"""Spell the Dutch time words that Whisper gets wrong, e.g. s'avonds for 's avonds.

The clipped article 's (from des) is a word of its own, but Whisper glues it to the next one.
None of these forms exists in Dutch, so they need neither context nor a model.
Example: `dutch_spelling.corrected("Gaan ze s'nachts?")` → `Gaan ze 's nachts?`.
"""

from __future__ import annotations

import re
from pathlib import Path

from lexifluent import yield_files


_PART = r"avond|ochtend?|morgen|middag|nacht"  # Parts of a day, with Whisper's zochtens for 's ochtends.
_START, _END = r"(?<![\w'’\-])", r"(?![\w\-])"
_FORMS = (
    # A misplaced apostrophe is proof enough, e.g. s'avonds, s'nacht and s'winters.
    re.compile(rf"{_START}[sz]['’]\s?({_PART}|winter|zomer|maandag|woensdag|zaterdag|zondag)s?{_END}", re.IGNORECASE),
    # Without one, the glued s has to be there twice, e.g. smiddags, zochtens and z'n avonds, but never z'n avond.
    re.compile(rf"{_START}(?:['’]?[sz]|s\s|z['’]n\s)({_PART})s{_END}", re.IGNORECASE),
    # Ochtends cannot stand alone, unlike a plural such as zomers.
    re.compile(rf"{_START}(?<!['’]s\s)(?<!\bdes\s)(ochtend)s{_END}", re.IGNORECASE),
)


def _spelled(match: re.Match[str]) -> str:
    """Write the article apart; a sentence start capitalizes the noun, e.g. S'avonds → 's Avonds."""

    noun = match[1].lower()
    noun = "ochtend" if noun == "ochten" else noun
    return f"'s {noun.capitalize() if match[0].lstrip("'’")[0].isupper() else noun}s"


def corrected(text: str) -> str:
    """Correct every misspelled time word and leave all other text alone, e.g. in a complete SRT file."""

    for form in _FORMS:
        text = form.sub(_spelled, text)
    return text


def moved(text: str, pos: int) -> int:
    """Follow a word start or end into the corrected text, e.g. every word after s'avonds shifts by one."""

    for form in _FORMS:
        shift = 0
        for match in form.finditer(text):
            if pos == match.start(1):
                shift += match.start() + len("'s ") - pos  # The noun itself, e.g. avonds in z'n avonds.
            elif pos > match.start():
                shift += len(_spelled(match)) - len(match[0])
        text, pos = form.sub(_spelled, text), pos + shift
    return pos


def correct_file(path: Path) -> bool:
    """Rewrite one subtitle file only when it needs it, e.g. right after transcription; report whether it changed."""

    text = path.read_text(encoding="utf-8-sig")
    if (new := corrected(text)) == text:
        return False
    yield_files.atomic_write(path, new)
    return True
