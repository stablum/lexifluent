"""Describe learning and reference languages across catalog, playback, and AI requests."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import NamedTuple

from lexifluent import yield_files


# Whisper transcription codes. The reference language is generated from text.
SPEECH_CODES = frozenset("""
af am ar as az ba be bg bn bo br bs ca cs cy da de el en es et eu fa fi fo
fr gl gu ha haw he hi hr ht hu hy id is it ja jw ka kk km kn ko la lb ln lo
lt lv mg mi mk ml mn mr ms mt my ne nl nn no oc pa pl ps pt ro ru sa sd
si sk sl sn so sq sr su sv sw ta te tg th tk tl tr tt uk ur uz vi yi yo yue zh
""".split())
# These write no spaces between words, so a single word has no position in its line.
UNSPACED = frozenset({"bo", "ja", "km", "lo", "my", "th", "yue", "zh"})
_CODE = re.compile(r"[a-z]{2,3}", re.ASCII)
PAIR_DIR = "language-pairs"
STANDALONE_DIR = "standalone"


class LanguagePair(NamedTuple):
    """Keep the language being learned separate from the learner's reference language."""

    learning: str
    reference: str

    @classmethod
    def parse(cls, key: str) -> LanguagePair:
        """Validate a catalog identifier, for example `fr-de` for French with German."""

        learning, _, reference = key.strip().lower().partition("-")
        if learning not in SPEECH_CODES or not _CODE.fullmatch(reference) or learning == reference:
            raise ValueError(f"Invalid language pair: {key}")
        return cls(learning, reference)

    @property
    def key(self) -> str:
        """Return the filesystem-safe identifier, for example `fr-de`."""

        return f"{self.learning}-{self.reference}"

    def root(self, base: Path) -> Path:
        """Keep the original Dutch–English catalog at its existing location."""

        return base if self == DEFAULT else base / PAIR_DIR / self.key

    @classmethod
    def at_root(cls, root: Path) -> LanguagePair:
        """Resolve language roles independently of the learner, e.g. Dutch verb practice."""

        profile = Profile.nested_at_root(root)
        return profile.pair if profile else DEFAULT

    def label(self, locale: str = "en") -> str:
        """Display a learner-first label, for example French · German reference."""

        return f"{language_name(self.learning, locale)} · {language_name(self.reference, locale)}"

    def direction(self, reverse: bool = False, locale: str = "en") -> str:
        """Display the question direction, which can run either way within a pair."""

        codes = self[::-1] if reverse else self
        return " → ".join(language_name(code, locale) for code in codes)


DEFAULT = LanguagePair("nl", "en")


class Profile(NamedTuple):
    """Identify a catalog independently of its editable name, e.g. the second Dutch learner."""

    pair: LanguagePair
    number: int = 1

    @classmethod
    def parse(cls, key: str) -> Profile:
        """Accept original pair keys and canonical numbered siblings, e.g. `nl-en-2`."""

        pair, _, suffix = key.rpartition("-")
        if "-" not in pair:
            return cls(LanguagePair.parse(key))
        if not re.fullmatch(r"[1-9][0-9]*", suffix) or suffix == "1":
            raise ValueError(f"Invalid language profile: {key}")
        return cls(LanguagePair.parse(pair), int(suffix))

    @property
    def key(self) -> str:
        """Keep the original key for the first catalog, e.g. `es-fr`."""

        return self.pair.key if self.number == 1 else f"{self.pair.key}-{self.number}"

    def root(self, base: Path) -> Path:
        """Leave existing media and SQLite files in place, including the base Dutch catalog."""

        return self.pair.root(base) if self.number == 1 else base / PAIR_DIR / self.key

    @classmethod
    def nested_at_root(cls, root: Path) -> Profile | None:
        """Validate reserved paths, e.g. only additional Dutch–English catalogs are nested."""

        if root.name.casefold() == PAIR_DIR:
            raise ValueError(f"Choose the base output directory or a catalog under {root}")
        if root.parent.name.casefold() != PAIR_DIR:
            return None
        profile = cls.parse(root.name)
        if profile == ORIGINAL:
            raise ValueError(f"The Dutch–English catalog uses the base output directory: {root.parent.parent}")
        return profile


ORIGINAL = Profile(DEFAULT)


def language_name(code: str, locale: str = "en") -> str:
    """Resolve language display names when the GUI's Babel dependency is available."""

    from babel import Locale

    return Locale.parse(locale).languages.get(code, code)


def subtitle_path(video: Path, reference: str) -> Path:
    """Find a specific reference subtitle, for example `movie.de.srt`."""

    return video.with_name(f"{video.stem}.{reference}.srt")


def standalone_at_root(root: Path) -> bool:
    """Recognize a standalone run root, for example `standalone/es-transcribe`."""

    return root.parent.name.casefold() == STANDALONE_DIR


def output_base(root: Path) -> Path:
    """Locate app-wide settings and counters from a pair or standalone output root."""

    if root.name.casefold() == STANDALONE_DIR:
        return root.parent
    if standalone_at_root(root) or Profile.nested_at_root(root) is not None:
        return root.parent.parent
    return root


def subtitle_base(root: Path, video: Path) -> Path:
    """Isolate sidecars for external videos, for example a clip shared by two pairs."""

    if video.parent == root / "videos":
        return video
    if not standalone_at_root(root) and Profile.nested_at_root(root) is None:
        return video
    identity = hashlib.sha256(str(video.resolve()).encode()).hexdigest()[:16]
    return root / "local-subtitles" / f"{video.stem}-{identity}{video.suffix}"


class Registry:
    """Keep ordered profile names and the last selection outside learner data, e.g. across upgrades."""

    def __init__(self, base: Path) -> None:
        """Read older pair lists without changing any files, e.g. at first launch after an upgrade."""

        self._path = base / "library" / "language-pairs.json"
        self.base = base
        self.active = ORIGINAL
        self._names = {ORIGINAL: ""}
        self._legacy = False
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        match saved:
            case {"version": 1, "profiles": dict(names), "active": str(active)}:
                for key, name in names.items():
                    profile = Profile.parse(key)
                    if profile.key != key or not isinstance(name, str):
                        raise ValueError(f"Invalid language profile: {key}")
                    self._names[profile] = name.strip()
            case {"pairs": list(pairs), "active": str(active)} if "version" not in saved:
                self._legacy = True
                for key in pairs:
                    if not isinstance(key, str):
                        raise ValueError(f"Invalid language pair: {key}")
                    self._names[Profile(LanguagePair.parse(key))] = ""
            case _:
                raise ValueError(f"Invalid language profile registry: {self._path}")
        self.active = Profile.parse(active)
        if self.active not in self._names:
            raise ValueError("The active language profile is missing from the registry.")

    @property
    def profiles(self) -> tuple[Profile, ...]:
        """Return profiles in menu order, e.g. when copying all catalogs for a trial run."""

        return tuple(self._names)

    def next_profile(self, pair: LanguagePair) -> Profile:
        """Adopt a first CLI catalog but never reuse an unregistered sibling, e.g. after a failed save."""

        profile = Profile(pair)
        while profile in self._names or (profile.number > 1 and profile.root(self.base).exists()):
            profile = Profile(pair, profile.number + 1)
        return profile

    def name(self, profile: Profile) -> str:
        """Keep user input separate from generated suffixes, e.g. when renaming a profile."""

        return self._names.get(profile, "")

    def label(self, profile: Profile, locale: str = "en") -> str:
        """Disambiguate unnamed learners and namesakes, e.g. Dutch · English (2)."""

        label = profile.pair.label(locale)
        name = self.name(profile)
        siblings = (p for p in self._names if p.pair == profile.pair and p != profile)
        if any(not name or self.name(p).casefold() == name.casefold() for p in siblings):
            label += f" ({profile.number})"
        return f"{label} — {name}" if name else label

    def select(self, profile: Profile, name: str | None = None) -> None:
        """Publish the new registry before changing live state, e.g. when naming an old catalog."""

        names = self._names.copy()
        names[profile] = self.name(profile) if name is None else name.strip()
        if profile == self.active and names == self._names:
            return
        if self._legacy:
            backup = self._path.with_suffix(".pre-profiles.json")
            if not backup.is_file():
                yield_files.atomic_copy(self._path, backup)
        data = {"version": 1, "active": profile.key, "profiles": {p.key: value for p, value in names.items()}}
        yield_files.atomic_write(self._path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        self._legacy = False
        self.active, self._names = profile, names
