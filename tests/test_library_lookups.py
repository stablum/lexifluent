"""Verify that YouTube lookups and video work run beside each other.

Example: `python -m unittest tests.test_library_lookups` needs neither a network nor a video tool.
"""

from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from tests import test_library_channel_refresh as channel_refresh  # Also selects the offscreen Qt platform.
from lexifluent import library_artifacts
from lexifluent import library_channels
from lexifluent import library_types as types
from lexifluent import library_workers
from lexifluent import task_cancel


class LookupLaneTests(channel_refresh.ChannelWindowCase):
    """Hold a real channel check and a real pipeline job at the same time.

    Example: Alpha's new video downloads while Beta's feed does not answer.
    """

    def setUp(self) -> None:
        """Replace only the pipeline's child process, e.g. keep its job in the real catalog."""

        super().setUp()
        self._header = self._window._ui.header
        self._downloads: list[str] = []
        self._downloading = threading.Event()
        self._finish = threading.Event()

        def run(record: types.VideoRecord, cmd: list[str], *_args: object, **_kwargs: object) -> None:
            """Stay in a video lane until the test lets go, e.g. like a long download."""

            if "--download-only" in cmd:
                self._downloads.append(record.meta.identity.video_id)
            self._downloading.set()
            self._finish.wait(5)
            task_cancel.current().checkpoint()

        self.enterContext(mock.patch.object(self._service._downloader, "_run", side_effect=run))

    def tearDown(self) -> None:
        """Let the held download go first, e.g. after a failed assertion."""

        self._finish.set()
        super().tearDown()

    def _start_check(self) -> None:
        """Press Check now and stop halfway, e.g. with Alpha saved and Beta still waiting."""

        self._release.clear()
        entered = self._gate_beta()
        self._header.check.click()
        self._wait_for(lambda: entered.is_set() and "aaaaaaaaaaa" in self._visible_ids())

    def _start_download(self, video_id: str) -> None:
        """Select a row and press Download, e.g. for a video that the check has just found."""

        self._window._restore_video_selection(video_id)
        self._header.download.click()
        self._wait_for(self._downloading.is_set)

    def test_download_starts_while_channels_are_checked(self) -> None:
        """Start a requested video at once instead of after the last channel."""

        self._start_check()
        self._start_download("aaaaaaaaaaa")
        self.assertTrue(self._window._busy)
        self.assertIsNotNone(self._window._check_task)
        self.assertIn("Checking…", self._channel_item(self._beta.channel_id).text())
        self._finish.set()
        self._wait_for(lambda: not self._window._busy)
        self.assertIsNotNone(self._window._check_task)
        self._release.set()
        self._wait_for(lambda: self._window._check_task is None)
        self.assertEqual(self._downloads, ["aaaaaaaaaaa"])
        self.assertEqual(self._service.db.jobs.all(), [])
        self.assertIsNotNone(self._service.db.video("bbbbbbbbbbb"))

    def test_check_runs_while_a_video_is_processed(self) -> None:
        """Keep both kinds of checks on time during a long pipeline, without hiding its progress."""

        self._start_download(self._old[0].identity.video_id)
        self._app.processEvents()
        shown = self._window.statusBar().currentMessage()
        for start in (self._header.check.click, self._window._scheduled_check):
            with self.subTest(start=start.__name__):
                self._window._timer.stop()
                self._feed.channel.reset_mock()
                start()
                self._wait_for(lambda: self._window._check_task is None)
                self.assertEqual(self._feed.channel.call_count, 2)
                self.assertTrue(self._window._timer.isActive())
                self.assertEqual(self._window.statusBar().currentMessage(), shown)
        self.assertTrue(self._window._busy)
        self.assertLessEqual({"aaaaaaaaaaa", "bbbbbbbbbbb"}, self._visible_ids())

    def test_found_download_starts_before_the_check_ends(self) -> None:
        """Begin an automatic download when its channel is saved, e.g. with thirty channels still to go."""

        self._service.db.set_channel_auto_download(self._alpha.channel_id, True)
        self._start_check()
        self._wait_for(self._downloading.is_set)
        self.assertIsNotNone(self._window._check_task)
        self.assertEqual(self._downloads, ["aaaaaaaaaaa"])

    def test_video_is_added_beside_a_check_and_a_download(self) -> None:
        """Use the second lookup worker for a pasted link, e.g. while everything else is occupied."""

        self._start_check()
        self._start_download("aaaaaaaaaaa")
        self._feed.video_info.return_value = types.VideoInfo(channel_refresh._meta("ccccccccccc", 5), {})
        add = library_workers.BackgroundTask(lambda _report: self._service.add_video("ccccccccccc"))
        self._window._queue_addition("Adding video…", add)
        self._wait_for(lambda: list(self._window._lookup_tasks.values()) == [self._window._check_task])
        self.assertIn("ccccccccccc", self._visible_ids())
        self.assertTrue(self._window._busy)

    def test_stopping_a_check_and_cancelling_a_video_are_separate(self) -> None:
        """Give each button one meaning while both kinds of work run."""

        self._start_check()
        self._start_download("aaaaaaaaaaa")
        self._header.check.click()
        self.assertFalse(self._header.check.isEnabled())
        self._release.set()
        self._wait_for(lambda: self._window._check_task is None)
        self.assertEqual(self._header.check.text(), "↻  Check now")
        self.assertTrue(self._header.check.isEnabled())
        self.assertTrue(self._window._busy)
        self.assertFalse(self._window._current_run.task.cancel_requested)
        self.assertEqual(self._service.db.setting("last_check_at", "0"), "0")

        self._start_check()
        self._header.cancel.click()
        self._finish.set()
        self._wait_for(lambda: not self._window._busy)
        self.assertFalse(self._window._check_task.cancel_requested)
        self._release.set()
        self._wait_for(lambda: self._window._check_task is None)
        self.assertNotEqual(self._service.db.setting("last_check_at", "0"), "0")

    def test_unfinished_check_plans_the_next_one(self) -> None:
        """Wait a full interval after a check without a result, rather than never checking again."""

        db = self._service.db
        db.set_setting("last_check_at", int(time.time()) - 24 * 3600)
        interval = round(float(db.setting("check_hours", "12")) * 3600) * 1000

        for outcome in (task_cancel.CancelledError("stopped"), RuntimeError("Disk full")):
            with (
                self.subTest(outcome=type(outcome).__name__),
                mock.patch.object(self._service, "check_all", side_effect=outcome),
                mock.patch.object(self._window, "_report_failure"),
            ):
                self._window._timer.stop()
                self._window._scheduled_check()
                self._wait_for(lambda: self._window._check_task is None)
                self.assertTrue(self._window._timer.isActive())
                self.assertEqual(self._window._timer.interval(), interval)

    def test_channels_are_marked_independently(self) -> None:
        """Keep one row marked when another lookup ends, e.g. a new channel beside a full check."""

        channels = library_channels.ChannelList()
        for channel in (self._alpha, self._beta):
            channels.add_channel(channel)
        for channel_id, active, marked in (
            (self._alpha.channel_id, True, [True, False]),
            (self._beta.channel_id, True, [True, True]),
            (self._alpha.channel_id, False, [False, True]),
            (self._beta.channel_id, False, [False, False]),
        ):
            channels.set_checking(channel_id, active)
            rows = [channels.item(row) for row in range(channels.count())]
            self.assertEqual(["Checking…" in row.text() for row in rows], marked)
            self.assertEqual(channels._timer.isActive(), any(marked))

    def test_scan_skips_a_file_that_a_pipeline_just_renamed(self) -> None:
        """Index the other videos when one disappears after the folder was listed."""

        videos = self._service.video_dir
        videos.mkdir(exist_ok=True)
        gone, kept = (videos / f"{record.identity.video_id}.mkv" for record in self._old[:2])
        for path in (gone, kept):
            path.write_bytes(b"video")
        sidecars = library_artifacts.MetadataSidecars(self._service.out_dir)

        def rename(_video_id: str) -> None:
            """Act between the listing and the first look at a file, e.g. as a merge would."""

            gone.unlink(missing_ok=True)

        with mock.patch.object(sidecars, "get", side_effect=rename):
            self.assertEqual(self._service._scan_local(sidecars, mock.Mock()), 1)
        self.assertIsNotNone(self._service.db.video(kept.stem).local)
        self.assertIsNone(self._service.db.video(gone.stem).local)


if __name__ == "__main__":
    unittest.main()
