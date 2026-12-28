"""Verify filtered cleanup scope and durable history against isolated libraries.

Example: `python -m unittest tests.test_library_removal` never deletes user downloads.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from tests import test_library as fixtures
from lexifluent import library_db
from lexifluent import library_gui
from lexifluent import library_lanes as lanes
from lexifluent import library_model
from lexifluent import library_removal_actions
from lexifluent import library_service
from lexifluent import library_theme
from lexifluent import library_types as types
from lexifluent import library_views as views
from lexifluent import library_widgets
from lexifluent import library_workers
from lexifluent import library_yields
from lexifluent import output_lock
from lexifluent import pipeline_progress as progress
from lexifluent import playback_progress
from lexifluent import task_cancel


class RemovalFixture:
    """Share isolated library setup; e.g. service tests and Qt scope tests use the same records."""

    def setUp(self) -> None:
        """Seed four tiny downloads with known watch states; e.g. exactly 95% remains partial."""

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.downloader = fixtures.FakeDownloader(self.root)
        self.service = library_service.LibraryService(
            self.root, {"python": Path("python")},
            feed=fixtures.FakeFeed([]), downloader=self.downloader,
        )
        self.ids = ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc", "ddddddddddd")
        titles = ("Wanted watched", "Other watched", "Wanted partial", "Wanted second channel")
        for video_id, title in zip(self.ids, titles, strict=True):
            self.service.db.upsert_video(fixtures.make_meta(video_id, title))
            self.downloader.download(self.service.db.video(video_id), lambda _: None)
        self.service.scan_local()
        for video_id, position in zip(self.ids, (96, 100, 95, 97), strict=True):
            self.service.db.record_playback(playback_progress.make(video_id, position, 100))


class FilteredRemovalTests(RemovalFixture, unittest.TestCase):
    """Exercise actual file ownership and SQLite history; e.g. watched cleanup and restart."""

    def test_watched_filter_removes_all_yields_and_retains_history_after_restart(self) -> None:
        """Honor existing watched classification and exact ownership; e.g. keep the 95% video."""

        before = self.service.db.video(self.ids[0])
        for folder, suffix in (
            ("audio", ".opus"), ("metadata", ".info.json"), ("subtitles", ".en.srt"),
            ("chapters", ".chapters.json"), ("logs", "-today.log"),
        ):
            directory = self.root / folder
            directory.mkdir(exist_ok=True)
            (directory / f"{self.ids[0]}{suffix}").write_bytes(b"yield")
        unrelated = self.root / "subtitles" / f"{self.ids[0]}2.srt"
        unrelated.write_bytes(b"keep")
        model = library_model.VideoTableModel()
        model.set_records(self.service.db.videos(), {video_id: None for video_id in self.ids})
        proxy = library_model.VideoFilterModel()
        proxy.setSourceModel(model)
        proxy.set_view(views.VideoView.WATCHED)
        matched = [proxy.index(row, 0).data(QtCore.Qt.ItemDataRole.UserRole).meta.identity.video_id
                   for row in range(proxy.rowCount())]
        self.assertEqual(set(matched), {self.ids[0], self.ids[1], self.ids[3]})
        plan = self.service.yield_selection(matched, lambda _: None)
        self.assertEqual(plan.file_count, 8)
        self.assertEqual(plan.size_bytes, 40)
        self.assertTrue(before.local.path.exists(), "preview must be read-only")

        result = self.service.remove_yield_selection(plan, lambda _: None)

        self.assertEqual(result, library_yields.RemovalResult(3, 8))
        self.assertTrue(unrelated.exists())
        reopened = library_db.LibraryDb(self.service.db.path)
        reopened.initialize()
        removed = reopened.video(self.ids[0])
        self.assertTrue(removed.removed)
        self.assertEqual(removed.playback, before.playback)
        self.assertEqual(removed.history.downloaded_at, before.history.downloaded_at)
        self.assertTrue(reopened.video(self.ids[2]).downloaded)
        self.assertIsNone(reopened.video(self.ids[2]).playback.completed_at)
        empty = self.service.yield_selection(matched, lambda _: None)
        self.assertEqual(empty.items, ())

    def test_one_pass_inventory_for_many_ids(self) -> None:
        """Keep directory scans independent of match count; e.g. 500 watched videos."""

        folders = ("videos", "audio", "metadata", "subtitles", "chapters", "logs")
        for folder in folders:
            (self.root / folder).mkdir(exist_ok=True)
        original = Path.iterdir
        scans: list[Path] = []

        def scan(path: Path):
            """Observe filesystem traversal; e.g. videos is scanned once for the whole batch."""

            scans.append(path)
            return original(path)

        with mock.patch.object(Path, "iterdir", scan):
            manifests = library_yields.VideoYields.inspect_many(self.root, self.ids)
        self.assertEqual(len(manifests), 4)
        self.assertEqual(scans, [self.root / folder for folder in folders])

    def test_pending_and_playing_videos_are_skipped_at_preview_and_execution(self) -> None:
        """Recheck protected work after confirmation; e.g. mpv opened during the preview."""

        fixtures.claim_download(self.service.db, self.ids[0])
        player = mock.Mock()
        self.service._playback.activate(self.ids[1], player)
        plan = self.service.yield_selection(self.ids, lambda _: None, excluded=frozenset({self.ids[2]}))
        self.assertEqual([item.yields.video_id for item in plan.items], [self.ids[3]])
        self.assertEqual(len(plan.skipped), 3)
        self.service._playback.activate(self.ids[3], mock.Mock())
        result = self.service.remove_yield_selection(plan, lambda _: None)
        self.assertEqual(result, library_yields.RemovalResult(0, 0, 4))
        self.assertTrue(all(self.service.db.video(video_id).downloaded for video_id in self.ids))

    def test_new_queue_and_job_after_preview_are_protected(self) -> None:
        """Preserve newly pending work; e.g. another repair was queued after inspection."""

        plan = self.service.yield_selection(self.ids, lambda _: None)
        fixtures.claim_download(self.service.db, self.ids[1])
        result = self.service.remove_yield_selection(
            plan, lambda _: None, excluded=frozenset({self.ids[0]}),
        )
        self.assertEqual(result, library_yields.RemovalResult(2, 2, 2))
        self.assertTrue(self.service.db.video(self.ids[0]).downloaded)
        self.assertIsNotNone(self.service.db.jobs.get(self.ids[1]))

    def test_stale_manifest_aborts_whole_batch_before_removal(self) -> None:
        """Never remove newly created unapproved yields; e.g. another tool wrote a log."""

        plan = self.service.yield_selection(self.ids, lambda _: None)
        directory = self.root / "logs"
        directory.mkdir()
        extra = directory / f"{self.ids[-1]}-new.log"
        extra.write_bytes(b"new")
        with self.assertRaisesRegex(RuntimeError, "confirmed manifest"):
            self.service.remove_yield_selection(plan, lambda _: None)
        self.assertTrue(extra.exists())
        self.assertTrue(all(self.service.db.video(video_id).local.path.exists() for video_id in self.ids))

    def test_foreign_or_misattributed_manifest_cannot_delete_any_files(self) -> None:
        """Validate every manifest before the first unlink; e.g. a different video's file."""

        plan = self.service.yield_selection(self.ids[:2], lambda _: None)
        foreign = self.root / "protected.txt"
        foreign.write_bytes(b"keep")
        for path in (foreign, self.service.db.video(self.ids[2]).local.path):
            forged = library_yields.VideoYields(self.root, self.ids[1], (path,))
            bad_plan = plan._replace(items=(plan.items[0], library_yields.YieldItem("Forged", forged)))
            with self.assertRaisesRegex(RuntimeError, "refusing yield"):
                self.service.remove_yield_selection(bad_plan, lambda _: None)
            self.assertTrue(path.exists())
            self.assertTrue(self.service.db.video(self.ids[0]).local.path.exists())

    def test_cancel_keeps_completed_removal_and_leaves_remaining_downloads(self) -> None:
        """Reconcile completed videos when cancellation interrupts the batch; e.g. stop after one."""

        plan = self.service.yield_selection(self.ids, lambda _: None)

        def cancel(message: str) -> None:
            """Stop before the second video's files; e.g. a worker cancellation checkpoint."""

            if message == f"Removing video · {self.ids[1]}":
                raise task_cancel.CancelledError()

        with self.assertRaises(task_cancel.CancelledError):
            self.service.remove_yield_selection(plan, cancel)
        self.assertTrue(self.service.db.video(self.ids[0]).removed)
        self.assertTrue(all(self.service.db.video(video_id).downloaded for video_id in self.ids[1:]))

    def test_redirected_managed_folder_preserves_protected_files(self) -> None:
        """Reject directory links even when files match; e.g. audio is a Windows junction."""

        protected = self.root / "protected"
        protected.mkdir()
        file = protected / f"{self.ids[0]}.opus"
        file.write_bytes(b"keep")
        redirected = self.root / "audio"
        if os.name == "nt":
            try:
                subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(redirected), str(protected)],
                    creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True, check=True,
                )
            except subprocess.CalledProcessError as exc:
                if b"Access is denied" in exc.stderr:
                    self.skipTest("environment forbids junction creation")
                raise
        else:
            redirected.symlink_to(protected, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, "redirected managed folder"):
            self.service.yield_selection(self.ids, lambda _: None)
        self.assertTrue(file.exists())

    def test_file_error_keeps_incomplete_video_out_of_removed_state(self) -> None:
        """Reconcile partial file deletion without claiming success; e.g. a locked video file."""

        audio_dir = self.root / "audio"
        audio_dir.mkdir()
        audio = audio_dir / f"{self.ids[0]}.opus"
        audio.write_bytes(b"audio")
        plan = self.service.yield_selection(self.ids, lambda _: None)
        video = self.service.db.video(self.ids[0]).local.path
        unlink = Path.unlink

        def locked(path: Path, *args, **kwargs):
            """Keep just the first video locked; e.g. another player owns its file."""

            if path == video:
                raise PermissionError("locked")
            return unlink(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", locked):
            with self.assertRaises(PermissionError):
                self.service.remove_yield_selection(plan, lambda _: None)
        self.assertFalse(audio.exists())
        self.assertTrue(video.exists())
        self.assertFalse(self.service.db.video(self.ids[0]).removed)
        self.assertTrue(all(self.service.db.video(video_id).downloaded for video_id in self.ids[1:]))

    def test_pipeline_owner_blocks_cleanup_before_any_unlink(self) -> None:
        """Respect the shared writer lock; e.g. a CLI pipeline is downloading a video."""

        plan = self.service.yield_selection(self.ids, lambda _: None)
        with output_lock.OutputLock(self.root, "pipeline"):
            with self.assertRaises(RuntimeError):
                self.service.remove_yield_selection(plan, lambda _: None)
        self.assertTrue(all(self.service.db.video(video_id).local.path.exists() for video_id in self.ids))

    def test_own_pipeline_protects_only_the_video_it_processes(self) -> None:
        """Allow cleanup beside our own child process; e.g. while Whisper transcribes the first video."""

        active, single, *batch = self.ids
        fixtures.claim_download(self.service.db, active)
        with output_lock.OutputLock(self.root, "pipeline"):
            with self.assertRaises(output_lock.OutputBusyError):
                self.service.remove_yields(self.service.video_yields(active))
            self.assertEqual(self.service.remove_yields(self.service.video_yields(single)), 1)
            plan = self.service.yield_selection((active, *batch), lambda _: None)
            result = self.service.remove_yield_selection(plan, lambda _: None)
        self.assertEqual(result, library_yields.RemovalResult(2, 2, 1))
        self.assertTrue(self.service.db.video(active).local.path.exists())
        self.assertTrue(all(self.service.db.video(video_id).removed for video_id in (single, *batch)))
        self.assertEqual(self.service.db.jobs.get(active).state, types.PipelineJobState.RUNNING)

    def test_leftovers_of_an_unfinished_download_are_removable(self) -> None:
        """Count any generated file, but not the sidecar that discovery writes; e.g. a cancelled download."""

        video_id = "eeeeeeeeeee"
        self.service.db.upsert_video(fixtures.make_meta(video_id, "Cancelled"))
        record = self.service.db.video(video_id)
        sidecar = self.root / "metadata" / f"{video_id}.info.json"
        sidecar.write_bytes(b"{}")
        (self.root / "videos" / f"{video_id}2.f616.mp4.part").write_bytes(b"other video")
        self.assertFalse(self.service.removable(record))
        part = self.root / "videos" / f"{video_id}.f616.mp4.part"
        part.write_bytes(b"partial")
        self.service.scan_local()
        record = self.service.db.video(video_id)
        self.assertFalse(record.downloaded)
        self.assertTrue(self.service.removable(record))

        self.assertEqual(self.service.remove_yields(self.service.video_yields(video_id)), 2)

        record = self.service.db.video(video_id)
        self.assertTrue(record.removed)
        self.assertFalse(self.service.removable(record))
        self.assertFalse(part.exists() or sidecar.exists())

    def test_old_title_based_names_are_removed_with_their_video(self) -> None:
        """Delete every file of an old download, but no look-alike; e.g. a title that quotes another ID."""

        video_id, other = self.ids[:2]
        self.service.db.video(video_id).local.path.unlink()
        own = [
            self.root / folder / f"Mr. X: deel 1 [{video_id}]{suffix}".replace(":", "：")
            for folder, suffix in (
                ("videos", ".mkv"), ("videos", ".en.srt"), ("videos", ".uncompact.srt"),
                ("audio", ".opus"), ("subtitles", ".srt"),
            )
        ]
        foreign = [
            self.root / "videos" / name for name in (
                f"Reactie op [{video_id}].deel 2 [{other}].mkv", f"{video_id}. Titel [{other}].en.srt",
                f"Titel [{video_id}2].mkv", f"Titel [{video_id}] kopie.mkv", f"Titel {video_id}.mkv",
            )
        ]
        for path in (*own, *foreign):
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"yield")
        self.service.scan_local()
        self.assertEqual(self.service.db.video(video_id).local.path, own[0])
        self.assertTrue(self.service.removable(self.service.db.video(video_id)))
        self.assertEqual(set(self.service.video_yields(other).paths) & set(foreign), set(foreign[:2]))
        manifest = self.service.video_yields(video_id)
        self.assertEqual(set(manifest.paths), set(own))
        with self.assertRaisesRegex(RuntimeError, "refusing yield"):
            manifest._replace(paths=(foreign[0],)).validate()

        self.assertEqual(self.service.remove_yields(manifest), len(own))

        self.assertTrue(self.service.db.video(video_id).removed)
        self.assertFalse(any(path.exists() for path in own))
        self.assertTrue(all(path.exists() for path in foreign))

    def test_concurrent_scan_cannot_restore_a_removed_video(self) -> None:
        """Finish a scan that already listed the file before unlinking it; e.g. during a channel check."""

        listed, resume = threading.Event(), threading.Event()
        reconcile = self.service.db.reconcile_media

        def slow(entries) -> None:
            """Hold the scan between its directory listing and its catalog update."""

            if not listed.is_set():
                listed.set()
                resume.wait(5)
            reconcile(entries)

        manifest = self.service.video_yields(self.ids[0])
        with mock.patch.object(self.service.db, "reconcile_media", side_effect=slow):
            scan = threading.Thread(target=self.service.scan_local)
            removal = threading.Thread(target=self.service.remove_yields, args=(manifest,))
            scan.start()
            self.assertTrue(listed.wait(5))
            removal.start()
            removal.join(0.2)
            self.assertTrue(manifest.paths[0].exists(), "removal must wait for the scan")
            resume.set()
            scan.join(5)
            removal.join(5)
        self.assertTrue(self.service.db.video(self.ids[0]).removed)


class BusyRemovalUiTests(RemovalFixture, unittest.TestCase):
    """Drive the real window while its shared lane is occupied; e.g. remove during a transcription."""

    @classmethod
    def setUpClass(cls) -> None:
        """Own one offscreen Qt application; e.g. no user's library window is opened."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Hold both worker pools and process the first video; e.g. each test decides when tasks run."""

        super().setUp()
        self.enterContext(mock.patch.object(self.service.vocabulary, "start"))
        self.window = library_gui.LibraryWindow(self.service)
        self.window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.addCleanup(self._close)
        for timer in (self.window._media_timer, self.window._timer, self.window._metadata_timer):
            timer.stop()
        self.lane: list[library_workers.BackgroundTask] = []
        self.beside: list[library_workers.BackgroundTask] = []
        self.enterContext(mock.patch.object(self.window._pool, "start", side_effect=self.lane.append))
        pool = mock.Mock(start=self.beside.append)
        self.enterContext(mock.patch.object(library_workers.Pool, "pool", return_value=pool))
        self.active = self.ids[0]
        self.window._queue_video_task(self.active, types.PipelineKind.DOWNLOAD)
        self.assertTrue(self.window._is_video_active(self.active))

    def _close(self) -> None:
        """Dispose of the window before its folder; e.g. release directory watchers on Windows."""

        self.window._prepare_to_quit()
        self.window.close()
        self.window.deleteLater()
        self._app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def _remove(self, video_id: str, *, meanwhile=lambda: None) -> None:
        """Confirm the selected video's removal; e.g. `meanwhile` acts while the dialog is open."""

        def accept(_box) -> QtWidgets.QMessageBox.StandardButton:
            """Answer Yes after the simulated wait."""

            meanwhile()
            return QtWidgets.QMessageBox.StandardButton.Yes

        self.window._restore_video_selection(video_id)
        with mock.patch.object(QtWidgets.QMessageBox, "exec", accept):
            self.window._remove_action.trigger()

    def test_only_the_processed_video_and_empty_rows_disable_removal(self) -> None:
        """Judge each row by itself; e.g. a cancelled download is removable, a remote video is not."""

        for video_id, title in (("eeeeeeeeeee", "Cancelled"), ("fffffffffff", "Remote")):
            self.service.db.upsert_video(fixtures.make_meta(video_id, title))
        (self.root / "videos" / "eeeeeeeeeee.f616.mp4.part").write_bytes(b"partial")
        self.window.refresh()
        self.assertTrue(self.window._busy)
        self.assertTrue(self.window._remove_filtered_action.isEnabled())
        expected = {self.active: False, self.ids[1]: True, "eeeeeeeeeee": True, "fffffffffff": False}
        for video_id, enabled in expected.items():
            with self.subTest(video_id=video_id):
                self.window._restore_video_selection(video_id)
                self.assertEqual(self.window._ui.header.remove.isEnabled(), enabled)

    def test_removal_beside_a_pipeline_holds_back_the_next_video(self) -> None:
        """Keep the queue still until files are gone; e.g. the active video finishes during the removal."""

        removed, waiting = self.ids[1:3]
        self.window._queue_video_task(waiting, types.PipelineKind.DOWNLOAD)
        self._remove(removed)
        self.assertEqual((len(self.lane), len(self.beside)), (1, 1))
        self.assertFalse(self.window._remove_action.isEnabled())
        self.assertFalse(self.window._remove_filtered_action.isEnabled())

        self.service.db.jobs.finish(self.active)
        self.lane[0].signals.finished.emit(None)
        self.assertEqual(self.window._runs, {})
        self.beside[0].run()

        self.assertTrue(self.service.db.video(removed).removed)
        self.assertTrue(self.window._is_video_active(waiting))
        self.assertTrue(self.window._remove_filtered_action.isEnabled())

    def test_removing_a_queued_video_drops_its_request(self) -> None:
        """Forget the job, label and playback wish together; e.g. the user no longer wants the video."""

        video_id = self.ids[1]
        self.window._queue_video_task(video_id, types.PipelineKind.DOWNLOAD)
        self.window._play_after_pipeline.add(video_id)
        self._remove(video_id)
        self.beside[0].run()

        model = self.window._ui.catalog.model
        self.assertIsNone(self.service.db.jobs.get(video_id))
        self.assertEqual(model.progress_at(model.row_for(video_id)).stage, progress.Stage.REMOVED)
        self.assertEqual(self.window._play_after_pipeline, set())
        self.assertTrue(self.window._is_video_active(self.active))

    def test_outcome_arrives_from_a_worker_thread_nobody_else_keeps(self) -> None:
        """Deliver completion although the window holds the only task reference; e.g. in the running app."""

        video_id = self.ids[1]
        self.window._queue_video_task(video_id, types.PipelineKind.DOWNLOAD)
        pool = QtCore.QThreadPool()
        with mock.patch.object(library_workers.Pool, "pool", return_value=pool):
            self._remove(video_id)
        self.assertTrue(pool.waitForDone(5000))
        self._app.processEvents()

        model = self.window._ui.catalog.model
        self.assertTrue(model.record(model.row_for(video_id)).removed)
        self.assertEqual(model.progress_at(model.row_for(video_id)).stage, progress.Stage.REMOVED)
        self.assertEqual(self.window._video_queue, {})
        self.assertIsNone(self.window._cleanup_task)

    def test_video_that_starts_during_confirmation_is_kept(self) -> None:
        """Recheck after the dialog closes; e.g. the queue reached the video in the meantime."""

        video_id = self.ids[1]
        run = lanes.Run("Starting download…", library_workers.BackgroundTask(mock.Mock()), video_id)
        self._remove(video_id, meanwhile=lambda: self.window._runs.update({lanes.Lane.DOWNLOAD: run}))
        self.assertEqual(self.beside, [])
        self.assertTrue(self.service.db.video(video_id).local.path.exists())
        self.assertIn("Already queued or processing", self.window.statusBar().currentMessage())

    def test_failed_removal_leaves_the_pipeline_running(self) -> None:
        """Report a locked file without ending other work; e.g. the video is still open in mpv."""

        video_id = self.ids[1]
        self._remove(video_id)
        with mock.patch.object(library_yields.VideoYields, "remove", side_effect=PermissionError("locked")):
            self.beside[0].run()
        self.assertIsNotNone(self.window.findChild(QtWidgets.QMessageBox))
        self.assertTrue(self.window._is_video_active(self.active))
        self.assertTrue(self.window._remove_action.isEnabled())

    def test_free_lane_keeps_removal_cancellable(self) -> None:
        """Prefer the shared lane when nothing else runs; e.g. Cancel stops a large cleanup."""

        self.service.db.jobs.finish(self.active)
        self.lane.pop().signals.finished.emit(None)
        self._remove(self.ids[1])
        self.assertEqual((len(self.lane), self.beside), (1, []))
        self.assertIs(self.window._current_run.task, self.lane[0])
        self.assertFalse(self.window._remove_action.isEnabled())
        self.lane[0].run()
        self.assertTrue(self.service.db.video(self.ids[1]).removed)
        self.assertIsNone(self.window._cleanup_task)


class FilteredRemovalUiTests(RemovalFixture, unittest.TestCase):
    """Use real Qt proxy filters while stubbing dispatch; e.g. Watched plus channel and search."""

    @classmethod
    def setUpClass(cls) -> None:
        """Own one offscreen Qt application; e.g. no user's library window is opened."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_filter_snapshot_combines_scope_and_search_without_row_selection(self) -> None:
        """Capture the actual proxy intersection; e.g. only Wanted watched in channel one."""

        model = library_model.VideoTableModel()
        records = [self.service.db.video(video_id)._replace(subscription_id=1 if idx < 3 else 2)
                   for idx, video_id in enumerate(self.ids)]
        model.set_records(records, {video_id: None for video_id in self.ids})
        proxy = library_model.VideoFilterModel()
        proxy.setSourceModel(model)
        proxy.set_view(views.VideoView.WATCHED)
        proxy.set_channels(frozenset({1}))
        proxy.set_search("Wanted")
        window = SimpleNamespace(
            _cleanup_task=None, _ui=SimpleNamespace(catalog=SimpleNamespace(proxy=proxy)),
            _service=self.service, _video_queue={}, _run_cleanup=mock.Mock(),
            _remove_inspected=mock.Mock(),
        )
        library_removal_actions.RemovalActionsMixin._remove_filtered(window)
        inspect = window._run_cleanup.call_args.args[1]
        proxy.set_search("")
        proxy.set_view(views.VideoView.ALL)
        selection = inspect(lambda _: None)
        self.assertEqual([item.yields.video_id for item in selection.items], [self.ids[0]])
        self.assertTrue(self.service.db.video(self.ids[0]).local.path.exists())

    def test_confirmation_defaults_to_cancel_and_shows_exact_scope(self) -> None:
        """Make destructive scope reviewable; e.g. two matches list all paths and titles."""

        window = QtWidgets.QMainWindow()
        plan = self.service.yield_selection(self.ids[:2], lambda _: None)
        with mock.patch.object(QtWidgets.QMessageBox, "exec", return_value=QtWidgets.QMessageBox.StandardButton.Cancel):
            accepted = library_removal_actions.RemovalActionsMixin._confirm_yields(window, plan, filtered=True)
        self.assertFalse(accepted)
        box = window.findChild(QtWidgets.QMessageBox)
        self.assertEqual(box.defaultButton(), box.button(QtWidgets.QMessageBox.StandardButton.Cancel))
        self.assertIn("2 matching video(s)", box.text())
        self.assertIn("captured", box.informativeText())
        self.assertIn(plan.items[0].title, box.detailedText())
        self.assertIn(str(plan.items[1].yields.paths[0]), box.detailedText())

    def test_filter_menu_shares_action_availability(self) -> None:
        """Keep menu state in one QAction; e.g. a busy worker disables both entry points."""

        bar = library_widgets.SmartFilterBar()
        action = QtGui.QAction("Remove filtered downloads…", bar)
        bar.set_removal_action(action)
        button = bar.findChild(QtWidgets.QToolButton, "filterActions")
        self.assertIs(button.menu().actions()[0], action)
        action.setEnabled(False)
        self.assertFalse(button.menu().actions()[0].isEnabled())

    def test_narrow_filter_bar_keeps_one_row_and_overflow_selection(self) -> None:
        """Retain filter semantics when the row overflows; e.g. choose Watched in a narrow window."""

        bar = library_widgets.SmartFilterBar()
        bar.setStyleSheet(library_theme.STYLE)
        counts = {spec.view: 27 for spec in views.VIDEO_VIEWS}
        counts[views.VideoView.ALL] = 775
        counts[views.VideoView.ISSUES] = 0
        bar.set_counts(counts, 775, False)
        changes: list[int] = []
        bar.view_changed.connect(changes.append)
        bar.resize(500, bar.sizeHint().height())
        bar.show()
        self.addCleanup(bar.close)
        self._app.processEvents()
        toolbar = bar.findChild(QtWidgets.QToolBar, "filterViews")
        extension = toolbar.findChild(QtWidgets.QToolButton, "qt_toolbar_ext_button")
        self.assertTrue(extension.isVisible())
        actions = {action.data(): action for action in extension.menu().actions()}
        watched = actions[int(views.VideoView.WATCHED)]
        self.assertFalse(actions[int(views.VideoView.ISSUES)].isEnabled())

        watched.trigger()
        bar.set_counts(counts, 27, False)
        self._app.processEvents()

        self.assertEqual(changes, [int(views.VideoView.WATCHED)])
        self.assertTrue(watched.isChecked())
        self.assertEqual(sum(action.isChecked() for action in toolbar.actions()), 1)
        tops = {toolbar.widgetForAction(action).y() for action in toolbar.actions()
                if toolbar.widgetForAction(action).isVisible()}
        self.assertEqual(len(tops), 1)
        self.assertTrue(bar.rect().contains(bar.findChild(QtWidgets.QToolButton, "filterActions").geometry()))
        bar.set_view(views.VideoView.ALL)
        self.assertFalse(watched.isChecked())
        self.assertEqual(changes, [int(views.VideoView.WATCHED)])
