"""Hand queued videos to the download and processing lanes in request order.

Example: `VideoQueueMixin._queue_video_task(...)` accepts work while busy.
"""

from __future__ import annotations

import time
from datetime import datetime

from lexifluent import i18n
from lexifluent import library_lanes as lanes
from lexifluent import library_types as types
from lexifluent import library_workers
from lexifluent import pipeline_progress as progress


class VideoQueueMixin:
    """Accept multiple video actions while downloading one and processing one at a time.

    Example: a second video downloads during Whisper, then waits for its own transcription.
    """

    def _queue_video_task(
        self,
        video_id: str,
        kind: types.PipelineKind,
        *,
        force_live_check: bool = False,
    ) -> bool:
        """Append a unique video request and start it when its lane is free.

        Example: three selected videos retain their click order.
        """

        if self._quitting:
            return False
        if self._is_video_pending(video_id) or not self._service.db.jobs.queue(
            (video_id,), kind, force_live_check=force_live_check,
        ):
            title = self._ui.catalog.model.title_for(video_id)
            self.statusBar().showMessage(i18n.tr('Already queued or processing · {title}', title=title), 4_000)
            return False
        self._continue_video_queue()
        return True

    def _is_video_pending(self, video_id: str) -> bool:
        """Check active and waiting work in constant time where possible.

        Example: duplicate Download clicks for one ID are ignored.
        """

        return self._is_video_active(video_id) or video_id in self._video_queue

    def _is_video_active(self, video_id: str) -> bool:
        """Distinguish videos in a lane from entries waiting behind them.

        Example: a downloading row says Processing while later rows say Queued.
        """

        return self._run_of(video_id) is not None

    def _start_ready_videos(self) -> None:
        """Give each free lane its oldest request, e.g. download B while A is transcribed."""

        jobs = self._service.pipeline_queue()
        if orphaned := self._has_orphans(jobs):
            self._service.recover_pipeline_jobs()
            jobs = self._service.pipeline_queue()
            orphaned = self._has_orphans(jobs)
        self._update_video_queue(jobs)
        if self._cleanup_task:
            # A removal may hold the writer locks or concern the next video itself.
            return
        if orphaned:
            # A child of a crashed application may still hold a writer lock.
            self._pipeline_timer.start(5_000)
            return
        now = int(time.time())
        waits = [job.retry_at - now for job in jobs if job.retry_at is not None and job.retry_at > now]
        for lane in lanes.Lane:
            job = next((job for job in self._video_queue.values() if lanes.Lane.of(job) is lane), None)
            if job is None or lane in self._runs:
                continue
            if self._lane_locks[lane].acquire(blocking=False):
                self._start_video(lane, job)
            else:
                # Other language pairs share both lanes, so Whisper never has to share the GPU.
                waits.append(1)
        if waits:
            self._pipeline_timer.start(min(waits) * 1000)
        else:
            self._pipeline_timer.stop()
        self._update_video_queue(jobs)

    def _has_orphans(self, jobs: list[types.PipelineJob]) -> bool:
        """Find started jobs without a worker here, e.g. after the application crashed."""

        return any(not job.state.waiting and not self._is_video_active(job.video_id) for job in jobs)

    def _start_video(self, lane: lanes.Lane, job: types.PipelineJob) -> None:
        """Run the job's next step, e.g. its transcription once the previous video is finished."""

        if job.state is types.PipelineJobState.INTERRUPTED:
            label = i18n.tr('Resuming interrupted pipeline…')
        elif job.kind is types.PipelineKind.CHAPTERS:
            label = i18n.tr('Creating bilingual chapters…')
        elif job.fetched:
            label = i18n.tr('Creating subtitles…')
        else:
            label = i18n.tr('Starting download…')
        task = library_workers.BackgroundTask(lambda report: self._service.run_pipeline_job(job, report))
        self._run_task(lane, lanes.Run(label, task, job.video_id), lambda _: self.refresh())

    def _continue_video_queue(self) -> None:
        """Advance after any foreground outcome or resume quiet maintenance.

        Example: failure of one video does not strand later requests.
        """

        if self._quitting:
            return
        self._start_ready_videos()
        self._update_actions()
        if not self._busy:
            self._schedule_metadata_backfill()

    def _finish_video_playback(self, video_id: str, *, succeeded: bool) -> None:
        """Consume playback intent on any outcome and launch only after success.

        Example: repeated double-clicks result in one mpv launch for this ID.
        """

        if video_id not in self._play_after_pipeline:
            return
        self._play_after_pipeline.remove(video_id)
        if succeeded and not self._quitting:
            self._play_from(None, video_id=video_id)

    def _update_video_queue(self, jobs: list[types.PipelineJob] | None = None) -> None:
        """Refresh waiting row labels and the compact status-bar summary.

        Example: after A completes, B becomes next and C becomes number two.
        """

        if jobs is None:
            jobs = self._service.pipeline_queue()
        self._video_queue.clear()
        deferred = 0
        now = int(time.time())
        for job in jobs:
            if not job.state.waiting or self._is_video_active(job.video_id):
                continue
            if job.retry_at is not None and job.retry_at > now:
                deferred += 1
                when = i18n.date_text(datetime.fromtimestamp(job.retry_at).astimezone(), '%a %H:%M')
                label = i18n.tr('Retry at {when}', when=when)
                self._ui.catalog.model.set_progress(
                    progress.make(job.video_id, progress.Stage.INTERRUPTED, job.fraction, label),
                )
                continue
            self._video_queue[job.video_id] = job
        for position, job in enumerate(self._video_queue.values(), start=1):
            if job.fetched and job.stage == progress.Stage.DOWNLOADING:
                update = progress.make(
                    job.video_id, progress.Stage.DOWNLOADING, 1.0, i18n.tr('Downloaded · waiting'),
                )
            else:
                label = i18n.tr('Queued · next') if position == 1 else i18n.tr('Queued · #{position}', position=position)
                update = progress.make(job.video_id, progress.Stage.QUEUED, 0.0, label)
            self._ui.catalog.model.set_progress(update)
        waiting = len(self._video_queue)
        active = sum(run.video_id is not None for run in self._runs.values())
        if active and waiting:
            text = i18n.tr('Pipeline queue: {active} active · {waiting} waiting', active=active, waiting=waiting)
        elif active:
            text = i18n.tr('Pipeline: active')
        elif waiting:
            text = i18n.tr('Pipeline queue: {waiting} waiting', waiting=waiting)
        else:
            text = ""
        if deferred:
            deferred_text = i18n.tr('Pipeline retries scheduled: {count}', count=deferred)
            text = f"{text} · {deferred_text}" if text else deferred_text
        self._ui.queue_status.setText(text)

    def _cancel_selected_pipeline(self) -> None:
        """Remove waiting work for the selected row, e.g. stop its scheduled retry."""

        record = self._selected_record()
        if not record:
            return
        video_id = record.meta.identity.video_id
        if self._is_video_active(video_id) or not self._service.db.jobs.cancel_waiting(video_id):
            return
        self._drop_request(video_id)
        self._continue_video_queue()

    def _drop_request(self, video_id: str) -> None:
        """Forget the row label and playback wish of discarded work, e.g. after its files are removed."""

        self._finish_video_playback(video_id, succeeded=False)
        self._ui.catalog.model.set_progress(progress.make(video_id, progress.Stage.CANCELLED))
        self.refresh()
