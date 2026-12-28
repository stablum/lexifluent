"""Share provider selections between Settings and the inference runtime."""

from __future__ import annotations

import argparse
import json
import logging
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


_LOG = logging.getLogger(__name__)
NO_TEXT_PROVIDER = i18n.mark("No AI text provider configured")
SETUP = i18n.mark("In {tab}, add or select a profile for {role} and save.")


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

    action = i18n.tr(SETUP, tab=i18n.tr("AI providers"), role=i18n.tr("Text provider order"))
    return f"{i18n.tr(NO_TEXT_PROVIDER)}. {action}"


class Provider(StrEnum):
    """Identify a provider independently from user-chosen profile names."""

    OPENAI = "openai"
    CLAUDE = "claude"
    FREEMODEL = "freemodel"
    OPENROUTER = "openrouter"
    MODELSCOPE_AI = "modelscope_ai"
    MODELSCOPE = "modelscope"
    GROQ = "groq"
    ZAI = "zai"
    SAMBANOVA = "sambanova"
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
GLM_53_FREE = "z-ai/glm-5.3:free"

MODELSCOPE_REGIONS = (Provider.MODELSCOPE_AI, Provider.MODELSCOPE)
# These chat routes lack dependable native schemas. Send the schema in the prompt and validate locally.
PROMPT_JSON = (*MODELSCOPE_REGIONS, Provider.ZAI)

SPECS = {
    Provider.OPENAI: ProviderSpec("OpenAI", "https://api.openai.com/v1", cfg.DEFAULT_OPENAI_TRANSLATION_MODEL),
    Provider.CLAUDE: ProviderSpec("Claude subscription", "", "claude-haiku-5-5", requires_key=False),
    Provider.FREEMODEL: ProviderSpec("FreeModel", "https://freemodel.in/v1", cfg.DEFAULT_OPENAI_TRANSLATION_MODEL),
    Provider.OPENROUTER: ProviderSpec(
        "OpenRouter", "https://openrouter.ai/api/v1", GLM_53_FREE, "openai/whisper-large-v3-turbo",
    ),
    Provider.MODELSCOPE_AI: ProviderSpec("ModelScope (.ai)", "https://api-inference.modelscope.ai/v1", "Qwen/Qwen3.8-27B"),
    Provider.MODELSCOPE: ProviderSpec("ModelScope (.cn)", "https://api-inference.modelscope.cn/v1", "Qwen/Qwen3.8-27B"),
    Provider.GROQ: ProviderSpec("Groq", "https://api.groq.com/openai/v1", "qwen/qwen3.8-27b", "whisper-large-v3-turbo"),
    Provider.ZAI: ProviderSpec("Z.ai", "https://api.z.ai/api/paas/v4", "glm-4.7-flash"),
    Provider.SAMBANOVA: ProviderSpec("SambaNova", "https://api.sambanova.ai/v1", "gpt-oss-120b"),
    Provider.CLOUDFLARE: ProviderSpec(
        "Cloudflare Workers AI", "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai",
        "@cf/google/gemma-4-26b-a4b-it", "@cf/openai/whisper-large-v3-turbo",
    ),
    Provider.SPEECHIFY: ProviderSpec("Speechify", "https://api.speechify.ai/v1", "", tts_model="simba-3.5"),
    Provider.CARTESIA: ProviderSpec("Cartesia", "https://api.cartesia.ai", "", tts_model="sonic-3.6"),
}


LEGACY_LUNA = "~openai/gpt-luna-latest"


class Profile(NamedTuple):
    """Hold a named account and its system keyring reference."""

    id: str
    name: str
    provider: Provider
    account_id: str
    credential: str
    model: str = ""
    prompt_schema: bool = False
    funding: bool = False
    effort: str = ""

    @classmethod
    def edited(
        cls, name: str, provider: Provider, account_id: str, key: str, *, previous: Profile | None = None,
    ) -> Profile:
        """Validate a new profile or reuse its key when editing the same provider."""

        name, account_id, key = name.strip(), account_id.strip(), key.strip()
        if not name:
            raise ValueError(i18n.tr("Enter a profile name."))
        if provider == Provider.CLOUDFLARE:
            if not re.fullmatch(r"[a-fA-F0-9]{32}", account_id):
                raise ValueError(i18n.tr("Enter the 32-character Cloudflare account ID."))
        else:
            account_id = ""
        credential = ""
        if SPECS[provider].requires_key:
            if key and (not key.isascii() or any(char.isspace() for char in key)):
                raise ValueError(i18n.tr("The API key must be a single line without spaces."))
            if key:
                credential = uuid4().hex
            elif previous is not None and previous.provider == provider:
                credential = previous.credential
            else:
                raise ValueError(i18n.tr("Enter an API key for this provider."))
        profile = cls(previous.id if previous else uuid4().hex, name, provider, account_id, credential)
        if previous and previous.provider == provider:
            return profile._replace(model=previous.model, prompt_schema=previous.prompt_schema,
                                    funding=previous.funding, effort=previous.effort)
        return profile

    @property
    def spec(self) -> ProviderSpec:
        """Provide the model IDs for this profile's provider."""

        spec = SPECS[self.provider]
        return spec._replace(text_model=self.model) if self.model else spec

    @property
    def text_label(self) -> str:
        """Distinguish effort overrides for the same model, e.g. in performance statistics."""
        name = self.spec.text_model
        return f"{name} [{self.effort}]" if self.effort else name

    @property
    def speech_route(self) -> Profile:
        """Rank Whisper apart from the account's text model, e.g. a busy Groq Qwen must not block transcription."""
        return self._replace(model=self.spec.speech_model, prompt_schema=False, funding=False, effort="")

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


# The environment has a stable routing ID, but never a credential in the catalog.
ENV = Profile("env:openai", "OpenAI · .env", Provider.OPENAI, "", "")


class Purpose(StrEnum):
    """Distinguish text jobs whose priorities can differ, e.g. practice and translation."""

    TRANSLATION = "translation"
    TRANSLATION_REVIEW = "translation_review"
    TRANSCRIPT_REVIEW = "transcription_review"
    CHAPTERS = "chapters"
    VOCABULARY = "vocabulary"
    PRACTICE = "practice"


TASKS = {
    None: i18n.mark("Default for text"),
    Purpose.TRANSLATION: i18n.mark("Translation"),
    Purpose.TRANSLATION_REVIEW: i18n.mark("Translation review"),
    Purpose.TRANSCRIPT_REVIEW: i18n.mark("Transcription review"),
    Purpose.CHAPTERS: i18n.mark("Chapters"),
    Purpose.VOCABULARY: i18n.mark("Vocabulary"),
    Purpose.PRACTICE: i18n.mark("Practice"),
}


_DEVICES = frozenset({"cpu", "cuda"})


class Settings(NamedTuple):
    """Keep ordered profile IDs and sparse overrides, e.g. a separate practice order."""

    profiles: tuple[Profile, ...] = ()
    # None preserves automatic environment discovery for unconfigured and legacy clients.
    # An explicitly empty list must never start billing the environment account.
    text_ids: tuple[str, ...] | None = None
    speech_ids: tuple[str, ...] = ()  # Hosted transcription order. Empty means local Whisper.
    local_model: str = cfg.DEFAULT_WHISPER_MODEL
    local_device: str = cfg.whisper_device()
    overrides: tuple[tuple[Purpose, tuple[str, ...]], ...] = ()

    def _selected(self, profile_id: str) -> Profile:
        """Resolve saved IDs without copying environment secrets into the profile store."""
        if profile_id == ENV.id:
            return ENV
        for profile in self.profiles:
            if profile.id == profile_id:
                return profile
        raise ValueError("The selected AI provider profile is missing.")

    def order(self, purpose=None) -> tuple[str, ...] | None:
        """Only absent overrides inherit the default, e.g. practice can be explicitly disabled."""
        return dict(self.overrides).get(purpose, self.text_ids)

    def _resolve(self, ids: tuple[str, ...]) -> tuple[Profile, ...]:
        """Preserve the user's relative priorities, e.g. Groq before Workers AI."""
        if len(set(ids)) != len(ids):
            raise ValueError("Select each profile once.")
        return tuple(self._selected(key) for key in ids)

    def chain(self, purpose=None) -> tuple[Profile, ...]:
        """Resolve the text order of one task, e.g. a custom order for practice."""
        profiles = self._resolve(self.order(purpose) or ())
        if not all(profile.spec.text_model for profile in profiles):
            raise ValueError("The selected profile does not support text generation.")
        return profiles

    def speech_chain(self) -> tuple[Profile, ...]:
        """Resolve the hosted transcription order, e.g. empty while Whisper runs locally."""
        profiles = self._resolve(self.speech_ids)
        if not all(profile.spec.speech_model for profile in profiles):
            raise ValueError("The selected profile does not support transcription.")
        return profiles

    def repaired(self) -> Settings:
        """Drop saved choices this version cannot honor, e.g. a Whisper model removed by an update."""
        profiles = tuple(profile for profile in self.profiles if profile.id != ENV.id)
        known = {profile.id: profile for profile in (*profiles, ENV)}

        def usable(ids: tuple[str, ...], model="text_model") -> tuple[str, ...]:
            """Keep the remaining priorities. An emptied text order stays disabled, e.g. never bills .env instead."""
            return tuple(key for key in dict.fromkeys(ids) if key in known and getattr(known[key].spec, model))

        return Settings(
            profiles,
            None if self.text_ids is None else usable(self.text_ids),
            usable(self.speech_ids, "speech_model"),
            self.local_model if self.local_model in cfg.MODEL_CHOICES else cfg.DEFAULT_WHISPER_MODEL,
            self.local_device if self.local_device in _DEVICES else cfg.whisper_device(),
            tuple((purpose, usable(ids)) for purpose, ids in self.overrides),
        )

    def validate(self) -> None:
        """Reject dangling routes before writing credentials or dispatching a request."""
        if any(profile.id == ENV.id for profile in self.profiles):
            raise ValueError("Reserved environment profile ID.")
        self.chain()
        for purpose, _ in self.overrides:
            self.chain(purpose)
        self.speech_chain()
        if self.local_model not in cfg.MODEL_CHOICES or self.local_device not in _DEVICES:
            raise ValueError("Invalid local Whisper settings.")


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
    """Read one atomic record, tolerating choices from other versions, e.g. an unknown provider after a downgrade.

    The stored record stays intact until the next save, so returning to the other version restores its choices.
    """

    data = json.loads(store.setting(_SETTING, "{}"))
    # A CPU-only build cannot honor an older CUDA preference. Keep the saved profile intact.
    if cfg.whisper_device() == "cpu":
        data["local_device"] = "cpu"
    profiles = []
    ignored = []
    for row in data.pop("profiles", ()):
        if row["provider"] not in Provider:
            ignored.append(f"provider {row['provider']}")
            continue
        row["provider"] = Provider(row["provider"])
        if row["provider"] == Provider.OPENROUTER:
            # 0.7.109 always used paid Luna. Never change an existing account's route silently.
            row.setdefault("model", LEGACY_LUNA)
        profiles.append(Profile(**_known(row, Profile, ignored)))
    first = data.pop("text_id", "")
    backups = data.pop("fallback_ids", ())
    ids = data.pop("text_ids", (first, *backups) if first or backups else None)
    # Before 0.9.10 a single account handled all hosted transcription.
    speech = data.pop("speech_id", "")
    data["speech_ids"] = tuple(data.get("speech_ids", (speech,) if speech else ()))
    routes = data.pop("overrides", {})
    if not isinstance(routes, dict):
        raise ValueError("Invalid text provider orders.")
    ignored.extend(f"task {key}" for key in routes if key not in Purpose)
    overrides = tuple((Purpose(key), tuple(order)) for key, order in routes.items() if key in Purpose)
    saved = Settings(tuple(profiles), tuple(ids) if ids is not None else None, overrides=overrides,
                     **_known(data, Settings, ignored))
    settings = saved.repaired()
    ignored.extend(name for name, old, new in zip(Settings._fields, saved, settings, strict=True) if old != new)
    if ignored:
        _LOG.warning("Ignored saved AI choices that this version cannot use: %s", ", ".join(ignored))
    return settings


def _known(row: dict, record: type[NamedTuple], ignored: list[str]) -> dict:
    """Separate fields added by a newer version, e.g. after a downgrade, and note their names only."""

    ignored.extend(f"field {key}" for key in row if key not in record._fields)
    return {key: value for key, value in row.items() if key in record._fields}


def save(store: _Store, settings: Settings, keys: dict[str, str]) -> None:
    """Publish profile references after the new keys have been saved to the vault."""

    settings.validate()
    before = {profile.credential for profile in load(store).profiles if profile.credential}
    after = {profile.credential for profile in settings.profiles if profile.credential}
    data = settings._asdict() | {"profiles": [profile._asdict() for profile in settings.profiles]}
    data["overrides"] = dict(settings.overrides)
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


def _settings(args) -> Settings:
    """Honor pipeline snapshots before shared settings, e.g. during an unsaved provider test."""
    return getattr(args, "_ai_settings", None) or _task_settings.get() or _library_settings


def for_purpose(args, purpose: Purpose) -> argparse.Namespace:
    """Isolate a stage's route without changing the caller, e.g. reviewing a translation."""
    scoped = argparse.Namespace(**vars(args)) if args is not None else argparse.Namespace()
    scoped._ai_purpose = purpose
    # Long-lived practice and vocabulary services resolve their model on each job.
    if purpose not in (Purpose.PRACTICE, Purpose.VOCABULARY):
        if identity := text_identity(scoped):
            scoped.openai_translation_model = identity
    return scoped


def text_purpose(args) -> Purpose:
    """Keep the default task identical for settings and feedback, e.g. an unscoped CLI translation."""
    return getattr(args, "_ai_purpose", Purpose.TRANSLATION)


def text_chain(args: argparse.Namespace | None = None) -> tuple[Profile, ...]:
    """Resolve the order for the actual task, e.g. practice rather than subtitle translation."""
    return _settings(args).chain(text_purpose(args))


def text_disabled(args) -> bool:
    """Prevent an empty order from silently using a paid environment key."""
    return _settings(args).order(text_purpose(args)) == ()


_MODEL_SEPARATOR = " → "


def includes_models(saved: str, current: str) -> bool:
    """Reuse approved stock only if every possible author remains selected, e.g. after adding a backup."""
    if saved == current:
        return True
    if not saved or _MODEL_SEPARATOR not in current:
        return False
    return set(saved.split(_MODEL_SEPARATOR)).issubset(current.split(_MODEL_SEPARATOR))


def text_identity(args: argparse.Namespace | None = None) -> str:
    """Key reusable work by ordered models, e.g. a fallback answer is not primary-only stock."""
    return _MODEL_SEPARATOR.join(p.text_label for p in text_chain(args))


def text_profile(args: argparse.Namespace | None = None) -> Profile | None:
    """Keep initial prompt planning stable, e.g. when a backup handles part of a batch."""
    chain = text_chain(args)
    return chain[0] if chain else None


def using_workers_ai(args=None) -> bool:
    """Plan compatible batches before dispatch, e.g. Workers AI may win from third place."""
    chain = _settings(None).chain(Purpose.PRACTICE) if args is None else text_chain(args)
    return any(p.provider == Provider.CLOUDFLARE for p in chain)


def speech_chain(args: argparse.Namespace) -> tuple[Profile, ...]:
    """Read the transcription order for a library-owned pipeline, e.g. empty for a CLI run without --library-ai."""

    settings = getattr(args, "_ai_settings", None)
    return settings.speech_chain() if settings is not None else ()


def tts_profiles(provider: Provider) -> tuple[Profile, ...]:
    """List saved accounts for the specified synthesis engine."""

    settings = _task_settings.get() or _library_settings
    return tuple(profile for profile in settings.profiles if profile.provider == provider and profile.spec.tts_model)
