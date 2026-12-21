"""Grade dictation against the actual spoken script without a slow remote judge.

Example: a synonym is a translation alternative, but is not the word pronounced in a dictation.
"""

import difflib
import re
import unicodedata

from lexifluent import sentence_practice as sentences
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import verb_practice


VERSION = 2


def feedback_note(reference: str) -> str:
    """Explain dictation credit in the reference language, e.g. Italian in an English course."""

    return i18n.tr('The transcript shows the words you heard. Word credit measures transcription accuracy.', locale=reference)


def _tokens(text: str, *, unspaced: bool = False) -> list[tuple[str, int, int]]:
    """Retain original character evidence beside normalized words; e.g. punctuation and case do not cause dictation failures."""

    if unspaced:
        # Keep vowel and tone marks with their base character while preserving original offsets.
        spans = []
        for idx, char in enumerate(text):
            category = unicodedata.category(char)
            if category.startswith("M") and spans and spans[-1][1] == idx:
                spans[-1] = (spans[-1][0], idx + 1)
            elif category[0] in "LN":
                spans.append((idx, idx + 1))
        return [(verb_practice.normalized(text[start:end]), start, end) for start, end in spans]
    return [(value, match.start(), match.end()) for match in re.finditer(r"\S+", text)
            if (value := verb_practice.normalized(match.group()))]


def grade(answer: str, content: dict, *, pair: language_pairs.LanguagePair) -> sentences.Grade:
    """Give exact word-level credit and localized mismatches; e.g. one missed supporting word does not fail every saved target."""

    reference = pair.reference
    unspaced = pair.learning in {"bo", "ja", "km", "lo", "my", "th", "yue", "zh"}
    expected, typed = _tokens(content["learning_text"], unspaced=unspaced), _tokens(answer, unspaced=unspaced)
    x, y = [row[0] for row in expected], [row[0] for row in typed]
    matcher = difflib.SequenceMatcher(a=x, b=y, autojunk=False)
    matched = {idx for a, _, size in matcher.get_matching_blocks() for idx in range(a, a + size)}
    targets, words = {}, []
    for word in content["words"]:
        indices, found = set(), True
        for form in word["learning_forms"]:
            # WordUse evidence may be a substring of an inflected token; align the containing spoken tokens.
            occurrences = re.finditer(re.escape(form), content["learning_text"], re.I)
            spans = [{idx for idx, (_, start, end) in enumerate(expected) if start < match.end() and end > match.start()}
                     for match in occurrences]
            found &= any(span <= matched for span in spans)
            indices.update(set.union(*spans) if spans else set())
        targets[word["word_id"]] = indices
        explanation = (i18n.tr('Spoken word transcribed correctly.', locale=reference) if found else
                       i18n.tr('Listen again to this word.', locale=reference))
        words.append(sentences.WordResult(word_id=word["word_id"], meaning_correct=found, target_used=found,
                                         form_correct=True if found else None, explanation=explanation,
                                         forms=[sentences.FormResult(feature=feat, correct=True if found else None,
                                                                     explanation=explanation) for feat in word["features"]]))
    failed = {word.word_id for word in words if not word.correct}
    errors = []
    for tag, a, b, c, d in matcher.get_opcodes():
        if tag == "equal":
            continue
        source = content["learning_text"][expected[a][1]:expected[b - 1][2]] if a < b else ""
        evidence = answer[typed[c][1]:typed[d - 1][2]] if c < d else ""
        affected = [key for key in failed if targets[key] & set(range(a, b))]
        errors.append(sentences.Error(kind={"delete": "omission", "insert": "extra_content", "replace": "transcription"}[tag],
                                      word_ids=affected, evidence=evidence, correction=source or i18n.tr('Remove this extra text.', locale=reference),
                                      source_forms=[source] if source else [],
                                      explanation=i18n.tr('Write the words you heard. Capitalization and sentence punctuation do not affect your score.', locale=reference)))
    covered = {key for error in errors for key in error.word_ids}
    if failed - covered or len(errors) > 15:
        errors = [sentences.Error(kind="other", word_ids=sorted(failed), evidence=answer,
                                  correction=content["learning_text"], source_forms=[content["learning_text"]],
                                  explanation=i18n.tr('Compare your transcription with every word of the spoken sentence.', locale=reference))]
    result = sentences.Grade(confident=True, correct=not errors, corrected=answer if not errors else content["learning_text"],
                             corrected_meaning=content["reference_text"], words=words, errors=errors, vocabulary=[],
                             explanation=feedback_note(reference))
    result.check(answer, content, "dictation")
    return result
