"""Name independent practice choices and their saved preferences.

Example: English-to-Dutch sentences and Dutch-to-English sentences keep separate resumable rounds.
"""

import enum

from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import practice
from lexifluent import sentence_practice
from lexifluent import comprehension
from lexifluent import grammar_practice
from lexifluent import verb_modes
from lexifluent import word_order


class Track(str, enum.Enum):
    """Keep navigation, preparation and settings on one identity; e.g. a direction is a practice destination rather than a hidden option."""

    WORD_TO_REFERENCE = "practice:to_reference"
    WORD_TO_LEARNING = "practice:to_learning"
    SOUND = "practice:sound_alike"
    WORD_DICTATION = "practice:word_dictation"
    VERBS = "verb"
    VERB_FORMS = "verb:forms"
    VERB_TABLE = "verb:table"
    SENTENCE_TO_REFERENCE = "sentence:to_reference"
    SENTENCE_TO_LEARNING = "sentence:to_learning"
    WORD_ORDER = "word_order"
    PHRASE_ORDER = "word_order:phrases"
    GRAMMAR = "grammar"
    LISTENING = "sentence:dictation"
    READ_COMPREHENSION = "comprehension:read"
    LISTEN_COMPREHENSION = "comprehension:listen"

    @property
    def kind(self) -> str:
        """Select the domain's persistence family; e.g. both word directions use practice_questions."""

        return self.value.partition(":")[0]

    @property
    def direction(self) -> practice.Direction | sentence_practice.Direction | comprehension.Direction | None:
        """Bind translation direction once; e.g. verb transformations operate only in Dutch."""

        value = self.value.partition(":")[2]
        if self.kind in {"verb", "word_order"}:
            return None
        direction = {'sentence': sentence_practice.Direction, 'comprehension': comprehension.Direction}.get(self.kind, practice.Direction)
        return direction(value) if value else None

    @property
    def variant(self) -> word_order.Variant | None:
        """Distinguish the two ordering modes that share a persistence family."""

        if self.kind == "word_order":
            return word_order.Variant.PHRASES if self == self.PHRASE_ORDER else word_order.Variant.WORDS
        return None

    @property
    def session_filter(self) -> tuple[str, str] | None:
        """Choose the scoped column and value for sessions and cached questions."""

        if self.kind == "verb":
            return "variant", self.stock_key
        if self.variant:
            return "variant", self.variant.value
        if direction := self.direction:
            return "direction", direction.value
        return None

    @property
    def stock_key(self) -> str:
        """Use the track suffix to keep standalone and directional stock independent."""

        return self.value.partition(":")[2]

    def label_for(self, pair: language_pairs.LanguagePair, *, compact: bool = False) -> str:
        """Label the selected course's track, e.g. French → Italian under Words."""

        if self.variant:
            return self.variant.label
        if self == self.SOUND:
            return i18n.tr('Sound alike') if compact else i18n.tr('Sound alike\nListen and choose')
        if self == self.WORD_DICTATION:
            return i18n.tr('Word dictation') if compact else i18n.tr('Word dictation\nListen and type')
        if self == self.GRAMMAR:
            return i18n.tr('Grammar practice')
        if self == self.VERBS:
            return i18n.tr('Verb transformations') if compact else i18n.tr('Verbs\nDutch transformations')
        if self == self.VERB_FORMS:
            return i18n.tr('Verb forms')
        if self == self.VERB_TABLE:
            return i18n.tr('Conjugation table')
        if self.kind == 'comprehension':
            if compact:
                return i18n.tr('Reading') if self == self.READ_COMPREHENSION else i18n.tr('Listening')
            return self.direction.label + '\n' + i18n.tr('Text and questions')
        direction = self.direction.label_for(pair)
        if compact:
            return direction
        title = {'practice': i18n.tr('Word quiz'), 'sentence': i18n.tr('Sentences')}[self.kind]
        if self == self.LISTENING:
            title = i18n.tr('Listening')
        return f'{title}\n{direction}'

    @property
    def settings_key(self) -> str:
        """Persist each destination's own round options; e.g. changing writing length does not change reading length."""

        return self.value + "_options"

    @property
    def defaults(self):
        """Start with the exercise's own round shape, e.g. five verb forms but three transformations."""

        if self.kind == "verb":
            return verb_modes.of(self.stock_key).Options()
        if self.kind == "practice":
            return practice.RoundOptions(direction=self.direction)
        models = {"sentence": sentence_practice, "word_order": word_order, "grammar": grammar_practice,
                  "comprehension": comprehension}
        return self.bound(models[self.kind].Options())

    def bound(self, opts):
        """Fix the direction or variant that this exercise stands for, e.g. in options once shared by two directions."""

        scope = {"direction": self.direction, "variant": self.variant}
        # Validate again, because the direction can decide other options, e.g. dictated words are always typed.
        return type(opts)(**dict(opts) | {name: value for name, value in scope.items() if value})

    @classmethod
    def for_options(cls, kind: str, opts) -> Track:
        """Derive preparation ownership from the actual request; e.g. opposite directions cannot share a generation lease."""

        direction = getattr(opts, "direction", None)
        if kind == "word_order":
            return cls.PHRASE_ORDER if opts.variant == word_order.Variant.PHRASES else cls.WORD_ORDER
        if kind == "verb":
            return cls(f"{kind}:{opts.variant}" if opts.variant else kind)
        return cls(f"{kind}:{direction.value}" if direction else kind)


# Domain kinds are shared by relational stock and generation ownership.
QUESTION_KINDS = ('practice', 'verb', 'sentence', 'word_order')


def for_pair(pair: language_pairs.LanguagePair) -> tuple[Track, ...]:
    """Share practice availability across navigation, the guided sequence and standby work."""

    # The verb curricula exist only in Dutch with English translations.
    return tuple(track for track in Track if track.kind != "verb" or pair == language_pairs.DEFAULT)


_GROUPS = (
    (i18n.mark('Words'), (Track.WORD_TO_REFERENCE, Track.WORD_TO_LEARNING, Track.SOUND, Track.WORD_DICTATION)),
    (i18n.mark('Verbs'), (Track.VERBS, Track.VERB_FORMS, Track.VERB_TABLE)),
    (i18n.mark('Sentences'), (Track.SENTENCE_TO_REFERENCE, Track.SENTENCE_TO_LEARNING, Track.WORD_ORDER,
                             Track.PHRASE_ORDER, Track.GRAMMAR, Track.LISTENING)),
    (i18n.mark('Passages'), (Track.READ_COMPREHENSION, Track.LISTEN_COMPREHENSION)),
)


def groups_for(pair: language_pairs.LanguagePair) -> list[tuple[str, tuple[Track, ...]]]:
    """Arrange the course alike in the Practice sidebar and the settings, e.g. no Verbs group in German."""

    available = for_pair(pair)
    groups = [(title, tuple(track for track in tracks if track in available)) for title, tracks in _GROUPS]
    return [group for group in groups if group[1]]
