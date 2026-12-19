"""Verify one provider role using synthetic input and the production request path."""

import argparse
import io
from typing import NamedTuple
import wave

from lexifluent import ai_http, ai_models, ai_profiles, cfg, i18n, resource_usage, whisper_cloud


class Target(NamedTuple):
    """Distinguish the roles of the same account, e.g. Groq text and transcription."""

    profile: ai_profiles.Profile | None
    role: resource_usage.Kind

    @property
    def label(self) -> str:
        """Identify the exact account and model before any request is sent."""

        if self.profile is None:
            return f"{i18n.tr('OpenAI from environment')} · {cfg.DEFAULT_OPENAI_TRANSLATION_MODEL}"
        spec = self.profile.spec
        if self.role == resource_usage.Kind.TEXT:
            model = ai_models.model_label(self.profile)
        elif self.role == resource_usage.Kind.TRANSCRIPTION:
            model = f"{i18n.tr('Transcription')} · {spec.speech_model}"
        else:
            model = i18n.tr("Text to speech")
        return f"{self.profile.name} · {spec.label} · {model}"

    @property
    def description(self) -> str:
        """Describe what leaves the computer, e.g. a second of generated silence."""

        if self.role == resource_usage.Kind.SPEECH:
            return i18n.tr("Check access to the voice catalog without generating speech.")
        if self.role == resource_usage.Kind.TRANSCRIPTION:
            return i18n.tr("Send one second of generated silence to the transcription model. This may use quota.")
        return i18n.tr("Ask the text model to reply with OK. This may use quota.")

    def run(self, keys: dict[str, str]) -> str:
        """Use only the selected account for this request, without publishing any edits."""

        settings = ai_profiles.Settings()
        if self.profile:
            settings = settings._replace(profiles=(self.profile,))
            if self.role == resource_usage.Kind.TEXT:
                settings = settings._replace(text_id=self.profile.id)
            elif self.role == resource_usage.Kind.TRANSCRIPTION:
                settings = settings._replace(speech_id=self.profile.id)
        with ai_profiles.snapshot(settings, draft_keys=keys):
            try:
                if self.profile and self.profile.spec.requires_key:
                    self.profile.api_key()
                elif not self.profile and not ai_profiles.environment_key(cfg.DEFAULT_OPENAI_ENV_FILE):
                    raise ValueError
            except (RuntimeError, ValueError, OSError):
                raise RuntimeError(i18n.tr("Could not read the API key. Check your profile and credential store.")) from None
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
                raise RuntimeError(i18n.tr("Could not reach the provider. Check the connection and try again.")) from None
            except ai_http.UpstreamLimit as exc:
                message = i18n.tr("The model host is temporarily overloaded. Try again later or choose another model.")
                if self.profile and self.profile.provider == ai_profiles.Provider.OPENROUTER and self.profile.spec.text_model.endswith(":free"):
                    message = i18n.tr("The model host is temporarily overloaded. Try again later or select openrouter/free.")
                delay = exc.retry_after or ""
                if delay.isascii() and delay.isdigit() and len(delay) <= 6:
                    message += " " + i18n.tr("Suggested wait: {seconds} s", seconds=int(delay))
                raise RuntimeError(f"HTTP 429 · {message}") from None
            except ai_http.RequestError as exc:
                raise RuntimeError(self._reason(exc.status)) from None
            except Exception:
                # Never display a raw provider payload or an exception that may echo a credential.
                raise RuntimeError(self._reason(None)) from None

    def _reason(self, status: int | None) -> str:
        """Map API failures to safe guidance, e.g. distinguish rejected access from a busy service."""

        if status in {402, 429}:
            message = i18n.tr("Check the provider’s quota, rate limits and billing.")
        elif self.profile and not self.profile.spec.requires_key:
            message = i18n.tr("Check the local sign-in and subscription.")
        elif status in {401, 403}:
            message = i18n.tr("Access denied. Check the API key, account and permissions.")
        elif status and status >= 500:
            message = i18n.tr("Provider temporarily unavailable. Try again later.")
        else:
            message = i18n.tr("No usable response. Check that the selected model is available for this account.")
        return f"HTTP {status} · {message}" if status else message

    def _generate(self) -> None:
        """Require usable output from the actual configured text model, e.g. a Responses API reply."""

        from lexifluent import openai_client

        args = argparse.Namespace(openai_timeout=30, openai_max_retries=0, library_ai=True)
        payload = {"model": cfg.DEFAULT_OPENAI_TRANSLATION_MODEL, "input": "Reply with only the word OK.",
                   "max_output_tokens": 128}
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
        whisper_cloud.transcribe_clip(self.profile, "en", audio.getvalue(), work, timeout=30, retries=0)


def targets(settings: ai_profiles.Settings, has_key: bool) -> list[Target]:
    """Offer active roles first and include draft profiles before their first save."""

    roles = resource_usage.Kind
    choices = [Target(None, roles.TEXT)] if has_key else []
    for profile in settings.profiles:
        if profile.spec.text_model:
            choices.append(Target(profile, roles.TEXT))
        if profile.spec.speech_model:
            choices.append(Target(profile, roles.TRANSCRIPTION))
        if profile.spec.tts_model:
            choices.append(Target(profile, roles.SPEECH))
    priority = [Target(settings.text, roles.TEXT), Target(settings.speech, roles.TRANSCRIPTION)]
    return sorted(choices, key=lambda item: priority.index(item) if item in priority else len(priority))
