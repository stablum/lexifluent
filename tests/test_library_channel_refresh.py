"""Verify committed channel results reach Qt before the whole check finishes.

Example: `python -m unittest tests.test_library_channel_refresh` uses gated feeds.
"""

from __future__ import annotations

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
from PySide6 import QtWidgets  # noqa: E402

import lexifluent  # noqa: E402
from lexifluent import i18n  # noqa: E402
from lexifluent import library_feed  # noqa: E402
from lexifluent import library_gui  # noqa: E402
from lexifluent import library_lookups  # noqa: E402
from lexifluent import library_model  # noqa: E402
from lexifluent import library_service  # noqa: E402
from lexifluent import library_types as types  # noqa: E402
from lexifluent import library_views as views  # noqa: E402
from lexifluent import library_widgets  # noqa: E402
from lexifluent import library_workers  # noqa: E402
from lexifluent import task_cancel  # noqa: E402


def _meta(video_id: str, published_at: int) -> types.VideoMeta:
    """Build sortable remote news entries without network or file dependencies.

    Example: a newer publication sorts above the existing browsing anchor.
    """

    ident = types.VideoIdentity(video_id, f"https://youtu.be/{video_id}", f"News {video_id}")
    origin = types.VideoOrigin("Alpha", "UC-alpha", published_at)
    details = types.VideoDetails(90, None, "", None, "not_live")
    return types.VideoMeta(ident, origin, details)


class ChannelWindowCase(unittest.TestCase):
    """Open a real window over two subscriptions whose lookups a test can hold.

    Example: `test_library_lookups` downloads a video of Alpha while Beta is being checked.
    """

    @classmethod
    def setUpClass(cls) -> None:
        """Keep one application for queued cross-thread catalog signals.

        Example: native button clicks dispatch workers into the production pool.
        """

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Seed two subscriptions and enough rows to verify stable scrolling.

        Example: Alpha already has history while Beta has not been initialized.
        """

        self._tmp = tempfile.TemporaryDirectory()
        self._feed = mock.Mock()
        self._service = library_service.LibraryService(
            Path(self._tmp.name), {"python": Path(sys.executable)}, feed=self._feed,
        )
        db = self._service.db
        self._alpha = db.add_channel("https://youtube.com/@alpha/videos", "Alpha", False)
        self._beta = db.add_channel("https://youtube.com/@beta/videos", "Beta", False)
        self._old = [_meta(f"{idx:011d}", idx + 100) for idx in range(60)]
        self._snapshots = {
            self._alpha.url: types.ChannelSnapshot(
                self._alpha.url, "UC-alpha", "Alpha", self._old, True,
            ),
            self._beta.url: types.ChannelSnapshot(
                self._beta.url, "UC-beta", "Beta", [_meta("bbbbbbbbbbb", 2000)], True,
            ),
        }
        db.store_snapshot(self._alpha.channel_id, self._snapshots[self._alpha.url])
        self._snapshots[self._alpha.url] = self._snapshots[self._alpha.url]._replace(
            videos=[_meta("aaaaaaaaaaa", 1000), *self._old],
        )
        self._feed.channel.side_effect = lambda url, _policy, _known: self._snapshots[url]
        self._release = threading.Event()
        self._window = library_gui.LibraryWindow(self._service)
        self._startup_scan_scheduled = self._window._media_timer.isActive()
        self._window._media_timer.stop()
        self._window._timer.stop()
        self._window._metadata_timer.stop()
        self._window.resize(1050, 650)
        self._window.show()
        self._app.processEvents()

    def tearDown(self) -> None:
        """Release gated workers before destroying their window and catalog.

        Example: even a failed assertion cannot leave Beta blocking a Qt pool.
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

    def _gate_beta(self) -> threading.Event:
        """Hold Beta's lookup until `_release` is set; the returned event tells that it has begun.

        Example: Alpha's results are saved while the same check still waits for Beta.
        """

        entered = threading.Event()

        def fetch(url: str, _policy: object, _known: set[str]) -> types.ChannelSnapshot:
            """Notice a requested stop like the real feed does, e.g. after pressing Stop check."""

            if url == self._beta.url:
                entered.set()
                self._release.wait(5)
                task_cancel.current().checkpoint()
            return self._snapshots[url]

        self._feed.channel.side_effect = fetch
        return entered

    def _wait_for(self, predicate: Callable[[], bool]) -> None:
        """Process real GUI events until a bounded worker observation succeeds.

        Example: wait for a visible new row while another lookup is gated.
        """

        deadline = time.monotonic() + 5
        while not predicate() and time.monotonic() < deadline:
            self._app.processEvents()
            time.sleep(0.01)
        self.assertTrue(predicate())

    def _visible_ids(self) -> set[str]:
        """Read displayed records through the production proxy model.

        Example: a scoped refresh must not leak Beta's videos into Alpha.
        """

        proxy = self._window._ui.catalog.proxy
        return {
            proxy.index(row, 0).data(QtCore.Qt.ItemDataRole.UserRole).meta.identity.video_id
            for row in range(proxy.rowCount())
        }

    def _channel_item(self, channel_id: int) -> QtWidgets.QListWidgetItem:
        """Find the current sidebar row after a catalog or pin-state rebuild.

        Example: a channel's activity stays attached to its ID rather than title.
        """

        channels = self._window._ui.catalog.channels
        return next(
            channels.item(row) for row in range(channels.count())
            if channels.item(row).data(QtCore.Qt.ItemDataRole.UserRole) == ("channel", channel_id)
        )


class ChannelRefreshTests(ChannelWindowCase):
    """Exercise actual SQLite commits, workers, widgets, and cancellation.

    Example: pause Beta's lookup and inspect Alpha's already visible results.
    """

    def test_upgrade_refreshes_cached_titles_before_next_scheduled_check(self) -> None:
        """Replace an English title on startup even when the previous scan just ran."""

        db = self._service.db
        db.set_setting("last_check_at", int(time.time()))
        self._window._schedule_next(initial=True)
        self.assertEqual(self._window._timer.interval(), 1000)
        self._window._timer.stop()
        old = self._old[0]
        updated = old._replace(identity=old.identity._replace(title="Vandaag"))
        self._snapshots[self._alpha.url] = self._snapshots[self._alpha.url]._replace(videos=[updated])
        trace = []
        self._service.check_all(trace.append)
        self.assertIn("YouTube locale requested: nl · saved titles changed: 1", "\n".join(trace))
        self._window.refresh()
        self.assertEqual(self._window._ui.catalog.model.title_for(old.identity.video_id), "Vandaag")
        self._window._schedule_next(initial=True)
        self.assertGreater(self._window._timer.interval(), 1000)

    def test_add_button_validates_and_reveals_one_video(self) -> None:
        """Paste a single video from a filtered catalog, e.g. while viewing Alpha's issues."""

        window = self._window
        meta = _meta("aaaaaaaaaaa", 1)
        self._feed.video_info.return_value = types.VideoInfo(meta, {"id": meta.identity.video_id})
        window._ui.catalog.channels.setCurrentItem(self._channel_item(self._alpha.channel_id))
        window._ui.header.search.setText("unrelated")
        window._video_view_changed(int(views.VideoView.ISSUES))
        observations = []

        def paste() -> None:
            """Use the actual dialog controls, e.g. correct a playlist link before submission."""

            dialog = self._app.activeModalWidget()
            dialog._url.setText("https://youtube.com/playlist?list=PL123")
            dialog.accept()
            observations.append(dialog.isVisible() and dialog._notice.isVisible())
            dialog._url.setText("https://youtu.be/aaaaaaaaaaa?t=42")
            dialog.accept()

        QtCore.QTimer.singleShot(0, paste)
        self._add_button().click()
        self.assertEqual(observations, [True])
        self._wait_for(lambda: not window._lookup_tasks)
        self.assertEqual(self._visible_ids(), {"aaaaaaaaaaa"})
        self.assertEqual(window._selected_record().meta.identity.video_id, "aaaaaaaaaaa")
        self.assertEqual(window._ui.catalog.proxy.facet_counts()[views.VideoView.AVAILABLE], 1)
        self.assertEqual(self._service.db.jobs.all(), [])
        self._feed.channel.assert_not_called()
        window._ui.catalog.channels.setCurrentRow(0)
        self.assertEqual(len(self._visible_ids()), 61)

    def test_add_button_tracks_a_pasted_channel(self) -> None:
        """Subscribe through the same button as single videos, e.g. from a link to a channel's playlists."""

        window = self._window
        url = "https://www.youtube.com/@gamma/videos"
        self._snapshots[url] = types.ChannelSnapshot(url, "UC-gamma", "Gamma", [_meta("ggggggggggg", 3000)], True)

        def paste() -> None:
            """Request future downloads in the form that also accepts videos."""

            dialog = self._app.activeModalWidget()
            dialog._url.setText("https://youtube.com/@gamma/playlists")
            dialog._download.setChecked(True)
            dialog.accept()

        QtCore.QTimer.singleShot(0, paste)
        self._add_button().click()
        self._wait_for(lambda: not window._lookup_tasks)
        channel = next(c for c in self._service.db.channels() if c.url == url)
        self.assertEqual((channel.title, channel.auto_download), ("Gamma", True))
        self.assertEqual(window._filter_key, ("channel", channel.channel_id))
        self.assertEqual(self._visible_ids(), {"ggggggggggg"})
        self._feed.video_info.assert_not_called()

    def test_add_dialog_explains_each_address_and_resets_the_other_option(self) -> None:
        """Keep a video's download choice from subscribing to downloads after the link changes."""

        kind = library_widgets.SourceKind
        dialog = library_widgets.AddSourceDialog(self._window)
        self.assertTrue(dialog._notice.isHidden() and dialog._download.isHidden())
        links = {
            "aaaaaaaaaaa": (kind.VIDEO, "aaaaaaaaaaa"),
            "youtube.com/watch?v=bbbbbbbbbbb&ab_channel=Beta": (kind.VIDEO, "bbbbbbbbbbb"),
            " @beta ": (kind.CHANNEL, "https://www.youtube.com/@beta/videos"),
            "youtube.com/shorts/ccccccccccc": (kind.VIDEO, "ccccccccccc"),
        }
        for link, (source, address) in links.items():
            with self.subTest(link=link):
                previous = dialog._download.text()
                dialog._url.setText(link)
                self.assertEqual(dialog._notice.text(), source.effect)
                self.assertEqual(dialog._download.text(), source.option)
                self.assertFalse(dialog._notice.isHidden() or dialog._download.isHidden())
                self.assertEqual(dialog._download.isChecked(), previous == source.option)
                dialog._download.setChecked(True)
                self.assertEqual(dialog.values(), (source, address, True))
        dialog._url.setText("https://vimeo.com/@beta")
        self.assertTrue(dialog._notice.isHidden() and dialog._download.isHidden())

    def test_add_dialog_shows_whole_explanations_in_every_language(self) -> None:
        """Leave room for text that wraps after opening, e.g. the two-line channel notice."""

        self.addCleanup(i18n.configure, i18n.language())
        for language in i18n.LANGUAGES:
            i18n.configure(language)
            for text in ("aaaaaaaaaaa", "@beta", "not an address"):
                with self.subTest(language=language, text=text):
                    dialog = library_widgets.AddSourceDialog(self._window)
                    dialog.show()
                    dialog._url.setText(text)
                    if dialog._found is None:
                        dialog.accept()
                    self._app.processEvents()
                    notice = dialog._notice
                    self.assertGreaterEqual(notice.height(), notice.heightForWidth(notice.width()))
                    dialog.close()

    def test_add_from_video_menu_dispatches_one_requested_download(self) -> None:
        """Check the opt-in path through the CLI boundary, e.g. a playlist watch link."""

        window = self._window
        menu = next(action.menu() for action in window.menuBar().actions() if action.text() == "Video")
        add = next(action for action in menu.actions() if action.text() == "Add video…")
        video_id = "ccccccccccc"
        url = f"https://www.youtube.com/watch?v={video_id}"
        document = {"id": video_id, "title": "Lecture"}
        self._feed.video_info.return_value = types.VideoInfo(library_feed.video_meta(document), document)

        def submit() -> None:
            """Choose immediate processing in the same form used by the sidebar."""

            dialog = self._app.activeModalWidget()
            dialog._url.setText(url + "&list=PL123")
            dialog._download.setChecked(True)
            dialog.accept()

        with mock.patch.object(self._service._downloader, "_run") as run:
            QtCore.QTimer.singleShot(0, submit)
            add.trigger()
            self._wait_for(lambda: not window._lookup_tasks and not window._busy)
        self._feed.video_info.assert_called_once_with(url)
        for call in run.call_args_list:
            record, cmd, *_ = call.args
            self.assertEqual(record.meta.identity.video_id, video_id)
            self.assertEqual(cmd[cmd.index("--url") + 1], url)
            self.assertIn("--no-play", cmd)
        self.assertEqual(["--download-only" in call.args[1] for call in run.call_args_list], [True, False])
        self.assertEqual(self._service.db.jobs.all(), [])

    def test_desktop_window_and_tray_use_the_app_name(self) -> None:
        """Show lexifluent in the app chrome and keep the catalog tab explicit."""

        window = self._window
        self.assertEqual(window.windowTitle(), f"lexifluent v{lexifluent.__version__}")
        self.assertEqual(window.menuBar().actions()[0].text(), "lexifluent")
        self.assertEqual(window._tray.toolTip(), "lexifluent")
        self.assertEqual(window._tray_menu.actions()[0].text(), "Open lexifluent")
        self.assertEqual(window._workspace_tabs.tabText(0), "YouTube Library")

    def _add_button(self) -> QtWidgets.QPushButton:
        """Find the sidebar's only way to grow the library, e.g. to click it like a user."""

        buttons = self._window.findChildren(QtWidgets.QPushButton)
        return next(button for button in buttons if button.text() == "+  Add")

    def test_startup_scan_runs_after_window_construction_on_worker(self) -> None:
        """Keep the window responsive while the initial local reconciliation waits.

        Example: a large metadata archive cannot delay the first visible catalog.
        """

        entered = threading.Event()
        threads = []

        def scan(_report: object) -> int:
            """Gate initial indexing without stalling the Qt event thread.

            Example: emulate slow file reads while the existing catalog is browsable.
            """

            threads.append(QtCore.QThread.currentThread())
            entered.set()
            self._release.wait(5)
            return 0

        self.assertTrue(self._startup_scan_scheduled)
        with mock.patch.object(self._service, "scan_local", side_effect=scan):
            self._window._media_timer.start(0)
            self._wait_for(entered.is_set)
            self.assertTrue(self._window.isVisible())
            self._window._ui.header.search.setText("News")
            self.assertEqual(len(self._visible_ids()), 60)
            self.assertNotEqual(threads[0], self._app.thread())
            self._release.set()
            self._wait_for(lambda: not self._window._media_active)

    def test_each_notification_follows_commit_and_precedes_next_lookup(self) -> None:
        """Expose only committed channel results before moving to another feed.

        Example: Alpha's new video exists when Beta has not been requested yet.
        """

        observed = []

        def changed() -> None:
            """Record durable catalog state at each channel completion boundary.

            Example: a reader opens its own SQLite connection after the commit.
            """

            ids = {record.meta.identity.video_id for record in self._service.db.videos()}
            observed.append((self._feed.channel.call_count, ids))

        self.assertEqual(self._service.check_all(channel_checked=changed), 0)
        self.assertEqual([count for count, _ids in observed], [1, 2])
        self.assertIn("aaaaaaaaaaa", observed[0][1])
        self.assertNotIn("bbbbbbbbbbb", observed[0][1])
        self.assertIn("bbbbbbbbbbb", observed[1][1])

    def test_check_now_refreshes_on_gui_thread_while_next_channel_waits(self) -> None:
        """Display new results without finishing the batch or losing browsing state.

        Example: a scrolled Alpha news view stays anchored after a newer upload arrives.
        """

        entered = self._gate_beta()
        ui = self._window._ui.catalog
        self._window._filter_key = ("channel", self._alpha.channel_id)
        self._window._refresh_channels()
        self._window._ui.header.search.setText("News")
        self._window._video_view_changed(int(views.VideoView.AVAILABLE))
        ui.table.selectRow(20)
        ui.table.verticalScrollBar().setValue(10)
        ui.table.horizontalScrollBar().setValue(200)
        self._app.processEvents()
        selected_id = self._window._selected_record().meta.identity.video_id
        top = ui.table.indexAt(QtCore.QPoint(0, 0))
        anchor_id = top.data(QtCore.Qt.ItemDataRole.UserRole).meta.identity.video_id
        scroll_x = ui.table.horizontalScrollBar().value()
        threads = []
        ui.model.modelReset.connect(lambda: threads.append(QtCore.QThread.currentThread()))

        self._window._ui.header.check.click()
        self._wait_for(lambda: entered.is_set() and "aaaaaaaaaaa" in self._visible_ids())

        self.assertFalse(self._window._busy)
        self.assertNotIn("bbbbbbbbbbb", self._visible_ids())
        self.assertEqual(self._window._filter_key, ("channel", self._alpha.channel_id))
        self.assertEqual(self._window._ui.header.search.text(), "News")
        self.assertEqual(ui.proxy.view, views.VideoView.AVAILABLE)
        self.assertEqual(ui.proxy.sortColumn(), library_model.PUBLISHED_COLUMN)
        self.assertEqual(ui.proxy.sortOrder(), QtCore.Qt.SortOrder.DescendingOrder)
        self.assertEqual(ui.proxy.facet_counts()[views.VideoView.ALL], 61)
        self.assertEqual(self._window._selected_record().meta.identity.video_id, selected_id)
        top = ui.table.indexAt(QtCore.QPoint(0, 0))
        self.assertEqual(top.data(QtCore.Qt.ItemDataRole.UserRole).meta.identity.video_id, anchor_id)
        self.assertEqual(ui.table.horizontalScrollBar().value(), scroll_x)
        self.assertTrue(threads)
        self.assertTrue(all(thread == self._app.thread() for thread in threads))
        self.assertEqual(self._window._ui.header.check.text(), "■  Stop check")
        self.assertTrue(self._window._ui.header.check.isEnabled())
        self.assertTrue(self._window._ui.header.cancel.isHidden())
        channels = ui.channels
        active_item = self._channel_item(self._beta.channel_id)
        self.assertIn("Checking…", active_item.text())
        self.assertFalse(active_item.icon().isNull())
        self.assertNotIn("Checking…", self._channel_item(self._alpha.channel_id).text())
        icon_key = active_item.icon().cacheKey()
        self._wait_for(lambda: active_item.icon().cacheKey() != icon_key)
        self._service.db.set_channel_pinned(self._beta.channel_id, True)
        self._window.refresh()
        self.assertIn("Checking…", self._channel_item(self._beta.channel_id).text())
        self.assertEqual(self._window._filter_key, ("channel", self._alpha.channel_id))
        self._release.set()
        self._wait_for(lambda: self._window._check_task is None)
        self.assertEqual(self._window._ui.header.check.text(), "↻  Check now")
        self.assertIsNotNone(self._service.db.video("bbbbbbbbbbb"))
        self.assertNotIn("Checking…", self._channel_item(self._beta.channel_id).text())
        self.assertTrue(self._channel_item(self._beta.channel_id).icon().isNull())
        self.assertFalse(channels._timer.isActive())

    def test_failed_channel_publishes_warning_and_preserves_existing_history(self) -> None:
        """Refresh saved errors after a failed lookup while continuing the batch.

        Example: Alpha's feed fails, but its old videos remain and Beta still appears.
        """

        self._feed.channel.side_effect = [RuntimeError("Offline"), self._snapshots[self._beta.url]]
        observed = []

        def changed() -> None:
            """Observe errors through fresh database reads at the completion boundary.

            Example: Alpha's warning is committed before Beta starts.
            """

            observed.append(self._service.db.channel(self._alpha.channel_id).last_error)

        self.assertEqual(self._service.check_all(channel_checked=changed), 0)
        self.assertEqual(observed, ["Offline", "Offline"])
        self.assertTrue(self._service.needs_title_refresh())
        self.assertIsNotNone(self._service.db.video(self._old[0].identity.video_id))
        self.assertIsNotNone(self._service.db.video("bbbbbbbbbbb"))

    def test_cancelled_check_keeps_visible_results_from_completed_channels(self) -> None:
        """Stop a later lookup without rolling back an earlier channel's visible rows.

        Example: stopping at Beta keeps Alpha's newly discovered upload in the table.
        """

        entered = self._gate_beta()
        self._window._ui.header.check.click()
        self._wait_for(lambda: entered.is_set() and "aaaaaaaaaaa" in self._visible_ids())
        self._window._ui.header.check.click()
        self.assertFalse(self._window._ui.header.check.isEnabled())
        self._release.set()
        self._wait_for(lambda: self._window._check_task is None)
        self.assertIn("aaaaaaaaaaa", self._visible_ids())
        self.assertNotIn("bbbbbbbbbbb", self._visible_ids())
        self.assertIsNone(self._service.db.channel(self._beta.channel_id).last_error)
        self.assertEqual(self._service.db.setting("last_check_at", "0"), "0")
        self.assertTrue(self._service.needs_title_refresh())
        self.assertNotIn("Checking…", self._channel_item(self._beta.channel_id).text())
        self.assertFalse(self._window._ui.catalog.channels._timer.isActive())

    def test_first_lookup_waits_for_worker_slot_and_clears_failed_activity(self) -> None:
        """Show activity only while a queued subscription is actually being checked.

        Example: a third new channel waits behind two others and returns to its warning on failure.
        """

        occupied = threading.Barrier(library_lookups.WORKERS + 1)
        entered = threading.Event()
        finish_lookup = threading.Event()
        task = library_workers.ChannelCheckTask(self._service, self._beta.channel_id)

        def occupy(_report: object) -> None:
            """Hold one lookup worker before the new subscription lookup begins.

            Example: model a check of all channels.
            """

            occupied.wait(5)
            self._release.wait(5)

        def fail(_url: str, _policy: object, _known: set[str]) -> None:
            """Gate a failing lookup so its visible activity can be inspected.

            Example: YouTube goes offline while resolving the channel title.
            """

            entered.set()
            finish_lookup.wait(5)
            raise RuntimeError("Offline")

        self._feed.channel.side_effect = fail
        for _ in range(library_lookups.WORKERS):
            self._window._lookup_pool.start(library_workers.BackgroundTask(occupy))
        occupied.wait(5)
        self._window._queue_addition("Adding Beta…", task)
        self.assertNotIn("Checking…", self._channel_item(self._beta.channel_id).text())
        self._release.set()
        try:
            self._wait_for(
                lambda: entered.is_set() and "Checking…" in self._channel_item(self._beta.channel_id).text()
            )
        finally:
            finish_lookup.set()
        self._wait_for(lambda: not self._window._lookup_tasks)
        item = self._channel_item(self._beta.channel_id)
        self.assertNotIn("Checking…", item.text())
        self.assertIn("!", item.text())
        self.assertIn("Something went wrong", item.toolTip())
        self.assertFalse(self._window._ui.catalog.channels._timer.isActive())

    def test_refresh_at_top_exposes_new_uploads_without_scrolling_to_selection(self) -> None:
        """Keep the newest uploads visible when the user is browsing the top.

        Example: an older selected row cannot pull the viewport away from a new upload.
        """

        ui = self._window._ui.catalog
        ui.table.selectRow(20)
        ui.table.verticalScrollBar().setValue(0)
        self._service.check_all()
        self._window.refresh()
        self._app.processEvents()
        self.assertEqual(ui.table.verticalScrollBar().value(), 0)
        top = ui.table.indexAt(QtCore.QPoint(0, 0))
        self.assertEqual(top.data(QtCore.Qt.ItemDataRole.UserRole).meta.identity.video_id, "bbbbbbbbbbb")


if __name__ == "__main__":
    unittest.main()
