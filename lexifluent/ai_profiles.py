"""Share provider selections between Settings and the inference runtime."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple, Protocol
from uuid import uuid4

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import provider_credentials


NO_TEXT_PROVIDER = i18n.mark("No AI text provider configured")


def environment_key(path: str | os.PathLike[str] | None) -> str:
    """Check only the OpenAI fallback without importing secrets into the UI process environment."""

    if key := os.environ.get("OPENAI_API_KEY", "").strip():
        return key
    if not path:
        return ""
    try:
        lines = Path(path).expanduser().read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return ""
    for line in lines:
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and name.strip() == "OPENAI_API_KEY":
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                return value[1:-1].strip()
            return value
    return ""


def missing_text(error: str) -> bool:
    """Identify unconfigured text jobs, including failures already saved in the catalog."""

    return NO_TEXT_PROVIDER in error or "OPENAI_API_KEY is not set" in error or i18n.tr(NO_TEXT_PROVIDER) in error


def setup_help() -> str:
    """Guide a user with only transcription set up to the separate text selector."""

    action = i18n.tr("In {tab}, add or select a profile for {role} and save.",
                     tab=i18n.tr("AI providers"), role=i18n.tr("Translation, review, and practice"))
    return f"{i18n.tr(NO_TEXT_PROVIDER)}. {action}"


class Provider(StrEnum):
    """Identify a provider independently from user-chosen profile names."""

    OPENAI = "openai"
    CLAUDE = "claude"
    FREEMODEL = "freemodel"
    OPENROUTER = "openrouter"
    GROQ = "groq"
    CLOUDFLARE = "cloudflare"
    SPEECHIFY = "speechify"
    CARTESIA = "cartesia"


class ProviderSpec(NamedTuple):
    """Describe the fixed model and API endpoints offered by one provider."""

    label: str
    base_url: str
    text_model: str
    speech_model: str = ""
    tts_model: str = ""
    requires_key: bool = True


# Keep Gemma requests small enough to preserve cue coverage.
CLOUDFLARE_TEXT_CUES = 12

SPECS = {
    Provider.OPENAI: ProviderSpec("OpenAI", "https://api.openai.com/v1", cfg.DEFAULT_OPENAI_TRANSLATION_MODEL),
    Provider.CLAUDE: ProviderSpec("Claude subscription", "", "claude-haiku-5-5", requires_key=False),
    Provider.FREEMODEL: ProviderSpec("FreeModel", "https://freemodel.in/v1", cfg.DEFAULT_OPENAI_TRANSLATION_MODEL),
    Provider.OPENROUTER: ProviderSpec("OpenRouter", "https://openrouter.ai/api/v1", "~openai/gpt-luna-latest"),
    Provider.GROQ: ProviderSpec("Groq", "https://api.groq.com/openai/v1", "qwen/qwen3.8-27b", "whisper-large-v3-turbo"),
    Provider.CLOUDFLARE: ProviderSpec(
        "Cloudflare Workers AI", "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai",
        "@cf/google/gemma-4-26b-a4b-it", "@cf/openai/whisper-large-v3-turbo",
    ),
    Provider.SPEECHIFY: ProviderSpec("Speechify", "https://api.speechify.ai/v1", "", tts_model="simba-3.5"),
    Provider.CARTESIA: ProviderSpec("Cartesia", "https://api.cartesia.ai", "", tts_model="sonic-3.6"),
}


class Profile(NamedTuple):
    """Hold a named account and its system keyring reference."""

    id: str
    name: str
    provider: Provider
    account_id: str
    credential: str

    @classmethod
    def edited(
        cls, name: str, provider: Provider, account_id: str, key: str, *, previous: Profile | None = None,
    ) -> Profile:
        """Validate a new profile or reuse its key when editing the same provider."""

        name, account_id, key = name.strip(), account_id.strip(), key.strip()
        if not name:
            raise ValueError("Enter a profile name.")
        if provider == Provider.CLOUDFLARE:
            if not re.fullmatch(r"[a-fA-F0-9]{32}", account_id):
                raise ValueError("Enter the 32-character Cloudflare account ID.")
        else:
            account_id = ""
        credential = ""
        if SPECS[provider].requires_key:
            if key and (not key.isascii() or any(char.isspace() for char in key)):
                raise ValueError("The API key must be a single line without spaces.")
            if key:
                credential = uuid4().hex
            elif previous is not None and previous.provider == provider:
                credential = previous.credential
            else:
                raise ValueError("Enter an API key for this provider.")
        return cls(previous.id if previous else uuid4().hex, name, provider, account_id, credential)

    @property
    def spec(self) -> ProviderSpec:
        """Provide the model IDs for this profile's provider."""

        return SPECS[self.provider]

    def api_root(self) -> str:
        """Resolve the provider's fixed API origin and the Cloudflare account path."""

        return self.spec.base_url.format(account_id=self.account_id)

    def api_key(self) -> str:
        """Read the selected profile's key only when making a request."""

        cache = _task_keys.get()
        if cache is not None and self.credential in cache:
            return cache[self.credential]
        try:
            key = provider_credentials.get(self.credential)
        except RuntimeError as exc:
            raise RuntimeError(f"{exc} Edit the {self.name!r} profile in the AI providers tab.") from None
        if cache is not None:
            cache[self.credential] = key
        return key


class Settings(NamedTuple):
    """Select one account per inference role and retain the local Whisper preset."""

    profiles: tuple[Profile, ...] = ()
    text_id: str = ""
    speech_id: str = ""
    local_model: str = cfg.DEFAULT_WHISPER_MODEL
    local_device: str = cfg.whisper_device()

    def _selected(self, profile_id: str) -> Profile | None:
        """Resolve a saved selection or fail explicitly if its profile is missing."""

        if not profile_id:
            return None
        for profile in self.profiles:
            if profile.id == profile_id:
                return profile
        raise ValueError("The selected AI provider profile is missing.")

    @property
    def text(self) -> Profile | None:
        """Use a named text provider or the standard OpenAI environment."""

        return self._selected(self.text_id)

    @property
    def speech(self) -> Profile | None:
        """Use a named speech provider or run Whisper locally."""

        return self._selected(self.speech_id)


class _Store(Protocol):
    """Use the existing catalog settings operations without importing the catalog."""

    def setting(self, key: str, default: str) -> str:
        """Read one application preference, for example the profile document."""
        ...

    def set_setting(self, key: str, value: str) -> None:
        """Replace one application preference in a SQLite transaction."""
        ...


_SETTING = "ai_provider_profiles"
_library_settings = Settings()
_task_settings: ContextVar[Settings | None] = ContextVar("ai_provider_settings", default=None)
_task_keys: ContextVar[dict[str, str] | None] = ContextVar("ai_provider_keys", default=None)


def load(store: _Store) -> Settings:
    """Read one atomic settings record, for example before launching a job."""

    data = json.loads(store.setting(_SETTING, "{}"))
    # A CPU-only build cannot honor an older CUDA preference. Keep the saved profile intact.
    if cfg.whisper_device() == "cpu":
        data["local_device"] = "cpu"
    profiles = tuple(Profile(**(row | {"provider": Provider(row["provider"])})) for row in data.pop("profiles", ()))
    settings = Settings(profiles=profiles, **data)
    if (text := settings.text) and not text.spec.text_model:
        raise ValueError("The selected profile does not support text generation.")
    if (speech := settings.speech) and not speech.spec.speech_model:
        raise ValueError("The selected profile does not support transcription.")
    if settings.local_model not in cfg.MODEL_CHOICES or settings.local_device not in {"cpu", "cuda"}:
        raise ValueError("Invalid local Whisper settings.")
    return settings


def save(store: _Store, settings: Settings, keys: dict[str, str]) -> None:
    """Publish profile references after the new keys have been saved to the vault."""

    before = {profile.credential for profile in load(store).profiles if profile.credential}
    after = {profile.credential for profile in settings.profiles if profile.credential}
    data = settings._asdict() | {"profiles": [profile._asdict() for profile in settings.profiles]}
    added = []
    try:
        for reference in after - before:
            provider_credentials.put(reference, keys[reference])
            added.append(reference)
        store.set_setting(_SETTING, json.dumps(data, ensure_ascii=False))
    except Exception:
        for reference in added:
            provider_credentials.discard(reference)
        raise
    for reference in before - after:
        provider_credentials.discard(reference)


def use_library_settings(settings: Settings) -> None:
    """Make the latest committed profile selections visible to new desktop tasks."""

    global _library_settings
    _library_settings = settings


@contextmanager
def snapshot(settings: Settings | None = None, *, draft_keys: dict[str, str] | None = None) -> Iterator[None]:
    """Isolate a task's providers and keys, e.g. test an edit without saving it."""

    if settings is None and _task_settings.get() is not None:
        yield
        return
    token = _task_settings.set(settings or _library_settings)
    keys = _task_keys.set(dict(draft_keys or {}))
    try:
        yield
    finally:
        _task_keys.reset(keys)
        _task_settings.reset(token)


def text_profile(args: argparse.Namespace | None = None) -> Profile | None:
    """Resolve the current text provider from a pipeline or GUI task snapshot."""

    settings = getattr(args, "_ai_settings", None) or _task_settings.get() or _library_settings
    return settings.text


def using_workers_ai() -> bool:
    """Apply Workers AI recovery to the current text selection, e.g. a practice preparation job."""

    profile = text_profile()
    return profile is not None and profile.provider == Provider.CLOUDFLARE

def speech_profile(args: argparse.Namespace) -> Profile | None:
    """Read the fixed speech selection for a library-owned pipeline."""

    settings = getattr(args, "_ai_settings", None)
    return settings.speech if settings is not None else None


def tts_profiles(provider: Provider) -> tuple[Profile, ...]:
    """List saved accounts for the specified synthesis engine."""

    settings = _task_settings.get() or _library_settings
    return tuple(profile for profile in settings.profiles if profile.provider == provider and profile.spec.tts_model)
