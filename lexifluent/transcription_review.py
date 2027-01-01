"""Conservative, resumable word, punctuation and case corrections before translation.

Example: `TranscriptionReview(pair, args).run()` resumes an interrupted audit.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, deque
from collections.abc import Collection, Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from contextvars import copy_context
from functools import cached_property
from itertools import batched, islice
from pathlib import Path

from lexifluent import i18n
from lexifluent import ai_profiles
from lexifluent import cfg
from lexifluent import openai_client
from lexifluent import opts
from lexifluent import pipeline_progress as progress
from lexifluent import srt
from lexifluent import subtitle_files
from lexifluent import transcription_audio
from lexifluent import transcription_rehearing as rehearing
from lexifluent import transcription_review_api as api
from lexifluent import transcription_rules as rules
from lexifluent import video_names
from lexifluent import yield_files


BATCH_CUES = 40
_CLOUDFLARE_REVIEW_CUES = 6
_CLOUDFLARE_REVIEW_WORKERS = 2
CONTEXT_CUES = 3


def pending_path(archive: Path) -> Path:
    """Locate unfinished review state; e.g. `video.srt.transcription-review.pending.json`."""

    return archive.with_name(f"{archive.name}.transcription-review.pending.json")


class TranscriptionReview:
    """Own sparse review, checkpoints and publication; e.g. resume without running Whisper again."""

    def __init__(self, pair: subtitle_files.SubtitlePair, args: argparse.Namespace,
                 audio: transcription_audio.Probe | None = None, info: Path | None = None) -> None:
        """Bind one primary yield, existing API settings and optional evidence; e.g. the video's info JSON names Fairphone."""

        self._pair = pair
        self._args = args
        self._path = pending_path(pair.archive)
        self._audio = audio
        self._info = info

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
                 "audio_checks": {}, "unsettled": [], "names_carried": False, "rehearing": None,
                 "policy": self._policy(), "video": self._page()}
        archive_source = self._pair.archive.read_text(encoding="utf-8-sig")
        if archive_source != source:
            state["previous_archive"] = archive_source  # Explicit fresh review chooses the playback copy.
        self._save(state)
        self._pair.invalidate()

    def _policy(self) -> dict:
        """Fingerprint settings that affect cached decisions; e.g. switching models restarts the audit."""

        batch_cues = min(BATCH_CUES, _CLOUDFLARE_REVIEW_CUES) if self._cloudflare else BATCH_CUES
        return {"version": 12, "batch_cues": batch_cues,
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
        state, judge, edits, formatting = self._load()
        source = state["source"]
        cues = judge.cues
        batch_cues = state["policy"]["batch_cues"]
        starts = range(state["next_cue"], len(cues) + 1, batch_cues)
        with closing(self._prepared_batches(state, judge, starts)) as batches:
            for targets, proposals in batches:
                batch, fmt_batch = [], []
                for proposal in proposals:
                    words, punctuation = self._approve(judge, proposal, state["audio_checks"])
                    batch.extend(words)
                    fmt_batch.extend(punctuation)
                    state["unsettled"].extend(item._asdict() for item in judge.unsettled(proposal.words, words))
                if judge.corrections([*edits, *batch]) > rules.edit_limit(cues):
                    print("Rejected verified word corrections: transcript edit limit exceeded.", flush=True)
                    batch = []
                for change in [*batch, *fmt_batch]:
                    print(f"Transcription cue {change.cue}: {change.original!r} → {change.replacement!r}", flush=True)
                edits.extend(batch)
                formatting.extend(fmt_batch)
                state["next_cue"] = targets.stop
                self._checkpoint(state, edits, formatting)
                progress.emit(progress.Stage.TRANSCRIBING, 1.0, i18n.tr(
                    "Checking transcription · {done}/{total} cues",
                    done=targets.stop - 1, total=len(cues),
                ))
        if not state.get("names_carried"):
            edits.extend(self._carry_names(judge, edits, state))
            state["names_carried"] = True
            self._checkpoint(state, edits, formatting)
        corrected = rules.apply(source, edits, formatting)
        if state["rehearing"] is None:
            state["rehearing"] = self._rehear(corrected, state)
            self._save(state)
        repairs = api.parse_edits(state["rehearing"]["repairs"], api.Edit)
        self._publish(rules.apply(corrected, repairs, []), len(edits) + len(repairs), len(formatting))
        return bool(edits or formatting or repairs)

    def _checkpoint(self, state: dict, edits: list[api.Edit], formatting: list[api.FormatEdit]) -> None:
        """Save accepted changes together with the progress they belong to, e.g. after every batch."""

        state.update(edits=[edit._asdict() for edit in edits], formatting=[fmt._asdict() for fmt in formatting])
        self._save(state)

    def _carry_names(self, judge: rules.Rules, edits: list[api.Edit], state: dict) -> list[api.Edit]:
        """Verify an approved name wherever other batches left the same misspelling, e.g. Sovereign → Soverin."""

        missed, carried = judge.missed_names(edits), []
        for cues in batched(dict.fromkeys(edit.cue for edit in missed), state["policy"]["batch_cues"]):
            part = [edit for edit in missed if edit.cue in cues]
            for edit in part:
                print(f"Proposed transcription cue {edit.cue}: {edit.original!r} → {edit.replacement!r} (approved elsewhere)", flush=True)
            verified = self._verify(judge, part, self._document(judge, state["video"], cues), {})
            for edit in verified:
                print(f"Transcription cue {edit.cue}: {edit.original!r} → {edit.replacement!r}", flush=True)
            carried.extend(verified)
        return carried

    def _rehear(self, corrected: str, state: dict) -> dict:
        """Listen again to lines that still have a broken word, and keep the hearings as evidence for the repairs."""

        nothing = {"hearings": {}, "repairs": []}
        if self._audio is None or not self._requests.words:
            return nothing
        judge = self._judge(srt.parse_srt(corrected), state["video"])
        listener = rehearing.Rehearing(judge, self._requests, state["video"], state["policy"]["batch_cues"])
        unclear = listener.unclear([rules.Unsettled(**item) for item in state["unsettled"]])
        cues = list(dict.fromkeys(item.cue for item in unclear))[:rehearing.max_cues(getattr(self._args, "device", None))]
        if not cues:
            return nothing
        print(f"Listening again to {len(cues)} unclear subtitle line(s).", flush=True)
        hearings = self._audio.hear({idx: judge.cues[idx - 1] for idx in cues})
        repairs = listener.repairs(unclear, hearings)
        return {"hearings": {str(idx): texts for idx, texts in hearings.items()}, "repairs": [edit._asdict() for edit in repairs]}

    def _repaired(self, corrected: str, state: dict) -> str:
        """Check saved repairs against their hearings before reusing them, e.g. when publishing failed halfway."""

        saved = state.setdefault("rehearing", None)
        if saved is None:
            return corrected
        judge = self._judge(srt.parse_srt(corrected), state["video"])
        repairs = api.parse_edits(saved["repairs"], api.Edit)
        by_cue: dict[int, list[api.Edit]] = {}
        for edit in repairs:
            by_cue.setdefault(edit.cue, []).append(edit)
        if (any(judge.phrase_rejection(edit, saved["hearings"].get(str(edit.cue), [])) for edit in repairs)
                or not all(judge.separate(group) for group in by_cue.values())):
            raise RuntimeError("Unsafe transcription checkpoint repairs")
        return rules.apply(corrected, repairs, [])

    def _load(self) -> tuple[dict, rules.Rules, list[api.Edit], list[api.FormatEdit]]:
        """Revalidate checkpoints and unchanged inputs; e.g. resume after the first copy was published."""

        state = json.loads(self._path.read_text(encoding="utf-8"))
        source = state["source"]
        cues = srt.parse_srt(source)
        if not cues or len(list(rules.TEXT.finditer(source))) != len(cues):
            raise RuntimeError("Cannot map transcription review to exact SRT text spans")
        edits = api.parse_edits(state["edits"], api.Edit)
        formatting = api.parse_edits(state["formatting"], api.FormatEdit)
        judge = self._judge(cues, state.setdefault("video", {}))
        self._validate_saved(state, judge, edits, formatting)
        state.setdefault("unsettled", [])
        corrected = rules.apply(source, edits, formatting)
        allowed = {source, corrected, self._repaired(corrected, state)}
        if isinstance(state.get("previous_result"), str):
            allowed.add(state["previous_result"])
        sidecar = self._pair.sidecar.read_text(encoding="utf-8-sig")
        archive = self._pair.archive.read_text(encoding="utf-8-sig")
        if sidecar not in allowed or (archive not in allowed and archive != state.get("previous_archive")):
            raise RuntimeError("Primary subtitles changed during review; preserved external edits. Use --force-transcription-review.")
        if state["policy"] != self._policy():
            state["previous_result"] = sidecar  # Retain a partial publication while the new policy is pending.
            state.update(next_cue=1, edits=[], formatting=[], audio_checks={}, unsettled=[], names_carried=False, rehearing=None,
                         policy=self._policy(), video=self._page())
            judge, edits, formatting = self._judge(cues, state["video"]), [], []
            self._save(state)
        return state, judge, edits, formatting

    def _page(self) -> dict:
        """Read the names on the video's page with the word list of its language, e.g. not Subscribe in English."""

        return video_names.context(self._info, opts.primary_subtitle_language(self._args))

    def _judge(self, cues: list[srt.SubtitleCue], video: dict) -> rules.Rules:
        """Bind the local rules to this transcript, its page and its language, e.g. German nouns with capitals."""

        return rules.Rules(cues, video.get("names", ()), opts.primary_subtitle_language(self._args))

    def _publish(self, corrected: str, words: int, formatting: int) -> None:
        """Finish both canonical copies before clearing pending state; e.g. retain the source in an audit file."""

        if corrected != self._pair.sidecar.read_text(encoding="utf-8-sig"):
            yield_files.atomic_write(self._pair.sidecar, corrected)
        self._pair.sync_archive()
        self._pair.complete()
        # Retain the exact original and accepted edits for inspection/restoration.
        self._path.replace(self._path.with_name(self._path.name.replace(".pending.json", ".json")))
        print(f"Transcription review complete · {words} word correction(s), "
              f"{formatting} punctuation/case correction(s).", flush=True)

    def _validate_saved(self, state: dict, judge: rules.Rules, edits: list[api.Edit], formatting: list[api.FormatEdit]) -> None:
        """Check checkpoint bounds before reusing edits; e.g. corrupt progress cannot silently skip cues."""

        next_cue, cues = state["next_cue"], judge.cues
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
        if (judge.corrections(edits) > rules.edit_limit(cues)
                or any(not judge.compatible(group) for group in by_cue.values())
                or any(judge.rejection(edit, range(1, next_cue)) for edit in edits)):
            raise RuntimeError("Unsafe transcription checkpoint edits")
        if (len({fmt.cue for fmt in formatting}) != len(formatting)
                or any(judge.format_rejection(fmt, range(1, next_cue)) for fmt in formatting)):
            raise RuntimeError("Unsafe transcription checkpoint formatting")
        checks = state.get("audio_checks", {})
        if (not isinstance(checks, dict) or len(checks) > transcription_audio.MAX_CHECKS
                or any(not re.fullmatch(r"[1-9][0-9]{0,8}", cue) or int(cue) >= next_cue
                       or (value is not None and not isinstance(value, str)) for cue, value in checks.items())):
            raise RuntimeError("Invalid transcription checkpoint audio checks")
        for edit in edits:
            if edit.confidence == api.AUDIO_REQUIRED:
                wording = judge.audio_wording(edit)
                if wording is None or checks.get(str(edit.cue)) != wording:
                    raise RuntimeError("Missing audio evidence for a transcription checkpoint edit")
        state.setdefault("audio_checks", checks)

    def _prepared_batches(
        self, state: dict, judge: rules.Rules, starts: range,
    ) -> Generator[tuple[range, list[api.Proposal]]]:
        """Prefetch immutable proposals while the caller verifies and saves in cue order."""

        count, video = len(judge.cues), state["video"]
        batches = (range(start, min(start + starts.step, count + 1)) for start in starts)
        workers = min(_CLOUDFLARE_REVIEW_WORKERS, len(starts))
        if not self._cloudflare or workers < 2:
            for targets in batches:
                self._report_batch(targets, count)
                yield targets, self._propose_batch(judge, video, targets)
            return

        pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="transcription-review")
        try:
            pending = deque((targets, pool.submit(copy_context().run, self._propose_batch, judge, video, targets))
                            for targets in islice(batches, workers))
            while pending:
                targets, future = pending.popleft()
                self._report_batch(targets, count)
                yield targets, future.result()
                # The caller verifies before refilling, keeping total requests within the same bound.
                if following := next(batches, None):
                    pending.append((following, pool.submit(copy_context().run, self._propose_batch, judge, video, following)))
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

    def _propose_batch(self, judge: rules.Rules, video: dict, targets: range) -> list[api.Proposal]:
        """Retry invalid Cloudflare output in two smaller groups and require full coverage."""

        try:
            return [self._propose(judge, video, targets)]
        except (api.InvalidReply, openai_client.StructuredOutputError):
            if not self._cloudflare or len(targets) < 2:
                raise
            print("Cloudflare returned incomplete review data; retrying with smaller groups.", flush=True)
        mid = targets.start + len(targets) // 2
        return [self._propose(judge, video, part) for part in (range(targets.start, mid), range(mid, targets.stop))]

    def _propose(self, judge: rules.Rules, video: dict, targets: range) -> api.Proposal:
        """Ask for corrections of one batch, e.g. cues 41 to 80."""

        return self._requests.propose(self._document(judge, video, targets), targets)

    def _document(self, judge: rules.Rules, video: dict, targets: Collection[int]) -> dict:
        """Build immutable chronological cues with read-only neighbors for context, e.g. around scattered names."""

        nearby = {idx + shift for idx in targets for shift in range(-CONTEXT_CUES, CONTEXT_CUES + 1)}
        entries = []
        for idx in sorted(nearby.intersection(range(1, len(judge.cues) + 1))):
            text = judge.cues[idx - 1].text
            words = rules.WORD.findall(text)  # Word indexes are one-based positions in this list.
            rare = judge.rare_words(idx) if self._requests.words else []
            entries.append({"cue": idx, "text": text, "words": words, "rare_words": rare, "editable": idx in targets})
        document = {"language": self._args.language, "cues": entries, "editable_cues": list(targets)}
        if video and self._requests.words:  # Names cannot help where only punctuation is reviewed.
            document = {"video": {**video, "names": judge.names}, **document}
        return document

    def _approve(self, judge: rules.Rules, proposal: api.Proposal,
                 audio_checks: dict[str, str | None]) -> tuple[list[api.Edit], list[api.FormatEdit]]:
        """Spend the shared audio budget in order and independently verify eligible edits."""

        targets, document, proposed, formatting = proposal
        proposed = [*proposed, *judge.lookalikes(targets, proposed)]
        eligible = self._check_audio(judge, self._eligible(judge, proposed, targets), audio_checks)
        supported_cues = {edit.cue for edit in eligible if edit.confidence == api.AUDIO_REQUIRED}
        eligible = [edit for edit in eligible if edit.cue not in supported_cues or edit.confidence == api.AUDIO_REQUIRED]
        fmt_counts = Counter(fmt.cue for fmt in formatting)
        eligible_fmt = []
        for fmt in formatting:
            reason = "several versions of one cue" if fmt_counts[fmt.cue] > 1 else judge.format_rejection(fmt, targets)
            if reason:
                print(f"Rejected punctuation/case of transcription cue {fmt.cue} ({reason}).", flush=True)
            else:
                eligible_fmt.append(fmt)
        candidates = [*eligible, *eligible_fmt]
        verified = self._verify(judge, candidates, document, audio_checks) if candidates else []
        words = [edit for edit in verified if isinstance(edit, api.Edit)]
        if appeals := self._appeals(judge, eligible, words, targets, audio_checks):
            words.extend(self._verify(judge, appeals, document, audio_checks))
        if judge.corrections(words) > rules.edit_limit(judge.cues[targets.start - 1:targets.stop - 1]):
            print("Rejected verified word corrections: batch edit limit exceeded.", flush=True)
            words = []
        return words, [fmt for fmt in verified if isinstance(fmt, api.FormatEdit)]

    def _verify(self, judge: rules.Rules, candidates: list[api.Edit | api.FormatEdit], document: dict,
                audio_checks: dict[str, str | None]) -> list[api.Edit | api.FormatEdit]:
        """Tell the independent check which names have written evidence, e.g. Fairphone in the video's title."""

        proven = {edit for edit in candidates if isinstance(edit, api.Edit) and judge.proven(edit)}
        return self._requests.verify(candidates, document, audio_checks, proven)

    @staticmethod
    def _eligible(judge: rules.Rules, proposed: list[api.Edit], targets: range) -> list[api.Edit]:
        """Keep what the local rules allow, e.g. two separate repairs in one cue but never two versions of one word."""

        groups: dict[tuple[int, str], list[api.Edit]] = {}
        audio_spans = set()
        for edit in proposed:
            edit = judge.refer_to_audio(edit, targets)
            change = f"transcription cue {edit.cue}: {edit.original!r} → {edit.replacement!r}"
            if reason := judge.rejection(edit, targets):
                print(f"Rejected {change} ({reason}).", flush=True)
                continue
            if edit.confidence == api.AUDIO_REQUIRED:
                span = (edit.cue, edit.word, edit.original, edit.replacement)
                if span in audio_spans:
                    continue
                audio_spans.add(span)
            print(f"Proposed {change}", flush=True)
            groups.setdefault((edit.cue, edit.confidence), []).append(edit)
        eligible = []
        for (cue, _), group in groups.items():
            if judge.compatible(group):
                eligible.extend(group)
            else:
                print(f"Rejected transcription cue {cue}: overlapping or too many word edits.", flush=True)
        return eligible

    def _appeals(self, judge: rules.Rules, eligible: list[api.Edit], approved: list[api.Edit], targets: range,
                 audio_checks: dict[str, str | None]) -> list[api.Edit]:
        """Let local audio answer a refusal over a form nobody writes, e.g. knalverwerkt → knalvuurwerk."""

        if self._audio is None:
            return []
        settled = {edit.cue for edit in approved} | {int(cue) for cue in audio_checks}
        refused = {edit.cue: judge.appeal(edit, targets) for edit in eligible if edit.cue not in settled}
        return self._check_audio(judge, [edit for edit in refused.values() if edit], audio_checks)

    @cached_property
    def _raw_cues(self) -> list[srt.SubtitleCue]:
        """Read uncompacted timings only when a split ending needs a tighter clip."""

        path = subtitle_files.uncompacted_backup_path(self._pair.archive)
        try:
            return srt.parse_srt(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return []

    def _check_audio(self, judge: rules.Rules, edits: list[api.Edit],
                     audio_checks: dict[str, str | None]) -> list[api.Edit]:
        """Spend the remaining local probe budget and forward only audio-supported edits."""

        matches, wordings, needed = {}, {}, {}
        for edit in edits:
            if edit.confidence != api.AUDIO_REQUIRED:
                continue
            if self._audio is None or len(audio_checks) + len(needed) >= transcription_audio.MAX_CHECKS:
                print(f"Skipped audio check for cue {edit.cue}: unavailable or budget exhausted.", flush=True)
                continue
            wording = judge.audio_wording(edit)
            if wording is None:
                print(f"Skipped audio check for cue {edit.cue}: unsuitable timing or missing anchors.", flush=True)
                continue
            needed[edit.cue] = wording
            if " " in edit.original:
                matches[edit.cue] = judge.focused_match(edit, self._raw_cues)
            else:
                wordings[edit.cue] = transcription_audio.Wording(judge.cues[edit.cue - 1], wording)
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
