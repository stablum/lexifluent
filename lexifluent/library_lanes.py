"""Run video downloads and video processing side by side, each one video at a time.

Example: video B downloads while video A is transcribed, and Pause or Cancel can reach either of them.
"""

from __future__ import annotations

import dataclasses
import enum
import threading
from collections.abc import Callable

from lexifluent import i18n
from lexifluent import library_pipeline_text as pipeline_text
from lexifluent import library_types as types
from lexifluent import library_workers
from lexifluent import pipeline_progress as progress
from lexifluent import playback_progress


class Lane(enum.Enum):
    """Name work that never overlaps itself, e.g. a second transcription waits for the first."""

    PROCESS = "process"  # Speech-to-text, translation and chapters, or a cleanup while no video needs it.
    DOWNLOAD = "download"

    @classmethod
    def of(cls, job: types.PipelineJob) -> Lane:
        """Choose by what a job still needs, e.g. the repair of a downloaded video needs no download."""

        return cls.PROCESS if job.fetched else cls.DOWNLOAD

    @classmethod
    def locks(cls) -> dict[Lane, threading.Lock]:
        """Create the guards that all language pairs share, e.g. one transcription at a time on the GPU."""

        return {lane: threading.Lock() for lane in cls}


@dataclasses.dataclass(slots=True)
class Run:
    """Follow one worker in its lane, e.g. its video and the last stage it reported. A cleanup has no video."""

    label: str
    task: library_workers.BackgroundTask
    video_id: str | None = None
    progress: progress.Update | None = None


class LanesMixin:
    """Own the running workers, and route their progress, outcome, Pause and Cancel.

    Example: the status bar follows the processed video; a download beside it reports in its own row.
    """

    @property
    def _busy(self) -> bool:
        """Report heavy work in either lane, e.g. to postpone quiet maintenance."""

        return bool(self._runs)

    @property
    def _current_run(self) -> Run | None:
        """Choose what the status bar shows, e.g. a transcription before the download beside it."""

        return self._runs.get(Lane.PROCESS) or self._runs.get(Lane.DOWNLOAD)

    @property
    def _controlled_run(self) -> Run | None:
        """Let Pause and Cancel follow a selected running video, e.g. stop B's download and keep A's transcription."""

        record = self._selected_record()
        return (record and self._run_of(record.meta.identity.video_id)) or self._current_run

    def _run_of(self, video_id: str) -> Run | None:
        """Find the worker of one video, e.g. to refuse its removal."""

        return next((run for run in self._runs.values() if run.video_id == video_id), None)

    def _run_task(self, lane: Lane, run: Run, finished: Callable[[object], None]) -> None:
        """Occupy a free lane with one video step or cleanup, and centralize its outcome.

        Example: `_run_task(Lane.DOWNLOAD, Run(label, task, video_id), handler)`.
        """

        label = run.label  # The slots look their run up again: holding it would keep its signals alive forever.
        self._metadata_timer.stop()
        self._runs[lane] = run
        self._ui.trace.append_message(f"▶ {label}")
        if run is self._current_run:
            self.statusBar().showMessage(label)

        def done(result: object) -> None:
            """Run the completion handler after freeing the lane, e.g. reload the catalog."""

            self._release(lane, succeeded=True)
            if self._quitting:
                return
            if not self._busy:
                self.statusBar().showMessage(i18n.tr('Ready'), 3000)
            self._ui.trace.append_message(f"✓ {label}")
            finished(result)
            self._continue_video_queue()

        def failed(message: str, trace: str) -> None:
            """Explain the failure in a box, or in the video's own row for a pipeline."""

            stopped = self._release(lane)
            if self._quitting:
                return
            self.refresh()
            heading = "" if stopped.video_id else i18n.tr('Library task failed')
            subject = self._ui.catalog.model.title_for(stopped.video_id) if stopped.video_id else ""
            self._report_failure(label, message, trace, heading=heading, subject=subject)
            self._continue_video_queue()

        def cancelled() -> None:
            """Leave an amber row and no dialog after a requested stop, e.g. of Whisper."""

            stopped = self._release(lane)
            if self._quitting:
                return
            if stopped.video_id:
                if stopped.task.cancel_requested:
                    # A download that ended just before Cancel has already queued its processing.
                    self._service.db.jobs.cancel_waiting(stopped.video_id)
                reached = progress.overall_fraction(stopped.progress)
                self._ui.catalog.model.set_progress(
                    progress.make(stopped.video_id, progress.Stage.CANCELLED, reached),
                )
            self.refresh()
            self.statusBar().showMessage(i18n.tr('Operation cancelled'), 8_000)
            self._ui.trace.append_message(i18n.tr('■ Cancelled · {label}', label=label))
            self._continue_video_queue()

        run.task.signals.progress.connect(lambda message: self._report_progress(message, lane))
        run.task.signals.finished.connect(done)
        run.task.signals.failed.connect(failed)
        run.task.signals.cancelled.connect(cancelled)
        self._update_actions()
        self._pool.start(run.task)

    def _release(self, lane: Lane, *, succeeded: bool = False) -> Run:
        """Free a lane, and settle a playback wish unless the video still needs processing.

        Example: Cancel frees the lane of its own video and leaves later videos queued.
        """

        run = self._runs.pop(lane)
        if run.video_id:
            self._lane_locks[lane].release()
            if not (succeeded and lane is Lane.DOWNLOAD):
                self._finish_video_playback(run.video_id, succeeded=succeeded)
        return run

    def _report_progress(self, message: str, lane: Lane | None = None) -> None:
        """Route structured stages to the GUI and raw output to the trace.

        Example: a cleanup beside both lanes has no `lane` and reports plain text.
        """

        if self._quitting:
            return
        if watched := playback_progress.parse(message):
            self._show_watched_progress(watched, update_status=True)
            return
        run = self._runs.get(lane)
        update = progress.parse(message)
        if run is None or update is None:
            if not any(other.progress for other in self._runs.values()):
                self.statusBar().showMessage(message)
            self._ui.trace.append_message(message)
            return
        previous, run.progress = run.progress, update
        self._ui.catalog.model.set_progress(update)
        if previous is None:
            self._update_video_queue()
            self._update_actions()
        title = self._ui.catalog.model.title_for(update.video_id)
        if previous is None or previous.stage is not update.stage:
            self._ui.trace.append_message(f"◆ {title} · {update.label}")
        if run is not self._current_run:
            return
        percent = ""
        terminal = {progress.Stage.READY, progress.Stage.FAILED, progress.Stage.CANCELLED}
        if update.fraction is not None or update.stage in terminal:
            percent = i18n.tr(' · {value:.0%} overall', value=progress.overall_fraction(update))
        shown = pipeline_text.caption(pipeline_text.status(update))
        self.statusBar().showMessage(f"{shown}{percent} · {title}")

    def _pause_active_task(self) -> None:
        """Toggle suspension of the controlled video and its process tree.

        Example: Ctrl+Shift+P freezes and later continues Whisper in memory.
        """

        run = self._controlled_run
        if not run or not run.progress:
            return
        update = run.progress
        resuming = run.task.paused
        if not (run.task.resume() if resuming else run.task.pause()):
            return
        self._service.set_pipeline_paused(update.video_id, not resuming)
        stage = i18n.tr(progress.stage_label(update.stage))
        if resuming:
            label, trace = i18n.tr('Resuming · {value}', value=stage), i18n.tr('▶ Pipeline resumed')
            shown = progress.make(update.video_id, update.stage, update.fraction, label)
        else:
            label, trace = i18n.tr('Paused · {value}', value=stage), i18n.tr('Ⅱ Pipeline paused')
            shown = progress.make(update.video_id, progress.Stage.PAUSED, progress.overall_fraction(update), label)
        self._ui.catalog.model.set_progress(shown)
        self.statusBar().showMessage(label)
        self._ui.trace.append_message(trace)
        self._update_actions()

    def _cancel_active_task(self) -> None:
        """Request cancellation of the controlled video or cleanup and its child tools.

        Example: Ctrl+Shift+X stops yt-dlp, ffmpeg, Whisper, or translation.
        """

        run = self._controlled_run
        if not run or not run.task.cancel():
            return
        if run.video_id:
            self._service.db.jobs.cancel_waiting(run.video_id)
        self.statusBar().showMessage(i18n.tr('Cancelling current operation…'))
        self._ui.trace.append_message(i18n.tr('■ Cancellation requested'))
        if update := run.progress:
            label = i18n.tr('Cancelling · {value}', value=i18n.tr(progress.stage_label(update.stage)))
            self._ui.catalog.model.set_progress(update._replace(label=label, detail=""))
        self._update_actions()
