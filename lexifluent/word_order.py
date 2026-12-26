"""Define bilingual sentence-building questions and instant, alternative-aware grading."""

import enum
from itertools import pairwise
import re

import pydantic as pd
from rapidfuzz.distance import LCSseq, Levenshtein

from lexifluent import i18n
from lexifluent import practice


PATTERNS = {
    "subordinate": i18n.mark("Subordinate clauses"),
    "inversion": i18n.mark("Inversion after a fronted phrase or clause"),
    "relative": i18n.mark("Relative clauses"),
    "verb_cluster": i18n.mark("Verb clusters"),
    "separable": i18n.mark("Separable verbs"),
    "clause_order": i18n.mark("Main and subordinate clause order"),
    "fronting": i18n.mark("Fronted phrases and clauses"),
    "embedded": i18n.mark("Embedded and relative clauses"),
    "coordination": i18n.mark("Coordinated clauses"),
}

# Share of words two sentences may have in common. In stored exercises, different sentences stay below one half.
_SAME = 0.6


class Variant(enum.StrEnum):
    """Distinguish local word placement from ordering whole sentence constituents."""

    WORDS = "words"
    PHRASES = "phrases"

    @property
    def tile_limits(self) -> tuple[int, int]:
        """Share inclusive solution sizes between generation and grading, e.g. four to seven phrases."""
        return (5, 10) if self == self.WORDS else (4, 7)

    @property
    def label(self) -> str:
        """Name the movable units directly on the practice and progress buttons."""

        return i18n.tr('Word order') if self == self.WORDS else i18n.tr('Phrase and clause order')

    @property
    def patterns(self) -> tuple[str, ...]:
        """Choose patterns that can be tested at the practiced level."""

        if self == self.WORDS:
            return ("subordinate", "inversion", "relative", "verb_cluster", "separable")
        return ("clause_order", "fronting", "embedded", "coordination")


class Options(pd.BaseModel):
    """Configure a round, e.g. three sentences with two extra blocks each."""

    count: int = pd.Field(default=3, ge=1, le=30)
    extras: int = pd.Field(default=2, ge=0, le=4)
    include_early: bool = False
    variant: Variant = Variant.WORDS


class Extra(practice.Content):
    """Keep a plausible extra block and an explanation of why it does not fit."""

    text: str = pd.Field(min_length=1, max_length=95)
    why: str = pd.Field(min_length=3, max_length=450)


class Proposal(practice.Content):
    """Receive the source sentence once as tiles, e.g. a finite verb separate from its subject."""

    word_id: int
    tiles: list[str] = pd.Field(min_length=4, max_length=10)
    # Generate the statement before its translation, e.g. avoid copying German into the first text field.
    reference_text: str = pd.Field(min_length=12, max_length=330, description="Complete reference-language translation of the tiles.")
    extras: list[Extra] = pd.Field(max_length=4)
    pattern: str
    explanation: str = pd.Field(min_length=16, max_length=850)
    target_form: str = pd.Field(min_length=1, max_length=80)

    def as_draft(self, language: str) -> "Draft":
        """Build the displayed sentence from its tiles, including sentence-initial Dutch IJ."""

        text = " ".join(self.tiles).rstrip(".!? ")
        initial = 2 if language == "nl" and text.casefold().startswith("ij") else 1
        sentence = text[:initial].upper() + text[initial:] + "."
        return Draft(learning_text=sentence, **self.model_dump(exclude={"learning_text"}))


class Draft(Proposal):
    """Keep the verified full sentence for review, e.g. replay or read-aloud after solving."""

    learning_text: str = pd.Field(min_length=12, max_length=330)

    @property
    def bank(self) -> list[str]:
        """Address tiles by stable ID, including extra blocks after the solution tiles."""

        return self.tiles + [extra.text for extra in self.extras]

    @property
    def prompt_blocks(self) -> list[str]:
        """Hide case clues before grading while preserving block IDs and original feedback text."""

        return [block.lower() for block in self.bank]

    def repeats(self, other: "Draft") -> bool:
        """Spot one sentence written for two words, e.g. only the weekday or the saved word was swapped."""

        # Sorted words also match the same sentence in another valid order.
        words = [sorted(normalized(draft.learning_text).split()) for draft in (self, other)]
        return LCSseq.normalized_similarity(*words) >= _SAME

    def check(self, word_id: int, opts: Options, *, language: str = "") -> None:
        """Reject malformed builds before audit, e.g. two visually indistinguishable tiles."""

        phrases = opts.variant == Variant.PHRASES
        minimum, maximum = opts.variant.tile_limits
        if self.word_id != word_id or self.pattern not in opts.variant.patterns or not minimum <= len(self.tiles) <= maximum:
            raise ValueError("Sentence builder targets, patterns or tile counts do not match")
        if len(self.extras) != opts.extras:
            raise ValueError(f"Supply {opts.extras} distinct distractors that differ from every solution block.")
        labels = [normalized(tile) for tile in self.bank]
        limit = 95 if phrases else 60
        if (not all(labels) or len(set(labels)) != len(labels)
                or any(len(tile) > limit or tile != tile.strip() or '\n' in tile for tile in self.bank)):
            raise ValueError("Each block needs distinct, readable text")
        if phrases:
            lengths = [len(label.split()) for label in labels]
            if min(lengths) < 2 or sum(length >= 3 for length in lengths[:len(self.tiles)]) < 2:
                raise ValueError("Use multiword constituents throughout, with at least two solution blocks of three words or more")
        if normalized(self.learning_text) != normalized(" ".join(self.tiles)):
            raise ValueError("The source blocks do not reconstruct the learning-language sentence")
        if normalized(self.reference_text) == normalized(self.learning_text):
            raise ValueError("The reference translation copies the learning-language sentence.")
        if language == "de":
            if phrases:
                # Check the noun too. A final "ein" can be a verb particle, e.g. "kauft ein".
                for left, right in pairwise(self.tiles):
                    if not re.search(r"\b(?:der|die|das|dem|den|des|ein(?:e[smnr]?)?)$", left, re.I):
                        continue
                    if re.match(r"(?:[a-zäöüß]+e[smnr]?\s+)?[A-ZÄÖÜ]", right):
                        raise ValueError("Keep the German article, modifiers and noun together in one phrase.")
            # A comma elsewhere, e.g. before a relative clause, cannot separate the reason clause.
            for match in re.finditer(r"\b(\w+)\s+(?:weil|obwohl|sodass)\b", self.learning_text, re.I):
                if match[1].casefold() not in {"und", "oder", "auch", "nur", "gerade", "nicht", "aber", "sondern"}:
                    raise ValueError("Separate the German subordinate clause with a comma on the preceding tile.")
        if not re.search(rf"(?<!\w){re.escape(self.target_form.strip())}(?!\w)", self.learning_text, re.I):
            raise ValueError("The saved vocabulary form is missing from the learning-language sentence")


class Drafts(practice.Content):
    """Return each proposed question with its selected vocabulary identity."""

    questions: list[Proposal]


class Verdict(practice.Content):
    """Record the reviewer's blind reconstruction, including natural equivalent orders."""

    word_id: int
    valid: bool
    reason: str
    orders: list[list[int]] = pd.Field(max_length=24)

    def leaves_open(self, draft: Draft, selected: list[int]) -> bool:
        """Spot the right blocks in an order nobody has judged, e.g. an adverb moved behind the verb."""
        return selected not in self.orders and sorted(selected) == list(range(len(draft.tiles)))

    def check_solution(self, draft: Draft) -> None:
        """Require the writer's order before revealing it, e.g. an alternative alone cannot unlock review."""
        if not self.valid or self.word_id != draft.word_id:
            raise ValueError(self.reason or "The independent review rejected the exercise")
        if list(range(len(draft.tiles))) not in self.orders:
            raise ValueError("The reviewer did not independently reconstruct the required blocks")

    def check(self, draft: Draft) -> None:
        """Restrict confirmed alternatives to the same membership, e.g. no interchangeable distractors."""
        self.check_solution(draft)
        expected = list(range(len(draft.tiles)))
        orders = [tuple(order) for order in self.orders]
        if any(sorted(order) != expected for order in orders):
            raise ValueError("The reviewer did not independently reconstruct the required blocks")
        if len(expected) == 4 and len(set(orders)) == 24:
            raise ValueError("Every ordering works, so this exercise cannot test order")


class Pending(practice.Content):
    """Keep the saved sense with the exact draft and optional blind solve, e.g. after a reviewer timeout."""

    lexeme: dict
    draft: Draft
    solution: Verdict | None = None


class Grade(pd.BaseModel):
    """Preserve feedback for each actual submission, e.g. two extra or missing blocks."""

    correct: bool
    partial: float
    solution: list[int]
    omitted: list[int]
    excluded: list[int]
    unjudged: bool = False  # AI was unavailable, so a valid order may count as wrong.


def normalized(text: str) -> str:
    """Compare words without capitalization or punctuation cues at the ends of tiles."""

    return " ".join(re.findall(r"\w+", text.casefold()))


def grade(draft: Draft, verdict: Verdict, selected: list[int]) -> Grade:
    """Choose the closest approved ordering and score the relative order of the blocks."""

    if (not selected or len(selected) != len(set(selected))
            or any(type(idx) is not int or not 0 <= idx < len(draft.bank) for idx in selected)):
        raise ValueError("The submitted blocks are missing or invalid")
    # Use LCS first so the animation preserves the largest possible ordered subsequence.
    solution = min(verdict.orders, key=lambda order: (-LCSseq.similarity(selected, order),
                                                     Levenshtein.distance(selected, order), order))
    return Grade(correct=selected == solution, partial=LCSseq.normalized_similarity(selected, solution),
                 solution=solution, omitted=[idx for idx in solution if idx not in selected],
                 excluded=[idx for idx in selected if idx not in solution])
