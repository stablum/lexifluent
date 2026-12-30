"""Run queued video jobs, one step at a time, with their checks, checkpoints and recovery.

Example: `LibraryService` mixes in `JobServiceMixin`; its window runs a download beside another video's processing.
"""

from __future__ import annotations

import math

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_artifacts
from lexifluent import library_pipeline
from lexifluent import library_types as types
from lexifluent import output_lock
from lexifluent import task_cancel


ReportFn = library_pipeline.ReportFn


class JobServiceMixin:
    """Keep the durable job table and the work it describes together.

    Example: `run_pipeline_job(job)` downloads a new video; the next call for it writes its subtitles.
    """

    def download(
        self,
        video_id: str,
        report: ReportFn = lambda _: None,
        *,
        force_live_check: bool = False,
    ) -> None:
        """Run both steps for one remote catalog entry, outside the window's lanes.

        Example: a live-row double-click uses `force_live_check=True`.
        """

        if not self.db.video(video_id):
            raise RuntimeError(f"unknown video: {video_id}")
        self.db.jobs.queue((video_id,), types.PipelineKind.DOWNLOAD, force_live_check=force_live_check)
        self.db.jobs.retry_now(video_id, force_live_check=force_live_check)
        job = self.db.jobs.get(video_id)
        if job is None or job.kind is not types.PipelineKind.DOWNLOAD:
            raise RuntimeError(f"Download is no longer queued for {video_id}")
        self.run_pipeline_job(job, report)
        if not job.fetched:
            self.run_pipeline_job(self.db.jobs.get(video_id), report)

    def _download_record(self, job: types.PipelineJob, report: ReportFn) -> types.VideoRecord:
        """Check prerequisites inside the retry boundary, e.g. wait for a live replay before its download."""

        video_id = job.video_id
        force_live_check = job.force_live_check
        record = self.db.video(video_id)
        if not record:
            raise RuntimeError(f"unknown video: {video_id}")
        if not job.fetched and (force_live_check or self._is_live(record)):
            record = self._refresh_live_status(record, report, force=force_live_check)
            if self._is_live(record):
                status = record.meta.details.live_status
                if status == "post_live" and force_live_check:
                    duration = record.meta.details.duration
                    if duration is None or not math.isfinite(duration) or duration <= 0:
                        raise RuntimeError("Replay duration is unavailable; cannot verify a complete download")
                    report(i18n.tr("Replay is processing · checking downloaded duration before transcription"))
                elif status == "post_live":
                    raise RuntimeError("Replay is still processing; double-click its row to try a verified download")
                else:
                    reason = {
                        "is_live": "Video is live now; wait for the broadcast to end",
                        "is_upcoming": "Video is upcoming; wait until it becomes available",
                        types.LIVE_UNKNOWN: "Video availability is unconfirmed; try a fresh status check later",
                    }[status]
                    raise RuntimeError(reason)
        return record

    def _record_pipeline_error(self, video_id: str, exc: Exception) -> None:
        """Keep diagnostics with the affected yields, e.g. show a missing API key."""

        if record := self.db.video(video_id):
            signature = library_artifacts.yield_signature(self.out_dir, record)
            self.db.set_download_error(video_id, str(exc), signature)

    def _refresh_live_status(
        self,
        record: types.VideoRecord,
        report: ReportFn,
        *,
        force: bool = False,
    ) -> types.VideoRecord:
        """Probe one blocked stream, allowing an explicit GUI override.

        Example: a live-row double-click checks immediately after broadcast end.
        """

        video_id = record.meta.identity.video_id
        wait = self.db.metadata.reserve_lookup(
            video_id,
            live_cooldown=cfg.DEFAULT_LIBRARY_LIVE_RECHECK_SECONDS,
            force=force,
        )
        if wait:
            raise RuntimeError(f"Live status was checked recently; retry in {wait} seconds")
        report(i18n.tr("Checking current stream status · {video_id}", video_id=video_id))
        info = self._feed.video_info(record.meta.identity.url)
        self._save_video_info(info)
        refreshed = self.db.video(video_id)
        assert refreshed is not None
        return refreshed

    def pipeline_queue(self) -> list[types.PipelineJob]:
        """Apply the shared pause to unfetched jobs, e.g. keep a local transcription ready to run."""

        jobs = self.db.jobs.all()
        if jobs and (retry := self.youtube_schedule.retry_at()):
            return [job.with_cooldown(retry) for job in jobs]
        return jobs

    def recover_pipeline_jobs(self) -> list[types.PipelineJob]:
        """Load work left live by an unclean prior application exit.

        Example: the window re-queues the transcription and the download active at a crash.
        """

        try:
            with output_lock.all_writers(self.out_dir):
                return self.db.jobs.recover()
        except output_lock.OutputBusyError:
            return []

    def run_pipeline_job(
        self,
        job: types.PipelineJob,
        report: ReportFn = lambda _: None,
    ) -> None:
        """Run the next step of a queued request through the shared idempotent pipeline.

        Example: a new video is downloaded and queued again; a fetched one gets its missing subtitles.
        """

        video_id = job.video_id
        tracker = library_pipeline.PipelineJobTracker(self.db, job, report)
        try:
            with tracker as tracked_report:
                if job.kind is types.PipelineKind.CHAPTERS:
                    self.db.set_download_error(video_id, None)
                    self._generate_chapters(tracker.job, tracked_report)
                else:
                    record = self._download_record(tracker.job, tracked_report)
                    self.db.set_download_error(video_id, None)
                    step = self._downloader.process if tracker.job.fetched else self._downloader.download
                    step(record, tracked_report)
                    self.scan_local(tracked_report)
        except task_cancel.CancelledError:
            control = task_cancel.current()
            if control and control.cancelled and not control.preserve_work:
                self.scan_local()
            raise
        except Exception as exc:
            self._record_pipeline_error(video_id, exc)
            raise

    def set_pipeline_paused(self, video_id: str, paused: bool) -> None:
        """Mirror live suspension state into the durable recovery record.

        Example: a crash while paused remains recoverable at next startup.
        """

        self.db.jobs.set_paused(video_id, paused)

    def _generate_chapters(self, job: types.PipelineJob, report: ReportFn) -> None:
        """Regenerate chapters for an existing downloaded video.

        Example: validating the archive is part of committing a completed job.
        """

        record = self.db.video(job.video_id)
        if not record or not record.local or not record.local.path.exists():
            raise RuntimeError("download this video before generating chapters")
        self._downloader.generate_chapters(record, report, job=job)
        if not self.chapter_set(job.video_id):
            raise RuntimeError("chapter pipeline completed without a readable chapter plan")

    @staticmethod
    def _is_live(record: types.VideoRecord) -> bool:
        """Prevent automatic pipeline work for active or scheduled streams.

        Example: `_is_live(record)` checks yt-dlp's live status.
        """

        return record.meta.details.live_status in types.LIVE_BLOCKED
