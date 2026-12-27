"""Sentence translation contracts with separate vocabulary meaning and inflection credit.

Example: a wrong superlative can fail form recall while preserving credit for the adjective's meaning.
"""

from __future__ import annotations

import difflib
import enum
import itertools
import os
import re
from typing import Literal

import pydantic as pd

from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import practice
from lexifluent import verb_practice
from lexifluent import vocabulary_learning as learning


SCENES = {"home": i18n.mark('Home and family'), "shopping": i18n.mark('Shopping'), "work": i18n.mark('Work and study'),
          "travel": i18n.mark('Travel and directions'), "food": i18n.mark('Food and cafés'), "appointments": i18n.mark('Appointments and services'),
          "social": i18n.mark('Conversations and plans'), "hobbies": i18n.mark('Hobbies and free time'), "public_life": i18n.mark('News and public life')}
FORMS = {"base": i18n.mark('Base form'), "person": i18n.mark('Subject and person'), "present": i18n.mark('Present tense'), "past": i18n.mark('Past tense'),
         "perfect": i18n.mark('Perfect tenses'), "future": i18n.mark('Future'), "conditional": i18n.mark('Conditionals'), "subjunctive": i18n.mark('Subjunctive'),
         "imperative": i18n.mark('Imperative'), "singular": i18n.mark('Singular'), "plural": i18n.mark('Plural'), "comparative": i18n.mark('Comparatives'),
         "superlative": i18n.mark('Superlatives'), "adjective_ending": i18n.mark('Adjective endings'), "possessive": i18n.mark('Possessives'),
         "diminutive": i18n.mark('Diminutives')}
Form = Literal["base", "person", "present", "past", "perfect", "future", "conditional", "subjunctive",
               "imperative", "singular", "plural", "comparative", "superlative", "adjective_ending", "possessive", "diminutive"]
_MARKS = " .,;:!?"  # Punctuation that a quoted word leaves behind, e.g. in "caldo.".
ErrorKind = Literal["meaning", "omission", "extra_content", "word_order", "verb_form", "agreement", "article",
                    "preposition", "spelling", "degree", "number", "idiom", "transcription", "other"]


class Direction(str, enum.Enum):
    """Separate dictation from translation skills; e.g. hearing Dutch does not count as English-to-Dutch writing."""

    TO_LEARNING = "to_learning"
    TO_REFERENCE = "to_reference"
    DICTATION = "dictation"

    def label_for(self, pair: language_pairs.LanguagePair) -> str:
        """Name the actual exercise, e.g. French dictation or French → Italian."""

        if self == self.DICTATION:
            language = language_pairs.language_name(pair.learning, i18n.language())
            return i18n.tr('{language} dictation', language=language)
        return practice.Direction(self.value).label_for(pair)


class Options(pd.BaseModel):
    """Configure whole-sentence recall; e.g. ten questions with up to two saved words each."""

    model_config = pd.ConfigDict(extra="forbid")
    direction: Direction = Direction.TO_LEARNING
    count: int = pd.Field(default=3, ge=1, le=50)
    words: int = pd.Field(default=2, ge=1, le=3)
    scene: str = "mixed"
    include_early: bool = False

    @pd.field_validator("scene")
    @classmethod
    def scene_exists(cls, value: str) -> str:
        """Reject unsupported contexts before network calls; e.g. a saved typo cannot invent a scenario."""

        if value not in {"mixed", *SCENES}:
            raise ValueError("Unknown sentence context")
        return value


class WordUse(practice.Content):
    """Ground an inflected target in both sentences; e.g. liep becomes zullen lopen without changing its saved meaning."""

    word_id: int
    learning_forms: list[str] = pd.Field(min_length=1, max_length=5)
    reference_forms: list[str] = pd.Field(min_length=1, max_length=5)
    features: list[Form] = pd.Field(min_length=1, max_length=5)
    explanation: str = pd.Field(min_length=3, max_length=700)

    @pd.field_validator("features")
    @classmethod
    def distinct_features(cls, values: list[Form]) -> list[Form]:
        """Count each grammatical feature once, e.g. a repeated plural tag before independent review."""

        return list(dict.fromkeys(values))

    def prepare_for_audit(self, learning_text: str, reference_text: str) -> None:
        """Resolve redundant or reversed labels before review, e.g. base plus singular for Haus."""
        if len(self.features) > 1 and "base" in self.features:
            self.features.remove("base")

        def present(forms: list[str], text: str) -> bool:
            """Require exact evidence on the proposed side, e.g. never infer an absent inflection."""
            return all(form.strip() and form.casefold() in text.casefold() for form in forms)

        if present(self.learning_forms, learning_text) and present(self.reference_forms, reference_text):
            return
        if present(self.learning_forms, reference_text) and present(self.reference_forms, learning_text):
            self.learning_forms, self.reference_forms = self.reference_forms, self.learning_forms


class Draft(practice.Content):
    """Pair natural sentences around saved learning targets; e.g. supporting vocabulary is freely allowed."""

    anchor_word_id: int
    scene: str
    learning_text: str = pd.Field(min_length=3, max_length=600)
    reference_text: str = pd.Field(min_length=3, max_length=700)
    words: list[WordUse] = pd.Field(min_length=1, max_length=3)
    alternatives: list[str] = pd.Field(max_length=6)
    explanation: str = pd.Field(min_length=3, max_length=1200)

    def check(self, plan: dict) -> set[int]:
        """Validate the anchor, selected companions and exact evidence; e.g. a particle must really occur."""

        ids = {row.word_id for row in self.words}
        candidates = {row["word_id"] for row in plan["words"]}
        if len(ids) > plan["max_words"]:
            raise ValueError("The sentence exceeds its saved vocabulary limit")
        if (self.anchor_word_id != plan["anchor_word_id"] or self.anchor_word_id not in ids
                or ids - candidates or len(ids) != len(self.words)):
            raise ValueError("Sentence targets were missing, duplicated or substituted")
        if self.scene not in SCENES or (not plan["allow_context_change"] and self.scene != plan["scene"]):
            raise ValueError("The sentence changed its requested life context")
        for row in self.words:
            if "base" in row.features and len(row.features) > 1:
                raise ValueError(f"Choose either base alone or specific grammatical tags for word {row.word_id}.")
            if {"singular", "plural"} <= set(row.features):
                raise ValueError(f"Choose one grammatical number for word {row.word_id}.")
            for language, text, forms in (("learning", self.learning_text, row.learning_forms), ("reference", self.reference_text, row.reference_forms)):
                for form in forms:
                    if not form.strip() or form.casefold() not in text.casefold():
                        raise ValueError(f"The {language} evidence {form!r} for word {row.word_id} is absent from its sentence; use exact substrings.")
        if any(not text.strip() or len(text) > 1000 for text in self.alternatives):
            raise ValueError("Invalid accepted sentence alternative")
        return ids


class Drafts(practice.Content):
    """Bound a generation batch by locally chosen anchors; e.g. four complete bilingual pairs at a time."""

    questions: list[Draft]


class Decision(practice.Content):
    """Audit content independently of identifier bookkeeping; e.g. each required question slot receives a real decision."""

    valid: bool
    reason: str


class Alignment(practice.Content):
    """Align exact fragments of one idea, or admit a gap; e.g. 'oft' has no match in an answer without 'spesso'."""

    learning_text: list[str]
    reference_text: list[str]

    @pd.field_validator("learning_text", "reference_text")
    @classmethod
    def split_fragments(cls, pieces: list[str]) -> list[str]:
        """Parse separated evidence such as 'bere ... acqua' before checking every span and intervening word."""
        return [part.strip() for piece in pieces for part in re.split(r"\s+(?:\.{3}|…)\s+", piece)]

    def locate(self, field: str, text: str) -> set[int]:
        """Find the characters of one side; e.g. a fabricated or mistyped 'mussste' raises instead of matching 'musste'."""

        def matches(fragment: str) -> list[re.Match]:
            """Find whole words only, though elided articles like Italian L' can be immediately followed by a noun."""
            left = r"(?<!\w)" if re.match(r"\w", fragment) else ""
            right = r"(?!\w)" if re.search(r"\w$", fragment) else ""
            return list(re.finditer(left + re.escape(fragment) + right, text, re.IGNORECASE))

        role, found = field.removesuffix("_text"), set()
        # Tokenized alignments may include commas alongside words, e.g. ["Mann", ",", "der"].
        fragments = [piece.strip() for piece in getattr(self, field) if re.search(r"\w", piece)]
        if getattr(self, field) and not fragments:
            raise ValueError(f"A {role} language audit fragment contains no words.")
        for fragment in fragments:
            # Reviewers join separated words, e.g. 'vivere da vicino' from 'vivere questo momento da vicino'.
            groups = [matches(fragment)]
            if not groups[0]:
                groups = [matches(word) for word in re.findall(r"\w+", fragment)]
            if not all(groups):
                raise ValueError(f"The {role} language audit fragment {fragment!r} is absent from its sentence.")
            for match in itertools.chain.from_iterable(groups):
                found.update(range(match.start(), match.end()))
        return found


class MeaningLink(Alignment):
    """Demand both sides of an idea in new exercises; e.g. 'would walk' can match 'zou' and 'lopen'."""

    learning_text: list[str] = pd.Field(min_length=1)
    reference_text: list[str] = pd.Field(min_length=1)


class AuditDecision(Decision):
    """Require evidence beyond the saved words; e.g. 'from the menu' needs a Dutch counterpart."""

    links: list[MeaningLink]

    def check_quotes(self, **pair: str) -> None:
        """Refuse evidence that neither text contains, e.g. a rejection because of an invented verb."""

        for field, text in pair.items():
            for link in self.links:
                link.locate(field, text)

    def open_words(self, **pair: str) -> dict[str, list[str]]:
        """List the words that no sound link settles, e.g. 'oft' matched with nothing or with an absent 'spesso'."""

        covered = {field: set() for field in pair}
        for link in self.links:
            try:
                sides = {field: link.locate(field, text) for field, text in pair.items()}
            except ValueError:
                continue
            if all(sides.values()):
                for field, found in sides.items():
                    covered[field] |= found
        return {field: [word.group() for word in re.finditer(r"\w+", text) if word.start() not in covered[field]]
                for field, text in pair.items()}

    def check_pair(self, *, learning_text: str, reference_text: str) -> None:
        """Check that accepted links exist and cover both texts; e.g. a fabricated counterpart cannot pass."""

        pair = dict(learning_text=learning_text, reference_text=reference_text)
        self.check_quotes(**pair)
        for field, words in self.open_words(**pair).items():
            if words:
                role = field.removesuffix("_text").capitalize()
                raise ValueError(f"{role} language details without a matched counterpart: {' '.join(words)}.")


class Review(AuditDecision):
    """Judge a learner's sentence, where a gap is a finding and no malformed reply, e.g. 'oft' without a match."""

    links: list[Alignment]


class OpenWord(practice.Content):
    """Settle one unmatched word by itself, e.g. 'Ich' is expressed by the verb ending in 'ho'."""

    reason: str
    counterpart: str
    fits: bool


class Verdict(AuditDecision):
    """Bind bilingual evidence to the local anchor, e.g. cache an approved link for a dictation hint."""

    anchor_word_id: int
    links: list[MeaningLink] = pd.Field(default_factory=list)


class FormResult(practice.Content):
    """Track a specific inflection when assessable; e.g. an omitted word supplies no evidence about its plural ending."""

    feature: Form
    correct: bool | None
    explanation: str = pd.Field(min_length=1, max_length=500)


class WordResult(practice.Content):
    """Keep lexical understanding distinct from form accuracy; e.g. slimmer shows the concept but misses a required superlative."""

    word_id: int
    meaning_correct: bool
    target_used: bool
    form_correct: bool | None
    explanation: str = pd.Field(min_length=1, max_length=700)
    forms: list[FormResult] = pd.Field(min_length=1, max_length=5)

    @property
    def correct(self) -> bool:
        """Rate the saved word independently of unrelated grammar; e.g. a global word-order error need not fail all targets."""

        return self.meaning_correct and self.form_correct is not False

    def excuse(self) -> None:
        """Drop a failure that no mistake supports, without inventing credit for its form, e.g. of an accepted synonym."""

        self.meaning_correct, self.form_correct = True, None
        for form in self.forms:
            form.correct = form.correct or None


class Error(practice.Content):
    """Attach a concrete correction only to affected targets; e.g. a supporting-word mistake can have no saved word IDs."""

    kind: ErrorKind
    word_ids: list[int] = pd.Field(max_length=3)
    evidence: str = pd.Field(max_length=2000)
    correction: str = pd.Field(min_length=1, max_length=1000)
    explanation: str = pd.Field(min_length=3, max_length=900)
    source_forms: list[str] = pd.Field(max_length=8)


class WrongLanguage(ValueError):
    """Mark a grade that corrects into the prompt's language, e.g. German feedback on a requested Italian answer."""


class UnlistedChange(ValueError):
    """Mark a correction that silently alters the answer, e.g. 'auf der' for 'auf die' without a finding."""


class Grade(practice.Content):
    """Persist whole-sentence correctness plus diagnostic word/form evidence; e.g. uncertain judgments stay pending."""

    confident: bool
    correct: bool
    corrected: str = pd.Field(min_length=3, max_length=1000)
    corrected_meaning: str = pd.Field(min_length=3, max_length=1000)
    explanation: str = pd.Field(min_length=3, max_length=1500)
    words: list[WordResult] = pd.Field(min_length=1, max_length=3)
    errors: list[Error] = pd.Field(max_length=15)
    vocabulary: list[learning.Correction] = pd.Field(max_length=10)

    def orient(self, source: str, target: str) -> None:
        """Recover unambiguous wrong-language feedback from the audited pair, e.g. a wholly unrelated answer."""
        if self.correct:
            return
        reversed_pair = (self.corrected, self.corrected_meaning) == (source, target)
        # A provider may translate the learner's unrelated reply into both fields and cite the entire prompt as its fix.
        copied_reply = (self.corrected == self.corrected_meaning and not self.vocabulary
                        and all(not word.meaning_correct for word in self.words)
                        and any(error.correction == source for error in self.errors))
        if not (reversed_pair or copied_reply):
            return
        self.corrected, self.corrected_meaning = target, source
        for error in self.errors:
            if error.correction == source:
                error.correction = target

    def reconcile_sources(self, source: str, *, drop: bool) -> None:
        """Restore misquoted source words, e.g. 'meinen' for 'meinem'; after a failed repair drop a highlight that matches nothing."""

        words = {word.casefold(): word for word in re.findall(r"\w+", source)}
        for error in self.errors:
            quotes = []
            for form in error.source_forms:
                near = difflib.get_close_matches(form.strip().casefold(), words, n=1, cutoff=0.75)
                if form.strip() and form in source:
                    quotes.append(form)
                elif near or not drop:
                    quotes.append(words[near[0]] if near else form)
            error.source_forms = list(dict.fromkeys(quotes))

    def reconcile_omissions(self, document: dict) -> None:
        """Ground omission feedback, e.g. an absent noun cannot demonstrate a singular ending."""
        for word in self.words:
            if not word.target_used and not word.meaning_correct and word.form_correct is None:
                for form in word.forms:
                    form.correct = None

        # A full replacement may cite every omitted noun by name but omit their database IDs.
        if self.correct or not self.confident or len(self.errors) != 1:
            return
        error, = self.errors
        if error.word_ids or error.evidence != document["learner_answer"] or error.correction != self.corrected:
            return
        if any(word.target_used or word.meaning_correct for word in self.words):
            return
        exercise = document["exercise"]
        learning = document["direction"] == "to_learning"
        target = exercise["learning_text" if learning else "reference_text"]
        source = exercise["reference_text" if learning else "learning_text"]
        forms = "reference_forms" if learning else "learning_forms"
        cited = set(error.source_forms)
        complete = cited == {source} or all(w[forms] and set(w[forms]) <= cited for w in exercise["words"])
        if self.corrected == target and complete:
            error.word_ids = [w.word_id for w in self.words]

    def reconcile_targets(self, document: dict) -> None:
        """Settle a failed word that no error cites, e.g. a right 'überstehen' in a sentence that fails for 'in Büro'."""

        key = "learning_forms" if document["direction"] == "to_learning" else "reference_forms"
        saved = {word["word_id"]: [verb_practice.normalized(form) for form in word[key]] for word in document["exercise"]["words"]}
        cited = {word_id for error in self.errors for word_id in error.word_ids}
        texts = [verb_practice.normalized(text) for text in (document["learner_answer"], self.corrected)]
        for word in self.words:
            forms = saved.get(word.word_id)
            if word.correct or word.word_id in cited or not forms:
                continue
            naming = (error for error in self.errors if any(
                f" {form} " in f" {verb_practice.normalized(text)} " for form in forms for text in (error.evidence, error.correction)))
            if error := next(naming, None):
                error.word_ids.append(word.word_id)
            elif all(f" {form} " in f" {text} " for form in forms for text in texts):
                word.excuse()
        self.correct = not self.errors and all(word.correct for word in self.words)

    def check(self, answer: str, content: dict, direction: str) -> None:
        """Reject fabricated or inconsistent diagnostics; e.g. a whole-sentence failure cannot blindly punish unrelated words."""

        if not self.confident:
            raise ValueError("The correction was uncertain. Retry or report the exercise; no failure was recorded.")
        expected = {row["word_id"]: set(row["features"]) for row in content["words"]}
        words = {row.word_id: row for row in self.words}
        if len(words) != len(self.words) or set(words) != set(expected):
            raise ValueError("The grader omitted or substituted target words")
        if self.correct != (not self.errors and all(row.correct for row in self.words)):
            raise ValueError("Contradictory sentence and vocabulary grading")
        if self.correct != (verb_practice.normalized(self.corrected) == verb_practice.normalized(answer)):
            raise ValueError("Correction contradicts the punctuation and spelling policy")
        affected = set()
        source = content["reference_text" if direction == "to_learning" else "learning_text"]
        if direction != "dictation":
            target = content["learning_text" if direction == "to_learning" else "reference_text"]
            original = verb_practice.normalized(source)
            if original != verb_practice.normalized(target) and verb_practice.normalized(self.corrected) == original:
                raise WrongLanguage("The correction copies the source instead of translating it into the answer language.")
            if original != verb_practice.normalized(target) and (
                verb_practice.normalized(self.corrected) == verb_practice.normalized(self.corrected_meaning)
                or any(verb_practice.normalized(e.correction) == original for e in self.errors)
            ):
                raise WrongLanguage("Use the answer language for every correction and the source language for its translation.")
        for error in self.errors:
            for form in error.source_forms:
                if not form.strip() or form not in source:
                    raise ValueError(f"Correction evidence was absent from the original source sentence: {form!r}. "
                                     "Copy an exact source span or use [] for a global error.")
            if error.evidence and error.evidence.casefold() not in answer.casefold():
                raise ValueError("Correction evidence was absent from the submitted sentence")
            if len(error.word_ids) != len(set(error.word_ids)) or not set(error.word_ids) <= set(words):
                raise ValueError("An error was attributed to unknown vocabulary")
            conflicts = [word_id for word_id in error.word_ids if words[word_id].correct]
            if conflicts:
                raise ValueError(f"An error contradicts its word assessment for word IDs {conflicts}: {error.kind} ({error.evidence!r})")
            affected.update(error.word_ids)
        for word in self.words:
            features = {row.feature for row in word.forms}
            if len(features) != len(word.forms) or features != expected[word.word_id]:
                required = sorted(expected[word.word_id])
                raise ValueError(f"Return exactly the features {required} for word {word.word_id}, using null if unassessable.")
            if any(row.correct is False for row in word.forms) and word.form_correct is not False:
                raise ValueError("An inflection result contradicts its word grade")
            if not word.correct and word.word_id not in affected:
                raise ValueError("Each failed target needs a specific correction")


def _word_ops(answer: str, other: str) -> list[tuple[str, int, int, int, int]]:
    """Compare two sentences word by word, e.g. ("replace", 2, 3, 2, 3) for a different third word."""

    keys = [[verb_practice.normalized(word) for word in text.split()] for text in (answer, other)]
    return difflib.SequenceMatcher(None, *keys, autojunk=False).get_opcodes()


def small_differences(learner: str, approved: str) -> list[dict[str, str]]:
    """Single out at most two changed words without showing the approved sentence, e.g. 'auf die' where it has 'auf der'."""

    own, other = learner.split(), approved.split()
    ops = [op[1:] for op in _word_ops(learner, approved) if op[0] != "equal"]
    if sum(max(b - a, d - c) for a, b, c, d in ops) > 2:
        return []
    return [dict(learner=" ".join(own[a:b]).strip(_MARKS), approved=" ".join(other[c:d]).strip(_MARKS)) for a, b, c, d in ops]


def _same_word(learner: str, approved: str) -> bool:
    """Recognize another form of a word by its short ending, e.g. 'die' and 'der' or 'Leben' and 'Lebens', unlike 'in' and 'con'."""

    pairs = itertools.product(*(verb_practice.normalized(text).split() for text in (learner, approved)))
    return any((stem := len(os.path.commonprefix(pair))) and max(map(len, pair)) - stem <= 2 for pair in pairs)


def near_copy_hints(answer: str, approved: str) -> dict[str, list]:
    """Point at the few words that differ, e.g. 'die' with its approved form 'der', but 'in' without the example's 'con'."""

    rows = small_differences(answer, approved)
    changed = [dict(word=row["learner"]) | (dict(approved_form=row["approved"]) if _same_word(**row) else {})
               for row in rows if row["learner"]]
    # A word of the learner's own can stand in for the absent one, e.g. 'regalo stupendo' for 'bellissimo regalo'.
    missing = [] if changed else [row["approved"] for row in rows]
    return {key: hints for key, hints in (("closer_look", changed), ("maybe_missing", missing)) if hints}


def counterpart(text: str, other: str, part: str) -> str | None:
    """Look up what a sentence has where the other one has this part, e.g. 'seines Leben' for 'seines Lebens'."""

    words, wanted = ([verb_practice.normalized(word) for word in row.split()] for row in (other, part))
    start = next((n for n in range(len(words) - len(wanted) + 1) if words[n:n + len(wanted)] == wanted), None)
    if start is None or not wanted:
        return None
    stop = start + len(wanted)
    spans = [(a + max(start - c, 0), b - max(d - stop, 0)) if tag == "equal" else (a, b)
             for tag, a, b, c, d in _word_ops(text, other) if c < stop and d > start]
    return " ".join(text.split()[spans[0][0]:spans[-1][1]]).strip(_MARKS)


class Finding(Error):
    """Weigh a difference before calling it a mistake, e.g. 'in' is also right where the example has 'con'."""

    learner_wording: Literal["wrong", "also_right"]


class Assessment(practice.Content):
    """Ask for findings and no verdict, since a grader that starts with "wrong" invents reasons, e.g. to replace a synonym."""

    errors: list[Finding] = pd.Field(max_length=15)
    words: list[WordResult] = pd.Field(min_length=1, max_length=3)
    corrected: str = pd.Field(min_length=3, max_length=1000)
    corrected_meaning: str = pd.Field(min_length=3, max_length=1000)
    explanation: str = pd.Field(min_length=3, max_length=1500)
    vocabulary: list[learning.Correction] = pd.Field(max_length=10)
    confident: bool

    @classmethod
    def for_targets(cls, targets: list[dict]) -> type[Assessment]:
        """Constrain the wire format to saved targets, e.g. one noun cannot acquire extra tense results."""
        ids = tuple(word["word_id"] for word in targets)
        features = tuple(dict.fromkeys(f for word in targets for f in word["features"]))
        counts = [len(word["features"]) for word in targets]
        form = pd.create_model("FormResult", __base__=FormResult, feature=(Literal[features], ...))
        bounds = pd.Field(min_length=min(counts), max_length=max(counts))
        word = pd.create_model("WordResult", __base__=WordResult, word_id=(Literal[ids], ...), forms=(list[form], bounds))
        size = pd.Field(min_length=len(ids), max_length=len(ids))
        return pd.create_model("Assessment", __base__=cls, words=(list[word], size))

    def _mistake(self, item: Finding, answer: str) -> Finding | None:
        """Reduce a rewritten sentence to its one change, e.g. a missing 'duro', or refuse it for naming no mistake."""

        if item.evidence.casefold() not in answer.casefold():
            # Graders misquote the very word they correct, e.g. 'seinem Leben' where the answer has 'seines Leben'.
            own = counterpart(answer, self.corrected, item.correction)
            item = item if own is None else item.model_copy(update=dict(evidence=own))
        elif verb_practice.normalized(item.correction) not in verb_practice.normalized(self.corrected):
            # The corrected sentence gets reviewed, so it outranks a deviating note, e.g. 'moderner Stil' for 'modernen Stil'.
            # Anything less similar can be a reply in the wrong language, which has its own recovery.
            fixed = counterpart(self.corrected, answer, item.evidence)
            if fixed and (_same_word(fixed, item.evidence) or difflib.SequenceMatcher(None, fixed, item.correction).ratio() > 0.7):
                item = item.model_copy(update=dict(correction=fixed))
        texts = (answer, self.corrected, item.evidence, item.correction)
        old, new, evidence, correction = (verb_practice.normalized(text) for text in texts)
        if correction != new or evidence not in {"", old}:
            return item if evidence != correction else None
        changes = small_differences(answer, self.corrected)
        if len(changes) == 1 and changes[0]["approved"]:
            return item.model_copy(update=dict(evidence=changes[0]["learner"], correction=changes[0]["approved"]))
        # Only an unrelated answer is wrong as a whole.
        words = set(old.split())
        return item if evidence == old and 2 * len(words & set(new.split())) < len(words) else None

    def _silent_mistakes(self, answer: str, corrected: str) -> list[Finding]:
        """Note a corrected ending that the grader changed without a usable note, e.g. 'seines Leben' to 'seines Lebens'."""

        changes = small_differences(answer, corrected)
        if not all(row["learner"] and row["approved"] and _same_word(**row) for row in changes):
            return []
        return [Finding(kind="other", word_ids=[], evidence=row["learner"], correction=row["approved"], source_forms=[],
                        explanation=self.explanation[:900], learner_wording="wrong") for row in changes]

    def grade(self, answer: str) -> Grade:
        """Count only real mistakes, e.g. an equally good preposition returns to the corrected sentence."""

        wrong = [item for item in self.errors if item.learner_wording == "wrong"]
        failed = {word_id for item in wrong for word_id in item.word_ids}
        excused, corrected, rewrite = set(), self.corrected, verb_practice.normalized(self.corrected)
        for item in self.errors:
            if item.learner_wording == "also_right":
                excused.update(set(item.word_ids) - failed)
                own = answer if verb_practice.normalized(item.correction) == rewrite else item.evidence
                if own and own in answer:
                    corrected = re.sub(rf"(?<!\w){re.escape(item.correction)}(?!\w)", lambda _, own=own: own, corrected, count=1)
        named = [mistake for item in wrong if (mistake := self._mistake(item, answer))] or self._silent_mistakes(answer, corrected)
        mistakes = list({(item.evidence, item.correction): item for item in named}.values())
        if self.confident and wrong and not mistakes:
            raise ValueError("An error repeats the whole corrected sentence without naming a mistake. As evidence copy only the "
                             "learner's wrong words, or as correction give only the missing words. If nothing is wrong, list no error.")
        if self.confident and not mistakes and verb_practice.normalized(corrected) != verb_practice.normalized(answer):
            raise UnlistedChange(f"corrected changes the learner's sentence to {corrected!r}, but errors lists no wrong wording. "
                                 "Add each changed, added or removed wording to errors and judge it as wrong or also_right.")
        words = [word.model_copy(deep=True) for word in self.words]
        for word in words:
            if word.word_id in excused and not word.correct:
                word.excuse()
        fields = self.model_dump(exclude={"errors", "words"}) | dict(corrected=corrected, words=[word.model_dump() for word in words])
        errors = [item.model_dump(exclude={"learner_wording"}) for item in mistakes]
        return Grade(correct=not errors and all(word.correct for word in words), errors=errors, **fields)
