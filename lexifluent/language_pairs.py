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
    def nested_at_root(cls, root: Path) -> LanguagePair | None:
        """Validate reserved catalog paths, for example `language-pairs/fr-de`."""

        if root.name.casefold() == PAIR_DIR:
            raise ValueError(f"Choose the base output directory or a catalog under {root}")
        if root.parent.name.casefold() != PAIR_DIR:
            return None
        pair = cls.parse(root.name)
        if pair == DEFAULT:
            raise ValueError(f"The Dutch–English catalog uses the base output directory: {root.parent.parent}")
        return pair

    @classmethod
    def at_root(cls, root: Path) -> LanguagePair:
        """Resolve the language owner of a catalog, including the original base directory."""

        return cls.nested_at_root(root) or DEFAULT

    def label(self, locale: str = "en") -> str:
        """Display a learner-first label, for example French · German reference."""

        return f"{language_name(self.learning, locale)} · {language_name(self.reference, locale)}"

    def direction(self, reverse: bool = False, locale: str = "en") -> str:
        """Display the question direction, which can run either way within a pair."""

        codes = self[::-1] if reverse else self
        return " → ".join(language_name(code, locale) for code in codes)


DEFAULT = LanguagePair("nl", "en")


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
    if standalone_at_root(root) or LanguagePair.nested_at_root(root) is not None:
        return root.parent.parent
    return root


def subtitle_base(root: Path, video: Path) -> Path:
    """Isolate sidecars for external videos, for example a clip shared by two pairs."""

    if video.parent == root / "videos":
        return video
    if not standalone_at_root(root) and LanguagePair.at_root(root) == DEFAULT:
        return video
    identity = hashlib.sha256(str(video.resolve()).encode()).hexdigest()[:16]
    return root / "local-subtitles" / f"{video.stem}-{identity}{video.suffix}"


class Registry:
    """Persist the enabled pairs and last selection independently from their catalogs."""

    def __init__(self, base: Path) -> None:
        self._path = base / "library" / "language-pairs.json"
        self.base = base
        self.active = DEFAULT
        self.pairs = (DEFAULT,)
        if self._path.exists():
            saved = json.loads(self._path.read_text(encoding="utf-8"))
            self.pairs = tuple(dict.fromkeys((DEFAULT, *map(LanguagePair.parse, saved["pairs"]))))
            self.active = LanguagePair.parse(saved["active"])
            if self.active not in self.pairs:
                raise ValueError("The active language pair is missing from the registry.")

    def select(self, pair: LanguagePair) -> None:
        """Commit a successfully opened pair, then update the live selection."""

        pairs = tuple(dict.fromkeys((*self.pairs, pair)))
        if pair != self.active or pairs != self.pairs:
            data = {"active": pair.key, "pairs": [item.key for item in pairs]}
            yield_files.atomic_write(self._path, json.dumps(data, indent=2) + "\n")
        self.active, self.pairs = pair, pairs
