"""Verify hosted Whisper requests, clip joining and the switch between accounts."""

import argparse
import base64
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib import error

from lexifluent import ai_health
from lexifluent import ai_http
from lexifluent import ai_profiles as profiles
from lexifluent import ai_quota
from lexifluent import cli
from lexifluent import pipeline
from lexifluent import srt
from lexifluent import whisper_cloud


_CLIPS = 3
_DURATION = 500_000  # Milliseconds, i.e. two full clips and a short one.


def _profile(provider):
    """Create a speech account without a real key."""

    return profiles.Profile.edited(provider.value, provider, "a" * 32, "fake-test-key")


def _parse(video: Path) -> argparse.Namespace:
    """Use the real command line defaults, e.g. for the subtitle layout."""

    argv = ["lexifluent_cli.py", "--video-file", str(video), "--no-play",
            "--no-transcription-review", "--no-reference-subs"]
    with mock.patch.object(sys, "argv", argv):
        return cli.parse_args()


def _limit(seconds) -> error.HTTPError:
    """Refuse one request until an allowance resets, e.g. Groq's hourly audio limit."""

    return error.HTTPError("url", 429, "limit", {"Retry-After": str(seconds)}, io.BytesIO(b"limited"))


def _down() -> error.HTTPError:
    """Simulate a server fault that also survives the retry on the same account."""

    return error.HTTPError("url", 503, "down", {}, io.BytesIO(b""))


class DispatchTests(unittest.TestCase):
    """Script each provider's replies below the real routing, retry and response checks."""

    def setUp(self):
        """Use a recording of three clips and a clock that only advances with requests and waits."""

        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.audio, self.target, self.checkpoint = (self.root / name for name in ("a.wav", "a.srt", "a.json"))
        self.audio.write_bytes(b"synthetic audio")
        self.args = _parse(self.root / "example.mkv")
        self.groq, self.workers, self.router = (
            _profile(p) for p in (profiles.Provider.GROQ, profiles.Provider.CLOUDFLARE, profiles.Provider.OPENROUTER))
        self.now = 10_000.0
        self.replies = {}  # Scripted faults per account. An account without any left works normally.
        self.sent, self.requests, self.waits = [], [], []
        clock = mock.Mock()
        clock.time.side_effect = clock.monotonic.side_effect = lambda: self.now
        clock.sleep.side_effect = self._sleep
        for module in (ai_health, ai_http, ai_quota):
            self.enterContext(mock.patch.object(module, "time", clock))
        self.enterContext(mock.patch.object(ai_health, "current", ai_health.Router()))
        self.enterContext(mock.patch.object(ai_http, "_read", side_effect=self._read))
        self.enterContext(mock.patch.object(profiles.provider_credentials, "get", return_value="token"))
        self.enterContext(mock.patch.object(whisper_cloud.media, "probe_duration_ms", return_value=_DURATION))
        self.enterContext(mock.patch.object(whisper_cloud.proc, "run", side_effect=lambda cmd: cmd[-1].write_bytes(b"mp3")))
        self.emit = self.enterContext(mock.patch.object(whisper_cloud.progress, "emit"))

    def _sleep(self, seconds):
        """Record a wait and skip it."""

        self.waits.append(seconds)
        self.now += seconds

    def _read(self, req, _timeout):
        """Answer in the account's own dialect with one cue that names the account."""

        self.now += 2
        profile = next(p for p in (self.groq, self.workers, self.router) if req.full_url.startswith(p.api_root()))
        self.sent.append(profile)
        self.requests.append(req)
        reply = {"segments": [{"start": 10, "end": 12, "text": f"Spoken for {profile.name}."}]}
        if faults := self.replies.get(profile):
            reply = faults.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if profile == self.workers:
            reply = {"success": True, "result": reply}
        return json.dumps(reply).encode()

    def _transcribe(self, *chain):
        """Transcribe with these accounts in order and return the text of each cue."""

        self.args._ai_settings = profiles.Settings(chain, speech_ids=tuple(p.id for p in chain))
        whisper_cloud.transcribe(self.audio, self.target, self.checkpoint, self.args)
        self.checkpoint.unlink()  # The pipeline also drops it once the subtitles are published.
        return [cue.text for cue in srt.parse_srt(self.target.read_text(encoding="utf-8"))]

    def test_limit_hands_the_remaining_clips_over(self):
        """A limited Groq keeps its finished clip, and its text model stays available."""

        self.replies[self.groq] = [{"segments": [{"start": 1, "end": 2, "text": "First."}]}, _limit(3600)]
        cues = self._transcribe(self.groq, self.workers)
        self.assertEqual(self.sent, [self.groq, self.groq, self.workers, self.workers])
        self.assertEqual(cues, ["First.", "Spoken for cloudflare.", "Spoken for cloudflare."])
        self.assertEqual(self.waits, [])
        self.assertEqual(ai_quota.route((self.groq, self.workers), lambda p: p), self.groq)

    def test_faults_switch_to_a_free_account_only(self):
        """An outage or an unusable reply moves the clip on, but never to an account that charges for it."""

        untimed = {"text": "No timings."}
        reversed_text = {"segments": [{"start": "soon", "end": 2, "text": "Bad."}]}
        for faults in ([_down(), _down()], [untimed], [reversed_text]):
            with self.subTest(fault=faults[0]), mock.patch.object(ai_health, "current", ai_health.Router()):
                self.sent.clear()
                self.replies[self.groq] = list(faults)
                cues = self._transcribe(self.groq, self.workers, self.router)
                self.assertEqual(self.sent, [self.groq] * len(faults) + [self.workers] * _CLIPS)
                self.assertEqual(len(cues), _CLIPS)
        self.sent.clear()
        self.replies = {self.groq: [untimed], self.workers: [untimed]}
        with mock.patch.object(ai_health, "current", ai_health.Router()), self.assertRaises(ai_http.InvalidOutput):
            self._transcribe(self.groq, self.workers, self.router)
        self.assertEqual(self.sent, [self.groq, self.workers])

    def test_paid_account_works_after_the_free_ones_run_out(self):
        """Reach OpenRouter only once no free account has quota left, and ask it for timed segments."""

        self.replies = {self.groq: [_limit(3600)], self.workers: [_limit(3600)]}
        cues = self._transcribe(self.groq, self.workers, self.router)
        self.assertEqual(self.sent, [self.groq, self.workers] + [self.router] * _CLIPS)
        self.assertEqual(cues, ["Spoken for openrouter."] * _CLIPS)
        req = self.requests[-1]
        self.assertEqual(req.full_url, "https://openrouter.ai/api/v1/audio/transcriptions")
        for part in (b"openai/whisper-large-v3-turbo", b"verbose_json", b'filename="clip.mp3"'):
            self.assertIn(part, req.data)

    def test_waits_for_a_short_limit(self):
        """Continue with the first account to recover, whether one or several are listed."""

        for chain, limits in (((self.groq,), (480,)), ((self.groq, self.workers), (480, 7200))):
            with self.subTest(accounts=len(chain)), mock.patch.object(ai_health, "current", ai_health.Router()):
                self.waits.clear()
                self.emit.reset_mock()
                self.replies = {p: [_limit(seconds)] for p, seconds in zip(chain, limits, strict=True)}
                self.assertEqual(self._transcribe(*chain), ["Spoken for groq."] * _CLIPS)
                self.assertEqual([round(seconds, -1) for seconds in self.waits], [480])
                notes = [call.args[-1] for call in self.emit.call_args_list if "next try" in call.args[-1]]
                self.assertEqual(len(notes), 1)
                self.assertIn(f"clip 1/{_CLIPS}", notes[0])

    def test_long_limit_keeps_finished_clips_for_another_account(self):
        """Fail without waiting for tomorrow's allowance, then let a new account finish the recording."""

        good = {"segments": [{"start": 10, "end": 12, "text": "Spoken for groq."}]}
        self.replies = {self.groq: [good, _limit(36_000)]}
        with self.assertRaisesRegex(ai_http.RequestError, "429"):
            self._transcribe(self.groq)
        self.assertEqual(self.waits, [])
        self.assertFalse(self.target.exists())
        self.sent.clear()
        self.assertEqual(self._transcribe(self.workers), ["Spoken for groq."] + ["Spoken for cloudflare."] * 2)
        self.assertEqual(self.sent, [self.workers] * 2)

    def test_refused_key_stops_at_once(self):
        """Report a wrong key instead of hiding it behind the next account."""

        self.replies[self.groq] = [error.HTTPError("url", 401, "denied", {}, io.BytesIO(b"bad key"))]
        with self.assertRaisesRegex(ai_http.RequestError, "401"):
            self._transcribe(self.groq, self.workers)
        self.assertEqual(self.sent, [self.groq])


class RequestTests(unittest.TestCase):
    """Check the wire formats and the way clips become one subtitle file."""

    def test_cloud_clip_overlap_stitches_only_matching_audio(self):
        """Keep the repeated phrase once at a seam, while preserving honest repetition."""

        first = srt.SubtitleCue(477_380, 482_480, "does make a big difference and then we get that milder")
        second = srt.SubtitleCue(477_500, 483_080, "make a big difference and then we get that milder Atlantic")
        following = srt.SubtitleCue(483_080, 488_220, "flow coming in")
        expected = srt.SubtitleCue(477_380, 483_080, "does make a big difference and then we get that milder Atlantic")
        # The third clip starts at minute 8, so the first one stays empty here.
        self.assertEqual(whisper_cloud._join_clips([[], [first], [second, following]]), [expected, following])
        self.assertEqual(whisper_cloud._join_clips([[first, second]]), [first, second])
        separate = second._replace(start_ms=483_000, end_ms=488_000)
        self.assertEqual(whisper_cloud._join_clips([[], [first], [separate]]), [first, separate])
        different = second._replace(text="Different words with overlapping timing.")
        self.assertEqual(whisper_cloud._join_clips([[], [first], [different]]), [first, different])

    def test_misheard_edges_do_not_repeat_a_sentence(self):
        """Replay a live Groq run, where the first clip ended inside the word "starts"."""

        ticket = "Please keep your ticket ready."
        museum = "On Tuesday the museum opens at 10 o'clock, and the first tour"
        left = srt.SubtitleCue(6_060, 12_500, f"{ticket} {museum} start")
        right = srt.SubtitleCue(8_100, 13_540, f"{museum} starts half an hour later.")
        expected = srt.SubtitleCue(6_060, 13_540, f"{ticket} {museum} starts half an hour later.")
        with mock.patch.object(whisper_cloud, "_CHUNK_MS", 10_000):
            self.assertEqual(whisper_cloud._join_clips([[left], [right]]), [expected])
        # The second clip can mishear its start as well, and the shared words can be a small part of a long sentence.
        intro = "After lunch we walk through the old harbour, where people from the whole region"
        left = srt.SubtitleCue(228_000, 242_500, f"{intro} come to buy fresh bread every sing")
        right = srt.SubtitleCue(237_500, 251_000, "gion come to buy fresh bread every single week, and most of them stay for coffee.")
        joined, = whisper_cloud._join_clips([[left], [right]])
        ending = "come to buy fresh bread every single week, and most of them stay for coffee."
        self.assertEqual(joined, srt.SubtitleCue(228_000, 251_000, f"{intro} {ending}"))
        # The rest of a cut word can equal a later word, e.g. "an" from "and" before "an hour".
        left = srt.SubtitleCue(236_000, 242_500, "The museum opens an")
        right = srt.SubtitleCue(237_500, 246_000, "The museum opens and after an hour it closes.")
        joined, = whisper_cloud._join_clips([[left], [right]])
        self.assertEqual(joined.text, right.text)

    def test_clips_may_divide_the_shared_audio_differently(self):
        """Join one cue with several in either direction, and keep the cues around them."""

        before, after = srt.SubtitleCue(230_000, 236_000, "Good evening."), srt.SubtitleCue(246_000, 248_000, "Goodbye.")
        whole = srt.SubtitleCue(236_500, 242_500, "The train is late. Please wait here. The next one lea")
        parts = [srt.SubtitleCue(239_500, 240_900, "Please wait here."),
                 srt.SubtitleCue(241_000, 245_000, "The next one leaves at nine.")]
        expected = srt.SubtitleCue(236_500, 245_000, "The train is late. Please wait here. The next one leaves at nine.")
        self.assertEqual(whisper_cloud._join_clips([[before, whole], [*parts, after]]), [before, expected, after])
        parts = [srt.SubtitleCue(237_600, 238_900, "Please wait here."), srt.SubtitleCue(239_000, 240_400, "Thank you.")]
        whole = srt.SubtitleCue(237_500, 245_000, "Please wait here. Thank you. The next one leaves at nine.")
        expected = [parts[0], srt.SubtitleCue(239_000, 245_000, "Thank you. The next one leaves at nine.")]
        self.assertEqual(whisper_cloud._join_clips([[before, *parts], [whole, after]]), [before, *expected, after])

    def test_sentence_divided_differently_is_not_lost(self):
        """Replay a live Groq run in which both clips once left the ticket sentence to each other."""

        museum = "On Tuesday the museum opens at 10 o'clock"
        tour = "and the first tour starts half an hour later."
        replies = ([{"start": 0, "end": 5.06, "text": "Good morning."},
                    {"start": 6.08, "end": 10.5, "text": f"Please keep your ticket ready. {museum}."}],
                   [{"start": 0, "end": 2, "text": "Please keep your ticket ready."},
                    {"start": 2, "end": 8, "text": f"{museum}, {tour}"}])
        with mock.patch.object(whisper_cloud, "_CHUNK_MS", 8_000):
            clips = [whisper_cloud._Window.at(idx, 27_090).cues(reply) for idx, reply in enumerate(replies)]
            joined = whisper_cloud._join_clips(clips)
        self.assertEqual(joined, [srt.SubtitleCue(0, 5_060, "Good morning."), srt.SubtitleCue(
            6_080, 13_500, f"Please keep your ticket ready. {museum}, {tour}")])

    def test_sentence_heard_by_one_clip_is_kept(self):
        """Use the other clip when Whisper skips a sentence on either side of the cut, or hears different words."""

        opening = srt.SubtitleCue(230_000, 238_600, "We walk along the harbour to the station.")
        closing = srt.SubtitleCue(241_400, 246_000, "The next train leaves at nine.")
        heard_right = [srt.SubtitleCue(237_500, 238_600, "to the station."), closing]
        heard_left = [opening, srt.SubtitleCue(241_400, 242_500, "The next train")]
        for middle in (srt.SubtitleCue(238_900, 239_900, "Mind the step."), srt.SubtitleCue(240_100, 241_100, "Mind the step.")):
            for left, right in ((sorted([*heard_left, middle]), heard_right), (heard_left, sorted([*heard_right, middle]))):
                with self.subTest(start=middle.start_ms, first_clip=middle in left):
                    text = " ".join(cue.text for cue in whisper_cloud._join_clips([left, right]))
                    self.assertEqual(text, f"{opening.text} {middle.text} {closing.text}")
        # Neither version lies on its own side of the cut and no word matches, so one of them has to stand.
        left, right = srt.SubtitleCue(239_500, 241_500, "Watch out!"), srt.SubtitleCue(238_500, 241_300, "Look there.")
        self.assertEqual(whisper_cloud._join_clips([[left], [right]]), [left])

    def test_rest_of_a_cut_word_is_dropped(self):
        """Replay the end of a real video, where the last clip began inside "zover" and heard a new word."""

        whole, rest = srt.SubtitleCue(236_230, 237_770, "En tot zover!"), srt.SubtitleCue(237_500, 239_500, "Fee!")
        self.assertEqual(whisper_cloud._join_clips([[whole], [rest]]), [whole])
        sentence = rest._replace(text="Tot de volgende keer.")
        self.assertEqual(whisper_cloud._join_clips([[whole], [sentence]]), [whole, sentence])

    def test_spoken_echo_is_kept(self):
        """Two speakers can really say the same words, so the shared audio must be long enough to contain them."""

        left = srt.SubtitleCue(237_000, 240_100, "It takes time, you know.")
        for start, kept in ((240_000, 2), (239_300, 1)):
            with self.subTest(start=start):
                right = srt.SubtitleCue(start, 243_000, "You know, I agree.")
                self.assertEqual(len(whisper_cloud._join_clips([[left], [right]])), kept)

    def test_cloud_pipeline_resumes_without_local_whisper(self):
        """A failed second upload preserves the first clip and never needs CUDA."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "example.mkv"
            video.touch()
            args = _parse(video)
            profile = _profile(profiles.Provider.GROQ)
            args._ai_settings = profiles.Settings((profile,), speech_ids=(profile.id,))

            def extract(_video, path, *_args):
                """Write one stable audio source revision for both attempts."""
                if not path.exists():
                    path.write_bytes(b"synthetic extracted audio")

            def clip(command):
                """Materialize a fake ffmpeg clip for the multipart body."""
                command[-1].write_bytes(b"synthetic upload")

            intro = " ".join((
                "It is Tuesday, the eighth of December. I'm meteorologist Brian Shields here in Europe.",
                "We are watching a change as winter begins, with some above average temperatures.",
                "We are tracking the influence from El Nino, as well as snow and rain on the move.",
                "We have a lot to cover about the temperatures as we work our way toward Christmas.",
                "We are going to cover all of that in the video. Now let's take a look at the setup.",
            ))
            first = {"segments": [{"start": 2, "end": 30.96, "text": intro}]}
            second = {"segments": [{"start": 5, "end": 7, "text": "Twee."}]}
            with mock.patch.object(pipeline.media, "extract_audio", side_effect=extract), \
                    mock.patch.object(pipeline.media, "probe_duration_ms", return_value=300_000), \
                    mock.patch.object(pipeline.proc, "run", side_effect=clip), \
                    mock.patch.object(pipeline.PipelineRunner, "_ensure_whisper_ready") as local, \
                    mock.patch.object(pipeline.proc, "check_cuda") as cuda, \
                    mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"), \
                    mock.patch.object(ai_http.Request, "send", autospec=True,
                                      side_effect=[first, RuntimeError("quota"), second]) as send:
                with self.assertRaisesRegex(RuntimeError, "quota"):
                    pipeline.run_pipeline(args, {}, root, root / "ignored.log")
                self.assertEqual(len(list((root / "subtitles").glob("*.cloud-asr.json"))), 1)
                self.assertEqual(pipeline.run_pipeline(args, {}, root, root / "ignored.log"), 0)
                local.assert_not_called()
                cuda.assert_not_called()
            self.assertEqual(send.call_count, 3)
            self.assertIn(b"synthetic upload", send.call_args.args[0].body)
            self.assertFalse(list((root / "subtitles").glob("*.cloud-asr.json")))
            cues = srt.parse_srt(video.with_suffix(".srt").read_text(encoding="utf-8"))
            self.assertEqual(cues[0].start_ms, 2_000)
            self.assertEqual(cues[-1].start_ms, 242_500)
            opening = cues[:-1]
            self.assertGreater(len(opening), 1)
            self.assertEqual(" ".join(cue.text for cue in opening), intro)
            self.assertEqual(opening[-1].end_ms, 35_960)  # Includes the configured gap extension.
            for left, right in zip(opening, opening[1:]):
                self.assertEqual(left.end_ms, right.start_ms)
            for cue in opening:
                self.assertLessEqual(srt.wrap_subtitle_text(cue.text, args.compact_line_width).count("\n"), 1)
                self.assertLessEqual(min(cue.end_ms, 30_960) - cue.start_ms, 9_000)

    def test_cloudflare_whisper_uses_timed_native_response(self):
        """Workers AI receives base64 audio and returns seconds under result."""

        profile = _profile(profiles.Provider.CLOUDFLARE)
        document = {"success": True, "result": {"segments": [{"start": .4, "end": 1.2, "text": " Hallo. "}]}}
        with mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"):
            request = whisper_cloud._cloudflare_request(profile, "nl", b"sample audio")
        self.assertIn(f"/accounts/{profile.account_id}/ai/run/", request.url)
        payload = json.loads(request.body)
        self.assertEqual(base64.b64decode(payload["audio"]), b"sample audio")
        self.assertEqual(payload["language"], "nl")
        entries = whisper_cloud._segments(document, profile.provider)
        window = whisper_cloud._Window(2_000, 3_000)
        self.assertEqual(window.cues(entries), [srt.SubtitleCue(2_400, 3_200, "Hallo.")])
        late = [{"start": 2.5, "end": 12, "text": "Dag."}, {"start": 3.2, "end": 4, "text": "Later."}]
        self.assertEqual(window.cues(late), [srt.SubtitleCue(4_500, 5_000, "Dag.")])  # The clip ends after 3 s.
