"""Offline bilingual sentence fixtures with independent word and morphology judgments.

Example: tests can miss a superlative without failing bicycle or conditional-verb recall in the same sentence.
"""

from __future__ import annotations

import json

from tests import verb_fixtures
from lexifluent import practice
from lexifluent import sentence_practice as sentences


DUTCH = "De slimste buurman zou eventueel naar de fietsen lopen."
ENGLISH = "The cleverest neighbour would possibly walk to the bicycles."
MEANING_LINKS = [
    {"learning_text": ["De slimste buurman"], "reference_text": ["The cleverest neighbour"]},
    {"learning_text": ["zou", "lopen"], "reference_text": ["would", "walk"]},
    {"learning_text": ["eventueel"], "reference_text": ["possibly"]},
    {"learning_text": ["naar de fietsen"], "reference_text": ["to the bicycles"]},
]
ENTRIES = [
    {"surface": "slim", "lemma": "slim", "pos": "adjective", "sentence": "Hij is slim.", "meaning": "clever"},
    {"surface": "fiets", "lemma": "fiets", "pos": "noun", "sentence": "Mijn fiets is rood.", "meaning": "bicycle"},
    {"surface": "liep", "lemma": "lopen", "pos": "verb", "sentence": "Ik liep naar huis.", "meaning": "walked"},
]


def seed(db) -> list[int]:
    """Save genuine clicked words and translations; e.g. the supporting neighbour is intentionally absent from vocabulary."""

    return verb_fixtures.seed_vocab(db, ENTRIES)


def options(**changes) -> sentences.Options:
    """Use every fixture word in one natural sentence; e.g. a specific-error test never depends on random companion selection."""

    return sentences.Options(count=1, words=3, scene="shopping", **changes)


def assessment(grade: sentences.Grade) -> dict:
    """Turn a grade back into the provider's findings; e.g. every stored error was wrong wording."""

    errors = [error.model_dump() | {"learner_wording": "wrong"} for error in grade.errors]
    return grade.model_dump(exclude={"correct"}) | {"errors": errors}


def response(grade: sentences.Grade) -> dict:
    """Encode the real strict-schema response boundary; e.g. tests validate both JSON and semantic diagnostics."""

    return {"output_text": json.dumps(assessment(grade))}


class FakeSentenceProvider:
    """Supply controlled semantic and grammar outcomes while preserving the production model contracts."""

    model = "test-sentence-provider"
    reasoning = "low"

    def __init__(self) -> None:
        """Track actual requests independently; e.g. exact approved answers need no grading request."""

        self.calls = []
        self.graded = []
        self.available = True
        self.approved = True
        self.grade_result = None

    def generate(self, plans: list[dict], direction: practice.Direction, focus: list[str]) -> list[dict]:
        """Use varied forms of each requested saved concept; e.g. captured liep appears as the conditional zou lopen."""

        self.calls.append((plans, direction, focus))
        if not self.available:
            raise OSError("Sentence provider unavailable")
        result = []
        forms = {"slim": (["slimste"], ["cleverest"], ["superlative", "adjective_ending"]),
                 "fiets": (["fietsen"], ["bicycles"], ["plural"]),
                 "lopen": (["zou", "lopen"], ["would", "walk"], ["conditional", "person"])}
        for plan in plans:
            uses = []
            for word in plan["words"][:plan["max_words"]]:
                learning_text, reference_text, features = forms[word["lemma"]]
                uses.append(sentences.WordUse(word_id=word["word_id"], learning_forms=learning_text, reference_forms=reference_text,
                                               features=features, explanation="A valid new form of the saved dictionary word."))
            draft = sentences.Draft(anchor_word_id=plan["anchor_word_id"], scene=plan["scene"], learning_text=DUTCH, reference_text=ENGLISH,
                                     words=uses, alternatives=[], explanation="Use the superlative, plural and conditional in this situation.")
            links = [sentences.MeaningLink.model_validate(link) for link in MEANING_LINKS] if self.approved else []
            verdict = sentences.Verdict(anchor_word_id=plan["anchor_word_id"], valid=self.approved,
                                        reason="Controlled independent approval", links=links)
            result.append({"draft": draft.model_dump(), "verdict": verdict.model_dump()})
        return result

    def grade(self, document: dict) -> sentences.Grade:
        """Diagnose specific fixture errors or accept synonyms; e.g. an intelligentste paraphrase earns sentence credit without target recall."""

        self.graded.append(document)
        if not self.available:
            raise OSError("Sentence provider unavailable")
        if self.grade_result is not None:
            return self.grade_result
        content, answer = document["exercise"], document["learner_answer"]
        nl = document["direction"] == "to_learning"
        degree = "slimmere" in answer or "cleverer" in answer
        syntax = "eventueel zou" in answer or "possibly would" in answer
        synonym = "intelligentste" in answer or "smartest" in answer
        words, affected = [], []
        for word in content["words"]:
            adjective = "superlative" in word["features"]
            missing_target = synonym and adjective and nl
            fail = degree and adjective
            if fail:
                affected.append(word["word_id"])
            features = []
            for feature in word["features"]:
                value = None if missing_target or (not nl and feature == "adjective_ending") else not (fail and feature == "superlative")
                features.append(sentences.FormResult(feature=feature, correct=value, explanation="Specific controlled form judgment"))
            form_correct = None if missing_target else not fail
            words.append(sentences.WordResult(word_id=word["word_id"], meaning_correct=True, target_used=not missing_target,
                                               form_correct=form_correct, forms=features,
                                               explanation="Use the saved adjective too." if missing_target else "Independent target assessment"))
        errors = []
        if degree:
            evidence, correction = ("slimmere", "slimste") if nl else ("cleverer", "cleverest")
            errors.append(sentences.Error(kind="degree", word_ids=affected, evidence=evidence, correction=correction,
                                          source_forms=["cleverest"] if nl else ["slimste"],
                                          explanation="The source asks for the superlative, not the comparative."))
        if syntax:
            evidence, correction = ("eventueel zou", "zou eventueel") if nl else ("possibly would", "would possibly")
            errors.append(sentences.Error(kind="word_order", word_ids=[], evidence=evidence, correction=correction,
                                          source_forms=["would possibly"] if nl else ["zou eventueel"],
                                          explanation="Correct the finite-verb position while keeping the target meanings."))
        corrected = content["learning_text"] if nl else content["reference_text"]
        return sentences.Grade(confident=True, correct=not errors, corrected=corrected if errors else answer,
                                 corrected_meaning=content["reference_text"] if nl else content["learning_text"],
                                 explanation="Check the requested degree and sentence structure.", words=words, errors=errors, vocabulary=[])


class SimpleSentenceProvider:
    """Supply checked examples for an arbitrary test vocabulary; e.g. large-pool scheduling tests need more than the fixed three-word teaching corpus."""

    model, reasoning = "round-size-sentences", "low"

    def generate(self, plans, direction, focus):
        """Bind selected targets to literal evidence; e.g. cache and quota tests never depend on a paid linguistic judgment."""

        results = []
        for plan in plans:
            selected = plan["words"][:plan["max_words"]]
            words = [sentences.WordUse(word_id=row["word_id"], learning_forms=[row["lemma"]],
                                        reference_forms=[row["meaning"]], features=["base"], explanation="Controlled evidence.")
                     for row in selected]
            draft = sentences.Draft(anchor_word_id=plan["anchor_word_id"], scene=plan["scene"], words=words,
                                     learning_text="Ik leer " + " en ".join(row["lemma"] for row in selected) + ".",
                                     reference_text="I learn " + " and ".join(row["meaning"] for row in selected) + ".",
                                     alternatives=[], explanation="Controlled bilingual fixture.")
            verdict = sentences.Verdict(anchor_word_id=plan["anchor_word_id"], valid=True, reason="Controlled independent approval.")
            results.append({"draft": draft.model_dump(), "verdict": verdict.model_dump()})
        return results
