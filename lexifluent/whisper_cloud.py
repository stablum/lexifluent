"""Produce the pipeline's normal SRT from hosted Whisper without local inference."""

import argparse
import base64
import functools
import json
import math
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

from lexifluent import i18n
from lexifluent import ai_http
from lexifluent import ai_profiles
from lexifluent import ai_quota
from lexifluent import media
from lexifluent import pipeline_progress as progress
from lexifluent import proc
from lexifluent import srt
from lexifluent import yield_files
from lexifluent import resource_usage


_CHUNK_MS = 240_000
_OVERLAP_MS = 2_500
# Seconds one clip may wait while every account is limited. Groq's hourly allowance frees four minutes of audio in about eight.
_PATIENCE = 600
_WORD_MS = 200  # Five words per second is fast speech.


class Effort(NamedTuple):
    """Bound the upload of one clip to one account, e.g. a single short attempt for a provider test."""

    timeout: float = 180
    retries: int = 2
    route_quota: bool = False  # Report a rate limit at once because another account can take the clip.


_SHARED = Effort(90, 1, True)


def _upload_request(profile: ai_profiles.Profile, language: str, audio: bytes) -> ai_http.Request:
    """Build the OpenAI-style multipart request for timed segments, e.g. for Groq and OpenRouter."""

    fields = {"model": profile.spec.speech_model, "response_format": "verbose_json",
              "timestamp_granularities[]": "segment", "temperature": "0"}
    if language != "auto":
        fields["language"] = language
    boundary = uuid4().hex
    prefix = f"--{boundary}\r\n"
    parts = [
        f'{prefix}Content-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    ext, mime = ("wav", "audio/wav") if audio.startswith(b"RIFF") else ("mp3", "audio/mpeg")
    parts.extend((
        f'{prefix}Content-Disposition: form-data; name="file"; filename="clip.{ext}"\r\n'
        f'Content-Type: {mime}\r\n\r\n'.encode(),
        audio,
        f"\r\n--{boundary}--\r\n".encode(),
    ))
    return ai_http.Request(f"{profile.api_root()}/audio/transcriptions", profile.spec.label, profile.api_key(),
                           b"".join(parts), f"multipart/form-data; boundary={boundary}")


def _cloudflare_request(profile: ai_profiles.Profile, language: str, audio: bytes) -> ai_http.Request:
    """Send an encoded clip to the Workers AI Whisper model directly."""

    payload = {"audio": base64.b64encode(audio).decode("ascii"), "vad_filter": True,
               "condition_on_previous_text": False, "task": "transcribe"}
    if language != "auto":
        payload["language"] = language
    return ai_http.Request(f"{profile.api_root()}/run/{profile.spec.speech_model}", profile.spec.label,
                           profile.api_key(), json.dumps(payload).encode())


def transcribe_clip(profile: ai_profiles.Profile, language: str, audio: bytes, work: ai_http.Work,
                    effort: Effort = Effort()) -> list:
    """Use the same timed response validation for real clips and silent connection tests."""

    build = _cloudflare_request if profile.provider == ai_profiles.Provider.CLOUDFLARE else _upload_request
    req = build(profile, language, audio)._replace(work=work, route_quota=effort.route_quota)
    return _segments(req.send(timeout=effort.timeout, retries=effort.retries), profile.provider)


def _segments(document: dict, provider: ai_profiles.Provider) -> list:
    """Distinguish a valid silent clip from an API failure or untimed response."""

    if provider == ai_profiles.Provider.CLOUDFLARE:
        if document.get("success") is not True:
            raise ai_http.InvalidOutput("Cloudflare Workers AI transcription did not succeed. Check the API token and quota.")
        document = document.get("result") or {}
    segments = document.get("segments")
    if isinstance(segments, list):
        return segments
    if isinstance(document.get("text"), str) and not document["text"].strip():
        return []
    raise ai_http.InvalidOutput("Hosted Whisper did not return timestamped subtitle segments.")


class _Window(NamedTuple):
    """Place one clip on the source timeline in milliseconds, e.g. minutes 4 to 8 plus the overlap on both sides."""

    offset: int
    span: int

    @classmethod
    def at(cls, idx: int, duration: int) -> _Window:
        """Divide the recording evenly, e.g. the last clip ends with the audio."""

        start = idx * _CHUNK_MS
        offset = max(0, start - _OVERLAP_MS)
        return cls(offset, min(duration, start + _CHUNK_MS + _OVERLAP_MS) - offset)

    def cues(self, segments: list) -> list[srt.SubtitleCue]:
        """Keep everything the clip heard, including the shared seconds, so that joining can compare both versions."""

        cues = []
        for segment in segments:
            try:
                first, last = (round(float(segment[key]) * 1000) for key in ("start", "end"))
                text = srt.normalize_subtitle_text([segment["text"]])
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                raise ai_http.InvalidOutput("Hosted Whisper returned invalid subtitle timings or text.") from None
            # Whisper can report times after the end of a short clip.
            first, last = max(0, first), min(last, self.span)
            if text and first < last:
                cues.append(srt.SubtitleCue(self.offset + first, self.offset + last, text))
        return cues


class _Match(NamedTuple):
    """Rank word alignments by their balance, e.g. a score of 11 for twelve equal words and one misheard word."""

    score: int = 0  # Equal words minus errors, i.e. misheard, missing and added words.
    debt: int = 0  # The errors alone, below zero, so that a tie goes to the alignment with fewer of them.
    left: int = 0  # Position after the last equal word on each side.
    right: int = 0

    @classmethod
    def overlap(cls, left: list[str], right: list[str]) -> _Match:
        """Align the end of one clip with the start of the next, e.g. "the first tour star" with "first tour starts".

        This is a semi-global sequence alignment: words before the overlap on the left and after it on the right
        cost nothing.
        """

        row = [cls(-j, -j) for j in range(len(right) + 1)]  # row[j]: best alignment that ends with right[:j].
        for i, word in enumerate(left, 1):
            diag, row[0] = row[0], cls()
            for j, other in enumerate(right, 1):
                above = row[j]
                same = word and word == other
                pair = cls(diag.score + 1, diag.debt, i, j) if same else diag._charged()
                row[j], diag = max(pair, max(above, row[j - 1])._charged()), above
        return max(row)

    def _charged(self) -> _Match:
        """Subtract one error, e.g. for a word that only one of the clips heard."""

        return self._replace(score=self.score - 1, debt=self.debt - 1)

    def plausible(self, shortest: int, shared_ms: int) -> bool:
        """Accept clear repeats that also fit in the shared audio, e.g. never an echoed "you know" 100 ms apart."""

        equal = self.score - self.debt
        return equal >= min(2, shortest) and -2 * self.debt <= equal and shared_ms >= equal * _WORD_MS


def _merge_overlap(left: list[srt.SubtitleCue], right: list[srt.SubtitleCue]) -> list[srt.SubtitleCue] | None:
    """Join the cues of two clips that cover the same audio, or give up if their words differ.

    Each clip hears its own edge badly, so the left text leads up to the last common word and the right text continues.
    """

    before, after = ([(cue, word) for cue in cues for word in cue.text.split()] for cues in (left, right))
    plain = ([re.sub(r"^\W+|\W+$", "", word.casefold()) for _, word in words] for words in (before, after))
    match = _Match.overlap(*plain)
    shared_ms = max(cue.end_ms for cue in left) - right[0].start_ms
    if not match.plausible(min(len(before), len(after)), shared_ms):
        return None
    (first, _), (last, _) = before[match.left - 1], after[match.right - 1]
    words = [word for cue, word in before[:match.left - 1] if cue is first]
    words += [word for cue, word in after[match.right - 1:] if cue is last]
    seam = srt.SubtitleCue(first.start_ms, last.end_ms, " ".join(words))
    return [*left[:left.index(first)], seam, *right[right.index(last) + 1:]]


def _heard(cue: srt.SubtitleCue, cues: list[srt.SubtitleCue]) -> bool:
    """Tell whether other cues cover at least half of this one, e.g. the same sentence from the neighboring clip.

    Whisper can stretch the rest of a cut word over the silence after it, so time for all its words is enough as well.
    """

    shared = sum(max(0, min(cue.end_ms, other.end_ms) - max(cue.start_ms, other.start_ms)) for other in cues)
    return shared >= min((cue.end_ms - cue.start_ms) / 2, len(cue.text.split()) * _WORD_MS)


def _join_seam(left: list[srt.SubtitleCue], right: list[srt.SubtitleCue], seam: int) -> list[srt.SubtitleCue]:
    """Combine what two clips heard in their shared seconds, without repeating or losing a sentence."""

    cues = _merge_overlap(left, right)
    if cues is None:
        # The versions differ too much to align, so each clip decides about its own side of the cut.
        cues = [cue for cue in left if cue.start_ms + cue.end_ms < 2 * seam]
        cues += [cue for cue in right if cue.start_ms + cue.end_ms >= 2 * seam]
    for cue in (*left, *right):
        if not _heard(cue, cues):
            cues.append(cue)  # Only one clip caught this sentence, or both left it to the other.
    return sorted(cues)


def _join_clips(chunks: list[list[srt.SubtitleCue]]) -> list[srt.SubtitleCue]:
    """Join all clips in order, e.g. the second at minute 4. Speech outside the shared seconds stays as it is."""

    joined: list[srt.SubtitleCue] = []
    for idx, chunk in enumerate(chunks):
        seam, cues = idx * _CHUNK_MS, sorted(chunk)
        first, last = seam - _OVERLAP_MS, seam + _OVERLAP_MS
        left = [cue for cue in joined if cue.end_ms > first]
        right = [cue for cue in cues if cue.start_ms < last]
        before = [cue for cue in joined if cue.end_ms <= first]
        after = [cue for cue in cues if cue.start_ms >= last]
        shared = _join_seam(left, right, seam) if left and right else left + right
        joined = [*before, *shared, *after]
    return sorted(joined)


def _read_checkpoint(path: Path, identity: list) -> list:
    """Reuse completed clips only for the same source revision and language, whichever account produced them."""

    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["identity"] == identity and isinstance(saved["chunks"], list):
            return [[srt.SubtitleCue(*cue) for cue in chunk] for chunk in saved["chunks"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


class _Dispatcher:
    """Share the clips of one recording among the selected accounts, e.g. Workers AI takes over from a limited Groq."""

    def __init__(self, chain: tuple[ai_profiles.Profile, ...], language: str) -> None:
        """Rank each account by its Whisper results, separately from its text model."""

        self._chain = tuple(profile.speech_route for profile in chain)
        self._language = language
        self._effort = _SHARED if len(chain) > 1 else Effort()

    def cues(self, audio: bytes, window: _Window, report) -> list[srt.SubtitleCue]:
        """Send one clip to the best available account, or wait for a short limit to end if none is left."""

        def send(profile: ai_profiles.Profile) -> list[srt.SubtitleCue]:
            """Count unusable timings against the account too, so that another one can take the clip."""

            work = ai_http.Work(resource_usage.Kind.TRANSCRIPTION, profile.spec.speech_model, audio_ms=window.span)
            return window.cues(transcribe_clip(profile, self._language, audio, work, self._effort))

        route = functools.partial(ai_quota.route, self._chain, send,
                                  task=resource_usage.Kind.TRANSCRIPTION, size=window.span)
        return ai_quota.outlast(self._chain, route, _PATIENCE, report)


def transcribe(audio: Path, target: Path, checkpoint: Path, args: argparse.Namespace) -> None:
    """Resume bounded cloud uploads and publish the SRT only when all clips finish."""

    chain = ai_profiles.speech_chain(args)
    if not chain or args.task != "transcribe":
        raise RuntimeError("Hosted Whisper requires a speech profile and the transcription task.")
    dispatcher = _Dispatcher(chain, args.language)
    duration = media.probe_duration_ms(audio)
    if not duration:
        raise RuntimeError("Cannot determine the duration of the audio to upload.")
    chunks = math.ceil(duration / _CHUNK_MS)
    stat = audio.stat()
    identity = [str(audio.resolve()), stat.st_size, stat.st_mtime_ns, args.language, _CHUNK_MS, _OVERLAP_MS]
    completed = _read_checkpoint(checkpoint, identity)
    if len(completed) > chunks:
        completed = []
    with tempfile.TemporaryDirectory(prefix="lexifluent-cloud-") as directory:
        clip = Path(directory) / "clip.mp3"
        for idx in range(len(completed), chunks):
            window = _Window.at(idx, duration)
            label = i18n.tr("Hosted Whisper · clip {idx}/{total}", idx=idx + 1, total=chunks)
            report = functools.partial(progress.emit, progress.Stage.TRANSCRIBING, idx / chunks)

            def waiting(seconds: float) -> None:
                """Show when transcription continues, e.g. while the only account waits out its hourly limit."""

                clock = i18n.date_text(datetime.now() + timedelta(seconds=seconds), "%H:%M")
                note = i18n.tr("provider limit, next try: {time}", time=clock)
                print(f"All transcription providers are limited. Next try in {seconds:.0f} s.", flush=True)
                report(f"{label} · {note}")

            report(label)
            proc.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{window.offset / 1000:.3f}",
                      "-i", audio, "-t", f"{window.span / 1000:.3f}", "-vn", "-ac", "1", "-ar", "16000",
                      "-c:a", "libmp3lame", "-b:a", "48k", clip])
            completed.append(dispatcher.cues(clip.read_bytes(), window, waiting))
            yield_files.atomic_write(checkpoint, json.dumps({"identity": identity, "chunks": completed}))
    cues = [cue._replace(end_ms=min(cue.end_ms, duration)) for cue in _join_clips(completed)
            if cue.start_ms < duration]
    # Keep clip joining and checkpoint reuse on the original provider segments.
    display_cues = sorted(part for cue in cues for part in srt.split_long_cue(cue, args))
    with yield_files.staged_path(target) as stage:
        stage.write_text(srt.render_srt(display_cues, args), encoding="utf-8")
        if issue := srt.file_issue(stage):
            checkpoint.unlink(missing_ok=True)
            raise RuntimeError(f"Hosted Whisper subtitles {issue}.")
        stage.replace(target)
