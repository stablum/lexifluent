"""Verify one provider role using synthetic input and the production request path."""

import argparse
import io
import math
from typing import NamedTuple
import wave

from lexifluent import ai_http, ai_profiles, cfg, i18n, resource_usage, whisper_cloud


def description(role: resource_usage.Kind) -> str:
    """Describe what leaves the computer, e.g. a second of generated silence."""

    if role == resource_usage.Kind.SPEECH:
        return i18n.tr("Check access to the voice catalog without generating speech.")
    if role == resource_usage.Kind.TRANSCRIPTION:
        return i18n.tr("Send one second of generated silence to the transcription model. This may use quota.")
    return i18n.tr("Ask the text model to reply with OK. This may use quota.")


class Failure(RuntimeError):
    """Carry safe guidance apart from the HTTP status, which belongs in the Activity trace, e.g. 401."""

    def __init__(self, message: str, status: int | None = None) -> None:
        """Keep the provider's own payload out, because it may echo a credential."""

        super().__init__(message)
        self.status = status


class Target(NamedTuple):
    """Distinguish the roles of the same account, e.g. Groq text and transcription."""

    profile: ai_profiles.Profile
    role: resource_usage.Kind

    def run(self, keys: dict[str, str]) -> str:
        """Use only the selected account for this request, without publishing any edits."""

        env = self.profile == ai_profiles.ENV
        settings = ai_profiles.Settings(() if env else (self.profile,))
        if self.role == resource_usage.Kind.TEXT:
            settings = settings._replace(text_ids=(self.profile.id,))
        elif self.role == resource_usage.Kind.TRANSCRIPTION:
            settings = settings._replace(speech_ids=(self.profile.id,))
        with ai_profiles.snapshot(settings, draft_keys=keys):
            try:
                if env:
                    if not ai_profiles.environment_key(cfg.DEFAULT_OPENAI_ENV_FILE):
                        raise ValueError
                elif self.profile.spec.requires_key:
                    self.profile.api_key()
            except (RuntimeError, ValueError, OSError):
                raise Failure(i18n.tr("Could not read the API key. Check your profile and credential store.")) from None
            try:
                if self.role == resource_usage.Kind.TRANSCRIPTION:
                    self._transcribe()
                    return i18n.tr("The transcription model accepted the test audio.")
                if self.role == resource_usage.Kind.SPEECH:
                    from lexifluent import cloud_tts

                    cloud_tts.check_access(self.profile)
                    return i18n.tr("Voice catalog accessible. Speech synthesis was not tested.")
                self._generate()
                return i18n.tr("The text model replied successfully.")
            except ai_http.NetworkError:
                raise Failure(i18n.tr("Could not reach the provider. Check the connection and try again.")) from None
            except ai_http.UpstreamLimit as exc:
                message = i18n.tr("The model host is temporarily overloaded. Try again later or choose another model.")
                if self.profile.provider == ai_profiles.Provider.OPENROUTER and self.profile.spec.text_model.endswith(":free"):
                    message = i18n.tr("The model host is temporarily overloaded. Try again later or select openrouter/free.")
                delay = ai_http.retry_seconds(exc.retry_after)
                if delay is not None and delay < 1_000_000:
                    message += " " + i18n.tr("Suggested wait: {seconds} s", seconds=math.ceil(delay))
                raise Failure(message, 429) from None
            except ai_http.RequestError as exc:
                if self.profile.provider in ai_profiles.MODELSCOPE_REGIONS:
                    if exc.status == 401:
                        hint = i18n.tr("Choose the ModelScope site where you created the token (.ai or .cn).")
                        raise Failure(hint, 401) from None
                    if exc.status == 403 and "bind your alibaba cloud account" in str(exc).lower():
                        hint = i18n.tr("Link your Alibaba Cloud account in ModelScope account settings.")
                        domain = "ai" if self.profile.provider == ai_profiles.Provider.MODELSCOPE_AI else "cn"
                        raise Failure(f"{hint} https://modelscope.{domain}/my/settings/account", 403) from None
                raise Failure(self._reason(exc.status), exc.status) from None
            except Exception:
                # Never display a raw provider payload or an exception that may echo a credential.
                raise Failure(self._reason(None)) from None

    def _reason(self, status: int | None) -> str:
        """Map API failures to safe guidance, e.g. distinguish rejected access from a busy service."""

        if status == 402:
            # Waiting cannot help, e.g. SambaNova rejects every request without a payment method.
            return i18n.tr("Payment required. Add a payment method or credits to your provider account.")
        if status == 429:
            return i18n.tr("Check the provider’s quota, rate limits and billing.")
        if not self.profile.spec.requires_key:
            return i18n.tr("Check the local sign-in and subscription.")
        if status in {401, 403}:
            return i18n.tr("Access denied. Check the API key, account and permissions.")
        if status and status >= 500:
            return i18n.tr("Provider temporarily unavailable. Try again later.")
        return i18n.tr("No usable response. Check that the selected model is available for this account.")

    def _generate(self) -> None:
        """Require usable output from the actual configured text model, e.g. a Responses API reply."""

        from lexifluent import openai_client

        args = argparse.Namespace(openai_timeout=30, openai_max_retries=0, library_ai=True, _provider_test=True)
        # Some models, such as GLM on SambaCloud or Z.ai, can reason even with automatic effort.
        thinking = self.profile.effort not in {"", "none", "off"}
        if not self.profile.effort and self.profile.provider in {ai_profiles.Provider.SAMBANOVA, ai_profiles.Provider.ZAI}:
            thinking = True
        payload = {"model": cfg.DEFAULT_OPENAI_TRANSLATION_MODEL, "input": "Reply with only the word OK.",
                   "max_output_tokens": 2048 if thinking else 128}
        response = openai_client.responses_api_request(args, payload)
        if response.get("error") or response.get("status") in {"failed", "incomplete"}:
            raise ValueError
        answer = openai_client.response_output_text(response).strip()
        if answer.strip(".*!\"'").casefold() != "ok":
            raise ValueError

    def _transcribe(self) -> None:
        """Build a one-second mono WAV in memory, without accessing recordings or videos."""

        audio = io.BytesIO()
        with wave.open(audio, "wb") as stream:
            stream.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
            stream.writeframes(bytes(32_000))
        work = ai_http.Work(self.role, self.profile.spec.speech_model, audio_ms=1000)
        whisper_cloud.transcribe_clip(self.profile, "en", audio.getvalue(), work, whisper_cloud.Effort(30, 0))
