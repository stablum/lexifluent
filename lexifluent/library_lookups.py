"""Run light YouTube lookups and folder scans on their own workers, beside the video pipeline.

Example: a download starts at once while the remaining channels are being checked.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime

from PySide6 import QtCore

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_workers


# One check of all channels plus one other lookup. YouTube answers larger bursts with a sign-in request.
WORKERS = 2


class LookupsMixin:
    """Keep channel checks, additions and metadata out of the video lane, so neither side waits for the other.

    Example: `LibraryWindow` checks thirty channels while Whisper transcribes a video.
    """

    def check_now(self, *, scheduled: bool = False) -> None:
        """Check all channels, e.g. from the toolbar, the tray or the twelve-hour timer."""

        label = i18n.tr('Checking channels…')
        self._show_lookup(label)
        if self._check_task:
            return
        if retry := self._service.youtube_schedule.retry_at():
            self._schedule_next(retry=retry)
            return
        task = library_workers.ChannelCheckTask(self._service, scheduled=scheduled)
        self._check_task = task
        queued = QtCore.Qt.ConnectionType.QueuedConnection
        task.signals.progress.connect(self._report_check)
        task.signals.videos_discovered.connect(self._notifications.add, queued)
        task.signals.catalog_changed.connect(self._channel_saved, queued)
        self._run_lookup(label, task, self._check_finished, heading=i18n.tr('Library task failed'))
        self._update_actions()

    def _toggle_check(self) -> None:
        """Start and stop a check with one button, so that Cancel always means the video, e.g. while both run."""

        if self._check_task is None:
            self.check_now()
        elif self._check_task.cancel():
            self.statusBar().showMessage(i18n.tr('Cancelling current operation…'))
            self._ui.trace.append_message(i18n.tr('■ Cancellation requested'))
            self._update_actions()

    def _channel_saved(self) -> None:
        """Show one channel's results and start a download it queued, e.g. while the next channel is checked."""

        self.refresh()
        self._continue_video_queue()

    def _check_finished(self, new_count: object) -> None:
        """Plan the next check and summarize this one, e.g. with two new downloads in the queue."""

        self._schedule_next()
        count = int(new_count or 0)
        self._show_lookup(i18n.tr('Check complete · {count} download(s) queued', count=count), 8_000)

    def _scheduled_check(self) -> None:
        """Run an overdue check, unless one is already running and will plan the next by itself."""

        if self._check_task is None:
            self.check_now(scheduled=True)

    def _schedule_next(self, *, initial: bool = False, postpone: bool = False, retry: int = 0) -> None:
        """Schedule and summarize the last completed channel check in local time.

        Example: `initial` catches up after app launch, `postpone` waits a full interval after a stopped check.
        """

        hours = float(self._service.db.setting("check_hours", str(cfg.DEFAULT_LIBRARY_CHECK_HOURS)))
        interval = max(900, round(hours * 3600))
        last_check = int(float(self._service.db.setting("last_check_at", "0")))
        now = int(time.time())
        due = last_check + interval if last_check and not postpone else now + (1 if initial else interval)
        if initial and last_check and self._service.needs_title_refresh():
            due = now + 1
        due = retry or max(due, self._service.youtube_schedule.retry_at())
        delay = max(1, due - now)
        self._timer.start(delay * 1000)
        when = i18n.date_text(datetime.fromtimestamp(now + delay).astimezone(), '%a %H:%M')
        if retry:
            self._show_lookup(i18n.tr('Retry at {when}', when=when), 8_000)
        checked_at = datetime.fromtimestamp(last_check).astimezone() if last_check else None
        checked = i18n.date_text(checked_at, '%d %b %H:%M') if checked_at else i18n.tr("never")
        self._ui.check_status.setText(i18n.tr('Last check: {checked} · Next check: {when}', checked=checked, when=when))
        detail = (
            i18n.tr('Last completed channel check: {checked_at:%Y-%m-%d %H:%M:%S %Z}.', checked_at=checked_at)
            if checked_at else i18n.tr('No channel check has completed yet.')
        )
        self._ui.check_status.setToolTip(i18n.tr('{detail}\nTimes are shown in your local timezone.', detail=detail))

    def _queue_addition(self, label: str, task: library_workers.BackgroundTask) -> None:
        """Look up an added video or channel, at once or after earlier ones, e.g. three links pasted in a row."""

        channel = isinstance(task, library_workers.ChannelCheckTask)
        if channel:
            task.signals.progress.connect(self._report_channel)
        notice = label
        if self._lookup_pool.activeThreadCount() >= self._lookup_pool.maxThreadCount():
            template = i18n.mark('○ Channel queued · {label}') if channel else i18n.mark("○ Video queued · {label}")
            notice = i18n.tr(template, label=label)
            self._ui.trace.append_message(notice)
        if not channel:
            self.statusBar().showMessage(notice, 5_000)

        def added(result: object) -> None:
            """Reveal the saved entry, e.g. select a new video unless the user navigated away."""

            if channel:
                message = i18n.tr('Channel added')
            else:
                if self._filter_key == ("added", None):
                    self._restore_video_selection(result)
                message = i18n.tr("Video added · {title}", title=self._ui.catalog.model.title_for(result))
            self._show_lookup(message, 3_000)

        heading = i18n.tr('Could not initialize channel') if channel else i18n.tr("Could not add video")
        self._run_lookup(label, task, added, heading=heading)

    def _run_lookup(
        self, label: str, task: library_workers.BackgroundTask, finished: Callable[[object], None], *, heading: str,
    ) -> None:
        """Give checks and additions the same start and outcome, e.g. both start the next queued download.

        A failure opens a box titled `heading`, because these tasks have no video row to show it in.
        """

        self._metadata_timer.stop()
        # Only this reference keeps the signals alive. The handlers must not hold `task` itself: that would leak it.
        batch = task is self._check_task
        task_id = id(task)
        self._lookup_tasks[task_id] = task

        def release() -> bool:
            """Forget the task before its outcome is handled; False when the app is quitting."""

            if self._lookup_tasks.pop(task_id, None) is self._check_task:
                self._check_task = None
            return not self._quitting

        def started() -> None:
            """Trace the actual start, e.g. after an earlier lookup finishes."""

            self._ui.trace.append_message(f"▶ {label}")

        def done(result: object) -> None:
            """Publish the result, then continue with work it may have queued."""

            if release():
                self._ui.trace.append_message(f"✓ {label}")
                self.refresh()
                finished(result)
                self._continue_video_queue()

        def failed(message: str, trace: str) -> None:
            """Explain the failure without touching the active video, e.g. for a private video."""

            if release():
                self.refresh()
                retry = self._service.youtube_schedule.retry_at()
                if batch and retry:
                    self._ui.trace.append_message(message)
                    self._schedule_next(retry=retry)
                else:
                    self._report_failure(label, message, trace, heading=heading)
                    self._keep_schedule()
                self._continue_video_queue()
                self._schedule_metadata_backfill(idle=True)

        def cancelled() -> None:
            """Confirm a requested stop; the channels checked before it keep their results."""

            if release():
                self.refresh()
                self.statusBar().showMessage(i18n.tr('Operation cancelled'), 8_000)
                self._ui.trace.append_message(i18n.tr('■ Cancelled · {label}', label=label))
                self._keep_schedule()
                self._continue_video_queue()

        task.signals.started.connect(started)
        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)
        task.signals.cancelled.connect(cancelled)
        task.signals.channel_checking.connect(self._ui.catalog.channels.set_checking)
        self._lookup_pool.start(task)

    def _keep_schedule(self) -> None:
        """Rearm the timer used up by a scheduled check that never completed, e.g. after Stop check."""

        if self._check_task is None and not self._timer.isActive():
            self._schedule_next(postpone=True)

    def _show_lookup(self, message: str, timeout: int = 0) -> None:
        """Use the status bar only while no video needs it, e.g. keep Whisper's percentage in view."""

        if not self._busy:
            self.statusBar().showMessage(message, timeout)

    def _report_check(self, message: str) -> None:
        """Name the channel being checked, e.g. `Checking channel 3/20`."""

        self._show_lookup(message)
        self._ui.trace.append_message(message)

    def _report_channel(self, message: str) -> None:
        """Trace the first lookup of a new channel, e.g. `Channel · Checking https://…`."""

        self._ui.trace.append_message(i18n.tr('Channel · {message}', message=message))

    def _report_metadata(self, message: str) -> None:
        """Send low-priority maintenance detail to the optional trace only.

        Example: a deferred lookup is visible without disturbing playback status.
        """

        self._ui.trace.append_message(i18n.tr('Metadata · {message}', message=message))

    def _maintenance_waits(self) -> bool:
        """Leave quiet maintenance for moments without other work, e.g. not during a transcription."""

        return bool(self._busy or self._lookup_tasks or self._metadata_active or self._media_active)

    def _schedule_metadata_backfill(
        self,
        *,
        idle: bool = False,
        immediate: bool = False,
    ) -> None:
        """Pace ready work or sleep until the exact next retry timestamp.

        Example: a sole deferred item sleeps until its 24-hour cooldown ends.
        """

        state = self._service.metadata_queue_state()
        if state.ready:
            seconds = cfg.DEFAULT_LIBRARY_METADATA_PACE_SECONDS
            if idle:
                seconds = cfg.DEFAULT_LIBRARY_METADATA_IDLE_SECONDS
            elif immediate:
                seconds = 1
        elif state.retry_at is not None:
            seconds = max(1, state.retry_at - int(time.time()))
        else:
            self._metadata_timer.stop()
            return
        seconds = max(seconds, self._service.youtube_schedule.retry_at() - int(time.time()))
        self._metadata_timer.start(seconds * 1000)

    def _metadata_tick(self) -> None:
        """Run one quiet metadata lookup only while foreground work is idle.

        Example: `_metadata_timer` invokes this at the configured safe pace.
        """

        if self._maintenance_waits():
            self._schedule_metadata_backfill()
            return
        self._metadata_active = True
        task = library_workers.BackgroundTask(self._service.backfill_metadata)
        task.signals.progress.connect(self._report_metadata)

        def done(result: object) -> None:
            """Refresh the queue after one attempted or empty maintenance tick.

            Example: a successful metadata worker invokes `done(result)`.
            """

            self._metadata_active = False
            self._metadata_task = None
            self.refresh()
            attempted = bool(getattr(result, "attempted", False))
            completed = bool(getattr(result, "completed", False))
            idle = not attempted or not completed
            if attempted and not completed:
                minutes = cfg.DEFAULT_LIBRARY_METADATA_IDLE_SECONDS // 60
                self._ui.trace.append_message(
                    i18n.tr('Metadata · Queue paused for {minutes} minutes after a failed lookup', minutes=minutes)
                )
            wait = getattr(result, "retry_after_seconds", None)
            if wait:
                self._metadata_timer.start(max(1, int(wait)) * 1000)
            else:
                self._schedule_metadata_backfill(idle=idle)

        def failed(message: str, trace: str) -> None:
            """Keep maintenance failures non-modal and retry them gently.

            Example: an unexpected database error invokes `failed(message, trace)`.
            """

            self._metadata_active = False
            self._metadata_task = None
            self._ui.trace.append_message(i18n.tr('✗ Metadata maintenance · {message}', message=message))
            self._ui.trace.append_message(trace)
            self._schedule_metadata_backfill(idle=True)

        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)
        self._metadata_task = task
        self._lookup_pool.start(task, -1)

    def _scan_changed_media(self) -> None:
        """Coalesce directory notifications into one idle, low-priority scan.

        Example: deleting a video externally corrects its row without polling.
        """

        if self._maintenance_waits():
            self._media_timer.start(5000)
            return
        if not self._local_scan_needed:
            self.refresh()
            return
        self._local_scan_needed = False
        self._media_active = True
        task = library_workers.BackgroundTask(self._service.scan_local)
        self._media_task = task

        def done(_result: object) -> None:
            """Reload the catalog only after the single directory scan completes.

            Example: a removed media path disappears from On device.
            """

            self._media_active = False
            self._media_task = None
            if not self._quitting:
                self.refresh()

        def failed(message: str, _trace: str) -> None:
            """Keep a filesystem scan failure visible without repeated reads.

            Example: an unavailable output drive records one trace message.
            """

            self._media_active = False
            self._media_task = None
            self._ui.trace.append_message(i18n.tr('Local media scan failed · {message}', message=message))

        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)
        self._lookup_pool.start(task, -1)
