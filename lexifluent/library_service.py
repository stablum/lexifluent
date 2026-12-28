"""Library orchestration for scans, channel checks, downloads, and playback.

Example: `LibraryService(out_dir, paths).check_all(report)`.
"""

from __future__ import annotations

import json
import math
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from lexifluent import i18n
from lexifluent import chapters
from lexifluent import cfg
from lexifluent import download_prefs
from lexifluent import library_artifacts
from lexifluent import language_pairs
from lexifluent import library_channel_service
from lexifluent import library_db
from lexifluent import library_feed
from lexifluent import library_metadata_db
from lexifluent import library_pipeline
from lexifluent import library_removal
from lexifluent import library_types as types
from lexifluent import mpv_process
from lexifluent import playback
from lexifluent import playback_progress
from lexifluent import output_lock
from lexifluent import task_cancel
from lexifluent import youtube
from lexifluent import vocabulary
from lexifluent import vocabulary_playback
from lexifluent import vocabulary_worker


ReportFn = Callable[[str], None]


def _ignore_report(message: str) -> None:
    """Provide a no-op progress callback for non-GUI use and tests.

    Example: `service.scan_local(_ignore_report)`.
    """


class MetadataBackfillResult(NamedTuple):
    """Describe one paced lookup without exposing scheduling to the service.

    Example: `result.remaining` updates the GUI queue indicator.
    """

    attempted: bool
    completed: bool
    remaining: int
    retry_after_seconds: int | None = None


class LibraryService(
    library_channel_service.ChannelServiceMixin,
    library_removal.RemovalServiceMixin,
):
    """Coordinate cohesive catalog operations independently from Qt widgets.

    Example: `service.track_channel("@OpenAI", False)` persists immediately.
    """

    def __init__(
        self,
        out_dir: Path,
        paths: dict[str, Path],
        *,
        feed: library_feed.YtDlpFeed | None = None,
        downloader: library_pipeline.PipelineDownloader | None = None,
        profile: language_pairs.Profile | None = None,
    ) -> None:
        self.out_dir = out_dir.resolve()
        self.paths = paths
        self.video_dir = self.out_dir / "videos"
        self.metadata_dir = self.out_dir / "metadata"
        self.db = library_db.LibraryDb.at_root(self.out_dir)
        if profile is not None and profile != self.db.catalog.profile:
            raise ValueError(f"Catalog location does not match language profile {profile.key}")
        self.db.initialize()
        cookies = self.cookies_from_browser()
        self._feed = feed or library_feed.YtDlpFeed(paths["python"], cookies, language=self.db.pair.learning)
        self._downloader = downloader or library_pipeline.PipelineDownloader(
            paths["python"],
            self.out_dir,
            cookies,
            prefs=self.video_prefs(),
        )
        self._playback = playback.PlaybackControl()
        self._artifacts = library_artifacts.ArtifactCache(self.out_dir)
        # A scan that listed a file before its removal would otherwise restore the catalog entry.
        self._inventory_lock = threading.RLock()
        self.vocabulary = vocabulary_worker.VocabularyService(self.db)

    def catalog(self) -> library_artifacts.CatalogState:
        """Load one catalog snapshot with filesystem-derived state precomputed.

        Example: `service.catalog()` feeds a model without paint-time I/O.
        """

        return self._artifacts.catalog(self.db.videos())

    def pipeline_issue(self, record: types.VideoRecord) -> str | None:
        """Resolve cached local subtitle health for actions and filtering.

        Example: `service.pipeline_issue(record)` decides Play versus Repair.
        """

        return self._artifacts.issue(record)

    def reload_clients(self) -> None:
        """Apply saved cookies and resolution policy to subsequent operations.

        Example: `service.reload_clients()` after saving from the Settings tab.
        """

        cookies = self.cookies_from_browser()
        self._feed = self._feed.with_cookies(cookies)
        self._downloader = self._downloader.with_settings(cookies, self.video_prefs())

    def video_prefs(self) -> download_prefs.VideoPrefs:
        """Read durable download preferences with safe resolution validation.

        Example: reopening the library retains a saved 720p ceiling.
        """

        raw = self.db.setting("video_resolution", str(cfg.DEFAULT_VIDEO_RESOLUTION))
        try:
            resolution = int(raw)
        except ValueError:
            resolution = cfg.DEFAULT_VIDEO_RESOLUTION
        if resolution not in cfg.VIDEO_RESOLUTIONS:
            resolution = cfg.DEFAULT_VIDEO_RESOLUTION
        allow_higher = self.db.setting(
            "allow_higher_resolution", str(int(cfg.DEFAULT_ALLOW_HIGHER_RESOLUTION)),
        ) in {"1", "True", "true"}
        return download_prefs.VideoPrefs(resolution, allow_higher)

    def playback_prefs(self) -> playback.PlaybackPrefs:
        """Validate each setting independently so a bad seek step preserves e.g. 80% speed."""

        prefs = playback.PlaybackPrefs.defaults()
        try:
            speed = int(self.db.setting("mpv_speed_percent", ""))
        except ValueError:
            pass
        else:
            low, high = cfg.MPV_SPEED_PERCENT_RANGE
            if low <= speed <= high:
                prefs = prefs._replace(speed_percent=speed)
        try:
            seconds = float(self.db.setting("mpv_seek_seconds", ""))
        except ValueError:
            return prefs
        low, high = cfg.MPV_SEEK_SECONDS_RANGE
        return prefs._replace(seek_seconds=seconds) if low <= seconds <= high else prefs

    def cookies_from_browser(self) -> str | None:
        """Read the optional yt-dlp browser cookie source.

        Example: `service.cookies_from_browser()` may return `firefox`.
        """

        return self.db.setting("cookies_from_browser", "").strip() or None

    def metadata_queue_state(self) -> library_metadata_db.MetadataQueueState:
        """Expose cooldown-aware queue state without leaking retry policy.

        Example: the GUI uses `state.retry_at` for its footer and timer.
        """

        retry_seconds = round(cfg.DEFAULT_LIBRARY_METADATA_RETRY_HOURS * 3600)
        return self.db.metadata.queue_state(retry_seconds)

    def scan_local(self, report: ReportFn = _ignore_report) -> int:
        """Reconcile downloaded media and ingest every available info sidecar.

        Example: `service.scan_local()` makes old downloads visible immediately.
        """

        sidecars = library_artifacts.MetadataSidecars(self.out_dir)
        return self._scan_local(sidecars, report)

    def _scan_local(
        self,
        sidecars: library_artifacts.MetadataSidecars,
        report: ReportFn,
    ) -> int:
        """Reconcile media while sharing on-demand metadata within this operation.

        Example: channel checks reuse `sidecars` instead of parsing them twice.
        """

        with self._inventory_lock:
            self.video_dir.mkdir(parents=True, exist_ok=True)
            self.metadata_dir.mkdir(parents=True, exist_ok=True)
            media_paths = sorted(
                path
                for path in self.video_dir.iterdir()
                if path.is_file() and path.suffix.casefold() in cfg.MEDIA_SUFFIXES
            )
            local_ids = {
                path: video_id for path in media_paths
                if (video_id := youtube.video_id_from_filename(path))
            }
            known_ids = {record.meta.identity.video_id for record in self.db.videos()}
            requested = known_ids | set(local_ids.values())
            # Historical archives stay unopened; their metadata is loaded on rediscovery.
            stable_sidecars = {}
            for video_id in requested:
                if meta := sidecars.get(video_id):
                    stable_sidecars[video_id] = meta._replace(details=meta.details._replace(live_status=None))
            scanned: list[types.ScannedMedia] = []
            for path, video_id in local_ids.items():
                try:
                    stat = path.stat()
                except FileNotFoundError:
                    # A pipeline beside this scan renamed or replaced the file. It scans again when it ends.
                    continue
                metadata_complete = video_id in stable_sidecars
                meta = stable_sidecars.get(video_id) or self._placeholder_meta(path, video_id)
                downloaded_at = int(getattr(stat, "st_birthtime", stat.st_ctime))
                local = types.LocalMedia(path.resolve(), downloaded_at, stat.st_size)
                scanned.append(types.ScannedMedia(meta, local, metadata_complete))
            self.db.reconcile_media(scanned)
            self.db.refresh_known_metadata(stable_sidecars.values())
            for record, error_sig in self.db.failed_downloads():
                video_id = record.meta.identity.video_id
                if error_sig == library_artifacts.yield_signature(self.out_dir, record):
                    continue
                if self._artifacts.issue(record) is None and self.chapter_set(video_id):
                    self.db.set_download_error(video_id, None)
            self.db.prune_remote_before(self._channel_policy().published_after)
        # Reporting may block while the task is paused, so it stays outside the lock.
        report(i18n.tr("Downloaded videos indexed · {count}", count=len(scanned)))
        return len(scanned)

    def backfill_metadata(self, report: ReportFn = _ignore_report) -> MetadataBackfillResult:
        """Attempt at most one fair, cooldown-aware metadata lookup.

        Example: a GUI timer calls `service.backfill_metadata(report)` once.
        """

        retry_seconds = round(cfg.DEFAULT_LIBRARY_METADATA_RETRY_HOURS * 3600)
        retry_before = int(time.time()) - retry_seconds
        video_ids = self.db.metadata.backfill_ids(1, retry_before)
        remaining = self.metadata_queue_state().pending
        if not video_ids:
            return MetadataBackfillResult(False, False, remaining)

        video_id = video_ids[0]
        if wait := self.db.metadata.reserve_lookup(video_id):
            return MetadataBackfillResult(False, False, remaining, wait)
        self.db.metadata.mark_attempt(video_id)
        report(i18n.tr("Reading queued metadata · {video_id}", video_id=video_id))
        try:
            info = self._feed.video_info(youtube.watch_url(video_id))
        except task_cancel.CancelledError:
            raise
        except Exception as exc:
            hours = cfg.DEFAULT_LIBRARY_METADATA_RETRY_HOURS
            report(i18n.tr(
                "Metadata deferred for {hours:g} hours · {video_id} · {error}",
                hours=hours, video_id=video_id, error=exc,
            ))
            return MetadataBackfillResult(True, False, remaining)

        # The sidecar is the durable authority that prevents a pruned row from re-queuing.
        self._save_video_info(info)
        policy = self._channel_policy()
        record = self.db.video(video_id)
        expired = (
            policy.published_after is not None
            and info.meta.origin.published_at is not None
            and info.meta.origin.published_at < policy.published_after
            and record is not None
            and not record.manually_added
            and not record.downloaded
        )
        if expired:
            removed = self.db.prune_remote_before(policy.published_after)
            remaining = self.metadata_queue_state().pending
            report(i18n.tr(
                "Metadata expired by retention · {video_id} · {removed:,} removed",
                video_id=video_id, removed=removed,
            ))
            return MetadataBackfillResult(True, True, remaining)
        remaining = self.metadata_queue_state().pending
        report(i18n.tr(
            "Metadata saved · {title} · {remaining:,} queued",
            title=info.meta.identity.title, remaining=remaining,
        ))
        return MetadataBackfillResult(True, True, remaining)

    def add_video(self, value: str, *, download: bool = False) -> str:
        """Resolve one explicit video without a channel scan, e.g. a watch link inside a playlist."""

        video_id = youtube.single_video_id(value)
        if not video_id:
            raise ValueError("Expected a YouTube video URL or ID")
        existing = self.db.video(video_id)
        meta = existing.meta if existing else library_artifacts.MetadataSidecars(self.out_dir).get(video_id)
        if meta is None:
            info = self._feed.video_info(youtube.watch_url(video_id))
            meta = info.meta
            if meta.identity.video_id != video_id:
                raise ValueError("YouTube returned a different video")
            self._write_metadata(info)
        self.db.add_video(meta, download=download)
        return video_id

    def track_channel(self, value: str, auto_download: bool) -> types.Channel:
        """Persist a recognizable subscription placeholder without network work.

        Example: `track_channel("@ruis", False)` can refresh the sidebar immediately.
        """

        url = library_feed.normalize_channel_url(value)
        title = library_feed.channel_placeholder(url)
        return self.db.add_channel(url, title, auto_download)

    def initialize_channel(
        self,
        channel_id: int,
        report: ReportFn = _ignore_report,
    ) -> types.Channel:
        """Fetch one new subscription's title and safe initial history baseline.

        Example: `initialize_channel(channel.channel_id, report)` runs on a lookup worker.
        """

        channel = self.db.channel(channel_id)
        if not channel:
            raise RuntimeError("tracked channel no longer exists")
        report(i18n.tr("Checking {url}", url=channel.url))
        try:
            sidecars = library_artifacts.MetadataSidecars(self.out_dir)
            self._check_channel(channel, report, sidecars)
        except task_cancel.CancelledError:
            raise
        except Exception as exc:
            self.db.set_channel_error(channel.channel_id, str(exc))
            raise
        updated = self.db.channel(channel.channel_id)
        assert updated is not None
        return updated

    def needs_title_refresh(self) -> bool:
        """Catch up catalogs last checked before localized discovery, e.g. German after an update."""

        language = self.db.pair.learning
        return (
            language != "en"
            and self.db.setting("channel_title_language", "") != language
            and bool(self.db.channels())
        )

    def check_all(
        self,
        report: ReportFn = _ignore_report,
        *,
        channel_checked: Callable[[], None] | None = None,
        channel_started: Callable[[int], None] | None = None,
        videos_discovered: Callable[[list[types.VideoMeta]], None] | None = None,
    ) -> int:
        """Publish each saved channel with its newly queued downloads.

        Example: `service.check_all(report)` is called by the twelve-hour timer.
        """

        sidecars = library_artifacts.MetadataSidecars(self.out_dir)
        self._scan_local(sidecars, report)
        queued = 0
        failed = False
        channels = self.db.channels()
        discoveries: list[types.VideoMeta] = []
        try:
            for idx, channel in enumerate(channels, start=1):
                report(i18n.tr(
                    "Checking channel {idx}/{total} · {title}",
                    idx=idx, total=len(channels), title=channel.title,
                ))
                if channel_started:
                    channel_started(channel.channel_id)
                try:
                    queued += len(self._check_channel(channel, report, sidecars, discoveries.extend))
                except task_cancel.CancelledError:
                    raise
                except Exception as exc:
                    failed = True
                    self.db.set_channel_error(channel.channel_id, str(exc))
                    report(i18n.tr("Could not check {title}: {error}", title=channel.title, error=exc))
                if channel_checked:
                    channel_checked()
        finally:
            # Publish committed discoveries even if a later feed was cancelled.
            if discoveries and videos_discovered:
                videos_discovered(discoveries)

        if not failed:
            self.db.set_setting("channel_title_language", self.db.pair.learning)
        self.db.set_setting("last_check_at", int(time.time()))
        return queued

    def download(
        self,
        video_id: str,
        report: ReportFn = _ignore_report,
        *,
        force_live_check: bool = False,
    ) -> None:
        """Run the full subtitle pipeline for one remote catalog entry.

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

    def _download_record(self, job: types.PipelineJob, report: ReportFn) -> types.VideoRecord:
        """Check prerequisites inside the retry boundary, e.g. wait for a live replay."""

        video_id = job.video_id
        force_live_check = job.force_live_check
        record = self.db.video(video_id)
        if not record:
            raise RuntimeError(f"unknown video: {video_id}")
        if force_live_check or self._is_live(record):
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

    def _save_video_info(self, info: types.VideoInfo) -> None:
        """Persist a full lookup while replacing unsupported live-state guesses.

        Example: a known stream missing its status stays blocked; an upload does not.
        """

        prior = self.db.video(info.meta.identity.video_id)
        self._write_metadata(info)
        self.db.upsert_video(info.meta)
        if info.meta.details.live_status is None and prior is not None and self._is_live(prior):
            self.db.set_live_status(info.meta.identity.video_id, types.LIVE_UNKNOWN)

    def recover_pipeline_jobs(self) -> list[types.PipelineJob]:
        """Load work left live by an unclean prior application exit.

        Example: the window re-queues the single pipeline active at a crash.
        """

        try:
            with output_lock.OutputLock(self.out_dir, "pipeline"):
                return self.db.jobs.recover()
        except output_lock.OutputBusyError:
            return []

    def run_pipeline_job(
        self,
        job: types.PipelineJob,
        report: ReportFn = _ignore_report,
    ) -> None:
        """Dispatch a queued request through the shared idempotent pipeline.

        Example: completed media is reused while missing subtitle stages rerun.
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
                    self._downloader.download(record, tracked_report)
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

    def chapter_set(self, video_id: str) -> chapters.ChapterSet | None:
        """Load the selected video's durable chapter plan when available.

        Example: `service.chapter_set(video_id)` feeds the inspector pane.
        """

        return self._artifacts.chapter_set(video_id)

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

    def apply_retention(self) -> int:
        """Prune untouched dated listings immediately after settings change.

        Example: `service.apply_retention()` removes known pre-April entries.
        """

        return self.db.prune_remote_before(self._channel_policy().published_after)

    def play(
        self,
        video_id: str,
        report: ReportFn = _ignore_report,
        *,
        start_seconds: float | None = None,
    ) -> None:
        """Resume a downloaded video from the catalog unless a start time is requested.

        Example: `service.play(video_id, report, start_seconds=90)` jumps to a chapter.
        """

        record = self.db.video(video_id)
        if not record or not record.local or not record.local.path.exists():
            raise RuntimeError("download this video before playing it")
        saved = record.playback
        if start_seconds is None and saved and saved.completed_at is None:
            position = saved.position_seconds
            duration = saved.duration_seconds or record.meta.details.duration
            if 0 < position < (duration or math.inf):
                policy = self.db.watch_policy()
                if not playback_progress.make(video_id, position, duration, policy=policy).completed:
                    start_seconds = position
        mpv_process.require()
        srts = playback.sidecar_subtitles(record.local.path, self.db.pair.reference)

        def save(update: playback_progress.Update) -> None:
            """Persist and publish one paced observation from mpv's IPC thread.

            Example: `save(update)` refreshes both SQLite and the live table bar.
            """

            update = self.db.record_playback(update)
            report(playback_progress.encode(update))

        observer = playback_progress.Observer(video_id, save, self.db.watch_policy)
        chapter_path = self._playback_chapters(video_id)
        session = playback.PlaybackSession(
            observer=observer,
            chapter_path=chapter_path,
            start_seconds=start_seconds,
            control=self._playback,
            words=vocabulary_playback.WordCapture(
                self.vocabulary,
                vocabulary.Source(f"youtube:{video_id}", video_id, record.meta.identity.title,
                                  record.meta.identity.url, str(record.local.path.resolve())),
                self.db.pair.learning, reference=self.db.pair.reference,
            ),
        )
        playback.play_video(
            record.local.path,
            srts,
            self.playback_prefs(),
            session,
        )

    def _playback_chapters(self, video_id: str) -> Path | None:
        """Repair derived chapters only while holding ownership, keeping playback independent.

        Example: during another pipeline, use an existing current plan without writing.
        """

        files = chapters.ChapterFiles.for_video(self.out_dir, video_id)
        try:
            with output_lock.OutputLock(self.out_dir, "pipeline"):
                return files.ensure_mpv()
        except output_lock.OutputBusyError:
            return files.mpv if files.ready() and files.mpv.is_file() else None

    def play_occurrence(self, event: dict, report: ReportFn = _ignore_report) -> None:
        """Replay a captured source even outside the catalog; e.g. a local CLI video."""

        start = event["cue_start_ms"] / 1000
        video_id = event["video_id"]
        if (video_id and self._playback.seek(video_id, start)) or self._playback.seek(event["source_key"], start):
            return
        record = self.db.video(video_id) if video_id else None
        if record and record.downloaded:
            self.play(video_id, report, start_seconds=start)
            return
        path = Path(event["path"])
        if not path.is_file():
            raise RuntimeError("This video file was removed. Use Open source to find the original video.")
        source = vocabulary.Source(event["source_key"], video_id, event["title"], event["url"], str(path))
        capture = vocabulary_playback.WordCapture(
            self.vocabulary, source, self.db.pair.learning, reference=self.db.pair.reference,
        )
        session = playback.PlaybackSession(start_seconds=start, control=self._playback, words=capture)
        subtitle_base = language_pairs.subtitle_base(self.out_dir, path)
        srts = playback.sidecar_subtitles(subtitle_base, self.db.pair.reference)
        playback.play_video(path, srts, self.playback_prefs(), session)

    def seek(self, video_id: str, seconds: float) -> bool:
        """Seek the matching library-owned mpv process when it is active.

        Example: `service.seek(video_id, 90)` avoids opening a second player.
        """

        return self._playback.seek(video_id, seconds)

    def close(self) -> None:
        """Quit this library's own mpv session, then save any pending word clicks.

        Example: app shutdown calls `service.close()` before Qt exits.
        """

        self._playback.quit()
        self.vocabulary.close()

    def _write_metadata(self, info: types.VideoInfo) -> None:
        """Keep the complete extractor sidecar for GUI-backfilled videos.

        Example: `_write_metadata(info)` creates `metadata/id.info.json`.
        """

        path = self.metadata_dir / f"{info.meta.identity.video_id}.info.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(info.document, ensure_ascii=False, indent=2)
        path.write_text(content, encoding="utf-8")

    @staticmethod
    def _placeholder_meta(path: Path, video_id: str) -> types.VideoMeta:
        """Derive the best offline title from a canonical or legacy filename.

        Example: `_placeholder_meta(Path("Title [id].mkv"), id)`.
        """

        title = path.stem.removesuffix(f"[{video_id}]").strip() or video_id
        ident = types.VideoIdentity(video_id, youtube.watch_url(video_id), title)
        origin = types.VideoOrigin("Unknown channel", None, None)
        details = types.VideoDetails(None, None, "", None, None)
        return types.VideoMeta(ident, origin, details)

    @staticmethod
    def _is_live(record: types.VideoRecord) -> bool:
        """Prevent automatic pipeline work for active or scheduled streams.

        Example: `_is_live(record)` checks yt-dlp's live status.
        """

        return record.meta.details.live_status in types.LIVE_BLOCKED
