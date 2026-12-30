"""Download the next video during a transcription, without ever transcribing two at once.

Example: `python -m unittest tests.test_library_lanes` uses real workers and a stand-in for the CLI child.
"""

from __future__ import annotations

import collections
import contextlib
import os
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

from tests import test_library as fixtures  # noqa: E402
from lexifluent import cli  # noqa: E402
from lexifluent import library_gui  # noqa: E402
from lexifluent import library_lanes as lanes  # noqa: E402
from lexifluent import library_pipeline  # noqa: E402
from lexifluent import library_service  # noqa: E402
from lexifluent import library_types as types  # noqa: E402
from lexifluent import library_views as views  # noqa: E402
from lexifluent import output_lock  # noqa: E402
from lexifluent import pipeline  # noqa: E402
from lexifluent import pipeline_progress as progress  # noqa: E402
from lexifluent import task_cancel  # noqa: E402
from lexifluent import youtube_schedule  # noqa: E402

A, B, C, D = (letter * 11 for letter in "abcd")


class HeldDownloader(fixtures.FakeDownloader):
    """Keep every step running until the test lets it go, and remember which steps overlapped."""

    def __init__(self, out_dir: Path) -> None:
        """Start with every gate closed, e.g. until `let("download", A)`."""

        super().__init__(out_dir)
        self.running: set[tuple[str, str]] = set()
        self.seen: list[frozenset[tuple[str, str]]] = []
        self.offline: set[str] = set()
        self._gates: dict[tuple[str, str], threading.Event] = collections.defaultdict(threading.Event)
        self._lock = threading.Lock()
        self._open = False

    def let(self, step: str, video_id: str) -> None:
        """Let one step finish, e.g. the first download."""

        self._gates[step, video_id].set()

    def let_all(self) -> None:
        """Finish everything from now on, e.g. at the end of a test."""

        self._open = True

    @contextlib.contextmanager
    def _held(self, step: str, stage: progress.Stage, record: types.VideoRecord, report) -> Iterator[None]:
        """Report some progress and wait, but still obey Pause and Cancel."""

        video_id = record.meta.identity.video_id
        with self._lock:
            self.running.add((step, video_id))
            self.seen.append(frozenset(self.running))
        try:
            report(progress.encode(progress.make(video_id, stage, 0.5)))
            while not self._open and not self._gates[step, video_id].wait(0.01):
                task_cancel.current().checkpoint()
            if video_id in self.offline:
                raise RuntimeError("offline")
            yield
        finally:
            with self._lock:
                self.running.remove((step, video_id))

    def download(self, record: types.VideoRecord, report) -> None:
        """Hold the download step, e.g. while another video is processed."""

        with self._held("download", progress.Stage.DOWNLOADING, record, report):
            super().download(record, report)

    def process(self, record: types.VideoRecord, report) -> None:
        """Hold the processing step, e.g. like a long transcription."""

        with self._held("process", progress.Stage.TRANSCRIBING, record, report):
            super().process(record, report)


class LaneTests(unittest.TestCase):
    """Drive the real window, catalog and thread pool, e.g. with three queued videos."""

    @classmethod
    def setUpClass(cls) -> None:
        """Own one offscreen Qt application, e.g. no user's library window is opened."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Open an idle window on a new catalog with four remote videos."""

        self._downloader, self._window = self._open()
        self._service = self._window._service

    def _open(self, **window_args) -> tuple[HeldDownloader, library_gui.LibraryWindow]:
        """Create one isolated library, e.g. a second one for another language pair."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        downloader = HeldDownloader(root)
        service = library_service.LibraryService(
            root, {"python": Path(sys.executable)}, feed=fixtures.FakeFeed([]), downloader=downloader,
        )
        for video_id in (A, B, C, D):
            service.db.upsert_video(fixtures.make_meta(video_id, f"Video {video_id[0].upper()}"))
        self.enterContext(mock.patch.object(service.vocabulary, "start"))
        window = library_gui.LibraryWindow(service, **window_args)
        window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        for timer in (window._media_timer, window._timer, window._metadata_timer):
            timer.stop()
        self.addCleanup(self._close, window)
        return downloader, window

    def _close(self, window: library_gui.LibraryWindow) -> None:
        """Stop the workers before their folder goes, e.g. after a failed assertion."""

        window._prepare_to_quit()
        window._pool.waitForDone(5_000)
        window.close()
        window.deleteLater()
        self._app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def _wait_for(self, ready: Callable[[], bool]) -> None:
        """Deliver worker signals until the state is reached, e.g. the next step has started."""

        deadline = time.monotonic() + 10
        while not ready():
            self.assertLess(time.monotonic(), deadline, f"still running: {self._downloader.running}")
            self._app.processEvents()
            time.sleep(0.002)
        self._app.processEvents()

    def _queue(self, *video_ids: str) -> None:
        """Request videos in order, e.g. like three clicks on Download."""

        for video_id in video_ids:
            self.assertTrue(self._window._queue_video_task(video_id, types.PipelineKind.DOWNLOAD))

    def _wait_running(self, *steps: tuple[str, str]) -> None:
        """Wait for exactly these steps, and for the window to know about their progress."""

        self._wait_for(lambda: self._downloader.running == set(steps) and len(self._window._runs) == len(steps)
                       and all(run.progress for run in self._window._runs.values()))

    def _process_a_beside_b(self, *later: str) -> None:
        """Reach the state this feature is about: A is transcribed while B downloads."""

        self._queue(A, B, *later)
        self._wait_running(("download", A))
        self._downloader.let("download", A)
        self._wait_running(("process", A), ("download", B))

    def _shown(self, video_id: str) -> progress.Update:
        """Read the pipeline cell of one row."""

        model = self._window._ui.catalog.model
        return model.progress_at(model.row_for(video_id))

    def test_next_videos_download_during_a_transcription_but_never_overlap_it(self) -> None:
        """Keep each kind of work one at a time and in queue order, e.g. for three videos."""

        self._process_a_beside_b(C)
        self.assertIn("Video A", self._window.statusBar().currentMessage())
        self.assertEqual(self._shown(B).stage, progress.Stage.DOWNLOADING)
        self._downloader.let("download", B)
        self._wait_running(("process", A), ("download", C))

        self.assertEqual(self._shown(B).label, "Downloaded · waiting")
        self.assertAlmostEqual(progress.overall_fraction(self._shown(B)), 0.35)
        self.assertEqual(self._window._ui.queue_status.text(), "Pipeline queue: 2 active · 1 waiting")
        # Neither video has subtitles yet, but both are on their way to get them.
        self.assertTrue(self._service.db.video(B).downloaded)
        self.assertEqual(self._window._ui.catalog.proxy.facet_counts()[views.VideoView.ISSUES], 0)

        self._downloader.let_all()
        self._wait_for(lambda: not self._window._busy)
        self.assertEqual(self._downloader.calls, [A, B, C])
        self.assertEqual(self._downloader.processed, [A, B, C])
        self.assertEqual(self._service.db.jobs.all(), [])
        for running in self._downloader.seen:
            self.assertEqual(len({step for step, _ in running}), len(running), running)

    def test_repair_of_a_downloaded_video_does_not_wait_for_a_download(self) -> None:
        """Use the free processing lane, e.g. for missing subtitles during a long download."""

        fixtures.FakeDownloader(self._service.out_dir).download(self._service.db.video(D), lambda _: None)
        self._service.scan_local()
        self._queue(A, D)
        self._wait_running(("download", A), ("process", D))

    def test_pause_and_cancel_follow_the_selected_row(self) -> None:
        """Reach the download beside a transcription, and leave the other video alone."""

        self._process_a_beside_b(C)
        header = self._window._ui.header
        self._window._restore_video_selection(B)
        self.assertEqual(header.cancel.toolTip(), "Video B")
        header.cancel.click()
        self._wait_running(("process", A), ("download", C))
        self.assertIsNone(self._service.db.jobs.get(B))
        self.assertEqual(self._window._play_after_pipeline, set())

        self._window._restore_video_selection(D)
        self.assertEqual(header.pause.toolTip(), "Video A")
        states = lambda: tuple(self._service.db.jobs.get(video_id).state for video_id in (A, C))
        running, paused = types.PipelineJobState.RUNNING, types.PipelineJobState.PAUSED
        header.pause.click()
        self.assertEqual(states(), (paused, running))
        self.assertEqual(self._shown(A).stage, progress.Stage.PAUSED)
        header.pause.click()
        self.assertEqual(states(), (running, running))

    def test_failed_download_leaves_the_transcription_and_later_videos_alone(self) -> None:
        """Move on to C and retry B later, e.g. after one broken download."""

        self._downloader.offline.add(B)
        self._process_a_beside_b(C)
        self._downloader.let("download", B)
        self._wait_running(("process", A), ("download", C))
        job = self._service.db.jobs.get(B)
        self.assertEqual((job.state, job.fetched), (types.PipelineJobState.INTERRUPTED, False))
        self.assertTrue(self._window._pipeline_timer.isActive())
        self.assertIn("Video A", self._window.statusBar().currentMessage())

    def test_youtube_pause_keeps_transcription_and_defers_the_whole_download_lane(self) -> None:
        """Show one deadline for B and C after B is refused while A is being transcribed."""

        self._process_a_beside_b(C)
        self._window._restore_video_selection(B)
        self._downloader.offline.add(B)
        with self.assertRaises(youtube_schedule.Cooldown):
            self._service.youtube_schedule.check_error("Log in om te bevestigen dat je geen bot bent")
        self._downloader.let("download", B)
        self._wait_running(("process", A))
        self.assertEqual(self._shown(B).label, self._shown(C).label)
        self.assertIn("Retry at", self._shown(B).label)
        self.assertGreater(self._window._pipeline_timer.interval(), 240_000)
        ui = self._window._ui
        self.assertFalse(ui.header.download.isEnabled())
        self.assertFalse(ui.catalog.detail.problem.fix.isEnabled())
        self.assertIn(self._shown(B).label.removeprefix("Retry at "), ui.catalog.detail.problem.advice.text())
        self._window._scheduled_check()
        self.assertIsNone(self._window._check_task)
        self.assertGreater(self._window._timer.interval(), 240_000)
        with mock.patch.object(self._service.youtube_schedule, "retry_at", return_value=0):
            self._window._continue_video_queue()
            self._wait_running(("process", A), ("download", C))

    def test_cancel_at_the_very_end_of_a_download_stops_its_processing(self) -> None:
        """Honor Cancel even when the finished download has just queued its next step."""

        jobs = self._service.db.jobs
        hand_over = jobs.mark_fetched

        def cancelled_meanwhile(video_id: str) -> None:
            """Request the stop after the job is queued again, before the worker returns."""

            hand_over(video_id)
            self._window._run_of(video_id).task.cancel()

        self._queue(A)
        self._wait_running(("download", A))
        with mock.patch.object(type(jobs), "mark_fetched", side_effect=cancelled_meanwhile):
            self._downloader.let("download", A)
            self._wait_for(lambda: not self._window._busy)
        self.assertIsNone(jobs.get(A))
        self.assertEqual(self._downloader.processed, [])

    def test_quit_and_restart_resume_both_steps(self) -> None:
        """Keep A's download and B's place, e.g. when the app is closed halfway."""

        self._process_a_beside_b()
        self._window._prepare_to_quit()
        self.assertTrue(self._window._pool.waitForDone(5_000))
        jobs = {job.video_id: (job.state, job.fetched) for job in self._service.db.jobs.all()}
        stopped = types.PipelineJobState.INTERRUPTED
        self.assertEqual(jobs, {A: (stopped, True), B: (stopped, False)})

    def test_language_pairs_share_both_lanes(self) -> None:
        """Let another pair download during a transcription, but not transcribe beside it."""

        self._process_a_beside_b()
        downloader, window = self._open(lane_locks=self._window._lane_locks)
        window._queue_video_task(C, types.PipelineKind.DOWNLOAD)
        self._app.processEvents()
        self.assertEqual(downloader.running, set())
        self._downloader.let("download", B)
        self._wait_for(lambda: downloader.running == {("download", C)})
        downloader.let("download", C)
        self._wait_for(lambda: not window._busy)
        self.assertTrue(self._window._lane_locks[lanes.Lane.PROCESS].locked())
        self.assertEqual(downloader.running, set())
        self._downloader.let_all()
        self._wait_for(lambda: downloader.running == {("process", C)})
        self.assertEqual(self._downloader.processed, [A, B])


class JobStepTests(unittest.TestCase):
    """Check which step a stored job needs next, e.g. after a restart."""

    def setUp(self) -> None:
        """Create a catalog with one remote and one downloaded video."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self._root = Path(temp.name)
        downloader = fixtures.FakeDownloader(self._root)
        self._service = library_service.LibraryService(
            self._root, {"python": Path(sys.executable)}, feed=fixtures.FakeFeed([]), downloader=downloader,
        )
        for video_id in (A, B):
            self._service.db.upsert_video(fixtures.make_meta(video_id, video_id))
        downloader.download(self._service.db.video(B), lambda _: None)
        self._service.scan_local()
        self._jobs = self._service.db.jobs

    def test_new_jobs_know_whether_they_need_a_download(self) -> None:
        """Skip it for files that are here, unless a broadcast must be checked first."""

        repair, chapters = types.PipelineKind.DOWNLOAD, types.PipelineKind.CHAPTERS
        for video_id, kind, live_status, force, fetched in (
            (A, repair, None, False, False), (B, repair, None, False, True), (B, chapters, None, False, True),
            (B, repair, "post_live", False, False), (B, repair, None, True, False),
        ):
            with self.subTest(video_id=video_id, kind=kind, live_status=live_status, force=force):
                self._service.db.set_live_status(video_id, live_status)
                self._jobs.queue((video_id,), kind, force_live_check=force)
                self.assertEqual(self._jobs.get(video_id).fetched, fetched)
                self._jobs.finish(video_id)

    def test_fetched_job_keeps_its_place_and_survives_a_failure(self) -> None:
        """Never download again because of a later problem, e.g. a missing API key."""

        self._jobs.queue((A, B), types.PipelineKind.DOWNLOAD)
        self._service.run_pipeline_job(self._jobs.get(A))
        self.assertEqual([job.video_id for job in self._jobs.all()], [A, B])
        self.assertEqual(self._jobs.get(A).state, types.PipelineJobState.QUEUED)
        with mock.patch.object(self._service._downloader, "process", side_effect=RuntimeError("no key")):
            with self.assertRaisesRegex(RuntimeError, "no key"):
                self._service.run_pipeline_job(self._jobs.get(A))
        self.assertTrue(self._jobs.get(A).fetched)
        self._jobs.retry_now(A)
        self._service.run_pipeline_job(self._jobs.get(A))
        self.assertIsNone(self._jobs.get(A))
        self.assertEqual(self._service._downloader.calls.count(A), 1)

    def test_processing_never_moves_the_bar_before_the_finished_download(self) -> None:
        """Count the download while the second child starts up, e.g. during `Preparing`."""

        self._jobs.queue((B,), types.PipelineKind.DOWNLOAD)
        reports: list[str] = []
        with library_pipeline.PipelineJobTracker(self._service.db, self._jobs.get(B), reports.append) as report:
            for stage, fraction in ((progress.Stage.QUEUED, None), (progress.Stage.PREPARING, 0.0),
                                    (progress.Stage.DOWNLOADING, 0.0), (progress.Stage.EXTRACTING, 0.5)):
                report(progress.encode(progress.make(B, stage, fraction)))
        shown = [progress.parse(message) for message in reports]
        reached = [progress.overall_fraction(update) for update in shown]
        self.assertEqual(reached, sorted(reached))
        self.assertAlmostEqual(reached[0], 0.35)
        self.assertEqual(shown[1].label, "Preparing")


class DownloadOnlyTests(unittest.TestCase):
    """Run the CLI's download step with real locks and a stand-in for yt-dlp."""

    def setUp(self) -> None:
        """Prepare an isolated output root and record each yt-dlp call."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self._root = Path(temp.name)
        self._video = self._root / "videos" / f"{A}.mkv"
        self._download = self.enterContext(mock.patch(
            "lexifluent.pipeline.youtube.download_video", side_effect=self._fetch,
        ))
        self.enterContext(mock.patch("lexifluent.pipeline.proc.require_command"))
        self._mpv = self.enterContext(mock.patch("lexifluent.pipeline.mpv_process.require"))

    def _fetch(self, *_args: object) -> Path:
        """Write the video file, and check that no second download could start meanwhile."""

        with self.assertRaises(output_lock.OutputBusyError), output_lock.OutputLock(self._root, "download"):
            pass
        self._video.write_bytes(b"video")
        return self._video

    def _args(self, *options: str):
        """Parse real command-line options, e.g. `--download-only`."""

        with mock.patch.object(sys, "argv", ["lexifluent", *options, "--out-dir", str(self._root)]):
            return cli.parse_args()

    def _run(self) -> int:
        """Run only the download of one video through the shared runner."""

        args = self._args("--url", f"https://www.youtube.com/watch?v={A}", "--download-only")
        runner = pipeline.PipelineRunner(args, {}, self._root, self._root / "run.log")
        with mock.patch.object(runner, "_run_locked") as processing:
            result = runner.run()
        processing.assert_not_called()
        return result

    def test_download_runs_while_another_video_is_processed(self) -> None:
        """Need neither the pipeline lock nor mpv, e.g. during another video's transcription."""

        with output_lock.OutputLock(self._root, "pipeline"):
            self.assertEqual(self._run(), 0)
            self.assertEqual(self._run(), 0)
        self._download.assert_called_once()
        self._mpv.assert_not_called()

    def test_download_waits_for_its_turn_and_reuses_a_file_finished_meanwhile(self) -> None:
        """Do not fail or fetch twice, e.g. when a command-line run is downloading the same video."""

        results: list[int] = []
        worker = threading.Thread(target=lambda: results.append(self._run()))
        with output_lock.OutputLock(self._root, "download"):
            worker.start()
            worker.join(0.3)
            self.assertTrue(worker.is_alive())
            self._video.parent.mkdir(exist_ok=True)
            self._video.write_bytes(b"video")
        worker.join(5)
        self.assertEqual(results, [0])
        self._download.assert_not_called()

    def test_download_only_needs_a_url(self) -> None:
        """Explain the wrong combination, e.g. for a file that is already here."""

        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            self._args("--video-file", "talk.mkv", "--download-only")


if __name__ == "__main__":
    unittest.main()
