"""Runtime mixin for playback, tray lifetime, and shutdown.

Example: `LibraryWindow(WindowRuntimeMixin, QMainWindow)` reuses this policy.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_window_menus
from lexifluent import library_workers
from lexifluent import playback_progress


class WindowRuntimeMixin(library_window_menus.MenusMixin):
    """Separate asynchronous runtime behavior from GUI layout; `library_lanes` owns the heavy video work.

    Example: `LibraryWindow` mixes this concern into the native main window.
    """

    def _run_playback(
        self,
        label: str,
        fn: Callable[[Callable[[str], None]], Any],
        finished: Callable[[object], None] | None = None,
    ) -> None:
        """Launch mpv outside the serialized compute and network lane.

        Example: _run_playback("Opening mpv…", service.play) works during Whisper.
        """

        task = library_workers.BackgroundTask(fn)
        task_id = id(task)
        self._playback_tasks[task_id] = task
        self._notifications.check_practice()
        self._ui.trace.append_message(f"▶ {label}")
        if not self._busy:
            self.statusBar().showMessage(label)

        def done(result: object) -> None:
            """Release one player worker after its visible mpv process exits.

            Example: closing mpv invokes done(None) and refreshes watched state.
            """

            self._playback_tasks.pop(task_id, None)
            self._notifications.check_practice()
            self._ui.trace.append_message(f"✓ {label}")
            if not self._busy:
                self.statusBar().showMessage(i18n.tr('Ready'), 3_000)
            if finished:
                finished(result)

        def failed(message: str, trace: str) -> None:
            """Expose a playback-only failure without disturbing active work.

            Example: missing mpv opens a non-blocking error while Whisper continues.
            """

            self._playback_tasks.pop(task_id, None)
            self._report_failure(label, message, trace, heading=i18n.tr('Playback failed'))

        task.signals.progress.connect(self._report_playback)
        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)
        self._playback_pool.start(task)

    def _report_playback(self, message: str) -> None:
        """Update watched state without overwriting an active pipeline stage.

        Example: mpv progress updates its row while translation remains in the status bar.
        """

        if watched := playback_progress.parse(message):
            self._show_watched_progress(watched, update_status=not self._busy)
            return
        if not self._busy:
            self.statusBar().showMessage(message)
        self._ui.trace.append_message(i18n.tr('Playback · {message}', message=message))

    def _show_watched_progress(
        self,
        watched: playback_progress.Update,
        *,
        update_status: bool,
    ) -> None:
        """Render one mpv observation with optional status-bar ownership.

        Example: concurrent playback updates its row without hiding Whisper's label.
        """

        became_watched = self._ui.catalog.model.set_watched_progress(watched)
        title = self._ui.catalog.model.title_for(watched.video_id)
        fraction = playback_progress.fraction(watched)
        label = i18n.tr('Watched') if watched.completed else i18n.tr('Watching · {fraction:.0%}', fraction=fraction)
        if update_status:
            self.statusBar().showMessage(f"{label} · {title}")
        if became_watched:
            self._ui.trace.append_message(i18n.tr('◆ {title} · Marked watched', title=title))

    def _show_window(self) -> None:
        """Restore and focus the library from its system-tray action.

        Example: the tray's Show action invokes `_show_window()`.
        """

        # Windows startup flags can hide the native window while Qt thinks it is visible.
        self.hide()
        self.setWindowState(self.windowState() & ~QtCore.Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _tray_activated(self, reason: QtWidgets.QSystemTrayIcon.ActivationReason) -> None:
        """Restore the app on normal tray-icon activation.

        Example: a tray double-click invokes `_tray_activated(reason)`.
        """

        if reason in {
            QtWidgets.QSystemTrayIcon.ActivationReason.Trigger,
            QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick,
        }:
            self._show_window()

    def _quit(self) -> None:
        """Exit explicitly even when minimize-to-tray is enabled.

        Example: lexifluent → Quit invokes `_quit()`.
        """

        self._prepare_to_quit()
        QtWidgets.QApplication.quit()

    def _prepare_to_quit(self) -> None:
        """Stop owned workers once, including on a Qt-initiated session exit."""

        if self._quitting:
            return
        self._quitting = True
        self._notifications.stop()
        self._timer.stop()
        self._metadata_timer.stop()
        self._pipeline_timer.stop()
        self._media_timer.stop()
        self._tray.hide()
        if self._resources is not None:
            self._resources.stop()
        self._stop_workers()

    def _stop_workers(self) -> None:
        """Cancel owned work and close mpv so Qt pools cannot delay process exit.

        Example: the tray Quit action invokes `_stop_workers()` before event-loop exit.
        """

        tasks = [run.task for run in self._runs.values()]
        tasks += [self._cleanup_task, self._metadata_task, self._media_task]
        tasks.extend(self._lookup_tasks.values())
        for task in tasks:
            if task:
                task.cancel(preserve_work=True)
        for pool in (self._pool, self._lookup_pool, self._playback_pool):
            pool.clear()
        self._service.close()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Hide to the tray when configured so twelve-hour checks continue.

        Example: the window close button invokes `closeEvent(event)`.
        """

        minimize = self._service.db.setting(
            "minimize_to_tray",
            str(int(cfg.DEFAULT_LIBRARY_MINIMIZE_TO_TRAY)),
        ) in {"1", "True", "true"}
        if (not self._quitting and minimize and self._tray.isVisible()
                and QtWidgets.QSystemTrayIcon.isSystemTrayAvailable()):
            event.ignore()
            self.hide()
            if self._service.db.setting("tray_hint_shown", "0") != "1":
                self._tray.showMessage(
                    i18n.tr('YouTube Library is still running'),
                    i18n.tr('Automatic channel checks continue in the tray.'),
                )
                self._service.db.set_setting("tray_hint_shown", 1)
            return
        event.accept()
        if not self._quitting:
            QtCore.QTimer.singleShot(0, self._quit)
