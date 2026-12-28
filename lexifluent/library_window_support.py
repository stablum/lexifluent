"""Runtime mixin for the video lane, playback, tray lifetime, and shutdown.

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
from lexifluent import library_pipeline_text as pipeline_text
from lexifluent import library_window_menus
from lexifluent import library_workers
from lexifluent import playback_progress
from lexifluent import pipeline_progress as progress


class WindowRuntimeMixin(library_window_menus.MenusMixin):
    """Separate asynchronous runtime behavior from GUI layout; `library_lookups` owns the light YouTube work.

    Example: `LibraryWindow` mixes this concern into the native main window.
    """

    def _run_task(
        self,
        label: str,
        task: library_workers.BackgroundTask,
        finished: Callable[[object], None] | None = None,
        *,
        retry_pipeline: bool = False,
    ) -> None:
        """Serialize video pipelines and cleanups, and centralize their progress/error UX.

        Example: `_run_task("Starting download…", BackgroundTask(run), handler)`.
        """

        if self._busy:
            self.statusBar().showMessage(i18n.tr('Another library task is already running'), 5000)
            return
        self._metadata_timer.stop()
        self._busy = True
        self._active_progress = None
        self._paused_progress = None
        self._pipeline_status_active = False
        self._reported_stage_key = None
        self.statusBar().showMessage(label)
        self._ui.trace.append_message(f"▶ {label}")
        task.signals.progress.connect(self._report_progress)

        def release(*, succeeded: bool = False) -> None:
            """Free the shared lane before refreshing, e.g. after a failed attempt."""

            self._busy = False
            self._active_task = None
            self._pipeline_status_active = False
            self._release_video_slot(succeeded=succeeded)
            self._active_progress = None
            self._paused_progress = None

        def done(result: object) -> None:
            """Run the completion handler after releasing the lane."""

            release(succeeded=True)
            if self._quitting:
                return
            self.statusBar().showMessage(i18n.tr('Ready'), 3000)
            self._ui.trace.append_message(f"✓ {label}")
            if finished:
                finished(result)
            self._continue_video_queue()

        def failed(message: str, trace: str) -> None:
            """Explain the failure in a box, or in the video's own row for a pipeline.

            Example: the worker's failed signal invokes `failed(message, trace)`.
            """

            video_id = self._active_video_id
            release()
            if self._quitting:
                return
            self.refresh()
            heading = "" if retry_pipeline else i18n.tr('Library task failed')
            subject = self._ui.catalog.model.title_for(video_id) if video_id else ""
            self._report_failure(label, message, trace, heading=heading, subject=subject)
            self._continue_video_queue()

        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)

        def cancelled() -> None:
            """Restore idle state without presenting a requested stop as failure.

            Example: stopping Whisper leaves an amber Cancelled row and no dialog.
            """

            update = self._active_progress
            video_id = self._active_video_id or (update.video_id if update else None)
            release()
            if self._quitting:
                return
            if video_id:
                cancelled_update = progress.make(
                    video_id,
                    progress.Stage.CANCELLED,
                    progress.overall_fraction(update),
                )
                self._ui.catalog.model.set_progress(cancelled_update)
            self.refresh()
            self.statusBar().showMessage(i18n.tr('Operation cancelled'), 8_000)
            self._ui.trace.append_message(i18n.tr('■ Cancelled · {label}', label=label))
            self._continue_video_queue()

        task.signals.cancelled.connect(cancelled)
        self._active_task = task
        self._update_actions()
        self._pool.start(task)

    def _pause_active_task(self) -> None:
        """Toggle suspension of the active video pipeline and its process tree.

        Example: Ctrl+Shift+P freezes and later continues Whisper in memory.
        """

        task = self._active_task
        update = self._active_progress
        if not task or not update:
            return
        if task.paused:
            if not task.resume():
                return
            self._service.set_pipeline_paused(update.video_id, False)
            original = self._paused_progress or update
            self._active_progress = original
            resuming = progress.make(
                original.video_id,
                original.stage,
                original.fraction,
                i18n.tr('Resuming · {value}', value=i18n.tr(progress.stage_label(original.stage))),
            )
            self._ui.catalog.model.set_progress(resuming)
            self.statusBar().showMessage(resuming.label)
            self._ui.trace.append_message(i18n.tr('▶ Pipeline resumed'))
        else:
            if not task.pause():
                return
            self._service.set_pipeline_paused(update.video_id, True)
            self._paused_progress = update
            paused = progress.make(
                update.video_id,
                progress.Stage.PAUSED,
                progress.overall_fraction(update),
                i18n.tr('Paused · {value}', value=i18n.tr(progress.stage_label(update.stage))),
            )
            self._ui.catalog.model.set_progress(paused)
            self.statusBar().showMessage(paused.label)
            self._ui.trace.append_message(i18n.tr('Ⅱ Pipeline paused'))
        self._update_actions()

    def _cancel_active_task(self) -> None:
        """Request cancellation of the active heavy task and its child tools.

        Example: Ctrl+Shift+X stops yt-dlp, ffmpeg, Whisper, or translation.
        """

        task = self._active_task
        if not task or not task.cancel():
            return
        if self._active_video_id:
            self._service.db.jobs.cancel_waiting(self._active_video_id)
        self.statusBar().showMessage(i18n.tr('Cancelling current operation…'))
        self._ui.trace.append_message(i18n.tr('■ Cancellation requested'))
        if update := self._active_progress:
            cancelling = progress.make(
                update.video_id,
                update.stage,
                update.fraction,
                i18n.tr('Cancelling · {value}', value=i18n.tr(progress.stage_label(update.stage))),
            )
            self._ui.catalog.model.set_progress(cancelling)
        self._update_actions()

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

    def _report_progress(self, message: str) -> None:
        """Route structured stages to the GUI and raw output to the trace.

        Example: yt-dlp progress updates invoke `_report_progress(message)`.
        """

        if self._quitting:
            return
        if watched := playback_progress.parse(message):
            self._show_watched_progress(watched, update_status=True)
            return
        if update := progress.parse(message):
            first_pipeline_update = self._active_progress is None
            self._pipeline_status_active = True
            self._active_progress = update
            self._ui.catalog.model.set_progress(update)
            if first_pipeline_update:
                self._update_video_queue()
                self._update_actions()
            title = self._ui.catalog.model.title_for(update.video_id)
            percent = ""
            terminal = {progress.Stage.READY, progress.Stage.FAILED, progress.Stage.CANCELLED}
            if update.fraction is not None or update.stage in terminal:
                percent = i18n.tr(' · {value:.0%} overall', value=progress.overall_fraction(update))
            shown = pipeline_text.caption(pipeline_text.status(update))
            self.statusBar().showMessage(f"{shown}{percent} · {title}")
            stage_key = (update.video_id, update.stage)
            if stage_key != self._reported_stage_key:
                self._ui.trace.append_message(f"◆ {title} · {update.label}")
                self._reported_stage_key = stage_key
            return
        if not getattr(self, "_pipeline_status_active", False):
            self.statusBar().showMessage(message)
        self._ui.trace.append_message(message)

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

        tasks = [self._active_task, self._cleanup_task, self._metadata_task, self._media_task]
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
