"""Describe immutable subtitle occurrences without depending on Qt or a player.

Example: `Transcript.load(path, 'es').context(0, 2, target_language='it')` identifies one exact word.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from lexifluent import srt


# Typographic twins of the apostrophe and hyphen, e.g. foto’s and foto's are one word.
_PLAIN = str.maketrans("’‘ʼ‐‑", "'''--")
# Punctuation of a sentence. Apostrophes and hyphens are left out because they can belong to a word, e.g. 's avonds.
_MARKS = ' .,;:!?…¿¡"“”„«»*'
_PAIRS = ("''", "()", "[]")
_ABBREVIATION = re.compile(r"[^\W\d_](?:\.[^\W\d_])+")  # Without its last period, e.g. d.w.z
# A clipped word starts with its apostrophe, e.g. 's in 's avonds; elsewhere that mark is a quote, as in the 'n' key.
_WORD = re.compile(r"(?:(?<!\S)['’](?=[stnmk]\b(?!['’])))?\w+(?:['’\-]\w+)*")


def normalized(text: str) -> str:
    """Fold case, spacing and apostrophe style while retaining accents; e.g. `Zo’n  vaart` and `zo'n vaart` are one term."""

    return " ".join(unicodedata.normalize("NFC", text.translate(_PLAIN)).casefold().split())


def headword(text: str) -> str:
    """Take the punctuation of its sentence off a term; e.g. `sjouwen?` is sjouwen, while 's avonds and a.m. stay whole."""

    term = text.translate(_PLAIN).strip(_MARKS)
    while len(term) > 2 and term[0] + term[-1] in _PAIRS:
        term = term[1:-1].strip(_MARKS)
    return f"{term}." if _ABBREVIATION.fullmatch(term) and f"{term}." in text else term


class Source(NamedTuple):
    """Snapshot a durable media reference; e.g. history survives file removal."""

    key: str
    video_id: str | None
    title: str
    url: str
    path: str

    @classmethod
    def local(cls, path: Path) -> Source:
        """Identify arbitrary local media by absolute path; e.g. a CLI input file."""

        path = path.resolve()
        digest = hashlib.sha256(os.path.normcase(str(path)).encode()).hexdigest()
        return cls(f"file:{digest}", None, path.stem, path.as_uri(), str(path))


class Token(NamedTuple):
    """Keep rendered punctuation separate from the word span; e.g. `woord,`."""

    display: str
    start: int
    end: int


def tokenize(text: str) -> list[Token]:
    """Split a subtitle into numbered pieces shared by the player, prompt and saved marks; e.g. `voorop,` keeps its comma."""

    tokens = []
    for part in re.finditer(r"\S+", text):
        matches = list(_WORD.finditer(part.group()))
        start = part.start() + matches[0].start() if matches else part.start()
        end = part.start() + matches[-1].end() if matches else start
        tokens.append(Token(part.group(), start, end))
    return tokens


class Cue(NamedTuple):
    """Keep timing and token offsets on the same source text; e.g. a Dutch cue."""

    start_ms: int
    end_ms: int
    text: str
    tokens: list[Token]


class Context(NamedTuple):
    """Supply the exact occurrence and nearby language; e.g. disambiguate `bank`."""

    language: str
    cue: Cue
    token: Token
    before: str
    after: str
    reference_hint: str
    target_language: str

    @property
    def surface(self) -> str:
        """Read the selected source span; e.g. retain the case of `Nederlandse`."""

        return self.cue.text[self.token.start:self.token.end]

    def document(self) -> dict[str, object]:
        """Serialize only linguistic context; e.g. exclude the video's private path."""

        return {
            "language": self.language, "target_language": self.target_language, "word": self.surface,
            "sentence": self.cue.text, "span": [self.token.start, self.token.end],
            "before": self.before, "after": self.after, "reference_text": self.reference_hint,
        }


class Selection(NamedTuple):
    """Separate capture time from cue time; e.g. click during an extended cue gap."""

    source: Source
    context: Context
    position: float
    clicked_at: float
    event_id: str


class LookupIdentity(NamedTuple):
    """Persist request policy beside its cache key; e.g. retries retain the original model."""

    key: str
    model: str
    version: int
    reasoning: str


TEXT_FIELDS = ("meaning", "lemma", "lemma_meaning", "part_of_speech", "note", "expression", "expression_meaning")
TOKEN_FIELDS = ("reference_tokens", "term_tokens")


class Meaning(NamedTuple):
    """Describe the complete term behind one click; e.g. `voorop` belongs to vooropstellen and means `make clear` here."""

    meaning: str
    lemma: str
    lemma_meaning: str
    part_of_speech: str
    note: str
    expression: str
    ambiguous: bool
    reference_tokens: tuple[int, ...] = ()
    expression_meaning: str = ""
    term_tokens: tuple[int, ...] = ()

    @classmethod
    def parse(cls, text: str) -> Meaning:
        """Reject malformed or empty model results and clean the terms; e.g. a copied `toch waar?` is saved as toch waar."""

        data = json.loads(text)
        if not isinstance(data, dict) or set(data) != set(cls._fields):
            raise ValueError("word translation has unexpected fields")
        for field in TEXT_FIELDS:
            if not isinstance(data[field], str) or len(data[field]) > 2000:
                raise ValueError(f"invalid word translation field: {field}")
            data[field] = data[field].strip()
        for field in ("lemma", "expression"):
            data[field] = headword(data[field])
        if type(data["ambiguous"]) is not bool or not data["meaning"] or not data["lemma"]:
            raise ValueError("word translation needs a meaning, lemma, and ambiguity flag")
        for field in TOKEN_FIELDS:
            tokens = data[field]
            if not isinstance(tokens, list) or any(type(idx) is not int or idx < 1 for idx in tokens):
                raise ValueError(f"invalid subtitle token numbers: {field}")
            data[field] = tuple(sorted(set(tokens)))
        return cls(**data)

    def completed(self) -> Meaning:
        """Keep an expression only when it says more than the lemma; e.g. plat with `platliggen` becomes that verb."""

        term = normalized(self.expression)
        gloss = self.expression_meaning or self.meaning
        if " " in term and term != normalized(self.lemma):
            return self._replace(expression_meaning=gloss)
        whole = self._replace(expression="", expression_meaning="")
        if not term or term == normalized(self.lemma):
            return whole
        return whole._replace(lemma=self.expression, lemma_meaning=gloss)


class Transcript:
    """Own source text and tokenization once for Python and Lua; e.g. avoid drift."""

    def __init__(self, language: str, cues: list[Cue]) -> None:
        """Keep cue indices stable for a launch; e.g. repeated words use distinct spans."""

        self.language = language
        self.cues = cues

    @classmethod
    def load(cls, path: Path, language: str) -> Transcript:
        """Tokenize Unicode words while preserving display text; e.g. `geïnteresseerd`."""

        cues = []
        for cue in srt.parse_srt(path.read_text(encoding="utf-8-sig")):
            text = html.unescape(re.sub(r"<[^>]*>", "", cue.text))
            cues.append(Cue(cue.start_ms, cue.end_ms, text, tokenize(text)))
        return cls(language, cues)

    def context(self, cue_idx: int, token_idx: int, reference: Transcript | None = None, *, target_language: str) -> Context:
        """Bind a token to its source sentence and two neighbors; e.g. split verbs."""

        cue = self.cues[cue_idx]
        token = cue.tokens[token_idx]
        if token.end <= token.start:
            raise ValueError("select a word rather than punctuation")
        before = " ".join(item.text for item in self.cues[max(0, cue_idx - 2):cue_idx])
        after = " ".join(item.text for item in self.cues[cue_idx + 1:cue_idx + 3])
        translated = ""
        if reference and reference is not self:
            translated = " ".join(item.text for _, item in reference.overlapping(cue))
        return Context(self.language, cue, token, before, after, translated, target_language)

    def overlapping(self, cue: Cue) -> Iterator[tuple[int, Cue]]:
        """Find the paired subtitle cues in display order, e.g. one long cue spans two short ones."""
        for idx, item in enumerate(self.cues, start=1):
            if item.start_ms < cue.end_ms and item.end_ms > cue.start_ms:
                yield idx, item

    def payload(self) -> list[dict[str, object]]:
        """Give Lua authoritative indices and words, so it needs no tokenizer; e.g. `sjouwen?` is drawn and sjouwen is named."""

        def piece(cue: Cue, token: Token) -> dict[str, object]:
            """Leave the word empty when there is nothing to click, e.g. for a loose dash."""

            word = headword(token.display) if token.end > token.start else ""
            return {"display": token.display, "word": word, "line": cue.text.count("\n", 0, token.start)}

        return [{"start": cue.start_ms / 1000, "end": cue.end_ms / 1000, "text": cue.text,
                 "tokens": [piece(cue, token) for token in cue.tokens]} for cue in self.cues]
