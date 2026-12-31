"""Replay a refused YouTube download and channel checks offline, e.g. against a temporary catalog."""

import argparse
import json
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from lexifluent import library_feed
from lexifluent import library_problems
from lexifluent import library_service
from lexifluent import library_types as types
from lexifluent import task_cancel
from lexifluent import youtube
from lexifluent import youtube_schedule


_CHALLENGE = "ERROR: [youtube] aaaaaaaaaaa: Log in om te bevestigen dat je geen bot bent"


class ScheduleTests(unittest.TestCase):
    """Keep the CLI and desktop in sync, e.g. while downloading in another profile."""

    def setUp(self) -> None:
        """Create two clients for one output tree, e.g. a restarted library and an older worker."""

        self._root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self._first = youtube_schedule.Schedule(self._root)
        self._second = youtube_schedule.Schedule(self._root / "language-pairs" / "de-it")
        self._clock = self.enterContext(mock.patch.object(youtube_schedule, "time", wraps=time))
        self._clock.time.return_value = 10_000
        self._clock.sleep.side_effect = self._advance

    def _advance(self, seconds: float) -> None:
        """Skip real delays, e.g. jump to the next channel start."""

        self._clock.time.return_value += seconds

    def test_pacing_allows_downloads_between_channels_and_stop_while_waiting(self) -> None:
        """Reserve individual starts, e.g. let the CLI use second 2 while a channel waits until second 10."""

        self._first.wait(channel=True)
        self._first.wait()
        self._second.wait()
        self.assertEqual(self._clock.time(), 10_002)
        self._second.wait(channel=True)
        self.assertEqual(self._clock.time(), 10_010)
        control = task_cancel.TaskControl()
        self._clock.sleep.side_effect = lambda _: control.cancel()
        with task_cancel.activate(control), self.assertRaises(task_cancel.CancelledError):
            self._first.wait(channel=True)

    def test_backoff_survives_restart_and_does_not_multiply_in_flight(self) -> None:
        """Only one increase per window, e.g. simultaneous 429 and bot responses."""

        for seconds in (300, 600, 1200, 2400, 3600, 3600):
            for message in (_CHALLENGE, "HTTP Error 429: Too Many Requests"):
                with self.assertRaises(youtube_schedule.Cooldown):
                    self._first.check_error(message)
            self._second.downloaded()  # A previous download can finish during the pause.
            with self.assertRaises(youtube_schedule.Cooldown):
                youtube_schedule.Schedule(self._root).wait()
            self.assertEqual(self._second.retry_at(), self._clock.time() + seconds)
            self._advance(seconds)
        self._second.downloaded()
        with self.assertRaises(youtube_schedule.Cooldown):
            self._second.check_error("HTTP Error 429")
        self.assertEqual(self._first.retry_at(), self._clock.time() + 300)

    def test_localized_challenges_use_the_same_explanation(self) -> None:
        """Distinguish a network-wide refusal from an individual age check, e.g. in Dutch."""

        expected = library_problems.explain("Sign in to confirm you're not a bot")
        for message in (
            _CHALLENGE, "Confirma que no eres un robot", "Conferma di non essere un robot",
            "Confirmez que vous n'êtes pas un robot", "Bestätige, dass du kein Bot bist",
        ):
            with self.subTest(message=message):
                self.assertEqual(library_problems.explain(message), expected)
        for message in ("Sign in to confirm your age", "HTTP Error 403", "Private video"):
            self._first.check_error(message)
        self.assertFalse(self._first.retry_at())

    def test_rate_limit_waits_without_changing_players(self) -> None:
        """A rate limit takes priority, e.g. even if a later error mentions missing formats."""

        guest = youtube.PlayerRequest("aaaaaaaaaaa", None, self._first)
        self.assertIs(guest.start(), youtube.DownloadMode.EMBEDDED)
        with self.assertRaises(youtube_schedule.Cooldown):
            guest.retry("HTTP Error 429: Too many requests\nRequested format is not available")
        with self.assertRaises(youtube_schedule.Cooldown):
            self._second.wait()
        self._advance(300)
        resumed = youtube.PlayerRequest("aaaaaaaaaaa", None, self._second)
        self.assertIs(resumed.start(), youtube.DownloadMode.EMBEDDED)

    def test_queued_download_uses_regular_player_once_after_pause(self) -> None:
        """Match a refused CLI download across restarts, e.g. even after an unrelated lookup succeeds."""

        args = argparse.Namespace(
            language="nl", download_progress_delta=1.0, video_format="b[height=1080]",
            merge_output_format="mkv", force=False, cookies_from_browser=None,
        )
        videos = self._root / "videos"
        final = videos / "aaaaaaaaaaa.mp4"

        def download() -> Path:
            """Use the same arguments on each launch, e.g. when resuming an interrupted job."""

            return youtube.download_video(
                youtube.watch_url(final.stem), videos, self._root / "metadata", {"python": Path(sys.executable)}, args,
            )

        with mock.patch.object(youtube, "_attempt", side_effect=[_CHALLENGE, final]) as attempt:
            for _ in range(2):
                with self.assertRaises(youtube_schedule.Cooldown):
                    download()
            attempt.assert_called_once()
            self._advance(300)
            for other in (
                youtube.PlayerRequest("bbbbbbbbbbb", None, self._second),
                youtube.PlayerRequest(final.stem, None, self._second, metadata=True),
            ):
                self.assertIs(other.start(), youtube.DownloadMode.EMBEDDED)
            self._second.downloaded()
            self.assertEqual(download(), final)
        initial, retry = (call.args[2] for call in attempt.call_args_list)
        self.assertIn("youtube:player_client=web_embedded;lang=nl", initial)
        self.assertIn("youtube:lang=nl", retry)
        self.assertEqual(retry[retry.index("-f") + 1], args.video_format)
        for cmd in (initial, retry):
            self.assertIn("--ignore-config", cmd)
            self.assertNotIn("--cookies-from-browser", cmd)
            self.assertNotIn("--cookies", cmd)
        disabled = "Playback on other websites has been disabled by the video owner"
        with mock.patch.object(youtube, "_attempt", side_effect=[disabled, final]) as fallback:
            self.assertEqual(download(), final)
        self.assertEqual(fallback.call_count, 2)
        self.assertEqual(fallback.call_args_list[0].args[2], initial)
        self.assertEqual(fallback.call_args_list[1].args[2], retry)

    def test_metadata_keeps_channel_and_explicit_cookie_defaults(self) -> None:
        """Limit guest player choice to single videos, e.g. a German link in a second profile."""

        feed = library_feed.YtDlpFeed(Path(sys.executable), language="de", schedule=self._second)
        url = youtube.watch_url("aaaaaaaaaaa")
        data = mock.Mock(returncode=0, stdout='{"id":"aaaaaaaaaaa"}')
        disabled = mock.Mock(returncode=1, stderr="Wiedergabe auf anderen Websites deaktiviert")
        with mock.patch.object(library_feed.subprocess, "run", side_effect=[disabled, data, data, data]) as run:
            feed.video_info(url)
            feed.with_cookies("firefox").video_info(url)
            feed._json(["--flat-playlist", "--dump-single-json", "https://www.youtube.com/@news/videos"])
        embedded, regular, explicit, channel = (call.args[0] for call in run.call_args_list)
        self.assertIn("youtube:player_client=web_embedded;lang=de", embedded)
        for cmd in (regular, explicit, channel):
            self.assertIn("youtube:lang=de", cmd)
        for cmd in (embedded, regular, channel):
            self.assertIn("--ignore-config", cmd)
        self.assertEqual(explicit[explicit.index("--cookies-from-browser") + 1], "firefox")

    def test_embedded_refusal_still_stops_the_batch(self) -> None:
        """A new bot challenge overrides fallback text, e.g. an earlier embedding warning."""

        with self.assertRaises(youtube_schedule.Cooldown):
            self._first.check_error(_CHALLENGE)
        self._advance(300)
        feed = library_feed.YtDlpFeed(Path(sys.executable), schedule=self._second)
        failure = mock.Mock(returncode=1, stderr=f"{_CHALLENGE}\nEmbedding disabled")
        with (
            mock.patch.object(library_feed.subprocess, "run", return_value=failure) as run,
            self.assertRaises(youtube_schedule.Cooldown),
        ):
            feed.video_info(youtube.watch_url("aaaaaaaaaaa"))
        run.assert_called_once()
        self.assertEqual(self._second.retry_at(), self._clock.time() + 600)
        self._advance(600)
        resumed = library_feed.YtDlpFeed(Path(sys.executable), schedule=youtube_schedule.Schedule(self._root))
        with mock.patch.object(library_feed.subprocess, "run", return_value=failure) as retry:
            with self.assertRaises(youtube_schedule.Cooldown):
                resumed.video_info("https://youtu.be/aaaaaaaaaaa")
        retry.assert_called_once()
        self.assertNotIn("--extractor-args", retry.call_args.args[0])
        self.assertEqual(self._first.retry_at(), self._clock.time() + 1200)
        self._advance(1200)
        next_request = youtube.PlayerRequest("aaaaaaaaaaa", None, self._first, metadata=True)
        self.assertIs(next_request.start(), youtube.DownloadMode.EMBEDDED)

    def test_in_flight_refusals_each_keep_one_durable_retry(self) -> None:
        """Two embedded lookups can fail together, e.g. before either worker sees the shared pause."""

        rejected = ("aaaaaaaaaaa", "bbbbbbbbbbb")
        requests = [youtube.PlayerRequest(video_id, None, self._first) for video_id in rejected]
        for request in requests:
            self.assertIs(request.start(), youtube.DownloadMode.EMBEDDED)
        for request in requests:
            with self.assertRaises(youtube_schedule.Cooldown):
                request.retry(_CHALLENGE)
        self.assertEqual(self._second.retry_at(), self._clock.time() + 300)
        self._advance(300)
        for video_id in reversed(rejected):
            restarted = youtube_schedule.Schedule(self._root)
            self.assertIs(youtube.PlayerRequest(video_id, "firefox", restarted).start(), youtube.DownloadMode.DEFAULT)
            self.assertIs(youtube.PlayerRequest(video_id, None, restarted).start(), youtube.DownloadMode.DEFAULT)
            self.assertIs(youtube.PlayerRequest(video_id, None, restarted).start(), youtube.DownloadMode.EMBEDDED)

    def test_real_child_observes_desktop_pause(self) -> None:
        """Observe the shared deadline from another Python process, e.g. the hidden download CLI."""

        self._clock.time.return_value = time.time()
        with self.assertRaises(youtube_schedule.Cooldown):
            self._first.check_error(_CHALLENGE)
        script = (
            "import sys, pathlib; from lexifluent import youtube_schedule; "
            "print(youtube_schedule.Schedule(pathlib.Path(sys.argv[1])).retry_at())"
        )
        output = subprocess.check_output([sys.executable, "-c", script, str(self._root)], text=True)
        self.assertEqual(int(output), self._first.retry_at())

    def test_scheduled_refresh_of_29_unchanged_channels(self) -> None:
        """Compare two paced passes through a realistic library, e.g. after a four-hour interval."""

        service = library_service.LibraryService(self._root, {"python": Path(sys.executable)})
        for idx in range(29):  # Subscription index.
            service.track_channel(f"@news{idx:02d}", False)
        starts = []

        def tab(cmd: list[str], **_kwargs: object) -> mock.Mock:
            """Record a yt-dlp invocation, e.g. a Videos listing followed by an empty Streams tab."""

            starts.append(self._clock.time())
            handle, section = cmd[-1].split("/")[-2:]
            video_id = handle[1:].zfill(11)
            entries = [{"id": video_id}] if section == "videos" else []
            data = {"title": handle, "channel_id": video_id, "entries": entries}
            return mock.Mock(returncode=0, stdout=json.dumps(data))

        def atom(request, **_kwargs: object) -> mock.MagicMock:
            """Record one matching feed response, e.g. after restarting the library."""

            starts.append(self._clock.time())
            video_id = request.full_url.split("=")[-1]
            body = (
                '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">'
                f"<entry><yt:videoId>{video_id}</yt:videoId><published>2026-12-30</published></entry></feed>"
            )
            response = mock.MagicMock()
            response.__enter__.return_value.read.return_value = body.encode()
            return response

        with (
            mock.patch.object(library_feed.subprocess, "run", side_effect=tab) as tabs,
            mock.patch.object(library_feed, "urlopen", side_effect=atom) as feeds,
        ):
            service.check_all(scheduled=True)
            self.assertEqual((tabs.call_count, feeds.call_count), (58, 29))
            self.assertTrue(all(b - a >= 2 for a, b in zip(starts, starts[1:])))
            starts.clear()
            self._advance(4 * 3600)
            service = library_service.LibraryService(self._root, {"python": Path(sys.executable)})
            service.check_all(scheduled=True)
            self.assertEqual((tabs.call_count, feeds.call_count), (58, 58))
            self.assertEqual(len(service.db.videos()), 29)
            self.assertEqual(starts[-1] - starts[0], 280)


class ChannelTrafficTests(unittest.TestCase):
    """Test the actual channel strategy and queue, e.g. a refresh that discovers a new live stream."""

    def setUp(self) -> None:
        """Use real SQLite state and substitute only the network, e.g. a flat Videos response."""

        self._root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self._paths = {"python": Path(sys.executable)}
        self._service = library_service.LibraryService(self._root, self._paths)
        self._db = self._service.db
        self._channel = self._service.track_channel("@test", True)
        self._feed = self._service._feed
        schedule = self._service.youtube_schedule
        self.enterContext(mock.patch.object(schedule, "CHANNEL_GAP", 0))
        self.enterContext(mock.patch.object(schedule, "REQUEST_GAP", 0))
        self._atom = {"aaaaaaaaaaa": library_feed._AtomVideoMeta(100, "first")}
        self._entries = [{"id": "aaaaaaaaaaa", "title": "first"}]

    def _tab(self, url: str, *_args: object) -> dict:
        """List only long-form uploads, e.g. a Short in Atom never reaches this tab."""

        entries = self._entries if url.endswith("/videos") else []
        return {"channel_id": "UC-test", "title": "Test", "entries": entries}

    def test_unchanged_feed_skips_tabs_and_new_upload_uses_both_once(self) -> None:
        """A feed is a change signal, e.g. no history pruning or auto-download for a Short."""

        self._entries.append({"id": "ooooooooooo", "title": "old"})
        self._atom["sssssssssss"] = library_feed._AtomVideoMeta(90, "Short")
        with (
            mock.patch.object(self._feed, "_atom_metadata", return_value=self._atom) as atom,
            mock.patch.object(self._feed, "_channel_tab", side_effect=self._tab) as tabs,
        ):
            self._service.initialize_channel(self._channel.channel_id)
            self.assertEqual(self._service.check_all(scheduled=True), 0)
            self.assertEqual(tabs.call_count, 2)
            self.assertIsNone(self._db.video("sssssssssss"))
            self.assertIsNotNone(self._db.video("ooooooooooo"))
            self._atom["bbbbbbbbbbb"] = library_feed._AtomVideoMeta(200, "new")
            self._entries.insert(0, {"id": "bbbbbbbbbbb", "title": "new"})
            self.assertEqual(self._service.check_all(scheduled=True), 1)
            self.assertEqual(tabs.call_count, 4)
            self.assertEqual(atom.call_count, 3)
            self.assertEqual(self._db.video("bbbbbbbbbbb").meta.origin.published_at, 200)
            self.assertEqual(self._service.check_all(), 0)
            self.assertEqual(tabs.call_count, 6)

    def test_reconcile_after_a_day_policy_change_or_empty_feed(self) -> None:
        """A shortcut cannot perpetuate itself, e.g. when a channel deletes an upload."""

        with (
            mock.patch.object(self._feed, "_atom_metadata", return_value=self._atom),
            mock.patch.object(self._feed, "_channel_tab", side_effect=self._tab) as tabs,
        ):
            self._service.initialize_channel(self._channel.channel_id)
            self._db.set_setting("channel_recent_limit", "25")
            self._service.check_all(scheduled=True)
            self.assertEqual(tabs.call_count, 4)
            with mock.patch("time.time", return_value=time.time() + 86401):
                self._service.check_all(scheduled=True)
                self.assertEqual(tabs.call_count, 6)
                self._atom.clear()
                self._service.check_all(scheduled=True)
                self.assertEqual(tabs.call_count, 8)

    def test_pending_broadcast_rechecked_with_same_feed(self) -> None:
        """A replay may be ready even when the feed IDs have not changed."""

        with (
            mock.patch.object(self._feed, "_atom_metadata", return_value=self._atom),
            mock.patch.object(self._feed, "_channel_tab", side_effect=self._tab),
        ):
            self._service.initialize_channel(self._channel.channel_id)
            self._atom["bbbbbbbbbbb"] = library_feed._AtomVideoMeta(200, "live")
            entry = {"id": "bbbbbbbbbbb", "title": "live", "live_status": "is_live"}
            self._entries.append(entry)
            self.assertEqual(self._service.check_all(scheduled=True), 0)
            entry["live_status"] = "was_live"
            self.assertEqual(self._service.check_all(scheduled=True), 1)

    def test_atom_429_stops_whole_batch_without_fallback(self) -> None:
        """A refused Atom request must not cascade, e.g. into 29 channel scans."""

        with (
            mock.patch.object(self._feed, "_atom_metadata", return_value=self._atom),
            mock.patch.object(self._feed, "_channel_tab", side_effect=self._tab),
        ):
            self._service.initialize_channel(self._channel.channel_id)
        self._db.set_channel_pinned(self._channel.channel_id, True)
        self._service.track_channel("@zulu", False)
        refused = urllib.error.HTTPError("https://example.com", 429, "Too Many Requests", {}, None)
        self.addCleanup(refused.close)
        with (
            mock.patch.object(library_feed, "urlopen", side_effect=refused) as atom,
            mock.patch.object(self._feed, "_json") as tabs,
            self.assertRaises(youtube_schedule.Cooldown),
        ):
            self._service.check_all(scheduled=True)
        atom.assert_called_once()
        tabs.assert_not_called()
        self.assertEqual(self._db.setting("last_check_at", "0"), "0")
        self.assertGreater(self._service.youtube_schedule.retry_at(), time.time())

    def test_refused_streams_tab_stops_instead_of_saving_a_partial_snapshot(self) -> None:
        """Keep a challenge on an optional tab from being treated as an ordinary missing listing."""

        responses = [
            mock.Mock(returncode=0, stdout='{"channel_id":"UC-test","title":"Test","entries":[]}'),
            mock.Mock(returncode=1, stderr=_CHALLENGE, stdout=""),
        ]
        with (
            mock.patch.object(library_feed.subprocess, "run", side_effect=responses) as run,
            self.assertRaises(youtube_schedule.Cooldown),
        ):
            self._service.check_all(scheduled=True)
        self.assertEqual(run.call_count, 2)
        self.assertIsNone(self._db.channel(self._channel.channel_id).checked_at)

    def test_challenge_takes_priority_over_format_fallback(self) -> None:
        """Prefer the original challenge to a final format error, e.g. when both share one process."""

        lines = [_CHALLENGE, "ERROR: Requested format is not available"]
        self.assertEqual(youtube._yt_dlp_error(lines, 1), _CHALLENGE)

    def test_download_refusal_defers_remote_work_only(self) -> None:
        """Replay the Dutch error, e.g. skip the next metadata probe and keep a local chapter job ready."""

        args = argparse.Namespace(
            language="nl", download_progress_delta=1.0, video_format="bv*+ba/b",
            merge_output_format="mkv", force=False, cookies_from_browser=None,
        )
        videos = [library_feed.video_meta({"id": video_id}) for video_id in ("aaaaaaaaaaa", "bbbbbbbbbbb")]
        snapshot = types.ChannelSnapshot(self._channel.url, "UC-test", "Test", videos, True)
        self._db.store_snapshot(self._channel.channel_id, snapshot)
        self._db.jobs.queue(["aaaaaaaaaaa"], types.PipelineKind.DOWNLOAD)
        self._db.jobs.queue(["bbbbbbbbbbb"], types.PipelineKind.CHAPTERS)
        with mock.patch.object(youtube.proc, "run", return_value=mock.Mock(returncode=1, stdout=_CHALLENGE)) as run:
            for video_id in ("aaaaaaaaaaa", "bbbbbbbbbbb"):
                with self.assertRaises(youtube_schedule.Cooldown):
                    youtube.download_video(
                        youtube.watch_url(video_id), self._root / "videos", self._root / "metadata", self._paths, args,
                    )
            run.assert_called_once()
        with mock.patch.object(self._feed, "video_info") as lookup:
            result = self._service.backfill_metadata()
            self.assertFalse(result.attempted)
            self.assertGreater(result.retry_after_seconds, 0)
            lookup.assert_not_called()
        remote, local = self._service.pipeline_queue()
        self.assertEqual(remote.retry_at, self._service.youtube_schedule.retry_at())
        self.assertIsNone(local.retry_at)
        self.assertIsNone(self._db.jobs.get(remote.video_id).retry_at)
