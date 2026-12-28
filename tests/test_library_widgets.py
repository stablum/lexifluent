"""Tests for the native chapter inspector's state and jump signal.

Example: `python -m unittest tests.test_library_widgets`.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import unittest
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore  # noqa: E402
from PySide6 import QtGui  # noqa: E402
from PySide6 import QtTest  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

from lexifluent import chapters  # noqa: E402
from lexifluent import library_chapter_actions  # noqa: E402
from lexifluent import library_channels  # noqa: E402
from lexifluent import library_db  # noqa: E402
from lexifluent import library_gui  # noqa: E402
from lexifluent import library_layout  # noqa: E402
from lexifluent import library_metadata_db  # noqa: E402
from lexifluent import library_model  # noqa: E402
from lexifluent import library_service  # noqa: E402
from lexifluent import library_types as types  # noqa: E402
from lexifluent import library_window_support  # noqa: E402
from lexifluent import library_settings  # noqa: E402
from lexifluent import library_widgets  # noqa: E402
from lexifluent import library_workers  # noqa: E402
from lexifluent import playback_progress  # noqa: E402


class DetailPanelTests(unittest.TestCase):
    """Verify chapter presentation without showing a native window.

    Example: `DetailPanelTests("test_bilingual_chapters_emit_seek_time")`.
    """

    @classmethod
    def setUpClass(cls) -> None:
        """Create the single QApplication required by widget construction.

        Example: handled once by `unittest`.
        """

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_click_youtube_id(self) -> None:
        """Check browser dispatch even with markup in metadata, e.g. a channel named <b>."""

        record = self._record(Path(__file__))._replace(local=None)
        origin = record.meta.origin._replace(channel='<a href="https://example.org">A & B</a>')
        panel = library_widgets.DetailPanel()
        panel.set_record(record._replace(meta=record.meta._replace(origin=origin)))
        facts = panel.findChild(QtWidgets.QLabel, "detailFacts")
        self.assertEqual(facts.text().count("<a "), 1)
        self.assertIn("A &amp; B", facts.text())
        self.assertTrue(facts.openExternalLinks())
        # Intercept Qt's link signal so the test never launches a browser.
        facts.setOpenExternalLinks(False)
        links = QtTest.QSignalSpy(facts.linkActivated)
        facts.resize(1600, 60)
        doc = QtGui.QTextDocument()
        doc.setHtml(facts.text())
        prefix, video_id = doc.toPlainText().rsplit(" ", 1)
        x = facts.fontMetrics().horizontalAdvance(prefix + " " + video_id[:5])
        pos = QtCore.QPoint(x, facts.height() // 2)
        QtTest.QTest.mouseClick(facts, QtCore.Qt.MouseButton.LeftButton, pos=pos)
        self.assertEqual(links.count(), 1)
        self.assertEqual(links.at(0), ["https://www.youtube.com/watch?v=aaaaaaaaaaa"])
        panel.set_record(None)
        self.assertEqual(facts.text(), "")

    def test_bilingual_chapters_emit_seek_time(self) -> None:
        """Show both titles and emit the exact double-click timestamp.

        Example: a 90-second chapter emits `90.0` to the window action.
        """

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aaaaaaaaaaa.mkv"
            path.write_bytes(b"video")
            record = self._record(path)
            chapter_set = chapters.ChapterSet(
                video_id="aaaaaaaaaaa",
                primary_language="nl",
                model="mock",
                generated_at=1,
                duration_ms=180_000,
                chapters=[
                    chapters.Chapter(0, "Inleiding", "Introduction"),
                    chapters.Chapter(90_000, "Vragen", "Questions"),
                ],
            )
            panel = library_widgets.DetailPanel()
            starts: list[float] = []
            panel.chapter_activated.connect(starts.append)

            panel.set_record(record, chapter_set)
            chapter_list = panel.findChild(QtWidgets.QListWidget, "chapterList")
            generate = panel.findChild(QtWidgets.QPushButton, "chapterGenerate")
            self.assertEqual(chapter_list.count(), 2)
            self.assertIn("Vragen", chapter_list.item(1).text())
            self.assertIn("Questions", chapter_list.item(1).text())
            panel._activate_chapter(chapter_list.item(1))
            self.assertEqual(starts, [90.0])
            self.assertTrue(generate.isEnabled())
            panel.set_job(True)
            self.assertFalse(generate.isEnabled())

    def test_long_description_scrolls_without_changing_panel_size_hint(self) -> None:
        """Keep description content out of the inspector's layout calculation.

        Example: a transcript-sized description scrolls inside a fixed pane.
        """

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aaaaaaaaaaa.mkv"
            path.write_bytes(b"video")
            record = self._record(path)
            panel = library_widgets.DetailPanel()
            panel.set_record(record)
            baseline = panel.sizeHint().height()
            long_details = record.meta.details._replace(
                description="A very long description.\n" * 2_000,
            )
            panel.set_record(record._replace(meta=record.meta._replace(details=long_details)))
            description = panel.findChild(QtWidgets.QTextEdit, "detailDescription")

            self.assertIsNotNone(description)
            self.assertTrue(description.isReadOnly())
            self.assertEqual(
                description.sizeAdjustPolicy(),
                QtWidgets.QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored,
            )
            self.assertEqual(panel.sizeHint().height(), baseline)

    def test_reader_from_hidden_details(self) -> None:
        """Read a long plain-text snapshot and dismiss it without opening Details."""

        panel = library_widgets.DetailPanel()
        record = self._record(Path(__file__))
        body = "<b>literal</b> & words" + "\nMore text" * 250
        details = record.meta.details._replace(description=body)
        panel.set_record(record._replace(meta=record.meta._replace(details=details)))
        panel.read.trigger()
        dialog = panel.findChild(QtWidgets.QDialog)
        reader = dialog.findChild(QtWidgets.QTextEdit, "descriptionReader")
        self.assertTrue(reader.isReadOnly())
        self.assertIn(body, reader.toPlainText())
        self.assertGreater(reader.height(), 2 * panel.minimumHeight())
        QtTest.QTest.keyClick(dialog, QtCore.Qt.Key.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.assertTrue(panel.isHidden())

    def test_settings_round_trip_recent_history_and_date_cutoff(self) -> None:
        """Expose bounded history and an optional calendar cutoff natively.

        Example: April 2026 is returned as `2026-04-01` after Save.
        """

        values = library_settings.SettingsValues(4, "firefox", True, False, 50, "2026-04-01")
        dialog = library_settings.SettingsPage(values)

        self.assertEqual(dialog.values(), values)

    def test_settings_save_feedback(self) -> None:
        """Click Save through a failed write, a retry and an unchanged draft."""

        values = library_settings.SettingsValues(4, "firefox", True, False, 50, "")
        page = library_settings.SettingsPage(values)
        window = mock.Mock(_settings=page)
        page.save_requested.connect(lambda: library_gui.LibraryWindow._apply_settings(window))
        box = page.findChild(QtWidgets.QDialogButtonBox)
        save = box.button(QtWidgets.QDialogButtonBox.StandardButton.Save)
        page._hours.setValue(6)
        self.assertEqual(page.feedback.text(), "Unsaved changes")
        window._save_settings.side_effect = [OSError("disk full"), True]
        window._load_settings.return_value = page.values()
        save.click()
        self.assertIn("Could not save the settings. Disk is full.", page.feedback.text())
        self.assertEqual(page.feedback.objectName(), "provider_error")
        save.click()
        self.assertEqual(page.feedback.text(), "Settings saved")
        self.assertEqual(page.feedback.objectName(), "provider_success")
        save.click()
        self.assertEqual(page.feedback.text(), "No changes to save.")
        self.assertEqual(window._save_settings.call_count, 2)

    def test_metadata_footer_distinguishes_deferred_work(self) -> None:
        """Never describe a cooled-down lookup as actively queued.

        Example: a sole failed lookup shows its next retry instead of `≤1/min`.
        """

        state = library_metadata_db.MetadataQueueState(1, 0, 2_000_000_000)

        text = library_gui._metadata_status_text(state)

        self.assertIn("Metadata: 1 deferred · retry", text)
        self.assertNotIn("queued", text)

    def test_metadata_footer_reports_ready_and_deferred_counts(self) -> None:
        """Expose mixed queue state without merging cooldown rows into ready work.

        Example: two ready and one deferred item keep both counts visible.
        """

        state = library_metadata_db.MetadataQueueState(3, 2, 2_000_000_000)

        self.assertEqual(
            library_gui._metadata_status_text(state),
            "Metadata: 2 queued · 1 deferred · ≤1/min",
        )

    @mock.patch("lexifluent.library_window_actions.QtWidgets.QMessageBox.warning")
    @mock.patch("lexifluent.windows_startup._winreg", None)
    def test_library_settings_persist_without_windows_registry(self, warning: mock.Mock) -> None:
        """Save ordinary settings on Debian while Windows startup is unavailable."""

        current = library_settings.SettingsValues(4, "", True, False, 50, "")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = library_db.LibraryDb(root / "library" / "catalog.sqlite3")
            db.initialize()
            window = mock.Mock()
            window._service.db = db
            window._app_db, window._app_root = db, root
            window._service.apply_retention.return_value = 0

            self.assertTrue(library_gui.LibraryWindow._save_settings(window, current._replace(check_hours=6), current))

            warning.assert_not_called()
            self.assertEqual(library_db.LibraryDb(db.path).setting("check_hours", ""), "6")

    def test_login_visibility(self) -> None:
        """Cover manual launches, a delayed login panel and a desktop without a tray."""

        window = mock.Mock(_quitting=False)
        window._tray.isVisible.return_value = True
        with (
            mock.patch.object(QtWidgets.QSystemTrayIcon, "isSystemTrayAvailable") as available,
            mock.patch.object(QtCore.QTimer, "singleShot") as timer,
        ):
            available.return_value = True
            library_gui.LibraryWindow.show_at_startup(window, False)
            window.show.assert_called_once()
            window.show.reset_mock()
            library_gui.LibraryWindow.show_at_startup(window, True)
            timer.assert_not_called()
            available.return_value = False
            library_gui.LibraryWindow.show_at_startup(window, True)
            timer.assert_called_once_with(10000, window, window._check_login_tray)
            available.return_value = True
            library_gui.LibraryWindow._check_login_tray(window)
            window.show.assert_not_called()
            available.return_value = False
            library_gui.LibraryWindow._check_login_tray(window)
            window.show.assert_called_once()

    @unittest.skipUnless(sys.platform == "linux", "Linux login integration")
    def test_linux_login_checkbox(self) -> None:
        """Save the same checkbox on Linux, e.g. after installing in a custom environment."""

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, XDG_CONFIG_HOME=tmp):
            root = Path(tmp)
            current = library_settings.SettingsValues(4, "", True, False, 50, "")
            window = mock.Mock(_app_root=root)
            window._service.apply_retention.return_value = 0
            page = library_settings.SettingsPage(current)
            box = page.findChild(QtWidgets.QCheckBox, "startAtLogin")
            self.assertTrue(box.isEnabled())
            for enabled in (True, False):
                box.click()
                values = page.values()
                self.assertEqual(values.start_at_login, enabled)
                self.assertTrue(library_gui.LibraryWindow._save_settings(window, values, current))
                self.assertEqual(library_settings.startup.is_enabled(root), enabled)
                current = values
            page.deleteLater()

    @mock.patch("lexifluent.library_settings.startup.supported", return_value=True)
    @mock.patch("lexifluent.library_settings.startup.set_enabled")
    @mock.patch("lexifluent.library_settings.startup.is_enabled")
    def test_gui_settings_control_login_start(
        self,
        is_enabled: mock.Mock,
        set_enabled: mock.Mock,
        _supported: mock.Mock,
    ) -> None:
        """Read and update the real per-user registration through Settings.

        Example: saving the checked box registers the current output root.
        """

        is_enabled.return_value = False
        values = library_settings.SettingsValues(4, "", True, True, 50, "")
        db = mock.Mock()
        db.setting.side_effect = lambda _key, default: default
        root = Path("D:/Videos")
        window = mock.Mock()
        window._service.out_dir = root
        window._service.db = db
        window._app_db, window._app_root = db, root
        window._service.apply_retention.return_value = 0

        current = library_gui.LibraryWindow._load_settings(window)
        self.assertEqual(current.check_hours, 12)
        self.assertTrue(library_gui.LibraryWindow._save_settings(window, values, current))

        is_enabled.assert_called_once_with(root)
        set_enabled.assert_called_once_with(True, root)
        db.set_setting.assert_any_call("check_hours", 4)

    def test_new_browser_cookies_release_deferred_metadata(self) -> None:
        """Retry cooled-down age-gated rows when usable credentials are supplied.

        Example: changing the cookie source from empty to Firefox retries now.
        """

        current = library_settings.SettingsValues(4, "", True, False, 50, "")
        db = mock.Mock()
        db.setting.side_effect = lambda _key, default: default
        db.metadata.reset_attempts.return_value = 1
        window = mock.Mock()
        window._service.out_dir = Path("D:/Videos")
        window._service.db = db
        window._app_db, window._app_root = db, window._service.out_dir
        window._service.apply_retention.return_value = 0

        library_gui.LibraryWindow._save_settings(window, current._replace(cookies_from_browser="firefox"), current)

        db.metadata.reset_attempts.assert_called_once_with()
        window._schedule_metadata_backfill.assert_called_once_with(immediate=True)
        window._ui.trace.append_message.assert_called_once()

    def test_metadata_scheduler_sleeps_until_deferred_retry(self) -> None:
        """Avoid 15-minute wakeups while every pending lookup is cooling down.

        Example: a retry due in two hours arms one two-hour timer.
        """

        window = mock.Mock()
        window._service.metadata_queue_state.return_value = (
            library_metadata_db.MetadataQueueState(1, 0, 8_200)
        )

        with mock.patch("lexifluent.library_window_support.time.time", return_value=1_000):
            library_window_support.WindowRuntimeMixin._schedule_metadata_backfill(window)

        window._metadata_timer.start.assert_called_once_with(7_200_000)

    def test_chapter_action_seeks_matching_active_player(self) -> None:
        """Prefer the running mpv process without entering the busy task lane.

        Example: a chapter double-click moves the already visible player.
        """

        record = self._record(Path(__file__))
        window = mock.Mock()
        window._selected_record.return_value = record
        window._service.seek.return_value = True
        window._ui = SimpleNamespace(trace=mock.Mock())

        library_chapter_actions.ChapterActionsMixin._play_chapter(window, 90.0)

        window._service.seek.assert_called_once_with("aaaaaaaaaaa", 90.0)
        window._play_from.assert_not_called()
        window.statusBar().showMessage.assert_called_once_with(
            "Seek → 1:30 · Example",
            3_000,
        )
        window._ui.trace.append_message.assert_called_once()

    def test_chapter_action_launches_when_no_matching_player(self) -> None:
        """Retain launch-at-time behavior when the selected video is not active.

        Example: a stopped video opens directly at the chosen chapter.
        """

        window = mock.Mock()
        window._selected_record.return_value = self._record(Path(__file__))
        window._service.seek.return_value = False

        library_chapter_actions.ChapterActionsMixin._play_chapter(window, 90.0)

        window._play_from.assert_called_once_with(90.0)

    def test_playback_dispatches_outside_busy_work_lane(self) -> None:
        """Keep a downloaded video playable while another video is processing.

        Example: an active Whisper task does not queue or reject an mpv launch.
        """

        record = self._record(Path(__file__))
        window = mock.Mock()
        window._busy = True
        window._selected_record.return_value = record

        library_chapter_actions.ChapterActionsMixin._play_from(window, None)

        window._run_task.assert_not_called()
        window._run_playback.assert_called_once()
        label, play, _finished = window._run_playback.call_args.args
        self.assertEqual(label, "Opening mpv…")
        report = mock.Mock()
        play(report)
        window._service.play.assert_called_once_with(
            "aaaaaaaaaaa",
            report,
            start_seconds=None,
        )

    def test_play_and_other_video_work_remain_enabled_during_processing(self) -> None:
        """Separate playback and queue admission from the active worker flag.

        Example: another repair can queue while Play remains available.
        """

        record = self._record(Path(__file__))
        header = SimpleNamespace(
            download=mock.Mock(),
            play=mock.Mock(),
            check=mock.Mock(),
            pause=mock.Mock(),
            cancel=mock.Mock(),
        )
        detail = mock.Mock()
        task = mock.Mock(cancel_requested=False, paused=False)
        window = SimpleNamespace(
            _busy=True,
            _selected_record=lambda: record,
            _service=SimpleNamespace(db=mock.Mock()),
            _ui=SimpleNamespace(
                header=header,
                catalog=SimpleNamespace(detail=detail),
            ),
            _active_progress=mock.Mock(),
            _watched_action=mock.Mock(),
            _active_task=task,
            _cancel_action=mock.Mock(),
            _pause_action=mock.Mock(),
            _remove_action=mock.Mock(),
            _remove_filtered_action=mock.Mock(),
            _can_remove=lambda shown: shown is record,
            _cleanup_task=None,
        )

        library_gui.LibraryWindow._update_actions(window)

        detail.set_job.assert_called_once()
        self.assertFalse(detail.set_job.call_args.args[0])
        header.download.setEnabled.assert_called_once_with(True)
        header.play.setEnabled.assert_called_once_with(True)
        header.check.setEnabled.assert_called_once_with(False)
        header.pause.setVisible.assert_called_once_with(True)
        header.cancel.setVisible.assert_called_once_with(True)
        window._remove_action.setEnabled.assert_called_once_with(True)
        window._remove_filtered_action.setEnabled.assert_called_once_with(True)

    def test_pause_action_suspends_and_checkpoints_active_pipeline(self) -> None:
        """Pause the process tree and retain its durable recovery state.

        Example: a speech-to-text pause keeps its reached fraction visible.
        """

        task = mock.Mock(paused=False)
        task.pause.return_value = True
        update = library_window_support.progress.make(
            "aaaaaaaaaaa",
            library_window_support.progress.Stage.TRANSCRIBING,
            0.25,
        )
        window = mock.Mock()
        window._active_task = task
        window._active_progress = update

        library_window_support.WindowRuntimeMixin._pause_active_task(window)

        task.pause.assert_called_once_with()
        window._service.set_pipeline_paused.assert_called_once_with("aaaaaaaaaaa", True)
        paused = window._ui.catalog.model.set_progress.call_args.args[0]
        self.assertEqual(paused.stage, library_window_support.progress.Stage.PAUSED)
        self.assertAlmostEqual(paused.fraction, 0.03 + 0.32 + 0.07 + 0.30 * 0.25)

    def test_remote_double_click_starts_without_confirmation(self) -> None:
        """Treat direct activation as sufficient intent to start processing.

        Example: double-clicking Available calls Download without a modal prompt.
        """

        index = mock.Mock()
        index.isValid.return_value = True
        index.row.return_value = 4
        record = types.VideoRecord(
            types.VideoMeta(
                types.VideoIdentity("aaaaaaaaaaa", "https://youtu.be/aaaaaaaaaaa", "Remote"),
                types.VideoOrigin("Channel", "UC-example", 1),
                types.VideoDetails(90, 1, "", None, "not_live"),
            ),
            1,
            1,
            None,
            None,
            None,
        )
        window = mock.Mock()
        window._record_from_proxy_index.return_value = record
        window._is_video_pending.return_value = False

        library_gui.LibraryWindow._activate_video(window, index)

        window._ui.catalog.table.selectRow.assert_called_once_with(4)
        window._download_selected.assert_called_once_with()

    def test_live_double_click_requests_an_immediate_status_check(self) -> None:
        """Pass an explicit override only for a blocked stream activation.

        Example: double-clicking Live now bypasses the stored lookup cooldown.
        """

        index = mock.Mock()
        index.isValid.return_value = True
        record = types.VideoRecord(
            types.VideoMeta(
                types.VideoIdentity("aaaaaaaaaaa", "https://youtu.be/aaaaaaaaaaa", "Live"),
                types.VideoOrigin("Channel", "UC-example", 1),
                types.VideoDetails(90, 1, "", None, "is_live"),
            ),
            1,
            1,
            None,
            None,
            None,
        )
        window = mock.Mock()
        window._record_from_proxy_index.return_value = record
        window._is_video_pending.return_value = False

        library_gui.LibraryWindow._activate_video(window, index)

        window._download_selected.assert_called_once_with(force_live_check=True)

    def test_live_activation_passes_override_to_service(self) -> None:
        """Carry the override into the queued worker without forcing toolbar work.

        Example: the queued live-row callback calls `download(..., force_live_check=True)`.
        """

        record = types.VideoRecord(
            types.VideoMeta(
                types.VideoIdentity("aaaaaaaaaaa", "https://youtu.be/aaaaaaaaaaa", "Live"),
                types.VideoOrigin("Channel", "UC-example", 1),
                types.VideoDetails(90, 1, "", None, "is_live"),
            ),
            1,
            1,
            None,
            None,
            None,
        )
        window = mock.Mock()
        window._selected_record.return_value = record
        window._service.db.jobs.get.return_value = None
        window._service.pipeline_issue.return_value = None

        library_gui.LibraryWindow._download_selected(window, force_live_check=True)

        window._queue_video_task.assert_called_once_with(
            "aaaaaaaaaaa", types.PipelineKind.DOWNLOAD, force_live_check=True
        )

    def test_cancel_action_requests_only_the_active_heavy_task(self) -> None:
        """Leave playback and queued work intact while stopping current compute.

        Example: cancelling Whisper updates its row to Cancelling immediately.
        """

        task = mock.Mock()
        task.cancel.return_value = True
        update = library_window_support.progress.make(
            "aaaaaaaaaaa",
            library_window_support.progress.Stage.TRANSCRIBING,
            0.25,
        )
        window = mock.Mock()
        window._active_task = task
        window._active_progress = update

        library_window_support.WindowRuntimeMixin._cancel_active_task(window)

        task.cancel.assert_called_once_with()
        window.statusBar().showMessage.assert_called_once_with("Cancelling current operation…")
        cancelling = window._ui.catalog.model.set_progress.call_args.args[0]
        self.assertEqual(cancelling.stage, update.stage)
        self.assertIn("Cancelling", cancelling.label)

    @staticmethod
    def _record(path: Path) -> types.VideoRecord:
        """Build one downloaded row for inspector rendering.

        Example: `_record(path)` supplies title, origin, and local state.
        """

        ident = types.VideoIdentity("aaaaaaaaaaa", "https://youtu.be/aaaaaaaaaaa", "Example")
        origin = types.VideoOrigin("Example channel", "UC-example", 1)
        details = types.VideoDetails(180, 10, "Description", None, "not_live")
        local = types.LocalMedia(path, 2, path.stat().st_size)
        return types.VideoRecord(types.VideoMeta(ident, origin, details), 1, 1, local, None, None)


class CatalogLayoutTests(unittest.TestCase):
    """Verify interactive columns, inspector sizing, and durable Qt state.

    Example: `CatalogLayoutTests("test_width_and_order_round_trip")`.
    """

    @classmethod
    def setUpClass(cls) -> None:
        """Create the QApplication required by table and header widgets.

        Example: handled once when this test class runs independently.
        """

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_width_and_order_round_trip(self) -> None:
        """Restore a moved and resized column into a fresh table.

        Example: Title remains first and 333 pixels wide after restart.
        """

        source, _model = self._table()
        source_header = source.horizontalHeader()
        source_header.moveSection(source_header.visualIndex(library_model.TITLE_COLUMN), 0)
        source.setColumnWidth(library_model.TITLE_COLUMN, 333)
        source_db = mock.Mock()
        source_window = self._window(source, source_db)

        library_gui.LibraryWindow._store_table_layout(source_window)

        key, encoded = source_db.set_setting.call_args.args
        self.assertEqual(key, "video_table_header_v1")
        target, _model = self._table()
        target_db = mock.Mock()
        target_db.setting.return_value = encoded
        target_window = self._window(target, target_db)
        library_gui.LibraryWindow._restore_table_layout(target_window)
        target_header = target.horizontalHeader()
        self.assertEqual(target_header.visualIndex(library_model.TITLE_COLUMN), 0)
        self.assertEqual(target.columnWidth(library_model.TITLE_COLUMN), 333)

    def test_default_layout_is_movable_resizable_and_resettable(self) -> None:
        """Keep every section interactive and recover the shipped arrangement.

        Example: View → Reset column layout puts Title back in column three.
        """

        table, model = self._table()
        header = table.horizontalHeader()
        self.assertTrue(header.sectionsMovable())
        for column in range(model.columnCount()):
            self.assertEqual(
                header.sectionResizeMode(column),
                QtWidgets.QHeaderView.ResizeMode.Interactive,
            )
        header.moveSection(header.visualIndex(library_model.TITLE_COLUMN), 0)
        table.setColumnWidth(library_model.TITLE_COLUMN, 333)

        library_gui.LibraryWindow._apply_default_table_layout(table, model)

        self.assertEqual(header.visualIndex(library_model.TITLE_COLUMN), library_model.TITLE_COLUMN)
        self.assertEqual(table.columnWidth(library_model.TITLE_COLUMN), 420)

    def test_catalog_places_table_and_inspector_in_vertical_splitter(self) -> None:
        """Build the actual adjustable boundary instead of a content-sized stack.

        Example: dragging the native handle reallocates table and detail height.
        """

        window = SimpleNamespace(
            _apply_default_table_layout=library_gui.LibraryWindow._apply_default_table_layout,
            _apply_default_catalog_layout=library_gui.LibraryWindow._apply_default_catalog_layout,
        )

        catalog = library_gui.LibraryWindow._build_catalog(window, QtWidgets.QListWidget())

        self.assertEqual(catalog.splitter.orientation(), QtCore.Qt.Orientation.Vertical)
        self.assertIs(catalog.splitter.widget(0), catalog.table)
        self.assertIs(catalog.splitter.widget(1), catalog.detail)
        self.assertFalse(catalog.splitter.childrenCollapsible())

    def test_compact_catalog_respects_explicit_choice(self) -> None:
        """Switch automatically until clicked, e.g. maximizing a short window."""

        catalog = library_gui.LibraryWindow._build_catalog(
            library_gui.LibraryWindow, QtWidgets.QListWidget()
        )
        splitter = catalog.splitter
        self.addCleanup(splitter.close)
        choices = QtTest.QSignalSpy(splitter.preference_changed)
        splitter.resize(960, 420)
        splitter.show()
        self._app.processEvents()
        self.assertTrue(catalog.detail.isHidden())
        splitter.resize(960, 800)
        self._app.processEvents()
        self.assertFalse(catalog.detail.isHidden())
        self.assertEqual(choices.count(), 0)
        splitter.setSizes([500, 290])
        sizes = splitter.sizes()
        button = catalog.filters.findChild(QtWidgets.QToolButton, "detailsToggle")
        button.click()
        self.assertEqual(choices.at(0), ["closed"])
        self.assertTrue(catalog.detail.isHidden())
        splitter.resize(960, 850)
        splitter.resize(960, 800)
        self.assertTrue(catalog.detail.isHidden())
        button.click()
        self._app.processEvents()
        self.assertEqual(splitter.sizes(), sizes)
        splitter.resize(960, 420)
        self.assertFalse(catalog.detail.isHidden())

    def test_inspector_split_round_trip(self) -> None:
        """Restore the manually selected inspector height in a fresh splitter.

        Example: a 190-pixel inspector remains 190 pixels after restart.
        """

        source = self._splitter()
        source.setSizes([410, 190])
        expected = source.sizes()
        source.restore_visibility("closed")
        source_db = mock.Mock()
        source_window = self._window(self._table()[0], source_db, source)

        library_gui.LibraryWindow._store_catalog_layout(source_window)

        key, encoded = source_db.set_setting.call_args.args
        self.assertEqual(key, "video_catalog_splitter_v1")
        target = self._splitter()
        target_db = mock.Mock()
        target_db.setting.side_effect = {"video_details_visibility": "closed", key: encoded}.get
        target_window = self._window(self._table()[0], target_db, target)
        library_gui.LibraryWindow._restore_catalog_layout(target_window)
        self.assertTrue(target.widget(1).isHidden())
        self.addCleanup(target.close)
        target.show()
        target.restore_visibility("open")
        self._app.processEvents()
        self.assertEqual(target.sizes(), expected)

    @staticmethod
    def _table() -> tuple[QtWidgets.QTableView, library_model.VideoTableModel]:
        """Create one table using the production default-layout policy.

        Example: `_table()` supplies a source or simulated restarted table.
        """

        model = library_model.VideoTableModel()
        table = QtWidgets.QTableView()
        table.setModel(model)
        library_gui.LibraryWindow._apply_default_table_layout(table, model)
        return table, model

    @staticmethod
    def _splitter() -> QtWidgets.QSplitter:
        """Create a production-shaped vertical catalog splitter for state tests.

        Example: `_splitter().sizes()` contains table and inspector heights.
        """

        splitter = library_layout.CatalogSplitter(QtWidgets.QTableView(), QtWidgets.QWidget())
        splitter.resize(800, 600)
        splitter.restore_visibility("open")
        return splitter

    @staticmethod
    def _window(
        table: QtWidgets.QTableView,
        db: mock.Mock,
        splitter: QtWidgets.QSplitter | None = None,
    ) -> SimpleNamespace:
        """Build the small window-shaped collaborator used by persistence methods.

        Example: `_window(table, db)` avoids booting background library work.
        """

        catalog = SimpleNamespace(table=table, splitter=splitter)
        return SimpleNamespace(
            _ui=SimpleNamespace(catalog=catalog),
            _service=SimpleNamespace(db=db),
        )


class ChannelQueueTests(unittest.TestCase):
    """Keep subscription input immediate while execution remains serial.

    Example: `ChannelQueueTests("test_add_is_allowed_during_video_work")`.
    """

    def test_add_is_allowed_during_video_work(self) -> None:
        """Persist and display a channel even while the video lane is busy.

        Example: several handles can be entered during one Whisper run.
        """

        channel = SimpleNamespace(channel_id=7, title="@ruis")
        window = mock.Mock()
        window._busy = True
        window._service.track_channel.return_value = channel

        library_gui.LibraryWindow._add_channel(window, "@ruis", False)

        window._service.track_channel.assert_called_once_with("@ruis", False)
        window._refresh_channels.assert_called_once_with()
        window.refresh.assert_not_called()
        label, task = window._queue_addition.call_args.args
        self.assertEqual(label, "Adding @ruis…")
        task.run()
        window._service.initialize_channel.assert_called_once_with(7, mock.ANY)

    def test_channel_click_filters_in_memory_without_refreshing_catalog(self) -> None:
        """Keep sidebar navigation independent from SQLite and model rebuilds.

        Example: selecting channel 7 only changes the resident proxy scope.
        """

        item = QtWidgets.QListWidgetItem("Channel")
        item.setData(QtCore.Qt.ItemDataRole.UserRole, ("channel", 7))
        catalog = SimpleNamespace(
            proxy=mock.Mock(),
            table=mock.Mock(),
            detail=mock.Mock(),
        )
        window = SimpleNamespace(
            _filter_key=("all", None),
            _ui=SimpleNamespace(catalog=catalog),
            _refresh_smart_filters=mock.Mock(),
            _update_actions=mock.Mock(),
            refresh=mock.Mock(),
        )
        window._apply_channel_scope = partial(library_gui.LibraryWindow._apply_channel_scope, window)

        library_gui.LibraryWindow._channel_filter_changed(window, item, None)

        catalog.proxy.set_channels.assert_called_once_with(frozenset({7}), added_only=False)
        catalog.table.clearSelection.assert_called_once_with()
        window.refresh.assert_not_called()

    def test_sidebar_places_pinned_channels_on_a_distinct_top_shelf(self) -> None:
        """Keep priority subscriptions visible without duplicating their rows.

        Example: Important appears below Pinned and before Regular.
        """

        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        pinned = types.Channel(
            1,
            "https://youtube.com/@important/videos",
            None,
            "Important",
            False,
            1,
            None,
            None,
            None,
            2,
        )
        regular = types.Channel(
            2,
            "https://youtube.com/@regular/videos",
            None,
            "Regular",
            True,
            1,
            None,
            None,
            None,
            None,
        )
        channels = library_channels.ChannelList()
        window = SimpleNamespace(
            _ui=SimpleNamespace(catalog=SimpleNamespace(channels=channels, proxy=mock.Mock())),
            _service=SimpleNamespace(db=SimpleNamespace(channels=lambda: [pinned, regular])),
            _filter_key=("all", None),
            _channels_by_id={},
        )
        window._apply_channel_scope = partial(library_gui.LibraryWindow._apply_channel_scope, window)

        library_gui.LibraryWindow._refresh_channels(window)

        labels = [channels.item(row).text() for row in range(channels.count())]
        self.assertEqual(sum("Important" in label for label in labels), 1)
        self.assertLess(labels.index("  ★  PINNED · 1"), labels.index("Important"))
        self.assertLess(labels.index("Important"), labels.index("  OTHER CHANNELS · 1"))
        self.assertIn("⚡ Regular", labels)

    def test_channel_lookups_share_the_single_worker_queue(self) -> None:
        """Queue multiple lookups on the same one-thread pool as video jobs.

        Example: two new channels wait behind an active download in entry order.
        """

        window = SimpleNamespace(
            _busy=True,
            _addition_tasks={},
            _metadata_timer=mock.Mock(),
            _pool=mock.Mock(),
            _ui=SimpleNamespace(trace=mock.Mock(), catalog=SimpleNamespace(channels=mock.Mock())),
            _report_channel=mock.Mock(),
        )
        service = mock.Mock()

        library_window_support.WindowRuntimeMixin._queue_addition(
            window,
            "Adding first…",
            library_workers.ChannelCheckTask(service, 1),
        )
        library_window_support.WindowRuntimeMixin._queue_addition(
            window,
            "Adding second…",
            library_workers.ChannelCheckTask(service, 2),
        )

        self.assertEqual(window._pool.start.call_count, 2)
        self.assertEqual(len(window._addition_tasks), 2)
        queued = [call.args[0] for call in window._ui.trace.append_message.call_args_list]
        self.assertIn("○ Channel queued · Adding first…", queued)
        self.assertIn("○ Channel queued · Adding second…", queued)

    def test_single_worker_executes_waiting_channels_in_order(self) -> None:
        """Verify queued work cannot overlap and retains submission order.

        Example: first and second channel lookups follow the active download.
        """

        pool = QtCore.QThreadPool()
        pool.setMaxThreadCount(1)
        entered = threading.Event()
        release = threading.Event()
        order: list[str] = []

        def active(_report: object) -> None:
            """Occupy the sole execution slot until both lookups are waiting.

            Example: this represents a long-running subtitle pipeline.
            """

            entered.set()
            release.wait(2)

        def first(_report: object) -> None:
            """Record the first queued channel lookup.

            Example: the first submitted handle resolves first.
            """

            order.append("first")

        def second(_report: object) -> None:
            """Record the second queued channel lookup.

            Example: the second submitted handle resolves second.
            """

            order.append("second")

        pool.start(library_workers.BackgroundTask(active))
        self.assertTrue(entered.wait(2))
        pool.start(library_workers.BackgroundTask(first))
        pool.start(library_workers.BackgroundTask(second))
        release.set()

        self.assertTrue(pool.waitForDone(5_000))
        self.assertEqual(order, ["first", "second"])


class VideoQueueTests(unittest.TestCase):
    """Verify user video requests enter one visible deterministic FIFO.

    Example: three Download clicks remain ordered behind active Whisper.
    """

    def test_download_action_queues_while_another_pipeline_is_busy(self) -> None:
        """Route a second selected remote video through queue admission.

        Example: Download remains actionable during the first transcription.
        """

        record = types.VideoRecord(
            types.VideoMeta(
                types.VideoIdentity("bbbbbbbbbbb", "https://youtu.be/bbbbbbbbbbb", "Second"),
                types.VideoOrigin("Channel", "UC-example", 1),
                types.VideoDetails(90, 1, "", None, "not_live"),
            ),
            1,
            1,
            None,
            None,
            None,
        )
        window = mock.Mock()
        window._busy = True
        window._selected_record.return_value = record
        window._service.db.jobs.get.return_value = None
        window._service.pipeline_issue.return_value = None

        library_gui.LibraryWindow._download_selected(window)

        window._queue_video_task.assert_called_once_with(
            "bbbbbbbbbbb", types.PipelineKind.DOWNLOAD, force_live_check=False,
        )
        window._run_task.assert_not_called()

    def test_finished_worker_releases_and_advances_video_queue(self) -> None:
        """Advance the waiting FIFO when the active worker emits completion.

        Example: finishing video A immediately hands the lane to video B.
        """

        signals = SimpleNamespace(
            progress=mock.Mock(),
            catalog_changed=mock.Mock(),
            finished=mock.Mock(),
            failed=mock.Mock(),
            cancelled=mock.Mock(),
        )
        task = mock.Mock()
        task.signals = signals
        finished = mock.Mock()
        window = SimpleNamespace(
            _busy=False,
            _quitting=False,
            _metadata_timer=mock.Mock(),
            _active_progress=None,
            _paused_progress=None,
            _pipeline_status_active=False,
            _reported_stage_key=None,
            _active_task=None,
            _pool=mock.Mock(),
            _ui=SimpleNamespace(trace=mock.Mock()),
            statusBar=mock.Mock(),
            _report_progress=mock.Mock(),
            _update_actions=mock.Mock(),
            _release_video_slot=mock.Mock(),
            _continue_video_queue=mock.Mock(),
            refresh=mock.Mock(),
        )

        library_window_support.WindowRuntimeMixin._run_task(
            window,
            "Download A",
            task,
            finished,
        )
        done = signals.finished.connect.call_args.args[0]
        done("result")

        finished.assert_called_once_with("result")
        window._release_video_slot.assert_called_once_with(succeeded=True)
        window._continue_video_queue.assert_called_once_with()
        self.assertFalse(window._busy)


class PlaybackLaneTests(unittest.TestCase):
    """Verify playback can run beside the serialized heavy-operation queue.

    Example: mpv starts while a simulated Whisper worker occupies its lane.
    """

    def test_watched_threshold_is_announced_once(self) -> None:
        """Announce Watched without claiming EOF or repeating each sample.

        Example: updates at 96%, 97%, and EOF produce one activity message.
        """

        model = library_model.VideoTableModel()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "video.mkv"
            path.write_bytes(b"video")
            record = DetailPanelTests._record(path)
        model.set_records([record], {"aaaaaaaaaaa": None})
        window = mock.Mock()
        window._ui.catalog.model = model

        for position in (95, 96, 97, 100):
            update = playback_progress.make("aaaaaaaaaaa", position, 100, position == 100)
            library_window_support.WindowRuntimeMixin._show_watched_progress(
                window,
                update,
                update_status=True,
            )

        window._ui.trace.append_message.assert_called_once_with("◆ Example · Marked watched")
        window.statusBar().showMessage.assert_called_with("Watched · Example")

    def test_playback_progress_preserves_active_pipeline_status(self) -> None:
        """Keep concurrent watched updates out of the busy status bar.

        Example: an mpv observation updates its row without hiding Translation.
        """

        window = mock.Mock()
        window._busy = True
        update = playback_progress.make("aaaaaaaaaaa", 30, 100)

        library_window_support.WindowRuntimeMixin._report_playback(
            window,
            playback_progress.encode(update),
        )

        window._show_watched_progress.assert_called_once_with(
            update,
            update_status=False,
        )

    def test_playback_starts_while_heavy_worker_is_occupied(self) -> None:
        """Use independent thread pools for visible playback and compute work.

        Example: playback enters before the blocked heavy task is released.
        """

        heavy_pool = QtCore.QThreadPool()
        heavy_pool.setMaxThreadCount(1)
        playback_pool = QtCore.QThreadPool()
        playback_pool.setMaxThreadCount(2)
        heavy_entered = threading.Event()
        release_heavy = threading.Event()
        playback_entered = threading.Event()

        def heavy(_report: object) -> None:
            """Hold the serial lane to model an active subtitle pipeline.

            Example: release_heavy ends the simulated Whisper operation.
            """

            heavy_entered.set()
            release_heavy.wait(2)

        def play(_report: object) -> None:
            """Record immediate entry into the independent playback lane.

            Example: setting playback_entered represents mpv launch.
            """

            playback_entered.set()

        window = SimpleNamespace(
            _busy=True,
            _playback_pool=playback_pool,
            _playback_tasks={},
            _notifications=mock.Mock(),
            _ui=SimpleNamespace(trace=mock.Mock()),
            _report_playback=mock.Mock(),
            statusBar=mock.Mock(),
        )
        heavy_pool.start(library_workers.BackgroundTask(heavy))
        self.assertTrue(heavy_entered.wait(2))

        library_window_support.WindowRuntimeMixin._run_playback(
            window,
            "Opening mpv…",
            play,
        )

        self.assertTrue(playback_entered.wait(2))
        release_heavy.set()
        self.assertTrue(heavy_pool.waitForDone(5_000))
        self.assertTrue(playback_pool.waitForDone(5_000))


class TrayLifetimeTests(unittest.TestCase):
    """Keep tray actions alive and make explicit shutdown release owned work.

    Example: `TrayLifetimeTests("test_tray_menu_is_owned_by_window")`.
    """

    @classmethod
    def setUpClass(cls) -> None:
        """Create the shared offscreen Qt application for tray widget tests.

        Example: a QMenu requires one QApplication instance.
        """

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    @mock.patch.object(QtWidgets.QApplication, "quit")
    def test_restart_from_hidden_window(self, quit_app) -> None:
        """Share Restart across both menus and use normal shutdown even from the tray."""

        self.addCleanup(self._app.setProperty, "restartRequested", False)
        with tempfile.TemporaryDirectory() as tmp:
            service = library_service.LibraryService(Path(tmp), {"python": Path(sys.executable)})
            with mock.patch.object(service.vocabulary, "start"):
                window = library_gui.LibraryWindow(service)
            try:
                tray = window._tray_menu.actions()
                menu = window.menuBar().actions()[0].menu().actions()
                self.assertEqual([action.text() for action in tray[-2:]], ["Restart", "Quit"])
                self.assertEqual(menu[-2:], tray[-2:])
                tray[-2].trigger()
                self.assertTrue(window._quitting)
                self.assertTrue(self._app.property("restartRequested"))
                quit_app.assert_called_once_with()
            finally:
                window._prepare_to_quit()
                window.deleteLater()
                self._app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def test_tray_menu_is_owned_by_window(self) -> None:
        """Retain the context menu after `_build_tray` returns.

        Example: right-click still exposes Quit after Python garbage collection.
        """

        class Window(library_window_support.WindowRuntimeMixin, QtWidgets.QMainWindow):
            """Supply the runtime mixin with a minimal native window.

            Example: `Window()._build_tray()` exercises real Qt ownership.
            """

            def check_now(self) -> None:
                """Stand in for the full library check action.

                Example: the tray action can connect without a service.
                """

            def _show_practice(self, activity: bool = False) -> None:
                """Stand in for practice navigation; e.g. the tray owns both study actions."""

            def _show_library(self) -> None:
                """Stand in for catalog navigation; e.g. the tray can select the Library tab."""

        window = Window()
        tray = window._build_tray()

        self.assertIs(window._tray_menu.parent(), window)
        self.assertIs(tray.contextMenu(), window._tray_menu)
        self.assertIn("Quit", [action.text() for action in window._tray_menu.actions()])

    @mock.patch.object(QtWidgets.QApplication, "quit")
    def test_header_quit_exits_when_window_close_hides_to_tray(self, quit_app: mock.Mock) -> None:
        """Click the header power button with the same tray preference as window close."""

        with tempfile.TemporaryDirectory() as tmp:
            service = library_service.LibraryService(Path(tmp), {"python": Path(sys.executable)})
            service.db.set_setting("minimize_to_tray", True)
            service.db.set_setting("tray_hint_shown", True)
            with mock.patch.object(service.vocabulary, "start"):
                window = library_gui.LibraryWindow(service)
            try:
                window.set_pair_menu(lambda: None)
                window.show()
                button = window.findChild(QtWidgets.QToolButton, "quitButton")
                self.assertTrue(button.isVisible())
                self.assertGreater(button.x(), window._pair_button.x())
                self.assertFalse(button.icon().isNull())
                self.assertIn(button.defaultAction(), window._tray_menu.actions())
                self.assertIn(button.defaultAction(), window.menuBar().actions()[0].menu().actions())

                with mock.patch.object(window._tray, "isVisible", return_value=True):
                    window.close()
                self.assertFalse(window.isVisible())
                quit_app.assert_not_called()

                window.show()
                QtTest.QTest.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)
                self.assertTrue(window._quitting)
                quit_app.assert_called_once_with()
            finally:
                window._prepare_to_quit()
                window.deleteLater()
                self._app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    @mock.patch.object(QtWidgets.QApplication, "quit")
    def test_explicit_quit_hides_tray_and_stops_workers(self, quit_app: mock.Mock) -> None:
        """Perform shutdown cleanup before asking the Qt event loop to exit.

        Example: active mpv and pipeline workers cannot leave a dead tray icon.
        """

        window = SimpleNamespace(
            _quitting=False,
            _timer=mock.Mock(),
            _metadata_timer=mock.Mock(),
            _media_timer=mock.Mock(),
            _pipeline_timer=mock.Mock(),
            _tray=mock.Mock(),
            _notifications=mock.Mock(),
            _resources=mock.Mock(),
            _stop_workers=mock.Mock(),
        )

        window._prepare_to_quit = partial(library_window_support.WindowRuntimeMixin._prepare_to_quit, window)
        library_window_support.WindowRuntimeMixin._quit(window)

        self.assertTrue(window._quitting)
        window._notifications.stop.assert_called_once_with()
        window._tray.hide.assert_called_once_with()
        window._resources.stop.assert_called_once_with()
        window._stop_workers.assert_called_once_with()
        quit_app.assert_called_once_with()

    def test_worker_shutdown_cancels_tasks_and_closes_playback(self) -> None:
        """Cancel active work, discard pending work, and close every owned mpv.

        Example: explicit Quit does not wait indefinitely for a thread pool.
        """

        tasks = [mock.Mock() for _ in range(5)]
        window = SimpleNamespace(
            _active_task=tasks[0],
            _metadata_task=tasks[1],
            _media_task=tasks[2],
            _addition_tasks={1: tasks[3]},
            _cleanup_task=tasks[4],
            _pool=mock.Mock(),
            _playback_pool=mock.Mock(),
            _service=mock.Mock(),
        )

        library_window_support.WindowRuntimeMixin._stop_workers(window)

        for task in tasks:
            task.cancel.assert_called_once_with(preserve_work=True)
        window._pool.clear.assert_called_once_with()
        window._playback_pool.clear.assert_called_once_with()
        window._service.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
