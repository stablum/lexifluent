"""Check subtitles against the local audio: confirm a proposed word, compare two wordings or hear a line again."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from collections.abc import Callable, Iterable
from functools import cached_property
from pathlib import Path
from typing import NamedTuple

from lexifluent import media
from lexifluent import proc
from lexifluent import srt
from lexifluent import whisper_local


MAX_CHECKS = 6
MAX_CUE_MS = 12_000
_PAD_MS = 300
_FOCUS_LEAD_MS = 240
_FOCUS_TRAIL_MS = 600
MAX_FOCUS_MS = 3_500
# Lead-in and run-out of each new hearing. Whisper writes the same sound differently with other speech around it.
_HEARINGS_MS = ((_PAD_MS, _PAD_MS), (3_000, _PAD_MS), (6_000, 2_000))


class Match(NamedTuple):
    """Anchor one proposed word inside its cue, e.g. 'eigenlijk amper kunnen'."""

    cue: srt.SubtitleCue
    words: tuple[str, ...]
    focus: tuple[int, int] | None = None


class Wording(NamedTuple):
    """Offer the audio a cue with one unknown word replaced, e.g. 'er is iemand geroyeerd'."""

    cue: srt.SubtitleCue
    text: str


def _confirmed(document: dict, match: Match, offset_ms: int) -> bool:
    """Require one confident, time-aligned match of the complete anchored phrase."""

    count = 0
    confident = False
    size = len(match.words)
    for segment in document["segments"]:
        clear_segment = (-0.5 <= segment["avg_logprob"] <= 0 and 0 <= segment["no_speech_prob"] <= 0.35
                         and 0 < segment["compression_ratio"] <= 2)
        words = segment.get("words", [])
        for idx in range(len(words) - size + 1):
            window = words[idx:idx + size]
            actual = tuple(w["word"].strip(" \t\r\n.,;:!?…¿¡()[]\"“”„«»").casefold() for w in window)
            if actual != match.words:
                continue
            start = offset_ms + window[0]["start"] * 1000
            end = offset_ms + window[-1]["end"] * 1000
            if match.cue.start_ms <= start < end <= match.cue.end_ms:
                count += 1
                confident = clear_segment and all(0.8 <= w["probability"] <= 1 for w in window)
    return count == 1 and confident


class Probe:
    """Decode short clips with the configured cached Whisper model, e.g. on a forced review."""

    def __init__(self, video: Path, paths: dict[str, Path], args: argparse.Namespace, *, audio: Path | None = None) -> None:
        """Bind the final video's audio and the pipeline's local Whisper settings."""

        self._media = video
        self._audio = audio
        self._paths = paths
        self._args = args

    @cached_property
    def _model(self) -> Path | None:
        """Resolve an existing model file so Whisper cannot download a model during review."""

        model = whisper_local.whisper_model_url(self._paths, self._args.model)
        if model:
            file = whisper_local.whisper_cache_root() / model.rsplit("/", 1)[-1]
            if file.is_file():
                return file
        return None

    def confirm(self, matches: dict[int, Match]) -> dict[int, str]:
        """Return independently decoded anchor phrases for supported edits only."""

        return self._collect(self._decode, matches)

    def prefer(self, wordings: dict[int, Wording]) -> dict[int, str]:
        """Return the new cue texts that fit the audio better than the present ones.

        Whisper repeats its own misspelling when it decodes a word it does not know, e.g. gerouilleerd,
        yet given both spellings it still favors the word that was said: geroyeerd.
        """

        return self._collect(self._compare, wordings)

    def hear(self, cues: dict[int, srt.SubtitleCue]) -> dict[int, list[str]]:
        """Transcribe lines again with more speech around them, e.g. 'dan er genoeg' where the subtitle has 'zand en geruif'."""

        return self._collect(self._listen, cues)

    def _collect[T: (Match, Wording, srt.SubtitleCue), R: (str, list[str])](
        self, check: Callable[[dict[int, T], Path], dict[int, R]], requests: dict[int, T],
    ) -> dict[int, R]:
        """Treat missing media, model or tools as no evidence, e.g. after a hosted transcription."""

        if not requests:
            return {}
        try:
            if not (self._media.is_file() and self._paths["whisper"].is_file() and self._model):
                print("Local audio check unavailable: media or cached Whisper model is missing.", flush=True)
                return {}
            with tempfile.TemporaryDirectory(prefix="subtitle-audio-") as tmp:
                return check(requests, Path(tmp))
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"Local audio check unavailable: {exc}", flush=True)
            return {}

    @staticmethod
    def _cut(source: Path, start: int, end: int, clip: Path) -> bool:
        """Extract one window in milliseconds as Whisper input, e.g. a cue with padding."""

        copy = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", f"{start / 1000:.3f}",
                "-i", source, "-t", f"{(end - start) / 1000:.3f}", "-vn", "-ac", "1", "-ar", "16000", clip]
        return proc.run(copy, check=False, timeout=30).returncode == 0

    def _compare(self, wordings: dict[int, Wording], root: Path) -> dict[int, str]:
        """Score present and proposed cue texts in one Whisper process per batch."""

        source = media.cached_audio(self._media, self._audio)
        clips = {}
        for idx, wording in wordings.items():
            clip = root / f"{idx}.wav"
            if self._cut(source, max(0, wording.cue.start_ms - _PAD_MS), wording.cue.end_ms + _PAD_MS, clip):
                clips[idx] = {"clip": str(clip), "old": wording.cue.text, "new": wording.text}
        if not clips:
            return {}
        request = root / "wordings.json"
        settings = {"model": str(self._model), "device": self._args.device, "language": self._args.language}
        request.write_text(json.dumps({**settings, "clips": list(clips.values())}), encoding="utf-8")
        proc.run([self._paths["python"], Path(__file__).with_name("whisper_compare.py"), request], timeout=180)
        try:
            gains = json.loads(request.with_suffix(".gains.json").read_text(encoding="utf-8"))
            scored = list(zip(clips, gains, strict=True))
        except (OSError, ValueError, TypeError):
            print("Could not read the local audio comparison.", flush=True)
            return {}
        for idx, gain in scored:
            print(f"Local audio cue {idx}: {gain:+.1f} for {wordings[idx].text!r}", flush=True)
        return {idx: wordings[idx].text for idx, gain in scored if gain > 0}

    def _decode(self, matches: dict[int, Match], root: Path) -> dict[int, str]:
        """Decode the regular and focused windows in one Whisper process per batch."""

        source = media.cached_audio(self._media, self._audio)
        clips = {}
        for idx, match in matches.items():
            cue = match.cue
            windows = [(max(0, cue.start_ms - _PAD_MS), cue.end_ms + _PAD_MS)]
            if match.focus is not None:
                start, end = match.focus
                focused = (max(0, start - _FOCUS_LEAD_MS), min(cue.end_ms, end + _FOCUS_TRAIL_MS))
                if focused[1] - focused[0] < windows[0][1] - windows[0][0]:
                    windows.append(focused)
            for n, (start, end) in enumerate(windows):
                clip = root / f"{idx}-{n}.wav"
                if self._cut(source, start, end, clip):
                    clips[clip] = (idx, start)
        if not clips:
            return {}
        self._transcribe(clips, root, "--word_timestamps", "True", timeout=180)

        confirmed = {}
        for clip, (idx, start) in clips.items():
            if idx in confirmed:
                continue
            try:
                document = json.loads(clip.with_suffix(".json").read_text(encoding="utf-8"))
                if _confirmed(document, matches[idx], start):
                    confirmed[idx] = " ".join(matches[idx].words)
            except (OSError, ValueError, TypeError, KeyError):
                print(f"Could not read local audio evidence for cue {idx}.", flush=True)
        return confirmed

    def _listen(self, cues: dict[int, srt.SubtitleCue], root: Path) -> dict[int, list[str]]:
        """Decode every window of every cue in one Whisper process and keep the different texts."""

        source = media.cached_audio(self._media, self._audio)
        clips = {}
        for idx, cue in cues.items():
            for n, (lead, trail) in enumerate(_HEARINGS_MS):
                clip = root / f"{idx}-{n}.wav"
                if self._cut(source, max(0, cue.start_ms - lead), cue.end_ms + trail, clip):
                    clips[clip] = idx
        if not clips:
            return {}
        self._transcribe(clips, root, timeout=600)  # Up to 30 clips, which a processor decodes slowly.
        heard: dict[int, list[str]] = {}
        for clip, idx in clips.items():
            try:
                text = " ".join(json.loads(clip.with_suffix(".json").read_text(encoding="utf-8"))["text"].split())
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                print(f"Could not read a new hearing of cue {idx}.", flush=True)
                continue
            if text and text not in heard.setdefault(idx, []):
                heard[idx].append(text)
        return {idx: texts for idx, texts in heard.items() if texts}

    def _transcribe(self, clips: Iterable[Path], root: Path, *options: str, timeout: int) -> None:
        """Let Whisper write one JSON per clip without a prompt, so that no expected text can steer it."""

        args = self._args
        command = [
            self._paths["whisper"], *clips, "--model", self._model, "--task", "transcribe",
            "--output_format", "json", "--output_dir", root, "--device", args.device,
            "--fp16", str(args.device == "cuda"), "--condition_on_previous_text", "False",
            "--temperature_increment_on_fallback", "None", *options,
        ]
        if args.language and args.language != "auto":
            command += ["--language", args.language]
        proc.run(command, timeout=timeout)
