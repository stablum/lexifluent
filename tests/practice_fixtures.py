"""Reusable isolated vocabulary and deterministic question strategies for practice tests.

Example: `seed(db)` creates real relational Dutch vocabulary without network calls.
"""

from __future__ import annotations

import time

from lexifluent import practice
from lexifluent import vocabulary
from lexifluent import vocabulary_translate
from lexifluent import vocabulary_accretion


TERMS = [("liep", "walked", "Ik liep naar huis."), ("eventueel", "possibly", "Ik kom eventueel morgen."),
         ("winkel", "shop", "De winkel is open."), ("slim", "clever", "Dat is een slim plan.")]


class EmptyAuditor:
    """Keep unrelated playback tests offline; e.g. their fake translator never triggers real lexical API work."""

    def analyse(self, jobs):
        """Return cached negative discoveries for fixtures; e.g. no synthetic word grows the vocabulary."""

        return [vocabulary_accretion.Analysis(id=row["id"], vocabulary=[], splits=[]) for row in jobs]

    def verify(self, jobs):
        """Reject unexpected positive proposals in unrelated tests; e.g. morphology belongs to dedicated integration tests."""

        raise AssertionError("Empty fixture discoveries do not need verification")


def seed(db, terms=TERMS) -> None:
    """Capture and resolve genuine vocabulary rows; e.g. preserve the same source spans used by mpv."""

    translator = vocabulary_translate.WordTranslator()
    for idx, (surface, meaning, sentence) in enumerate(terms):
        start = sentence.index(surface)
        token = vocabulary.Token(surface, start, start + len(surface))
        cue = vocabulary.Cue(1000, 5000, sentence, [token])
        ctx = vocabulary.Context(db.pair.learning, cue, token, "", "", "", db.pair.reference)
        source = vocabulary.Source("video", "video", "Practice fixture", "https://youtu.be/video", "video.mkv")
        selection = vocabulary.Selection(source, ctx, 2, time.time() + idx, f"word:{idx}:{surface}")
        row = db.vocab.save(selection, translator.cache_identity(ctx.document()))
        db.vocab.claim_lookup("fixture")
        result = vocabulary.Meaning(meaning, surface, meaning, "term", "", "", False)
        db.vocab.finish_lookup(row["id"], "fixture", result)


class FakeGenerator:
    """Supply realistic display content with controllable failure and rejection paths."""

    model, reasoning = "test-provider", "low"

    def __init__(self) -> None:
        """Track actual batch calls; e.g. ensure cached rounds still work offline."""

        self.calls = []
        self.available = True
        self.rejected = set()

    def generate(self, rows: list[dict], direction: practice.Direction) -> list[dict]:
        """Keep fixed correct answers in the catalog; e.g. reverse practice gets only incorrect Dutch options."""

        self.calls.append((rows, direction))
        if not self.available:
            raise ConnectionError("test provider offline")
        en = {"fiets": ("car", "train"), "liep": ("ran", "stood"), "eventueel": ("eventually", "currently"),
              "winkel": ("market", "office"), "slim": ("slender", "cautious")}
        nl = {"fiets": ("auto", "trein"), "liep": ("rende", "stond"), "eventueel": ("uiteindelijk", "momenteel"),
              "winkel": ("markt", "kantoor"), "slim": ("slank", "voorzichtig")}
        results = []
        for row in rows:
            if direction == practice.Direction.TO_REFERENCE:
                choices = en.get(row["surface"], ("radio", "telephone"))
            else:
                choices = nl.get(row["surface"], ("radio", "telefoon"))
            distractors = [{"text": text, "explanation": f"{text} has a different meaning.",
                            "kind": "near_meaning"} for text in choices]
            draft = dict(lookup_id=row["lookup_id"], distractors=distractors,
                         explanation=f"{row['surface']} means {row['meaning']}.")
            if direction != practice.Direction.SOUND:
                draft.update(cue="", inflection=None)
            results.append({"draft": draft,
                            "verdict": {"lookup_id": row["lookup_id"], "valid": row["lookup_id"] not in self.rejected,
                                        "reason": "test quality verdict"}})
        return results
