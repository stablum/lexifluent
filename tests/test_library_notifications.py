"""Verify discovery boundaries, aggregation, settings, and dismissible tray UI.

Example: `python -m unittest tests.test_library_notifications` needs no network.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore  # noqa: E402
from PySide6 import QtGui  # noqa: E402
from PySide6 import QtTest  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

from tests import practice_fixtures  # noqa: E402
from lexifluent import library_gui  # noqa: E402
from lexifluent import library_balloon  # noqa: E402
from lexifluent import library_notifications as notifications  # noqa: E402
from lexifluent import library_practice_reminders as reminders  # noqa: E402
from lexifluent import library_practice
from lexifluent import practice_service  # noqa: E402
from lexifluent import practice_stats
from lexifluent import practice_tracks
from lexifluent import library_service  # noqa: E402
from lexifluent import library_types as types  # noqa: E402
from lexifluent import library_views as views  # noqa: E402
from lexifluent import task_cancel  # noqa: E402


def _meta(video_id: str, channel: str) -> types.VideoMeta:
    """Make remote entries whose title also exercises HTML escaping.

    Example: a channel named `Alpha & Friends` stays literal in the balloon.
    """

    ident = types.VideoIdentity(video_id, f"https://youtu.be/{video_id}", f"News <{video_id}>")
    origin = types.VideoOrigin(channel, f"UC-{channel}", 1000)
    return types.VideoMeta(ident, origin, types.VideoDetails(90, None, "", None, "not_live"))


class TrayNotificationTests(unittest.TestCase):
    """Exercise actual SQLite discovery and Qt widgets with isolated subscriptions.

    Example: a channel baseline never enters the same alert as its next upload.
    """

    @classmethod
    def setUpClass(cls) -> None:
        """Keep a single GUI event loop for worker delivery and native controls.

        Example: queued discovery signals must run on this application's thread.
        """

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Create two pinned channels and one ordinary channel with empty baselines.

        Example: no test reads the user's catalog or calls YouTube.
        """

        self._tmp = tempfile.TemporaryDirectory()
        self._feed = mock.Mock()
        self._service = library_service.LibraryService(
            Path(self._tmp.name), {"python": Path(sys.executable)}, feed=self._feed,
        )
        self._channels = [self._service.track_channel(f"@{name}", False) for name in ("alpha", "beta", "other")]
        self._snapshots = {}
        for channel, title in zip(self._channels, ("Alpha & Friends", "Beta", "Other")):
            snapshot = types.ChannelSnapshot(channel.url, f"UC-{title}", title, [], True)
            self._service.db.store_snapshot(channel.channel_id, snapshot)
            self._snapshots[channel.url] = snapshot
        for channel in self._channels[:2]:
            self._service.db.set_channel_pinned(channel.channel_id, True)
        self._feed.channel.side_effect = lambda url, _policy, _known: self._snapshots[url]
        self._release = threading.Event()
        self._window = library_gui.LibraryWindow(self._service)
        self._window._timer.stop()
        self._window._pipeline_timer.stop()  # Teardown events would otherwise start a real yt-dlp download.
        self._window._media_timer.stop()
        self._window._metadata_timer.stop()
        self._notifier = self._window._notifications
        self._notifier.configure(notifications.NotificationPrefs(duration_seconds=0))

    def tearDown(self) -> None:
        """Release workers before destroying their notification owner and database.

        Example: a failed gated test cannot strand a Qt worker.
        """

        self._release.set()
        self._window._prepare_to_quit()
        for pool in (self._window._pool, self._window._lookup_pool):
            pool.waitForDone(5000)
        self._app.processEvents()
        self._window.close()
        self._window.deleteLater()
        self._app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self._tmp.cleanup()

    def _wait_for(self, predicate: Callable[[], bool]) -> None:
        """Allow real queued work to finish within a bounded deadline.

        Example: wait until a worker's batch has reached the visible balloon.
        """

        deadline = time.monotonic() + 5
        while not predicate() and time.monotonic() < deadline:
            self._app.processEvents()
            time.sleep(0.01)
        self.assertTrue(predicate())

    def _discover(self) -> list[types.VideoMeta]:
        """Populate all three feeds after their established baseline.

        Example: return values can also drive controller-only UI checks.
        """

        videos = []
        for channel, video_id in zip(self._channels, ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")):
            snapshot = self._snapshots[channel.url]
            meta = _meta(video_id, snapshot.title)
            self._snapshots[channel.url] = snapshot._replace(videos=[meta])
            videos.append(meta)
        return videos

    def test_worker_groups_all_channels_on_gui_thread(self) -> None:
        """Keep a slow channel in the same balloon as earlier pinned discoveries.

        Example: one check of three channels opens one balloon, after its last channel.
        """

        self._discover()
        entered = threading.Event()
        first = self._service.db.channels()[0]

        def fetch(url: str, _policy: object, _known: object) -> types.ChannelSnapshot:
            """Gate a later feed after the first pinned channel is committed.

            Example: no balloon may open while the remaining batch is still scanning.
            """

            if url != first.url:
                entered.set()
                self._release.wait(5)
            return self._snapshots[url]

        self._feed.channel.side_effect = fetch
        self._notifier.configure(notifications.NotificationPrefs(delay_seconds=0, duration_seconds=0))
        balloon = self._notifier._balloon
        threads = []
        original = balloon.present

        def present(*args: object) -> None:
            """Observe thread affinity at the actual widget update boundary.

            Example: the worker never directly opens a QWidget.
            """

            threads.append(QtCore.QThread.currentThread())
            original(*args)

        with mock.patch.object(balloon, "present", side_effect=present) as shown:
            self._window.check_now()
            self._wait_for(entered.is_set)
            self.assertFalse(balloon.isVisible())
            self.assertFalse(self._notifier._pending)
            self._release.set()
            self._wait_for(balloon.isVisible)
            self._wait_for(lambda: self._window._check_task is None)
            self.assertEqual(shown.call_count, 1)
        self.assertEqual(threads, [self._app.thread()])
        text = balloon._videos.toPlainText()
        self.assertIn("Alpha & Friends", text)
        self.assertIn("Beta", text)
        self.assertIn("News <aaaaaaaaaaa>", text)
        self.assertNotIn("Other", text)
        self.assertNotIn("ccccccccccc", text)
        self.assertIn("2 new videos", balloon._heading.text())

    def test_batch_is_emitted_before_auto_download_attempts(self) -> None:
        """Notify about catalog discovery without waiting for expensive pipeline work.

        Example: the signal is already published when the first download begins.
        """

        self._discover()
        channel = self._channels[0]
        self._service.db.set_channel_auto_download(channel.channel_id, True)
        batches = []
        with mock.patch.object(self._service, "run_pipeline_job") as run:
            self.assertEqual(self._service.check_all(videos_discovered=batches.append), 1)
            run.assert_not_called()
        self.assertEqual([len(batch) for batch in batches], [3])
        self.assertEqual(len(self._service.db.jobs.all()), 1)

    def test_baseline_rediscovery_and_archived_metadata_stay_quiet(self) -> None:
        """Exclude subscription imports, repeat scans, and known archived entries.

        Example: pinning a channel does not turn its historical rows into new uploads.
        """

        self._discover()
        fresh = self._service.track_channel("@fresh", False)
        self._service.db.set_channel_pinned(fresh.channel_id, True)
        self._snapshots[fresh.url] = types.ChannelSnapshot(
            fresh.url, "UC-fresh", "Fresh", [_meta("ddddddddddd", "Fresh")], True,
        )
        path = self._service.metadata_dir / "aaaaaaaaaaa.info.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": "aaaaaaaaaaa", "title": "Archived", "channel": "Alpha"}), encoding="utf-8")
        batches = []
        self._service.check_all(videos_discovered=batches.append)
        ids = {meta.identity.video_id for meta in batches[0]}
        self.assertEqual(ids, {"bbbbbbbbbbb", "ccccccccccc"})
        self._service.check_all(videos_discovered=batches.append)
        self.assertEqual(len(batches), 1)

    def test_cancel_after_commit_preserves_discoveries(self) -> None:
        """Publish saved discoveries even at the first cancellation checkpoint.

        Example: cancellation during a saved channel's progress report still notifies.
        """

        self._discover()
        first = self._service.db.channels()[0]
        batches = []

        def report(message: str) -> None:
            """Stop at the first post-commit progress message.

            Example: simulate the Cancel button racing a channel's SQLite commit.
            """

            if "retained" in message:
                raise task_cancel.CancelledError()

        with self.assertRaises(task_cancel.CancelledError):
            self._service.check_all(report, videos_discovered=batches.append)
        self.assertEqual(len(batches), 1)
        self.assertEqual(batches[0][0].origin.channel, first.title)
        self.assertIsNotNone(self._service.db.video(batches[0][0].identity.video_id))

    def test_delay_deduplicates_and_updates_one_visible_balloon(self) -> None:
        """Bound grouping time and merge later arrivals without stacking windows.

        Example: duplicate IDs and another check produce one readable list.
        """

        videos = self._discover()
        self._service.check_all()
        balloon = self._notifier._balloon
        self._notifier.add(videos[:1])
        remaining = self._notifier._timer.remainingTime()
        self._notifier.add(videos)
        self.assertLessEqual(self._notifier._timer.remainingTime(), remaining)
        self.assertFalse(balloon.isVisible())
        self.assertEqual(len(self._notifier._pending), 2)
        self._notifier._show_pending()
        self._notifier.add(videos)
        self.assertIs(self._notifier._balloon, balloon)
        self.assertEqual(balloon._videos.toPlainText().count("News <aaaaaaaaaaa>"), 1)
        self.assertEqual(len(self._notifier._pending), 2)

    def test_unpin_or_remove_during_delay_excludes_titles(self) -> None:
        """Use current subscription state when the grouping delay expires.

        Example: stopping tracking before an alert prevents a stale notification.
        """

        videos = self._discover()
        self._service.check_all()
        self._notifier.add(videos)
        self._service.db.set_channel_pinned(self._channels[0].channel_id, False)
        self._service.db.remove_channel(self._channels[1].channel_id)
        self._notifier._show_pending()
        self.assertFalse(self._notifier._balloon.isVisible())
        self.assertFalse(self._notifier._pending)

    def test_disable_discards_visible_and_queued_notifications(self) -> None:
        """Make deactivation immediate and prevent replay when re-enabled.

        Example: Save off closes the balloon and cancels its queued timer.
        """

        videos = self._discover()
        self._service.check_all()
        for visible in (False, True):
            self._notifier.configure(notifications.NotificationPrefs(duration_seconds=0))
            self._notifier.add(videos)
            if visible:
                self._notifier._show_pending()
            self._notifier.configure(notifications.NotificationPrefs(enabled=False))
            self.assertFalse(self._notifier._pending)
            self.assertFalse(self._notifier._timer.isActive())
            self.assertFalse(self._notifier._balloon.isVisible())
        self._notifier.add(videos)
        self.assertFalse(self._notifier._pending)

    def test_mpv_defers_practice_without_snoozing_and_silences_discoveries(self) -> None:
        """Hold a playback worker open; the reminder returns afterwards, but the video found meanwhile stays quiet."""

        videos = self._discover()
        self._service.check_all()
        practice_fixtures.seed(self._service.db)
        notifier = self._notifier
        notifier.check_practice()
        self.assertTrue(notifier._balloon.isVisible())
        self._window._run_playback("mpv", lambda _: self._release.wait(5))
        try:
            self.assertFalse(notifier._balloon.isVisible())
            notifier.check_practice()
            self.assertIsNone(notifier._reminder)
            notifier.add(videos)
            self.assertFalse(notifier._timer.isActive())
            notifier._show_pending()
            self.assertFalse(notifier._balloon.isVisible())
            self.assertIsNone(notifier._reminder)
        finally:
            self._release.set()
            self._wait_for(lambda: not self._window._playback_tasks)
        self.assertTrue(notifier._balloon._practice.isVisible())
        self.assertFalse(notifier._balloon._videos.isVisible())
        self.assertEqual(self._service.db.setting("practice_snooze_until", "0"), "0")

    def test_discoveries_stay_quiet_while_the_app_is_in_front(self) -> None:
        """Skip videos found or due while a library window is active; e.g. returning during the grouping delay."""

        videos = self._discover()
        self._service.check_all()
        notifier, balloon = self._notifier, self._notifier._balloon
        self._window.show()
        self._window.activateWindow()
        self._wait_for(self._window.isActiveWindow)
        notifier.add(videos)
        self.assertFalse(notifier._timer.isActive())
        self.assertFalse(notifier._pending)
        with mock.patch.object(QtWidgets.QApplication, "activeWindow", return_value=None) as front:
            notifier.add(videos)
            self.assertTrue(notifier._timer.isActive())
            front.return_value = self._window
            notifier._show_pending()
            self.assertFalse(balloon.isVisible())
            self.assertFalse(notifier._pending)
            front.return_value = None  # The library is on screen behind another app.
            notifier.add(videos[:1])
            notifier._show_pending()
            self.assertTrue(balloon.isVisible())
            front.return_value = balloon  # Scrolling the list activates only the balloon.
            notifier.add(videos)
            self.assertIn("2 new videos", balloon._heading.text())

    def test_hidden_only_setting_and_hidden_window_delivery(self) -> None:
        """Respect the optional hidden-only setting for a window behind another app.

        Example: arrivals are consumed while the library is on screen, while tray arrivals show normally.
        """

        videos = self._discover()
        self._service.check_all()
        self._notifier.configure(notifications.NotificationPrefs(duration_seconds=0, only_hidden=True))
        self._window.show()
        with mock.patch.object(QtWidgets.QApplication, "activeWindow", return_value=None):
            self._notifier.add(videos)
            self._notifier._show_pending()
            self.assertFalse(self._notifier._balloon.isVisible())
            self.assertFalse(self._notifier._pending)
            self._window.hide()
            self._notifier.add(videos)
            self._notifier._show_pending()
            self.assertTrue(self._notifier._balloon.isVisible())

    def test_close_escape_timeout_hover_and_shutdown(self) -> None:
        """Consume each balloon on dismissal and keep reading interactions safe.

        Example: Escape, close, and timeout cannot cause a second queued alert.
        """

        videos = self._discover()
        self._service.check_all()
        balloon = self._notifier._balloon
        for dismiss in (
            lambda: QtTest.QTest.keyClick(balloon, QtCore.Qt.Key.Key_Escape),
            lambda: balloon.findChild(QtWidgets.QToolButton, "dismissNotification").click(),
        ):
            self._notifier.add(videos)
            self._notifier._show_pending()
            dismiss()
            self.assertFalse(balloon.isVisible())
            self.assertFalse(self._notifier._pending)
        self._notifier.configure(notifications.NotificationPrefs(duration_seconds=1))
        self._notifier.add(videos)
        self._notifier._show_pending()
        enter = QtGui.QEnterEvent(QtCore.QPointF(), QtCore.QPointF(), QtCore.QPointF())
        self._app.sendEvent(balloon, enter)
        self.assertFalse(balloon._timer.isActive())
        self._app.sendEvent(balloon, QtCore.QEvent(QtCore.QEvent.Type.Leave))
        self.assertTrue(balloon._timer.isActive())
        self._app.processEvents()
        balloon._timer.start(10)
        self._wait_for(lambda: not balloon.isVisible())
        self.assertFalse(balloon.isVisible())
        self.assertFalse(self._notifier._pending)
        self._notifier.stop()
        self._notifier.add(videos)
        self.assertFalse(self._notifier._timer.isActive())

    def test_title_click_opens_library_selects_video_and_clears_filters(self) -> None:
        """Navigate to the exact upload without automatically starting work.

        Example: a previous search cannot hide the title clicked in a balloon.
        """

        videos = self._discover()
        self._service.check_all()
        self._window._ui.header.search.setText("no matches")
        self._window._video_view_changed(int(views.VideoView.WATCHED))
        self._notifier.add(videos)
        self._notifier._show_pending()
        self._notifier._balloon._videos.anchorClicked.emit(QtCore.QUrl("aaaaaaaaaaa"))
        self.assertTrue(self._window.isVisible())
        self.assertEqual(self._window._filter_key, ("pinned", None))
        self.assertEqual(self._window._ui.header.search.text(), "")
        self.assertEqual(self._window._selected_record().meta.identity.video_id, "aaaaaaaaaaa")
        self.assertFalse(self._window._busy)
        self.assertFalse(self._notifier._balloon.isVisible())

    @mock.patch("lexifluent.library_settings.startup.is_enabled", return_value=False)
    def test_settings_save_reload_and_disabled_controls(self, _startup) -> None:
        """Persist every tuning control and apply deactivation immediately.

        Example: reopening Settings retains a two-minute grouping delay.
        """

        window = self._window
        tabs = window._workspace_tabs
        window.hide()
        balloon = self._notifier._balloon
        settings = next(button for button in balloon.findChildren(QtWidgets.QPushButton) if button.text() == "Settings…")
        settings.click()
        page = window._workspaces.currentWidget()
        self.assertEqual(tabs.tabText(tabs.currentIndex()), "Settings")
        self.assertIs(page.window(), window)
        self.assertTrue(page.isVisible())
        buttons = page.findChild(QtWidgets.QDialogButtonBox)
        enabled = page.findChild(QtWidgets.QCheckBox, "notifyEnabled")
        delay = page.findChild(QtWidgets.QSpinBox, "notifyDelay")
        starting_delay = delay.value()
        delay.setValue(starting_delay + 1)
        tabs.setCurrentIndex(0)
        app_menu = window.menuBar().actions()[0].menu()
        next(action for action in app_menu.actions() if action.text() == "Settings…").trigger()
        self.assertIs(window._workspaces.currentWidget(), page)
        self.assertEqual(delay.value(), starting_delay + 1)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).click()
        self.assertEqual(delay.value(), starting_delay)

        delay.setValue(120)
        page.findChild(QtWidgets.QSpinBox, "notifyDuration").setValue(0)
        page.findChild(QtWidgets.QCheckBox, "notifyOnlyHidden").setChecked(True)
        enabled.setChecked(False)
        self.assertFalse(delay.isEnabled())
        page.findChild(QtWidgets.QSpinBox, "practiceSnoozeHours").setValue(6)
        page.findChild(QtWidgets.QCheckBox, "practiceReminderEnabled").setChecked(False)
        self.assertFalse(page.findChild(QtWidgets.QSpinBox, "practiceSnoozeHours").isEnabled())
        with mock.patch.object(self._service, "reload_clients"):
            buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Save).click()
        self.assertIs(window._workspaces.currentWidget(), page)
        prefs = notifications.NotificationPrefs(False, 120, 0, True)
        practice_prefs = reminders.ReminderPrefs(False, 6)
        self.assertEqual(notifications.NotificationPrefs.load(self._service.db), prefs)
        self.assertEqual(self._notifier._prefs, prefs)
        self.assertEqual(reminders.ReminderPrefs.load(self._service.db), practice_prefs)
        self.assertEqual(self._notifier._practice._prefs, practice_prefs)
        self._service.db.set_setting("notify_delay_seconds", "broken")
        self._service.db.set_setting("notify_duration_seconds", "999999999")
        loaded = notifications.NotificationPrefs.load(self._service.db)
        self.assertEqual(loaded.delay_seconds, 30)
        self.assertEqual(loaded.duration_seconds, 600)

    def test_trace_provider_attempt(self) -> None:
        """Forward a worker request to both views without exposing its payload or credentials."""
        from lexifluent import ai_http

        trace = self._window._ui.trace
        req = ai_http.Request("https://example.org/private", "Groq", "private-key", b"private prompt",
                              work=ai_http.Work(model="example-model"))
        with mock.patch.object(ai_http, "_read", return_value=b'{"text":"private reply"}') as read:
            worker = threading.Thread(target=req.send, kwargs=dict(timeout=5, retries=0))
            worker.start()
            worker.join(5)
            read.assert_called_once()
        expected = "AI → Text generation · Groq · example-model"
        self._wait_for(lambda: expected in trace.page.output.toPlainText())
        line = next(row for row in trace._output.toPlainText().splitlines() if expected in row)
        self.assertNotIn("private", line)

    def test_trace_tab_shares_dock_history(self) -> None:
        """Verify both views see past and live messages, e.g. after clearing the tab."""
        window = self._window
        trace = window._ui.trace
        trace.append_message("before opening")
        tabs = window._workspace_tabs
        idx = next(i for i in range(tabs.count()) if tabs.tabText(i) == "Activity trace")
        tabs.setCurrentIndex(idx)
        self.assertIs(window._workspaces.currentWidget(), trace.page)
        self.assertIn("before opening", trace.page.output.toPlainText())
        trace.toggleViewAction().trigger()
        trace.append_message("live message")
        self.assertIn("live message", trace.page.output.toPlainText())
        trace.page.output.clear()
        self.assertEqual(trace._output.toPlainText(), "")

    def test_workspace_tabs_keep_catalog_and_practice_state_in_one_window(self) -> None:
        """Open Activity from the tray, then switch tabs without recounting the open quiz question."""

        window = self._window
        search = window._ui.header.search
        search.setText('Beta')
        self.assertIsNone(window._practice)
        practice_fixtures.seed(self._service.db)
        self._notifier.check_practice()
        self.assertTrue(self._notifier._balloon.isVisible())
        activity = next(action for action in window._tray_menu.actions() if action.text() == "Practice activity…")
        activity.trigger()
        self._wait_for(lambda: window._practice is not None)
        self.assertFalse(self._notifier._balloon.isVisible())
        self.assertGreater(float(self._service.db.setting("practice_snooze_until", "0")), time.time() + 11 * 3600)
        view = window._practice
        self.assertIs(view.window(), window)
        self.assertIs(window._workspaces.currentWidget(), view)
        engine = practice_service.PracticeService(self._service.db, practice_fixtures.FakeGenerator())
        page = library_practice.Page.WORD_TO_REFERENCE
        quiz = view._panels[page]
        quiz._engine = engine
        quiz._controls.fields["count"].setValue(3)
        self.assertEqual(view._tabs.currentIndex(), library_practice.Page.ACTIVITY)
        self.assertIsNone(self._service.db.practice.active())
        self.assertTrue(window.isVisible())
        view._nav._buttons.button(page).click()
        self._wait_for(lambda: quiz._current is not None)
        question = quiz._current['id']
        modifiers = QtCore.Qt.KeyboardModifier.ControlModifier | QtCore.Qt.KeyboardModifier.ShiftModifier
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_F, modifiers)
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_Escape)
        self.assertFalse(view.isVisible())
        self.assertTrue(search.isVisible())
        self.assertEqual(search.text(), 'Beta')
        self.assertFalse(window._practice_in_foreground())

        tabs = window._workspace_tabs
        QtTest.QTest.mouseClick(tabs, QtCore.Qt.MouseButton.LeftButton, pos=tabs.tabRect(2).center())
        self.assertIs(window._practice, view)
        self.assertIs(window._workspaces.currentWidget(), view)
        self.assertEqual(view._tabs.currentIndex(), page)
        self.assertEqual(quiz._current['id'], question)
        self.assertEqual(practice_stats.snapshot(self._service.db)['totals']['shown'], 1)
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_Escape)
        QtTest.QTest.keyClick(search, QtCore.Qt.Key.Key_R, modifiers)
        self.assertTrue(view.isVisible())

        window.showMaximized()
        self._app.processEvents()
        window.hide()
        activity.trigger()
        self.assertTrue(window.isVisible())
        self.assertTrue(window.isMaximized())
        self.assertIs(window._practice, view)
        self.assertEqual(view._tabs.currentIndex(), library_practice.Page.ACTIVITY)

    def test_clicking_practice_reminder_opens_the_saved_full_practice_mode(self) -> None:
        """Route reminder text to the sequence cursor rather than the manually last used tab."""

        db = self._service.db
        practice_fixtures.seed(db)
        db.set_setting('practice_last_track', 'verb')
        db.set_setting('practice_sequence', json.dumps({'completed': 1, 'skipped': 0}))
        self._notifier.check_practice()
        balloon = self._notifier._balloon
        self.assertTrue(balloon.isVisible())
        with mock.patch.object(library_practice.library_word_quiz.WordQuiz, 'activate'), \
             mock.patch.object(library_practice.library_word_quiz.WordQuiz, 'enter_sequence'):
            QtTest.QTest.mouseClick(balloon._practice._message, QtCore.Qt.MouseButton.LeftButton)
            self._app.processEvents()
        view = self._window._practice
        self.assertIs(view.window(), self._window)
        self.assertFalse(balloon.isVisible())
        self.assertEqual(view._tabs.currentIndex(), library_practice.Page.WORD_TO_LEARNING)
        self.assertIn(f'2/{len(practice_tracks.for_pair(db.pair))}', view._sequence._status.text())
        self.assertIsNone(db.practice.last_answer(time.time()))

    def test_vocabulary_tab_can_open_before_practice_and_keep_its_selection(self) -> None:
        """Exercise both lazy tabs and keep the chosen occurrence when returning via the shortcut."""

        practice_fixtures.seed(self._service.db)
        window = self._window
        tabs = window._workspace_tabs
        window.show()
        self._app.processEvents()
        self.assertEqual([tabs.tabText(idx) for idx in range(3)], ['YouTube Library', 'Vocabulary', 'Practice'])
        self.assertIsNone(window._vocabulary)
        QtTest.QTest.mouseClick(tabs, QtCore.Qt.MouseButton.LeftButton, pos=tabs.tabRect(1).center())
        view = window._vocabulary
        self.assertIs(view.window(), window)
        view._search.setText('liep')
        view._words.selectRow(0)
        selected = view._selected_event()['id']
        self.assertTrue(view._timer.isActive())
        self.assertFalse(window._practice_in_foreground())

        activity = next(action for action in window._tray_menu.actions() if action.text() == 'Practice activity…')
        activity.trigger()
        self._wait_for(lambda: window._practice is not None)
        self.assertIs(window._workspaces.currentWidget(), window._practice)
        self.assertEqual(tabs.tabText(tabs.currentIndex()), 'Practice')
        self.assertFalse(view._timer.isActive())
        modifiers = QtCore.Qt.KeyboardModifier.ControlModifier | QtCore.Qt.KeyboardModifier.ShiftModifier
        QtTest.QTest.keyClick(window._practice, QtCore.Qt.Key.Key_W, modifiers)
        self.assertIs(window._workspaces.currentWidget(), view)
        self.assertEqual(tabs.tabText(tabs.currentIndex()), 'Vocabulary')
        self.assertTrue(view._timer.isActive())
        self.assertEqual(view._search.text(), 'liep')
        self.assertEqual(view._selected_event()['id'], selected)
        QtTest.QTest.keyClick(view, QtCore.Qt.Key.Key_F, QtCore.Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(view._search.hasFocus())
        QtTest.QTest.keyClick(view._search, QtCore.Qt.Key.Key_Escape)
        self.assertTrue(window._ui.catalog.table.isVisible())

    def test_large_batch_is_scrollable_and_keeps_all_titles(self) -> None:
        """Keep the entire list accessible instead of truncating a native toast.

        Example: the last of fifty titles is still present below the scrollbar.
        """

        snapshot = self._snapshots[self._channels[0].url]
        videos = [_meta(f"{idx:011d}", snapshot.title) for idx in range(50)]
        self._snapshots[snapshot.url] = snapshot._replace(videos=videos)
        self._service.check_all(videos_discovered=self._notifier.add)
        self._notifier._show_pending()
        self._app.processEvents()
        balloon = self._notifier._balloon
        self.assertIn("50 new videos", balloon._heading.text())
        self.assertIn("News <00000000049>", balloon._videos.toPlainText())
        self.assertGreater(balloon._videos.verticalScrollBar().maximum(), 0)
        self.assertLessEqual(balloon.height(), 440)
        self.assertLessEqual(balloon.width(), 440)

    def test_popup_stays_on_monitor_for_each_taskbar_edge_and_fallback(self) -> None:
        """Fit tray balloons to usable monitor bounds, including negative coordinates.

        Example: a left-side second monitor never sends the balloon off screen.
        """

        available = QtCore.QRect(-1920, 40, 1920, 1000)
        anchors = (
            QtCore.QRect(-40, 1040, 24, 24), QtCore.QRect(-40, 0, 24, 24),
            QtCore.QRect(-1944, 40, 24, 24), QtCore.QRect(0, 40, 24, 24), QtCore.QRect(),
        )
        for anchor in anchors:
            with self.subTest(anchor=anchor):
                rect = library_balloon.popup_rect(anchor, available, QtCore.QSize(440, 360))
                self.assertTrue(available.contains(rect))


if __name__ == "__main__":
    unittest.main()
