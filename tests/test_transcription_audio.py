"""Exercise the local audio evidence gate around real Whisper output structure."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import media
from lexifluent import proc
from lexifluent import srt
from lexifluent import transcription_audio


def segment(phrase: str, prob: float = 0.96, *, start: float = 0.4) -> dict:
    """Represent independently timed words, e.g. a local decode of 'eigenlijk amper kunnen'."""

    words = []
    for idx, word in enumerate(phrase.split()):
        at = start + idx * 0.2
        words.append({"word": f" {word}", "start": at, "end": at + 0.15, "probability": prob})
    return {"words": words, "avg_logprob": -0.13, "no_speech_prob": 0.03, "compression_ratio": 1.1}


class TranscriptionAudioTests(unittest.TestCase):
    """Check that acoustic evidence is exact, unique and inside the requested cue."""

    def test_local_decode_requires_exact_confident_anchors(self) -> None:
        """Accept the anchored word and reject nearby, low-confidence or competing readings."""

        cue = srt.SubtitleCue(174380, 178180, "We hebben eigenlijk een hamper kunnen spelen.")
        match = transcription_audio.Match(cue, ("eigenlijk", "amper", "kunnen"))
        good = segment("Eigenlijk amper kunnen.")
        for segments, confirmed in (
            ([good], True),
            ([segment("eigenlijk een handbal kunnen")], False),
            ([segment("eigenlijk een amper kunnen")], False),
            ([segment("wij amper kunnen")], False),
            ([segment("eigenlijk amper kunnen", prob=0.65)], False),
            ([segment("eigenlijk amper kunnen", start=0.1)], False),
            ([{**good, "no_speech_prob": 0.5}], False),
            ([good, segment("eigenlijk amper kunnen", start=2)], False),
            ([good, segment("eigenlijk amper kunnen", prob=0.65, start=2)], False),
        ):
            with self.subTest(segments=segments):
                self.assertEqual(transcription_audio._confirmed({"segments": segments}, match, 174080), confirmed)

    def test_comparison_keeps_only_wordings_that_fit_the_sound_better(self) -> None:
        """Pair each gain with its own cue, and treat a failed or partial comparison as no evidence."""

        cues = {3: "Er is iemand gerouilleer.", 7: "Een mooie kerstgedag."}
        texts = {3: "Er is iemand geroyeerd.", 7: "Een mooie kerstdag."}
        wordings = {idx: transcription_audio.Wording(srt.SubtitleCue(idx * 1000, idx * 1000 + 900, text), texts[idx])
                    for idx, text in cues.items()}
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "video.mkv"
            file.write_bytes(b"x")
            args = argparse.Namespace(model="turbo", device="cpu", language="nl")
            probe = transcription_audio.Probe(file, {"whisper": file, "python": file}, args)
            probe.__dict__["_model"] = file
            for gains, expected in (([5.4, -8.7], {3: texts[3]}), ([-1.0, 0.0], {}), ([5.4], {}), (None, {})):
                def run(cmd, **_kwargs):
                    """Stand in for ffmpeg and the Whisper script, e.g. by writing its gains."""

                    if cmd[0] != "ffmpeg":
                        clips = json.loads(cmd[-1].read_text(encoding="utf-8"))["clips"]
                        self.assertEqual([(c["old"], c["new"]) for c in clips], [(cues[i], texts[i]) for i in cues])
                        if gains is not None:
                            cmd[-1].with_suffix(".gains.json").write_text(json.dumps(gains))
                    return subprocess.CompletedProcess(cmd, 0)

                with self.subTest(gains=gains), mock.patch.object(proc, "run", side_effect=run), \
                        mock.patch.object(media, "cached_audio", return_value=file), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(probe.prefer(wordings), expected)

    def test_a_line_is_heard_in_several_windows(self) -> None:
        """Keep each different text once, and treat an unreadable window as silence."""

        cue = srt.SubtitleCue(24440, 33080, "Doet u dit niet zand en geruif worden gebruikt.")
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "video.mkv"
            file.write_bytes(b"x")
            args = argparse.Namespace(model="turbo", device="cpu", language="nl")
            probe = transcription_audio.Probe(file, {"whisper": file, "python": file}, args)
            probe.__dict__["_model"] = file
            for texts, expected in ((["zon en geluid", " dan er\n genoeg ", "zon en geluid"], {2: ["zon en geluid", "dan er genoeg"]}),
                                    (["", None, "dan er genoeg"], {2: ["dan er genoeg"]}), ([None] * 3, {})):
                starts = []

                def run(cmd, **_kwargs):
                    """Stand in for ffmpeg and Whisper, e.g. by writing one JSON per clip."""

                    if cmd[0] == "ffmpeg":
                        starts.append(float(cmd[cmd.index("-ss") + 1]))
                    else:
                        self.assertNotIn("--initial_prompt", cmd)
                        for clip, text in zip(cmd[1:cmd.index("--model")], texts, strict=True):
                            if text is not None:
                                clip.with_suffix(".json").write_text(json.dumps({"text": text}), encoding="utf-8")
                    return subprocess.CompletedProcess(cmd, 0)

                with self.subTest(texts=texts), mock.patch.object(proc, "run", side_effect=run), \
                        mock.patch.object(media, "cached_audio", return_value=file), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(probe.hear({2: cue}), expected)
                    self.assertEqual(starts, [24.14, 21.44, 18.44])
