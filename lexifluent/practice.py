"""Validated practice content and FSRS review policy, independent of the native UI.

Example: `ReviewPolicy().answer(card_json, correct=True, unsure=False, now=now, elapsed_ms=800)`.
"""

from __future__ import annotations

import enum
import re
from datetime import datetime, timezone

import fsrs
import pydantic as pd

from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import vocabulary


class Direction(enum.StrEnum):
    """Keep recognition and reverse recall separate; e.g. Dutch → English has its own schedule."""

    TO_REFERENCE = "to_reference"
    TO_LEARNING = "to_learning"
    SOUND = "sound_alike"
    WORD_DICTATION = "word_dictation"

    @property
    def heard(self) -> bool:
        """Tell questions that are a spoken word from written ones, e.g. they need recordings and reveal no text."""

        return self in {self.SOUND, self.WORD_DICTATION}

    def languages(self, pair: language_pairs.LanguagePair) -> tuple[str, str]:
        """Resolve prompt and choice languages, e.g. Italian then German on reverse cards."""
        return (pair.reference, pair.learning) if self == self.TO_LEARNING else pair

    def label_for(self, pair: language_pairs.LanguagePair) -> str:
        """Show translation direction using the pair's languages."""

        if self == self.SOUND:
            return i18n.tr('Sound alike')
        if self == self.WORD_DICTATION:
            return i18n.tr('Word dictation')
        return pair.direction(self == self.TO_LEARNING, i18n.language())


class Content(pd.BaseModel):
    """Reject unexpected or coerced AI fields; e.g. a string is never accepted as a verdict."""

    model_config = pd.ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Distractor(Content):
    """Explain a plausible but incorrect option; e.g. a false friend versus the intended sense."""

    text: str = pd.Field(min_length=1, max_length=140)
    explanation: str = pd.Field(min_length=1, max_length=400)
    kind: str = pd.Field(pattern="^(false_friend|near_meaning|grammar|other)$")


def lexeme(row: dict) -> dict:
    """Keep a matched word and translation, e.g. prefer lopen/to walk over the occurrence liep/walked."""

    word, meaning = row.get("lemma"), row.get("lemma_meaning")
    if not (word and meaning):
        word, meaning = row["surface"], row["meaning"]
    return dict(lemma=word, meaning=meaning, part_of_speech=row.get("part_of_speech"))


def choice_label(text: str) -> str:
    """Use one gloss per button, e.g. show 'stream' for 'stream; brook'."""

    return text.split(";", 1)[0].strip()


def choice_labels(texts: list[str]) -> list[str]:
    """Require the options that actually appear to be distinct, e.g. 'shop; store' and 'shop' collide."""

    labels = [choice_label(text) for text in texts]
    normalized = [vocabulary.normalized(text).strip(" .!?") for text in labels]
    if len(labels) != 3 or len(set(normalized)) != 3 or not all(normalized) or any("\n" in text or "\r" in text for text in texts):
        raise ValueError("Practice choices must be three distinct, single-line answers")
    return labels


def _check_languages(labels: list[str], pair: language_pairs.LanguagePair, direction: Direction) -> None:
    """Catch clear source-language intrusions, e.g. kaufen among Italian choices."""
    if direction == Direction.SOUND:
        return
    import wordfreq

    source, target = direction.languages(pair)
    # Only compare equally detailed lists. Small lists omit many legitimate translations.
    available = wordfreq.available_languages("large")
    if source not in available or target not in available:
        return
    src = wordfreq.get_frequency_dict(source)
    dst = wordfreq.get_frequency_dict(target)
    for label in labels:
        for token in re.findall(r"[^\W\d_]+", label.lower()):
            # Require at least two occurrences per million and a 300-fold preference.
            # Short words and shared vocabulary such as 'auto' remain for the auditor.
            freq = src.get(token, 0)
            if len(token) >= 4 and freq >= 2e-6 and freq > 300 * dst.get(token, 0):
                language = language_pairs.language_name(target)
                raise ValueError(f"'{label}' looks like {language_pairs.language_name(source)}. "
                                 f"Use only {language} for all three choices.")


def display_choices(choices: list[dict], pair: language_pairs.LanguagePair, direction: Direction) -> list[dict]:
    """Shorten labels without changing order or grading roles, e.g. keep the stored correct index valid."""

    if direction == Direction.WORD_DICTATION:
        return []  # The answer is always typed.
    labels = choice_labels([choice['text'] for choice in choices])
    _check_languages(labels, pair, direction)
    return [dict(choice, text=label) for choice, label in zip(choices, labels, strict=True)]


def card_choices(card: dict, pair: language_pairs.LanguagePair, direction: Direction) -> list[dict]:
    """Use identical labels for audit and play, e.g. shorten a list of synonyms on the correct button."""

    correct = dict(text=card["answer"], explanation=card["explanation"], kind="correct")
    return display_choices([correct, *card["distractors"]], pair, direction)


class Draft(Content):
    """Keep the saved target fixed for listening, e.g. distinguish kaart from kaars."""

    lookup_id: int
    distractors: list[Distractor] = pd.Field(min_length=2, max_length=2)
    explanation: str = pd.Field(min_length=1, max_length=500)

    @staticmethod
    def for_direction(direction: Direction) -> type[Draft | DictationDraft]:
        """Keep sound-only questions free of written cues, e.g. the spoken target stays hidden."""

        return {Direction.SOUND: Draft, Direction.WORD_DICTATION: DictationDraft}.get(direction, WordDraft)

    def card(self, term: dict, direction: Direction) -> dict:
        """Freeze the question shared by review and playback, e.g. a spoken target has no written prompt."""

        return dict(prompt="", answer=term["learning_text"], surface=term["learning_text"], meaning=term["reference_text"],
                    explanation=self.explanation, distractors=[item.model_dump() for item in self.distractors])


class DictationDraft(Content):
    """Tell whether a word's spelling follows from its sound, e.g. hart does not because hard sounds the same."""

    lookup_id: int
    ambiguous: bool  # Also true when the pronunciation could not be checked.

    def card(self, term: dict, direction: Direction) -> dict:
        """Freeze the spoken word, and give its meaning as a cue when the sound alone does not settle the spelling."""

        word, meaning = term["learning_text"], term["reference_text"]
        cue = meaning if self.ambiguous and not reveals(meaning, word) else ""
        return dict(prompt="", answer=word, surface=word, meaning=meaning, cue=cue, explanation="", distractors=[])


class Inflection(Content):
    """Pair a new grammatical form with its own translation, e.g. huizen and houses."""

    form: str = pd.Field(min_length=1, max_length=140, pattern=r"^[^;\r\n]+$")
    gloss: str = pd.Field(min_length=1, max_length=140, pattern=r"^[^;\r\n]+$")


class WordDraft(Draft):
    """Allow a checked variation on the saved dictionary entry, e.g. a plural on a later review."""

    cue: str = pd.Field(max_length=80, pattern=r"^[^\r\n]*$")
    inflection: Inflection | None

    def card(self, term: dict, direction: Direction) -> dict:
        """Resolve the exact visible prompt and expected answer before audit, e.g. walked plus past singular."""

        card = super().card(term, direction)
        if variant := self.inflection:
            prior = term["prior_forms"]
            if not prior or recall_key(variant.form) in map(recall_key, prior):
                raise ValueError("Use the dictionary entry first and vary only with a new inflection")
            if not self.cue:
                raise ValueError("Specify the requested grammatical form in the cue")
            card.update(surface=variant.form, meaning=variant.gloss, lemma=term["learning_text"], lemma_meaning=term["reference_text"])
        word, meaning = card["surface"], card["meaning"]
        prompt, answer = (meaning, word) if direction == Direction.TO_LEARNING else (word, meaning)
        if reveals(self.cue, choice_label(answer)):
            raise ValueError("The cue gives away the answer")
        card.update(prompt=prompt, answer=answer, cue=self.cue)
        return card


class Drafts(Content):
    """Validate a bounded generation batch; e.g. six vocabulary terms in one request."""

    questions: list[Draft]


class Verdict(Content):
    """Keep semantic approval separate from question generation; e.g. reject two valid synonyms."""

    lookup_id: int
    valid: bool
    reason: str


class Verdicts(Content):
    """Match independent quality checks to exact vocabulary IDs; e.g. no missing verdicts."""

    verdicts: list[Verdict]


_TRANSLATED = (Direction.TO_REFERENCE, Direction.TO_LEARNING)


class RoundOptions(Content):
    """Bound a configurable round, e.g. seven distinct terms with optional early review."""

    direction: Direction
    # Only the two translation quizzes start with seven words, e.g. Sound alike with five.
    count: int = pd.Field(default_factory=lambda opts: 7 if opts["direction"] in _TRANSLATED else 5, ge=1, le=50)
    include_early: bool = False
    typed: bool = pd.Field(default=False, exclude_if=lambda typed: not typed)

    @pd.model_validator(mode="after")
    def _check_format(self) -> RoundOptions:
        """Restrict typed recall to production, e.g. keep Sound alike on its listening choices."""

        if self.direction == Direction.WORD_DICTATION:
            self.typed = True
        elif self.typed and self.direction != Direction.TO_LEARNING:
            raise ValueError("Typed recall requires the reverse word quiz")
        return self


def recall_key(text: str) -> str:
    """Allow case and spacing variations in typed recall, e.g. ' Liep ' matches 'liep'."""

    return vocabulary.normalized(text)


def reveals(cue: str, answer: str) -> bool:
    """Find the answer as a whole word in its cue, e.g. the English meaning 'land' gives away the Dutch word land."""

    return re.search(rf"(?<!\w){re.escape(recall_key(answer))}(?!\w)", recall_key(cue)) is not None


class ReviewPolicy:
    """Use maintained FSRS scheduling with conservative recognition ratings; e.g. a lucky guess is Hard."""

    def __init__(self, document: str | None = None) -> None:
        """Persist the exact policy with each round; e.g. future analysis can reproduce its schedules."""

        self._scheduler = fsrs.Scheduler.from_json(document) if document else fsrs.Scheduler(enable_fuzzing=False)

    def document(self) -> str:
        """Serialize model parameters and learning steps; e.g. keep a round auditable."""

        return self._scheduler.to_json()

    @staticmethod
    def word_card_id(word_id: int, direction: str) -> int:
        """Give each listening skill its own word card while preserving existing translation IDs."""

        match direction:
            case Direction.SOUND:
                return -word_id
            case Direction.WORD_DICTATION:
                return -(1 << 32) - word_id  # Below every Sound alike card.
        return word_id * 2 + (direction == Direction.TO_LEARNING)

    @staticmethod
    def new_card(card_id: int, now: float) -> str:
        """Give review logs a stable distinct skill ID; e.g. future fitting never merges two simultaneous cards."""

        return fsrs.Card(card_id=card_id, due=datetime.fromtimestamp(now, timezone.utc)).to_json()

    def recall(self, card_json: str | None, now: float) -> float:
        """Rank due reviews by FSRS retrievability R; e.g. prioritize a fragile remembered word."""

        if not card_json:
            return 0.0
        card = fsrs.Card.from_json(card_json)
        return self._scheduler.get_card_retrievability(card, datetime.fromtimestamp(now, timezone.utc))

    def answer(self, card_json: str | None, *, correct: bool, unsure: bool, now: float, elapsed_ms: int) -> dict:
        """Map outcome to Again/Hard/Good, never speed-based Easy; e.g. interruptions do not lower mastery."""

        instant = datetime.fromtimestamp(now, timezone.utc)
        card = fsrs.Card.from_json(card_json) if card_json else fsrs.Card(due=instant)
        before = card.to_json()
        rating = fsrs.Rating.Again if not correct else (fsrs.Rating.Hard if unsure else fsrs.Rating.Good)
        recall = self._scheduler.get_card_retrievability(card, instant)
        card, log = self._scheduler.review_card(card, rating, instant, elapsed_ms)
        return {"before_json": before, "after_json": card.to_json(), "rating": int(rating),
                "recall": recall, "log_json": log.to_json(), "due_at": card.due.timestamp()}
