"""Produce the pipeline's normal SRT from hosted Whisper without local inference."""

import argparse
import base64
import json
import math
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from lexifluent import i18n
from lexifluent import ai_http
from lexifluent import ai_profiles
from lexifluent import media
from lexifluent import pipeline_progress as progress
from lexifluent import proc
from lexifluent import srt
from lexifluent import yield_files
from lexifluent import resource_usage


_CHUNK_MS = 240_000
_OVERLAP_MS = 2_500


def _groq_request(profile: ai_profiles.Profile, language: str, audio: bytes) -> ai_http.Request:
    """Build the multipart request for Groq's timed Whisper transcription."""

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
                    *, timeout: float = 180, retries: int = 2) -> list:
    """Use the same timed response validation for real clips and silent connection tests."""

    build = _groq_request if profile.provider == ai_profiles.Provider.GROQ else _cloudflare_request
    req = build(profile, language, audio)._replace(work=work)
    return _segments(req.send(timeout=timeout, retries=retries), profile.provider)


def _segments(document: dict, provider: ai_profiles.Provider) -> list:
    """Distinguish a valid silent clip from an API failure or untimed response."""

    if provider == ai_profiles.Provider.CLOUDFLARE:
        if document.get("success") is not True:
            raise RuntimeError("Cloudflare Workers AI transcription did not succeed. Check the API token and quota.")
        document = document.get("result") or {}
    segments = document.get("segments")
    if isinstance(segments, list):
        return segments
    if isinstance(document.get("text"), str) and not document["text"].strip():
        return []
    raise RuntimeError("Hosted Whisper did not return timestamped subtitle segments.")


def _cues(segments: list, offset: int, start: int, end: int) -> list[srt.SubtitleCue]:
    """Assign each overlapping window's segments by midpoint on the source timeline."""

    cues = []
    for segment in segments:
        try:
            first = offset + round(float(segment["start"]) * 1000)
            last = offset + round(float(segment["end"]) * 1000)
            text = srt.normalize_subtitle_text([segment["text"]])
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            raise RuntimeError("Hosted Whisper returned invalid subtitle timings or text.") from None
        if text and first < last and start <= (first + last) / 2 < end:
            cues.append(srt.SubtitleCue(max(0, first), last, text))
    return cues


def _merge_clip_overlap(left: srt.SubtitleCue, right: srt.SubtitleCue) -> srt.SubtitleCue | None:
    """Merge a strong suffix/prefix match at an overlapping Whisper clip boundary."""

    overlap_ms = left.end_ms - right.start_ms
    if right.start_ms < left.start_ms or overlap_ms <= 0:
        return None
    left_ms, right_ms = left.end_ms - left.start_ms, right.end_ms - right.start_ms
    if overlap_ms < 0.5 * min(left_ms, right_ms):
        return None
    before, after = left.text.split(), right.text.split()
    left_words = [re.sub(r"^\W+|\W+$", "", word.casefold()) for word in before]
    right_words = [re.sub(r"^\W+|\W+$", "", word.casefold()) for word in after]
    shortest = min(len(before), len(after))
    for count in range(shortest, max(4, math.ceil(0.6 * shortest)) - 1, -1):
        if all(right_words[:count]) and left_words[-count:] == right_words[:count]:
            text = " ".join(before[:-count] + after)
            return srt.SubtitleCue(left.start_ms, max(left.end_ms, right.end_ms), text)
    return None


def _join_clips(chunks: list[list[srt.SubtitleCue]]) -> list[srt.SubtitleCue]:
    """Stitch duplicated audio between adjacent clips while preserving within-clip speech."""

    joined: list[srt.SubtitleCue] = []
    for chunk in chunks:
        cues = sorted(chunk)
        if joined and cues and (merged := _merge_clip_overlap(joined[-1], cues[0])):
            joined[-1] = merged
            cues = cues[1:]
        joined.extend(cues)
    return sorted(joined)


def _read_checkpoint(path: Path, identity: list) -> list:
    """Reuse completed clips only for the same source revision, language, and backend."""

    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["identity"] == identity and isinstance(saved["chunks"], list):
            return [[srt.SubtitleCue(*cue) for cue in chunk] for chunk in saved["chunks"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


def transcribe(audio: Path, target: Path, checkpoint: Path, args: argparse.Namespace) -> None:
    """Resume bounded cloud uploads and publish the SRT only when all clips finish."""

    profile = ai_profiles.speech_profile(args)
    if profile is None or args.task != "transcribe":
        raise RuntimeError("Hosted Whisper requires a speech profile and the transcription task.")
    duration = media.probe_duration_ms(audio)
    if not duration:
        raise RuntimeError("Cannot determine the duration of the audio to upload.")
    chunks = math.ceil(duration / _CHUNK_MS)
    stat = audio.stat()
    identity = [str(audio.resolve()), stat.st_size, stat.st_mtime_ns, args.language,
                profile.provider, profile.spec.speech_model, _CHUNK_MS, _OVERLAP_MS]
    completed = _read_checkpoint(checkpoint, identity)
    if len(completed) > chunks:
        completed = []
    with tempfile.TemporaryDirectory(prefix="yt-whisper-cloud-") as directory:
        clip = Path(directory) / "clip.mp3"
        for idx in range(len(completed), chunks):
            start = idx * _CHUNK_MS
            end = min(start + _CHUNK_MS, duration)
            offset = max(0, start - _OVERLAP_MS)
            span = min(duration, end + _OVERLAP_MS) - offset
            progress.emit(progress.Stage.TRANSCRIBING, idx / chunks, i18n.tr(
                "Hosted Whisper · clip {idx}/{total}",
                idx=idx + 1, total=chunks,
            ))
            proc.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{offset / 1000:.3f}",
                      "-i", audio, "-t", f"{span / 1000:.3f}", "-vn", "-ac", "1", "-ar", "16000",
                      "-c:a", "libmp3lame", "-b:a", "48k", clip])
            work = ai_http.Work(resource_usage.Kind.TRANSCRIPTION, profile.spec.speech_model, audio_ms=span)
            segments = transcribe_clip(profile, args.language, clip.read_bytes(), work)
            completed.append(_cues(segments, offset, start, end))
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
