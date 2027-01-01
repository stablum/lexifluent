"""Decide without AI which proposed subtitle corrections are small and well-founded enough to verify.

Example: `Rules(cues, names).rejection(edit, targets)` explains why Piet cannot become Pien.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from functools import cache, cached_property
from itertools import pairwise
from typing import NamedTuple

from lexifluent import srt
from lexifluent import transcription_audio
from lexifluent import transcription_review_api as api


# Vowel signs and joiners belong to the letter before them, e.g. in Hindi, and re has no class for them.
_MARKS = "".join(char for char in map(chr, range(0x300, 0x10000)) if unicodedata.category(char)[0] == "M") + "\u200c\u200d"
_LETTERS = rf"(?:[^\W\d_][{_MARKS}]*)+"
WORD = re.compile(rf"{_LETTERS}(?:['’\-]{_LETTERS})*")
TEXT = re.compile(
    r"^\d{2}:\d{2}:\d{2},\d{3}[^\n]*-->[^\n]*\n(?P<text>.*?)"
    r"(?=\n[ \t]*\n|\Z)", re.MULTILINE | re.DOTALL,
)
_PUNCT = str.maketrans("", "", '.,;:!?…"“”„«»()[]')
_INDEFINITE_ARTICLES = frozenset({"een", "a", "an"})
# Two-letter first parts of separable verbs, which Whisper writes apart, e.g. op gevraagd.
_PARTICLES = frozenset({"af", "in", "na", "om", "op"})
# Words above this Zipf frequency, about three uses per million, are hardly misheard names, e.g. Technik.
_FAMILIAR = 3.5
_MAX_PHRASE = 5  # Words of a repair found by listening again, e.g. niet zand en geruif.
_MAX_RESEMBLING = 3  # Words of the same video offered for one broken word, e.g. techproducten and techredactie.
_MODALS = frozenset("""
    kan kunnen kon konden moet moeten moest moesten
    mag mogen mocht mochten zal zullen zou zouden wil wilt willen wilde wilden
    can could must may might shall should will would
""".split())
# Protect small changes that can reverse a claim or alter its participants/quantity.
# In languages without a list here, the independent check names such words itself.
_PROTECTED = _MODALS | frozenset("""
    niet geen nooit niets niks niemand nergens nee zonder wel ik mij me jij jou je u
    hij hem zij haar ze wij ons we jullie hun hen het mijn jouw uw zijn onze mezelf
    jezelf zichzelf elkaar dit dat deze die een twee drie vier vijf zes zeven acht negen tien
    honderd duizend miljoen miljard
    no not never none nobody nothing nowhere without yes i me you he him she her it us we they them
    my mine your yours his hers its our ours their theirs myself yourself himself herself
    itself ourselves yourselves themselves
    one two three four five six seven eight nine ten hundred thousand million billion
""".split())


class Unsettled(NamedTuple):
    """Remember a broken word, and the one-word correction that did not hold if there was one, e.g. geruif and gruis."""

    cue: int
    word: str
    refused: str = ""


def _distance(left: str, right: str, *, inside: bool = False) -> int:
    """Count character insertions, deletions and substitutions; e.g. fro and vrouw differ by three.

    With `inside`, compare with the best matching part of `right`, e.g. one phrase in a longer hearing.
    """

    row = [0] * (len(right) + 1) if inside else list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        prev, row = row, [i]
        for j, b in enumerate(right, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
    return min(row) if inside else row[-1]


@cache
def _has_frequencies(language: str) -> bool:
    """Check for an offline word list; those for Chinese, Japanese and Korean need extra packages, e.g. MeCab."""

    import wordfreq

    return language in wordfreq.available_languages() and language not in {"ja", "ko", "zh"}


def zipf(word: str, language: str = "nl") -> float | None:
    """Rate how common a word is, e.g. 1.5 is about three uses per 100 million words, or None without a word list."""

    if not _has_frequencies(language):
        return None
    import wordfreq

    return wordfreq.zipf_frequency(word, language)


def _lower(text: str) -> bool:
    """Recognize text without capitals, also in scripts that have none, e.g. Hebrew."""

    return bool(text) and text == text.lower()


def _alphabetic(text: str) -> bool:
    """Accept letters with their vowel signs, e.g. Hindi words, which str.isalpha refuses."""

    return bool(text) and all(char.isalpha() or char in _MARKS for char in text)


def _letters(text: str) -> str:
    """Leave out apostrophes and split Korean syllables, so that distances count letters, e.g. l'amicco → l'amico."""

    return "".join(unicodedata.normalize("NFD", char) if "가" <= char <= "힣" else char for char in text if char not in "'’")


def starts_sentence(text: str, pos: int) -> bool:
    """Tell whether a capital can come from its position; Whisper often gives a new cue one as well."""

    before = text[:pos].rstrip(" \n\"'“„‘«¿¡(-–—")
    return not before or before[-1] in ".!?…:"


def _retains_ending(parts: list[str], replacement: str) -> bool:
    """Recognize a retained Dutch split ending, e.g. zijn represented by cijns."""

    if len(parts) != 2 or parts[1] != "zijn":
        return False
    first, ending = parts
    stem = replacement.removesuffix("s")
    prefix, suffix = stem[:-len(ending)], stem[-len(ending):]
    return len(first) >= 4 and len(prefix) >= 4 and suffix[1:] == ending[1:] and _distance(first, prefix) <= 1


def _span(text: str, edit: api.Edit, *, match_case: bool = True) -> tuple[int, int] | None:
    """Map a word index onto an exact contiguous span; e.g. a compound split across a wrapped line."""

    words = list(WORD.finditer(text))
    count = len(edit.original.split(" "))
    if not 1 <= edit.word <= len(words) - count + 1:
        return None
    start, end = words[edit.word - 1].start(), words[edit.word + count - 2].end()
    actual = " ".join(text[start:end].split())
    matches = actual == edit.original if match_case else actual.casefold() == edit.original.casefold()
    return (start, end) if matches else None


def apply(source: str, edits: list[api.Edit], formatting: list[api.FormatEdit]) -> str:
    """Merge validated text changes inside exact cue spans; e.g. timestamps and line breaks survive."""

    regions = list(TEXT.finditer(source))
    texts = {idx: region["text"] for idx, region in enumerate(regions, 1)}
    for fmt in formatting:
        parts = re.split(r"(\s+)", texts[fmt.cue])
        tokens = iter(fmt.replacement.split())
        texts[fmt.cue] = "".join(next(tokens) if part and not part.isspace() else part for part in parts)
    # The last word goes first, because a changed number of words renumbers the ones after it.
    for edit in sorted(edits, key=lambda edit: (edit.cue, -edit.word)):
        text = texts[edit.cue]
        if (span := _span(text, edit, match_case=False)) is None:
            raise RuntimeError("Transcription edit no longer matches its source span")
        original, replacement = text[slice(*span)], edit.replacement
        if replacement.islower():  # Any other replacement has the capitals of its name, e.g. PowNed.
            if original.isupper():
                replacement = replacement.upper()
            elif original[0].isupper():
                replacement = replacement.capitalize()
        texts[edit.cue] = text[:span[0]] + replacement + text[span[1]:]
    for idx in reversed(range(1, len(regions) + 1)):
        region = regions[idx - 1]
        source = source[:region.start("text")] + texts[idx] + source[region.end("text"):]
    return source


def edit_limit(cues: list[srt.SubtitleCue]) -> int:
    """Allow one verified correction per started 100 words; e.g. 101 words allow two."""

    words = sum(len(WORD.findall(cue.text)) for cue in cues)
    return max(1, (words + 99) // 100)


class Rules:
    """Judge proposals against one immutable transcript and the names known from its video."""

    def __init__(self, cues: list[srt.SubtitleCue], names: list[str] | tuple[str, ...] = (), language: str = "nl") -> None:
        """Bind the evidence once, e.g. names from the title such as Fairphone."""

        self.cues = cues
        self._language = language
        self._dutch = language == "nl"
        lower = Counter(word for cue in cues for word in WORD.findall(cue.text) if _lower(word))
        # A page capitalizes ordinary words in titles; the speakers show which ones, e.g. Waarom.
        self.names = tuple(name for name in names if not name[1:].islower() or lower[name.lower()] <= self._capitals[name])

    @cached_property
    def _capitals(self) -> Counter[str]:
        """Count capitals that no sentence start explains, e.g. how often the speakers mention OpenAI."""

        return Counter(match[0] for cue in self.cues for match in WORD.finditer(cue.text)
                       if not _lower(match[0])
                       and (not match[0][1:].islower() or not starts_sentence(cue.text, match.start())))

    def _ordinary(self, word: str) -> bool:
        """Recognize a word that is capitalized only by its position, e.g. Guldes but not Piet in `met Piet`."""

        return word[1:].islower() and word not in self.names and not self._capitals[word]

    def _unusual(self, word: str) -> bool:
        """Recognize forms that hardly occur, which is 1-2% of ordinary Dutch speech, e.g. depriehouding."""

        freq = zipf(word, self._language)
        return freq is not None and freq < 1.5

    def corrections(self, edits: list[api.Edit]) -> int:
        """Count what the limit bounds: corrected cues, and a name only once however often it returns, e.g. Azen → ASN."""

        return len({edit.replacement if self.known_name(edit) else edit.cue for edit in edits})

    def compatible(self, edits: list[api.Edit]) -> bool:
        """Allow two separate word repairs per cue besides proven names, e.g. kast → kas and oosten → oogsten."""

        if len(edits) <= 1:
            return True
        if any(edit.confidence != "very_high" for edit in edits):
            return False
        return self.separate(edits) and len({(edit.original, edit.replacement) for edit in edits if not self.known_name(edit)}) <= 2

    @staticmethod
    def separate(edits: list[api.Edit]) -> bool:
        """Check that edits of one cue touch different words, e.g. not word 5-7 and word 7."""

        spans = sorted((edit.word, edit.word + len(edit.original.split(" "))) for edit in edits)
        return all(left[1] <= right[0] for left, right in pairwise(spans))

    def rare_words(self, cue: int) -> list[str]:
        """Point the reviewer at forms it could read past, e.g. depriehouding or a cue starting with Wafens."""

        text = self.cues[cue - 1].text
        return [match[0] for match in WORD.finditer(text) if self._unusual(match[0]) and (
            _lower(match[0]) or starts_sentence(text, match.start()) and self._ordinary(match[0])
            # Elsewhere a capital says less, e.g. for a German noun such as Regirung.
            or not self._dutch and match[0] not in self.names)]

    def rejection(self, edit: api.Edit, targets: range) -> str | None:
        """Explain local ineligibility for verification; e.g. a correction touches a protected pronoun."""

        if edit.cue not in targets or not 1 <= edit.cue <= len(self.cues):
            return "cue is outside the editable range"
        has_reasons = bool(edit.context_reason.strip() and edit.sound_reason.strip())
        if edit.confidence not in {"very_high", api.AUDIO_REQUIRED} or not has_reasons:
            return "missing high confidence or supporting reasons"
        text = self.cues[edit.cue - 1].text
        if (span := _span(text, edit)) is None:
            return "original text does not match the indexed word span"
        start, end = span
        neighbors = text[max(0, start - 1):start] + text[end:end + 1]
        if any(char.isalnum() or char == "_" for char in neighbors):
            return "span touches a number or identifier"
        old, new = edit.original, edit.replacement
        if self.known_name(edit):
            return self._name_rejection(edit)
        if not self._dutch and old not in self.names:
            old, new = old.lower(), new.lower()  # The independent check tells a word from a name, e.g. Chat-Rollette.
        elif new.islower() and starts_sentence(text, start) and self._ordinary(old.split(" ")[0]):
            old = old[0].lower() + old[1:]
        return self._word_rejection(old, new, audio=edit.confidence == api.AUDIO_REQUIRED)

    def known_name(self, edit: api.Edit) -> bool:
        """Require written evidence for a name: the video's own page, or repeated use against a one-off."""

        old, new = edit.original, edit.replacement
        if _lower(new) or old in self.names:
            return False
        return new in self.names or self._capitals[new] >= 2 and self._capitals[old] <= 1

    def proven(self, edit: api.Edit) -> bool:
        """Report written evidence to the independent check, also in scripts without capitals, e.g. from a Hebrew title."""

        uncased = edit.replacement.lower() == edit.replacement.upper()
        return self.known_name(edit) or uncased and edit.replacement in self.names

    def _name_rejection(self, edit: api.Edit) -> str | None:
        """Bound the change towards a known spelling, e.g. Verphone → Fairphone or Chat GPT → ChatGPT."""

        old_words, new = edit.original.split(" "), edit.replacement
        if not WORD.fullmatch(new) or len(new) < 3 or len(old_words) > 2:
            return "a name correction needs one or two words and one name"
        if edit.confidence == api.AUDIO_REQUIRED:
            return "audio checks cannot settle how a name is written"
        if any(word.lower() in _PROTECTED for word in old_words):
            return "contains a protected word"
        old_letters, new_letters = "".join(old_words).lower(), new.lower()
        if old_letters == new_letters:
            return "no lexical change" if len(old_words) == 1 else None
        if edit.original.islower() and any((zipf(word, self._language) or 0) >= 4 for word in old_words):
            return "a common word is hardly a misheard name"
        distance, length = _distance(old_letters, new_letters), max(len(old_letters), len(new_letters))
        return f"spelling differs by {distance} edits across {length} letters" if 2 * distance > length else None

    def _word_rejection(self, old: str, new: str, *, audio: bool) -> str | None:
        """Bound an ordinary correction by its form and spelling, e.g. no phrases, names or pronouns."""

        if old == new.lower():
            return "no lexical change"
        if not _lower(old):
            return "capitalized source words may be names"
        initial_cap = not _lower(new)
        if initial_cap and new != new.capitalize():
            return "replacement must be lowercase or have a single initial capital"
        old_words, new_words = old.split(" "), new.split(" ")
        if (len(old_words), len(new_words)) not in {(1, 1), (1, 2), (2, 1)}:
            return "phrase replacements are outside the review scope"
        if audio and (initial_cap or not all(_alphabetic(w) for w in [*old_words, new])):
            return "audio checks require lowercase words and one lowercase replacement"
        unknown = audio and len(old_words) == 1  # Letters say little about a form nobody writes, so sound decides.
        if unknown and not self._unusual(old):
            return "audio checks of a single word require one that hardly occurs in the language"
        if not self._dutch:
            old, new = _letters(old), _letters(new)
            old_words, new_words = old.split(" "), new.split(" ")
        # Only an audio-supported lexical repair can absorb a spurious indefinite article.
        word_core = old_words[1:] if audio and old_words[0] in _INDEFINITE_ARTICLES else old_words
        if word_core != old_words and word_core[0] == new:
            return "audio checks cannot simply delete an article"
        old_parts = " ".join(word_core).replace("-", " ").split(" ")
        new_parts = new.lower().replace("-", " ").split(" ")
        joined = "".join(word_core) == new and (word_core[0] in _PARTICLES or not self._dutch)
        if (max(len(old_parts), len(new_parts)) > 2
                or any(not _alphabetic(part) or len(part) < 2 for part in [*old_parts, *new_parts])
                or not joined and any(len(word.replace("-", "")) < 3 for word in [*word_core, *new_words])):
            return "expected whole words or a compound with one internal separator"
        old_letters, new_letters = "".join(old_parts), "".join(new_parts)
        length = max(len(old_letters), len(new_letters))
        if length > 40:
            return "word span exceeds 40 letters"
        retained = audio and _retains_ending(old_parts, new_letters)
        protected_parts = old_parts[:-1] if retained else old_parts
        if any(part in _PROTECTED for part in [*protected_parts, *new_parts]):
            return "contains a protected word"
        distance = _distance(old_letters, new_letters)
        # Leave pronunciation to the independent verifier while bounding orthographic drift.
        if 2 * distance > length if unknown else distance > 3 or 7 * distance > 3 * length:
            return f"spelling differs by {distance} edits across {length} letters"
        if initial_cap and (len(new_words) != 1 or distance > 1):
            return "capitalized repairs require one word and at most one letter change"
        return None

    def lookalikes(self, targets: range, proposed: list[api.Edit]) -> list[api.Edit]:
        """Ask about words that resemble a name on the page, which the model reads past, e.g. Burkhardt for Burghardt."""

        if self._dutch:
            return []
        taken = {(edit.cue, edit.word + shift) for edit in proposed for shift in range(len(edit.original.split(" ")))}
        names = [name for name in self.names if (zipf(name, self._language) or 0) < _FAMILIAR]
        found, similar = [], {}
        for idx in targets:
            for pos, word in enumerate(WORD.findall(self.cues[idx - 1].text), 1):
                if word not in similar:
                    similar[word] = None if _lower(word) or word in self.names else self._similar_name(word, names)
                if (name := similar[word]) and (idx, pos) not in taken:
                    found.append(api.Edit(idx, pos, word, name, "very_high", f"The video's own page writes {name}, "
                                          f"which {word} resembles. Whether the speaker means it is still open.",
                                          "Compare how both are pronounced."))
        return found

    def _similar_name(self, word: str, names: list[str]) -> str | None:
        """Find the closest name within a quarter of the letters, e.g. Kire for Kiri but not Landwirts for Landwirt."""

        old, best = word.lower(), (1 / 4, None)
        if (zipf(word, self._language) or 0) >= _FAMILIAR:
            return None
        for name in names:
            new, length = name.lower(), max(len(word), len(name))
            # One word inside the other is an inflection or a compound.
            if 4 * abs(len(old) - len(new)) > length or old in new or new in old:
                continue
            if (share := _distance(old, new) / length) <= best[0] and (best[1] is None or share < best[0]):
                best = share, name
        return best[1]

    def missed_names(self, edits: list[api.Edit]) -> list[api.Edit]:
        """Find approved misspellings of names that stayed elsewhere, e.g. Sovereign → Soverin approved in a later batch."""

        by_cue: dict[int, list[api.Edit]] = {}
        meanings: dict[str, dict[str, list[api.Edit]]] = {}
        for edit in edits:
            by_cue.setdefault(edit.cue, []).append(edit)
            # An existing word can mean itself elsewhere, e.g. soeverein in a video about the company Soverin.
            # Where nouns can have capitals, that includes capitalized words, e.g. German Hand in a video about a Hund.
            wordlike = _lower(edit.original) or not self._dutch
            existing = wordlike and " " not in edit.original and not self._unusual(edit.original)
            if not existing and self.known_name(edit):
                meanings.setdefault(edit.original, {}).setdefault(edit.replacement, []).append(edit)
        everywhere, missed = range(1, len(self.cues) + 1), []
        for idx, cue in enumerate(self.cues, 1):
            words, group = WORD.findall(cue.text), by_cue.get(idx, [])
            for original, names in meanings.items():
                if len(names) > 1:
                    continue  # One spelling stood for two names, so it says nothing about a third place.
                (name, known), = names.items()
                # Quote the corrected line, because the misspelled one reads as proof of the wrong spelling.
                example = self.cues[known[0].cue - 1].text.replace(original, name)
                places = ", ".join(str(edit.cue) for edit in known[:5])
                reason = (f"The name {name} was also misheard as {original!r} elsewhere in this video. "
                          f"That is already corrected in cue {places}, for example: {example}")
                count = len(original.split(" "))
                for word in range(1, len(words) - count + 2):
                    if " ".join(words[word - 1:word + count - 1]) != original:
                        continue
                    edit = known[0]._replace(cue=idx, word=word, context_reason=reason)
                    if self.compatible([*group, edit]) and self.rejection(edit, everywhere) is None:
                        group = [*group, edit]
                        missed.append(edit)
        return missed

    def unsettled(self, proposed: list[api.Edit], approved: list[api.Edit]) -> list[Unsettled]:
        """List broken words that the reviewer saw without finding the right one, e.g. geruif after gruis was refused."""

        fixed = {(edit.cue, word) for edit in approved for word in edit.original.split(" ")}
        return [Unsettled(edit.cue, word, edit.replacement) for edit in proposed if 1 <= edit.cue <= len(self.cues)
                for word in edit.original.split(" ") if word in self.rare_words(edit.cue) and (edit.cue, word) not in fixed]

    @cached_property
    def _topic_words(self) -> dict[str, list[tuple[int, str]]]:
        """Index the less common words that this video repeats, e.g. techproducten in cues 81, 97 and 580."""

        uses: dict[str, list[tuple[int, str]]] = {}
        for idx, cue in enumerate(self.cues, 1):
            for word in WORD.findall(cue.text):
                uses.setdefault(word.lower(), []).append((idx, word))
        return {word: places for word, places in uses.items()
                if len(places) > 1 and len(word) >= 5 and (zipf(word, self._language) or 0) < _FAMILIAR}

    def resembling(self, broken: Unsettled) -> list[tuple[int, str]]:
        """Find similar words that the speakers use themselves, at the nearest place, e.g. cue 81 for techbedrukte."""

        old, found = _letters(broken.word.lower()), []
        for word, places in self._topic_words.items():
            new = _letters(word)
            # A compound can hide the word, e.g. Mistral in gebruikmistrol, but a much shorter one says little.
            share = _distance(new, old, inside=True) / len(new)
            if new != old and share < 1 / 2 and 2 * len(new) >= len(old):
                found.append((share, *min(places, key=lambda place: abs(place[0] - broken.cue))))
        return [(cue, word) for _, cue, word in sorted(found)[:_MAX_RESEMBLING]]

    def phrase(self, repair: api.Repair) -> api.Edit | None:
        """Find the one place a repair means, e.g. words 5 to 7 for 'zand en geruif'."""

        if not 1 <= repair.cue <= len(self.cues):
            return None
        words, old = WORD.findall(self.cues[repair.cue - 1].text), repair.original.split()
        places = [pos for pos in range(1, len(words) - len(old) + 2) if words[pos - 1:pos - 1 + len(old)] == old]
        if not old or len(places) != 1:
            return None
        return api.Edit(repair.cue, places[0], " ".join(old), " ".join(repair.replacement.split()), api.HEARD_AGAIN,
                        repair.context_reason, repair.sound_reason)

    def phrase_rejection(self, edit: api.Edit, hearings: list[str]) -> str | None:
        """Bound a repair found by listening again, e.g. zand en geruif → dan zal er geweld but never a lost negation."""

        text = self.cues[edit.cue - 1].text if 1 <= edit.cue <= len(self.cues) else ""
        if (span := _span(text, edit)) is None:
            return "original text does not match the indexed word span"
        if edit.confidence != api.HEARD_AGAIN or not (hearings and edit.context_reason.strip() and edit.sound_reason.strip()):
            return "missing hearings or supporting reasons"
        old, new = edit.original.split(" "), re.sub(r",(?= )", "", edit.replacement).split(" ")
        if not all(WORD.fullmatch(word) for word in new):
            return "replacement must consist of words"
        if [word.lower() for word in old] == [word.lower() for word in new]:
            return "no lexical change"
        if max(len(old), len(new)) > _MAX_PHRASE or abs(len(old) - len(new)) > 2:
            return "changes more than a short phrase"
        if not set(old) & set(self.rare_words(edit.cue)):
            return "contains no unknown word"
        # A modal verb can be swallowed in speech. Negations, pronouns and numbers need to be heard.
        fixed = _PROTECTED - _MODALS - _INDEFINITE_ARTICLES
        before, after = (Counter(word.lower() for word in words if word.lower() in fixed) for words in (old, new))
        heard = {word.lower() for hearing in hearings for word in WORD.findall(hearing)}
        if before - after or (after - before).keys() - heard:
            return "changes a protected word"
        start, end = span
        for idx, word in enumerate(new):
            known = word in old or word in self.names or self._capitals[word] >= 2
            if self._dutch and not (_lower(word) or known or idx == 0 and starts_sentence(text, start)):
                return "adds a name without written evidence"
        # Two unchanged words on each side keep the comparison at the right place in a longer hearing.
        around = WORD.findall(text[:start])[-2:], WORD.findall(text[end:])[:2]
        phrase = "".join([*around[0], *new, *around[1]]).lower()
        length = max(len("".join(old)), len("".join(new)))
        distance = min(_distance(phrase, "".join(WORD.findall(hearing)).lower(), inside=True) for hearing in [text, *hearings])
        return f"sounds unlike every hearing ({distance} edits across {length} letters)" if 2 * distance > length else None

    def refer_to_audio(self, edit: api.Edit, targets: range) -> api.Edit:
        """Send what text cannot settle to audio, e.g. half of a split word or gerouilleer → geroyeerd."""

        edit = self.complete_split(edit, targets)
        if self.rejection(edit, targets) and (heard := self.appeal(edit, targets)):
            return heard
        return edit

    def appeal(self, edit: api.Edit, targets: range) -> api.Edit | None:
        """Offer an unknown single word to the audio check, e.g. knalverwerkt after its text-only refusal."""

        heard = edit._replace(confidence=api.AUDIO_REQUIRED)
        return heard if " " not in edit.original and self.rejection(heard, targets) is None else None

    def complete_split(self, edit: api.Edit, targets: range) -> api.Edit:
        """Widen a partial split-word proposal for the audio check, e.g. include the recognized final syllable."""

        if not 1 <= edit.cue <= len(self.cues) or edit.cue not in targets or edit.confidence not in {"very_high", api.AUDIO_REQUIRED}:
            return edit
        if not edit.replacement.isalpha() or not edit.replacement.islower() or len(edit.replacement) > 40:
            return edit
        text = self.cues[edit.cue - 1].text
        parts = edit.original.split(" ")
        if len(parts) == 1 and _span(text, edit) is not None:
            parts = WORD.findall(text)[edit.word - 1:edit.word + 1]
        if _retains_ending(parts, edit.replacement):
            repaired = edit._replace(original=" ".join(parts), confidence=api.AUDIO_REQUIRED)
            if self.rejection(repaired, targets) is None:
                return repaired
        return edit

    def audio_match(self, edit: api.Edit) -> transcription_audio.Match | None:
        """Anchor a two-to-one repair on unchanged words on both sides of the span."""

        cue = self.cues[edit.cue - 1]
        words = WORD.findall(cue.text.casefold())
        start = edit.word - 1
        end = start + 2
        if not 0 < start < end < len(words) or not 0 < cue.end_ms - cue.start_ms <= transcription_audio.MAX_CUE_MS:
            return None
        retained = _retains_ending(edit.original.split(" "), edit.replacement)
        if retained and start < 2:
            return None
        # A focused raw cue can finish just before the second following word.
        after = 1 if retained else 2
        left, right = max(0, start - 2), min(len(words), end + after)
        if retained:
            source = words[left:right]
            occurrences = sum(words[idx:idx + len(source)] == source for idx in range(len(words) - len(source) + 1))
            if occurrences != 1:
                return None
        phrase = (*words[left:start], edit.replacement, *words[end:right])
        return transcription_audio.Match(cue, phrase)

    def focused_match(self, edit: api.Edit, raw_cues: list[srt.SubtitleCue]) -> transcription_audio.Match:
        """Use one raw cue that contains the exact split phrase inside the displayed cue."""

        match, parts = self.audio_match(edit), edit.original.split(" ")
        if not _retains_ending(parts, edit.replacement):
            return match
        bounds = []
        for raw in raw_cues:
            if raw.start_ms < match.cue.start_ms or raw.end_ms > match.cue.end_ms:
                continue
            if not 0 < raw.end_ms - raw.start_ms <= transcription_audio.MAX_FOCUS_MS:
                continue
            words = WORD.findall(raw.text)
            bounds.extend((raw.start_ms, raw.end_ms) for i in range(len(words) - 1) if words[i:i + 2] == parts)
        return match._replace(focus=bounds[0]) if len(bounds) == 1 else match

    def audio_wording(self, edit: api.Edit) -> str | None:
        """Name the text that audio must support: anchored words for a split, the whole cue for an unknown word."""

        if " " in edit.original:
            match = self.audio_match(edit)
            return " ".join(match.words) if match else None
        cue = self.cues[edit.cue - 1]
        span = _span(cue.text, edit)
        if span is None or not 0 < cue.end_ms - cue.start_ms <= transcription_audio.MAX_CUE_MS:
            return None
        return cue.text[:span[0]] + edit.replacement + cue.text[span[1]:]

    def format_rejection(self, edit: api.FormatEdit, targets: range) -> str | None:
        """Allow punctuation/case only while preserving words and quantities; e.g. 1,5 cannot become 15."""

        if edit.cue not in targets or not 1 <= edit.cue <= len(self.cues) or not edit.reason.strip():
            return "cue is outside the editable range or has no reason"
        old, new = edit.original, edit.replacement
        if old != self.cues[edit.cue - 1].text or old == new or new != " ".join(new.split()):
            return "original text or spacing does not match"
        old_tokens, new_tokens = old.split(), new.split()
        # Case folding can expand letters (e.g. ß → ss); require the same alphabetic tokens too.
        old_words, new_words = WORD.findall(old), WORD.findall(new)
        if (len(old_tokens) != len(new_tokens)
                or any(a.translate(_PUNCT).casefold() != b.translate(_PUNCT).casefold()
                       for a, b in zip(old_tokens, new_tokens, strict=True))
                or [word.lower() for word in old_words] != [word.lower() for word in new_words]):
            return "words changed"
        limit = max(4, min(8, len(old_words) // 4))
        punct_edits = sum(_distance(a.lower(), b.lower()) for a, b in zip(old_tokens, new_tokens, strict=True))
        if abs(len(new) - len(old)) > limit or punct_edits > limit:
            return f"more than {limit} punctuation changes"
        for old_word, new_word in zip(old_words, new_words, strict=True):
            # Sentence capitalization must not turn ordinary words into shouted acronyms, unlike asn in a video about ASN.
            if new_word != old_word and new_word.isupper() and len(new_word) > 1 and new_word not in self.names:
                return "a word became an acronym"
        if re.findall(r"\d+(?:[.,:/-]\d+)*", old) != re.findall(r"\d+(?:[.,:/-]\d+)*", new):
            return "numbers changed"
        return None
