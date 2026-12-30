"""Write word dictation questions on this computer, without asking an AI provider.

Example: the learner hears hart and types it. Its meaning is shown because hard sounds the same.
"""

import logging
import subprocess

from lexifluent import language_pairs
from lexifluent import practice
from lexifluent import practice_generate
from lexifluent import sound_pairs


# Local questions stay valid whichever AI provider is selected.
POLICY = dict(model="local", reasoning="", prompt_version=1)


class Writer:
    """Stand in for an AI question generator, e.g. word dictation also works offline."""

    def __init__(self, pair: language_pairs.LanguagePair) -> None:
        """Bind the course, since homophones belong to the learning language."""

        self._pair = pair

    def generate(self, rows: list[dict], direction: practice.Direction) -> list[dict]:
        """Approve every word, noting whether its sound settles the spelling, e.g. not for hart, which could be hard."""

        words = {row["lookup_id"]: practice_generate.term(row, direction)["answer"] for row in rows}
        try:
            twins = sound_pairs.homophones(list(words.values()), self._pair.learning)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            # The exercise still works, since every question then shows the meaning.
            logging.getLogger(__name__).warning("Homophone check failed: %s", exc)
            twins = None
        verdict = dict(valid=True, reason="Saved vocabulary")
        return [dict(draft=dict(lookup_id=key, ambiguous=twins is None or bool(twins[word])),
                     verdict=dict(verdict, lookup_id=key)) for key, word in words.items()]
