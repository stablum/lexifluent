"""Read how a video's own YouTube page writes its names, so a misheard one can be recognized.

Example: `video_names.context(metadata / "ID.info.json")` lists Fairphone for an interview about that phone.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

from lexifluent import transcription_rules as rules


_MAX_NAMES = 80
_LINK = re.compile(r"\S*(?:://|www\.|@)\S*|\S+\.(?:nl|com|be|org|net|eu|tv|ly)\b\S*", re.IGNORECASE)


def _names(text: str, language: str) -> Iterator[str]:
    """Find capitals that no sentence start explains, unless the first word is uncommon, e.g. Fairphone but not Bekijk."""

    for line in text.splitlines():
        if line.isupper():
            continue  # A shouted headline says nothing about capitals.
        line = _LINK.sub(" ", line)
        for match in rules.WORD.finditer(line):
            word = re.sub(r"['’]s$", "", match[0])
            initial = word[1:].islower() and rules.starts_sentence(line, match.start())
            if initial and (rules.zipf(word, language) or 0) >= 4:
                continue
            # Dutch writes compounds of a name with a hyphen, e.g. Fairphone-gebruikers.
            yield from (part for part in dict.fromkeys((word, *word.split("-"))) if len(part) > 2 and not part.islower())


def context(info: Path | None, language: str = "nl") -> dict:
    """Return the public title, channel and names, or nothing for a local file; links and contact details stay out."""

    try:
        page = json.loads(info.read_text(encoding="utf-8")) if info else {}
    except (OSError, ValueError):
        page = {}
    title, channel, description = (str(page.get(key) or "") for key in ("title", "channel", "description"))
    texts = [title, channel, *map(str, page.get("tags") or []), description]
    names = dict.fromkeys(name for text in texts for name in _names(text, language))
    if not (title or channel or names):
        return {}
    return {"title": title, "channel": channel, "names": list(names)[:_MAX_NAMES]}
