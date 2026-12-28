"""Conservative, resumable word, punctuation and case corrections before translation.

Example: `TranscriptionReview(pair, args).run()` resumes an interrupted audit.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, deque
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from contextvars import copy_context
from functools import cached_property
from itertools import islice
from pathlib import Path

from lexifluent import i18n
from lexifluent import ai_profiles
from lexifluent import cfg
from lexifluent import openai_client
from lexifluent import pipeline_progress as progress
from lexifluent import srt
from lexifluent import subtitle_files
from lexifluent import transcription_audio
from lexifluent import transcription_review_api as api
from lexifluent import yield_files


BATCH_CUES = 40
_CLOUDFLARE_REVIEW_CUES = 6
_CLOUDFLARE_REVIEW_WORKERS = 2
CONTEXT_CUES = 3
_WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*")
_TEXT = re.compile(
    r"^\d{2}:\d{2}:\d{2},\d{3}[^\n]*-->[^\n]*\n(?P<text>.*?)"
    r"(?=\n[ \t]*\n|\Z)", re.MULTILINE | re.DOTALL,
)
_PUNCT = str.maketrans("", "", '.,;:!?…"“”„«»()[]')
_INDEFINITE_ARTICLES = frozenset({"een", "a", "an"})
# Protect small changes that can reverse a claim or alter its participants/quantity.
_PROTECTED = frozenset("""
    niet geen nooit niets niks niemand nergens nee zonder wel ik mij me jij jou je u
    hij hem zij haar ze wij ons we jullie hun hen het mijn jouw uw zijn onze mezelf
    jezelf zichzelf elkaar dit dat deze die een twee drie vier vijf zes zeven acht negen tien
    honderd duizend miljoen miljard kan kunnen kon konden moet moeten moest moesten
    mag mogen mocht mochten zal zullen zou zouden wil wilt willen wilde wilden
    no not never none nobody nothing nowhere without yes i me you he him she her it us we they them
    my mine your yours his hers its our ours their theirs myself yourself himself herself
    itself ourselves yourselves themselves
    one two three four five six seven eight nine ten hundred thousand million billion
    can could must may might shall should will would
""".split())


def pending_path(archive: Path) -> Path:
    """Locate unfinished review state; e.g. `video.srt.transcription-review.pending.json`."""

    return archive.with_name(f"{archive.name}.transcription-review.pending.json")


def _distance(left: str, right: str) -> int:
    """Count character insertions, deletions and substitutions; e.g. fro and vrouw differ by three."""

    row = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        prev, row = row, [i]
        for j, b in enumerate(right, 1):
            row.append(min(row[-1] + 1, prev[j] + 1, prev[j - 1] + (a != b)))
    return row[-1]


def _rare_words(words: list[str]) -> list[str]:
    """Point the reviewer at Dutch forms it could read past, e.g. depriehouding; names are never editable."""

    import wordfreq

    # Zipf 1.5 is about three uses per 100 million words, which flags 1-2% of ordinary speech.
    return [word for word in words if word.islower() and wordfreq.zipf_frequency(word, "nl") < 1.5]


def _retains_ending(parts: list[str], replacement: str) -> bool:
    """Recognize a retained Dutch split ending, e.g. zijn represented by cijns."""

    if len(parts) != 2 or parts[1] != "zijn":
        return False
    first, ending = parts
    stem = replacement.removesuffix("s")
    prefix, suffix = stem[:-len(ending)], stem[-len(ending):]
    return len(first) >= 4 and len(prefix) >= 4 and suffix[1:] == ending[1:] and _distance(first, prefix) <= 1


def _word_rejection(edit: api.Edit, cues: list[srt.SubtitleCue], targets: range) -> str | None:
    """Explain local ineligibility for verification; e.g. a correction touches a protected pronoun."""

    if edit.cue not in targets or not 1 <= edit.cue <= len(cues):
        return "cue is outside the editable range"
    old, new = edit.original, edit.replacement
    audio = edit.confidence == api.AUDIO_REQUIRED
    has_reasons = bool(edit.context_reason.strip() and edit.sound_reason.strip())
    if edit.confidence not in {"very_high", api.AUDIO_REQUIRED} or not has_reasons:
        return "missing high confidence or supporting reasons"
    if old == new.lower():
        return "no lexical change"
    if not old.islower():
        return "capitalized source words may be names"
    initial_cap = not new.islower()
    if initial_cap and new != new.capitalize():
        return "replacement must be lowercase or have a single initial capital"
    old_words, new_words = old.split(" "), new.split(" ")
    if (len(old_words), len(new_words)) not in {(1, 1), (1, 2), (2, 1)}:
        return "phrase replacements are outside the review scope"
    if audio and not (new.islower() and all(w.isalpha() for w in [*old_words, new])):
        return "audio checks require lowercase words and one lowercase replacement"
    unknown = audio and len(old_words) == 1  # Letters say little about a form nobody writes, so sound decides.
    if unknown and not _rare_words(old_words):
        return "audio checks of a single word require one that hardly occurs in Dutch"
    # Only an audio-supported lexical repair can absorb a spurious indefinite article.
    word_core = old_words[1:] if audio and old_words[0] in _INDEFINITE_ARTICLES else old_words
    if word_core != old_words and word_core[0] == new:
        return "audio checks cannot simply delete an article"
    old_parts = " ".join(word_core).replace("-", " ").split(" ")
    new_parts = new.lower().replace("-", " ").split(" ")
    if (max(len(old_parts), len(new_parts)) > 2
            or any(not part.isalpha() or len(part) < 2 for part in [*old_parts, *new_parts])
            or any(len(word.replace("-", "")) < 3 for word in [*word_core, *new_words])):
        return "expected whole words or a compound with one internal separator"
    old_letters, new_letters = "".join(old_parts), "".join(new_parts)
    length = max(len(old_letters), len(new_letters))
    if length > 40:
        return "word span exceeds 40 letters"
    retained = audio and _retains_ending(old_parts, new_letters)
    protected_parts = old_parts[:-1] if retained else old_parts
    if any(part in _PROTECTED for part in [*protected_parts, *new_parts]):
        return "contains a protected word"
    text = cues[edit.cue - 1].text
    if (span := _span(text, edit)) is None:
        return "original text does not match the indexed word span"
    start, end = span
    neighbors = text[max(0, start - 1):start] + text[end:end + 1]
    if any(char.isalnum() or char == "_" for char in neighbors):
        return "span touches a number or identifier"
    distance = _distance(old_letters, new_letters)
    # Leave pronunciation to the independent verifier while bounding orthographic drift.
    if 2 * distance > length if unknown else distance > 3 or 7 * distance > 3 * length:
        return f"spelling differs by {distance} edits across {length} letters"
    if initial_cap and (len(new_words) != 1 or distance > 1):
        return "capitalized repairs require one word and at most one letter change"
    return None


def _span(text: str, edit: api.Edit, *, match_case: bool = True) -> tuple[int, int] | None:
    """Map a word index onto an exact contiguous span; e.g. a compound split across a wrapped line."""

    words = list(_WORD.finditer(text))
    count = len(edit.original.split(" "))
    if not 1 <= edit.word <= len(words) - count + 1:
        return None
    start, end = words[edit.word - 1].start(), words[edit.word + count - 2].end()
    actual = " ".join(text[start:end].split())
    matches = actual == edit.original if match_case else actual.casefold() == edit.original.casefold()
    if not matches:
        return None
    return start, end


def _refer_to_audio(edit: api.Edit, cues: list[srt.SubtitleCue], targets: range) -> api.Edit:
    """Send what text cannot settle to audio, e.g. half of a split word or gerouilleer → geroyeerd."""

    edit = _complete_split(edit, cues, targets)
    heard = edit._replace(confidence=api.AUDIO_REQUIRED)
    if " " not in edit.original and _word_rejection(edit, cues, targets) and not _word_rejection(heard, cues, targets):
        return heard
    return edit


def _complete_split(edit: api.Edit, cues: list[srt.SubtitleCue], targets: range) -> api.Edit:
    """Widen a partial split-word proposal for the audio check, e.g. include the recognized final syllable."""

    if not 1 <= edit.cue <= len(cues) or edit.cue not in targets or edit.confidence not in {"very_high", api.AUDIO_REQUIRED}:
        return edit
    if not edit.replacement.isalpha() or not edit.replacement.islower() or len(edit.replacement) > 40:
        return edit
    text = cues[edit.cue - 1].text
    parts = edit.original.split(" ")
    if len(parts) == 1 and _span(text, edit) is not None:
        words = _WORD.findall(text)
        parts = words[edit.word - 1:edit.word + 1]
    if _retains_ending(parts, edit.replacement):
        repaired = edit._replace(original=" ".join(parts), confidence=api.AUDIO_REQUIRED)
        if _word_rejection(repaired, cues, targets) is None:
            return repaired
    return edit


def _audio_match(cue: srt.SubtitleCue, edit: api.Edit) -> transcription_audio.Match | None:
    """Anchor a two-to-one repair on unchanged words on both sides of the span."""

    words = _WORD.findall(cue.text.casefold())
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


def _audio_wording(cue: srt.SubtitleCue, edit: api.Edit) -> str | None:
    """Name the text that audio must support: anchored words for a split, the whole cue for an unknown word."""

    if " " in edit.original:
        match = _audio_match(cue, edit)
        return " ".join(match.words) if match else None
    span = _span(cue.text, edit)
    if span is None or not 0 < cue.end_ms - cue.start_ms <= transcription_audio.MAX_CUE_MS:
        return None
    return cue.text[:span[0]] + edit.replacement + cue.text[span[1]:]


def _format_safe(edit: api.FormatEdit, cues: list[srt.SubtitleCue], targets: range) -> bool:
    """Allow punctuation/case only while preserving words and quantities; e.g. 1,5 cannot become 15."""

    if edit.cue not in targets or not 1 <= edit.cue <= len(cues) or not edit.reason.strip():
        return False
    old, new = edit.original, edit.replacement
    if old != cues[edit.cue - 1].text or old == new or new != " ".join(new.split()):
        return False
    old_tokens, new_tokens = old.split(), new.split()
    if len(old_tokens) != len(new_tokens):
        return False
    if any(a.translate(_PUNCT).casefold() != b.translate(_PUNCT).casefold()
           for a, b in zip(old_tokens, new_tokens, strict=True)):
        return False
    # Case folding can expand letters (e.g. ß → ss); require the same alphabetic tokens too.
    old_words, new_words = _WORD.findall(old), _WORD.findall(new)
    if [word.lower() for word in old_words] != [word.lower() for word in new_words]:
        return False
    limit = max(4, min(8, len(old_words) // 4))
    if abs(len(new) - len(old)) > limit:
        return False
    punct_edits = sum(_distance(a.lower(), b.lower()) for a, b in zip(old_tokens, new_tokens, strict=True))
    if punct_edits > limit:
        return False
    for old_word, new_word in zip(old_words, new_words, strict=True):
        if new_word != old_word and new_word.isupper() and len(new_word) > 1:
            return False  # Sentence capitalization must not turn ordinary words into shouted acronyms.
    return re.findall(r"\d+(?:[.,:/-]\d+)*", old) == re.findall(r"\d+(?:[.,:/-]\d+)*", new)


def _apply(source: str, edits: list[api.Edit], formatting: list[api.FormatEdit]) -> str:
    """Merge validated text changes inside exact cue spans; e.g. timestamps and line breaks survive."""

    regions = list(_TEXT.finditer(source))
    texts = {idx: region["text"] for idx, region in enumerate(regions, 1)}
    for fmt in formatting:
        parts = re.split(r"(\s+)", texts[fmt.cue])
        tokens = iter(fmt.replacement.split())
        texts[fmt.cue] = "".join(next(tokens) if part and not part.isspace() else part for part in parts)
    for edit in edits:
        text = texts[edit.cue]
        span = _span(text, edit, match_case=False)
        if span is None:
            raise RuntimeError("Transcription edit no longer matches its source span")
        start, end = span
        original = text[start:end]
        replacement = edit.replacement
        if original.isupper():
            replacement = replacement.upper()
        elif original[0].isupper():
            replacement = replacement.capitalize()
        texts[edit.cue] = text[:start] + replacement + text[end:]
    for idx in reversed(range(1, len(regions) + 1)):
        region = regions[idx - 1]
        source = source[:region.start("text")] + texts[idx] + source[region.end("text"):]
    return source


def _edit_limit(cues: list[srt.SubtitleCue]) -> int:
    """Allow one verified correction per started 100 words; e.g. 101 words allow two."""

    words = sum(len(_WORD.findall(cue.text)) for cue in cues)
    return max(1, (words + 99) // 100)


def _compatible_word_edits(edits: list[api.Edit]) -> bool:
    """Allow one repair or the same single-word repair at distinct positions, e.g. repeated binaren."""

    if len(edits) <= 1:
        return True
    first = edits[0]
    if first.confidence != "very_high" or any(" " in word for word in (first.original, first.replacement)):
        return False
    forms = {(edit.original, edit.replacement, edit.confidence) for edit in edits}
    return len(forms) == 1 and len({edit.word for edit in edits}) == len(edits)


class TranscriptionReview:
    """Own sparse review, checkpoints and publication; e.g. resume without running Whisper again."""

    def __init__(self, pair: subtitle_files.SubtitlePair, args: argparse.Namespace,
                 audio: transcription_audio.Probe | None = None) -> None:
        """Bind one primary yield and existing API settings; e.g. CLI and library share Luna."""

        self._pair = pair
        self._args = args
        self._path = pending_path(pair.archive)
        self._audio = audio

    def _configure(self) -> None:
        """Refresh the task and model together on resume, e.g. after changing a review policy."""
        args = ai_profiles.for_purpose(self._args, ai_profiles.Purpose.TRANSCRIPT_REVIEW)
        self._cloudflare = ai_profiles.using_workers_ai(args)
        self._requests = api.ReviewRequests(args, cloudflare=self._cloudflare)
        self._model = getattr(args, "openai_translation_model", cfg.DEFAULT_OPENAI_TRANSLATION_MODEL)

    def begin(self) -> None:
        """Snapshot the unedited source before making API calls; e.g. --force-transcription-review."""

        self._configure()
        source = self._pair.sidecar.read_text(encoding="utf-8-sig")
        state = {"source": source, "next_cue": 1, "edits": [], "formatting": [],
                 "audio_checks": {}, "policy": self._policy()}
        archive_source = self._pair.archive.read_text(encoding="utf-8-sig")
        if archive_source != source:
            state["previous_archive"] = archive_source  # Explicit fresh review chooses the playback copy.
        self._save(state)
        self._pair.invalidate()

    def _policy(self) -> dict:
        """Fingerprint settings that affect cached decisions; e.g. switching models restarts the audit."""

        batch_cues = min(BATCH_CUES, _CLOUDFLARE_REVIEW_CUES) if self._cloudflare else BATCH_CUES
        return {"version": 9, "batch_cues": batch_cues,
                "model": self._model,
                "reasoning": getattr(self._args, "openai_reasoning_effort", cfg.DEFAULT_OPENAI_TRANSLATION_REASONING),
                "language": self._args.language,
                "whisper_model": getattr(self._args, "model", None)}

    def _save(self, state: dict) -> None:
        """Persist only whole successful batches; e.g. an interrupted request leaves its batch pending."""

        yield_files.atomic_write(self._path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")

    def run(self) -> bool:
        """Resume bounded batches, then publish only verified edits; e.g. leave raw SRT intact on API failure."""

        self._configure()
        state, cues, edits, formatting = self._load()
        source = state["source"]
        audio_checks = state["audio_checks"]
        batch_cues = state["policy"]["batch_cues"]
        edit_limit = _edit_limit(cues)
        starts = range(state["next_cue"], len(cues) + 1, batch_cues)
        with closing(self._prepared_batches(cues, starts, batch_cues)) as batches:
            for targets, proposals in batches:
                batch, fmt_batch = [], []
                for proposal in proposals:
                    words, punctuation = self._approve(cues, proposal, audio_checks)
                    batch.extend(words)
                    fmt_batch.extend(punctuation)
                corrected_cues = {edit.cue for edit in [*edits, *batch]}
                if len(corrected_cues) > edit_limit:
                    print("Rejected verified word corrections: transcript edit limit exceeded.", flush=True)
                    batch = []
                for change in [*batch, *fmt_batch]:
                    print(f"Transcription cue {change.cue}: {change.original!r} → {change.replacement!r}", flush=True)
                edits.extend(batch)
                formatting.extend(fmt_batch)
                state.update(next_cue=targets.stop, edits=[edit._asdict() for edit in edits],
                             formatting=[fmt._asdict() for fmt in formatting])
                self._save(state)
                progress.emit(progress.Stage.TRANSCRIBING, 1.0, i18n.tr(
                    "Checking transcription · {done}/{total} cues",
                    done=targets.stop - 1, total=len(cues),
                ))
        self._publish(source, edits, formatting)
        return bool(edits or formatting)

    def _load(self) -> tuple[dict, list[srt.SubtitleCue], list[api.Edit], list[api.FormatEdit]]:
        """Revalidate checkpoints and unchanged inputs; e.g. resume after the first copy was published."""

        state = json.loads(self._path.read_text(encoding="utf-8"))
        source = state["source"]
        cues = srt.parse_srt(source)
        if not cues or len(list(_TEXT.finditer(source))) != len(cues):
            raise RuntimeError("Cannot map transcription review to exact SRT text spans")
        edits = api.parse_edits(state["edits"], api.Edit)
        formatting = api.parse_edits(state["formatting"], api.FormatEdit)
        self._validate_saved(state, cues, edits, formatting)
        allowed = {source, _apply(source, edits, formatting)}
        if isinstance(state.get("previous_result"), str):
            allowed.add(state["previous_result"])
        sidecar = self._pair.sidecar.read_text(encoding="utf-8-sig")
        archive = self._pair.archive.read_text(encoding="utf-8-sig")
        if sidecar not in allowed or (archive not in allowed and archive != state.get("previous_archive")):
            raise RuntimeError("Primary subtitles changed during review; preserved external edits. Use --force-transcription-review.")
        if state["policy"] != self._policy():
            state["previous_result"] = sidecar  # Retain a partial publication while the new policy is pending.
            state.update(next_cue=1, edits=[], formatting=[], audio_checks={}, policy=self._policy())
            edits, formatting = [], []
            self._save(state)
        return state, cues, edits, formatting

    def _publish(self, source: str, edits: list[api.Edit], formatting: list[api.FormatEdit]) -> None:
        """Finish both canonical copies before clearing pending state; e.g. retain the source in an audit file."""

        corrected = _apply(source, edits, formatting)
        if corrected != self._pair.sidecar.read_text(encoding="utf-8-sig"):
            yield_files.atomic_write(self._pair.sidecar, corrected)
        self._pair.sync_archive()
        self._pair.complete()
        # Retain the exact original and accepted edits for inspection/restoration.
        self._path.replace(self._path.with_name(self._path.name.replace(".pending.json", ".json")))
        print(f"Transcription review complete · {len(edits)} word correction(s), "
              f"{len(formatting)} punctuation/case correction(s).", flush=True)

    def _validate_saved(self, state: dict, cues: list[srt.SubtitleCue], edits: list[api.Edit], formatting: list[api.FormatEdit]) -> None:
        """Check checkpoint bounds before reusing edits; e.g. corrupt progress cannot silently skip cues."""

        next_cue = state["next_cue"]
        if type(next_cue) is not int or not 1 <= next_cue <= len(cues) + 1:
            raise RuntimeError("Invalid transcription checkpoint progress")
        batch_cues = state["policy"].get("batch_cues")
        if type(batch_cues) is not int or batch_cues < 1:
            raise RuntimeError("Invalid transcription checkpoint batch size")
        if next_cue != len(cues) + 1 and (next_cue - 1) % batch_cues:
            raise RuntimeError("Invalid transcription checkpoint batch boundary")
        by_cue: dict[int, list[api.Edit]] = {}
        for edit in edits:
            by_cue.setdefault(edit.cue, []).append(edit)
        if (len(by_cue) > _edit_limit(cues)
                or any(not _compatible_word_edits(group) for group in by_cue.values())
                or any(_word_rejection(edit, cues, range(1, next_cue)) for edit in edits)):
            raise RuntimeError("Unsafe transcription checkpoint edits")
        if (len({fmt.cue for fmt in formatting}) != len(formatting)
                or any(not _format_safe(fmt, cues, range(1, next_cue)) for fmt in formatting)):
            raise RuntimeError("Unsafe transcription checkpoint formatting")
        checks = state.get("audio_checks", {})
        if (not isinstance(checks, dict) or len(checks) > transcription_audio.MAX_CHECKS
                or any(not re.fullmatch(r"[1-9][0-9]{0,8}", cue) or int(cue) >= next_cue
                       or (value is not None and not isinstance(value, str)) for cue, value in checks.items())):
            raise RuntimeError("Invalid transcription checkpoint audio checks")
        for edit in edits:
            if edit.confidence == api.AUDIO_REQUIRED:
                wording = _audio_wording(cues[edit.cue - 1], edit)
                if wording is None or checks.get(str(edit.cue)) != wording:
                    raise RuntimeError("Missing audio evidence for a transcription checkpoint edit")
        state.setdefault("audio_checks", checks)

    def _prepared_batches(
        self, cues: list[srt.SubtitleCue], starts: range, batch_cues: int,
    ) -> Generator[tuple[range, list[api.Proposal]]]:
        """Prefetch immutable proposals while the caller verifies and saves in cue order."""

        batches = (range(start, min(start + batch_cues, len(cues) + 1)) for start in starts)
        workers = min(_CLOUDFLARE_REVIEW_WORKERS, len(starts))
        if not self._cloudflare or workers < 2:
            for targets in batches:
                self._report_batch(targets, len(cues))
                yield targets, self._propose_batch(cues, targets)
            return

        pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="transcription-review")
        try:
            pending = deque((targets, pool.submit(copy_context().run, self._propose_batch, cues, targets))
                            for targets in islice(batches, workers))
            while pending:
                targets, future = pending.popleft()
                self._report_batch(targets, len(cues))
                yield targets, future.result()
                # The caller verifies before refilling, keeping total requests within the same bound.
                if following := next(batches, None):
                    pending.append((following, pool.submit(copy_context().run, self._propose_batch, cues, following)))
        finally:
            pool.shutdown(cancel_futures=True)

    @staticmethod
    def _report_batch(targets: range, count: int) -> None:
        """Report the next checkpoint position, e.g. while a prefetched request is still in flight."""

        label = i18n.tr(
            "Checking transcription · cues {start}-{end}/{total}",
            start=targets.start, end=targets.stop - 1, total=count,
        )
        print(f"{label}...", flush=True)
        progress.emit(progress.Stage.TRANSCRIBING, 1.0, label)

    def _propose_batch(self, cues: list[srt.SubtitleCue], targets: range) -> list[api.Proposal]:
        """Retry invalid Cloudflare output in two smaller groups and require full coverage."""

        try:
            return [self._propose(cues, targets)]
        except (api.InvalidReply, openai_client.StructuredOutputError):
            if not self._cloudflare or len(targets) < 2:
                raise
            print("Cloudflare returned incomplete review data; retrying with smaller groups.", flush=True)
        mid = targets.start + len(targets) // 2
        return [self._propose(cues, part) for part in (range(targets.start, mid), range(mid, targets.stop))]

    def _propose(self, cues: list[srt.SubtitleCue], targets: range) -> api.Proposal:
        """Send immutable chronological cues with read-only neighbors for context."""

        context = range(max(1, targets.start - CONTEXT_CUES), min(len(cues) + 1, targets.stop + CONTEXT_CUES))
        entries = []
        for idx in context:
            text = cues[idx - 1].text
            words = _WORD.findall(text)  # Word indexes are one-based positions in this list.
            rare = _rare_words(words) if self._requests.dutch else []
            entries.append({"cue": idx, "text": text, "words": words, "rare_words": rare, "editable": idx in targets})
        document = {"language": self._args.language, "cues": entries, "editable_cues": list(targets)}
        return self._requests.propose(document, targets)

    def _approve(self, cues: list[srt.SubtitleCue], proposal: api.Proposal,
                 audio_checks: dict[str, str | None]) -> tuple[list[api.Edit], list[api.FormatEdit]]:
        """Spend the shared audio budget in order and independently verify eligible edits."""

        targets, document, proposed, formatting = proposal
        groups: dict[tuple[int, str], list[api.Edit]] = {}
        audio_spans = set()
        for edit in proposed:
            edit = _refer_to_audio(edit, cues, targets)
            change = f"transcription cue {edit.cue}: {edit.original!r} → {edit.replacement!r}"
            if reason := _word_rejection(edit, cues, targets):
                print(f"Rejected {change} ({reason}).", flush=True)
            else:
                if edit.confidence == api.AUDIO_REQUIRED:
                    span = (edit.cue, edit.word, edit.original, edit.replacement)
                    if span in audio_spans:
                        continue
                    audio_spans.add(span)
                print(f"Proposed {change}", flush=True)
                groups.setdefault((edit.cue, edit.confidence), []).append(edit)
        eligible = []
        for (cue, _), group in groups.items():
            if _compatible_word_edits(group):
                eligible.extend(group)
            else:
                print(f"Rejected transcription cue {cue}: multiple eligible word edits.", flush=True)
        eligible = self._check_audio(cues, eligible, audio_checks)
        supported_cues = {edit.cue for edit in eligible if edit.confidence == api.AUDIO_REQUIRED}
        eligible = [edit for edit in eligible if edit.cue not in supported_cues or edit.confidence == api.AUDIO_REQUIRED]
        fmt_counts = Counter(fmt.cue for fmt in formatting)
        eligible_fmt = [fmt for fmt in formatting if fmt_counts[fmt.cue] == 1 and _format_safe(fmt, cues, targets)]
        candidates = [*eligible, *eligible_fmt]
        verified = self._requests.verify(candidates, document, audio_checks) if candidates else []
        words = [edit for edit in verified if isinstance(edit, api.Edit)]
        if len({edit.cue for edit in words}) > _edit_limit(cues[targets.start - 1:targets.stop - 1]):
            print("Rejected verified word corrections: batch edit limit exceeded.", flush=True)
            words = []
        return words, [fmt for fmt in verified if isinstance(fmt, api.FormatEdit)]

    @cached_property
    def _raw_cues(self) -> list[srt.SubtitleCue]:
        """Read uncompacted timings only when a split ending needs a tighter clip."""

        path = subtitle_files.uncompacted_backup_path(self._pair.archive)
        try:
            return srt.parse_srt(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return []

    def _focused_match(self, match: transcription_audio.Match, edit: api.Edit) -> transcription_audio.Match:
        """Use one raw cue that contains the exact split phrase inside the displayed cue."""

        parts = edit.original.split(" ")
        if not _retains_ending(parts, edit.replacement):
            return match
        bounds = []
        for raw in self._raw_cues:
            if raw.start_ms < match.cue.start_ms or raw.end_ms > match.cue.end_ms:
                continue
            if not 0 < raw.end_ms - raw.start_ms <= transcription_audio.MAX_FOCUS_MS:
                continue
            words = _WORD.findall(raw.text)
            bounds.extend((raw.start_ms, raw.end_ms) for i in range(len(words) - 1) if words[i:i + 2] == parts)
        return match._replace(focus=bounds[0]) if len(bounds) == 1 else match

    def _check_audio(self, cues: list[srt.SubtitleCue], edits: list[api.Edit],
                     audio_checks: dict[str, str | None]) -> list[api.Edit]:
        """Spend the remaining local probe budget and forward only audio-supported edits."""

        matches, wordings, needed = {}, {}, {}
        for edit in edits:
            if edit.confidence != api.AUDIO_REQUIRED:
                continue
            if self._audio is None or len(audio_checks) + len(needed) >= transcription_audio.MAX_CHECKS:
                print(f"Skipped audio check for cue {edit.cue}: unavailable or budget exhausted.", flush=True)
                continue
            cue = cues[edit.cue - 1]
            wording = _audio_wording(cue, edit)
            if wording is None:
                print(f"Skipped audio check for cue {edit.cue}: unsuitable timing or missing anchors.", flush=True)
                continue
            needed[edit.cue] = wording
            if " " in edit.original:
                matches[edit.cue] = self._focused_match(_audio_match(cue, edit), edit)
            else:
                wordings[edit.cue] = transcription_audio.Wording(cue, wording)
        if needed:
            print(f"Checking local audio for {len(needed)} subtitle cue(s).", flush=True)
            heard = self._audio.confirm(matches) if matches else {}
            if wordings:
                heard = heard | self._audio.prefer(wordings)
            for idx, wording in needed.items():
                supported = heard.get(idx) == wording
                audio_checks[str(idx)] = wording if supported else None
                status = "confirmed" if supported else "did not support the replacement"
                print(f"Local audio cue {idx}: {status}.", flush=True)
        return [edit for edit in edits
                if edit.confidence != api.AUDIO_REQUIRED or audio_checks.get(str(edit.cue))]
