"""Apply bounded channel snapshots and select safe automatic downloads.

Example: `LibraryService` mixes in `ChannelServiceMixin` for scheduled checks.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from datetime import timezone

from lexifluent import i18n
from lexifluent import cfg
from lexifluent import library_artifacts
from lexifluent import library_feed
from lexifluent import library_types as types
from lexifluent import youtube


ReportFn = Callable[[str], None]


class ChannelServiceMixin:
    """Keep channel discovery and live-transition policy together.

    Example: `_check_channel` releases a pending stream after a later listing.
    """

    def _check_channel(
        self,
        channel: types.Channel,
        report: ReportFn,
        sidecars: library_artifacts.MetadataSidecars,
        discovered: Callable[[list[types.VideoMeta]], None] | None = None,
        *, scheduled: bool = False,
    ) -> list[str]:
        """Persist one snapshot and select safe future auto-download candidates.

        Example: `_check_channel(channel, report, sidecars)` returns new IDs after baseline.
        """

        initial_check = channel.baseline_at is None
        known_ids, feed_key = self.db.channel_history(channel.channel_id)
        use_cache = scheduled and not initial_check and not channel.last_error
        policy = self._channel_policy()._replace(
            scheduled=scheduled, youtube_id=channel.youtube_id, previous_feed=feed_key if use_cache else "",
        )
        snapshot = self._feed.channel(channel.url, policy, known_ids)
        if snapshot is None:
            self.db.mark_channel_check(channel.channel_id)
            return []
        snapshot = self._apply_sidecars(snapshot, sidecars, policy.published_after)
        archived = frozenset(
            meta.identity.video_id for meta in snapshot.videos if sidecars.get(meta.identity.video_id) is not None
        )
        result = self.db.store_snapshot(channel.channel_id, snapshot, archived=archived)
        new_ids = [video_id for video_id in result.new_ids if video_id not in archived]
        if not initial_check and discovered:
            new_set = set(new_ids)
            videos = [
                meta._replace(origin=meta.origin._replace(channel=snapshot.title))
                for meta in snapshot.videos if meta.identity.video_id in new_set
            ]
            # Publish committed discoveries before report() can observe cancellation.
            discovered(videos)
        if not snapshot.complete:
            warning = "Partial refresh: Streams could not be checked; history preserved"
            self.db.mark_channel_check(channel.channel_id, warning)
            report(f"{snapshot.title}: {warning}")
        locale = youtube.metadata_locale(self.db.pair.learning) or i18n.tr("default")
        summary = i18n.tr(
            "{title}: {kept} retained, {new} new",
            title=snapshot.title, kept=len(snapshot.videos), new=len(new_ids),
        )
        if result.pruned:
            summary += " · " + i18n.tr("Old remote entries removed: {count}", count=result.pruned)
        titles = i18n.tr(
            "YouTube locale requested: {locale_name} · saved titles changed: {changed}",
            locale_name=locale, changed=result.titles_changed,
        )
        report(f"{summary} · {titles}")
        return result.queued

    @staticmethod
    def _apply_sidecars(
        snapshot: types.ChannelSnapshot,
        sidecars: library_artifacts.MetadataSidecars,
        published_after: int | None,
    ) -> types.ChannelSnapshot:
        """Use durable metadata before deciding if flat channel rows are retained.

        Example: an undated old row stays excluded after its first full lookup.
        """

        videos = []
        for meta in snapshot.videos:
            cached = sidecars.get(meta.identity.video_id)
            if cached is None:
                videos.append(meta)
                continue
            fresh = meta.details
            old = cached.details
            title = meta.identity.title
            ident = meta.identity._replace(
                title=title if title != meta.identity.video_id else cached.identity.title,
            )
            origin = meta.origin._replace(
                channel=meta.origin.channel if meta.origin.channel != "Unknown channel" else cached.origin.channel,
                channel_id=meta.origin.channel_id or cached.origin.channel_id,
                published_at=(
                    meta.origin.published_at
                    if meta.origin.published_at is not None
                    else cached.origin.published_at
                ),
            )
            status = fresh.live_status
            if status is None and old.live_status in types.LIVE_BLOCKED:
                status = types.LIVE_UNKNOWN
            details = fresh._replace(
                duration=fresh.duration if fresh.duration is not None else old.duration,
                view_count=fresh.view_count if fresh.view_count is not None else old.view_count,
                description=fresh.description or old.description,
                thumbnail_url=fresh.thumbnail_url or old.thumbnail_url,
                live_status=status,
            )
            videos.append(types.VideoMeta(ident, origin, details))
        if published_after is not None:
            videos = [
                meta
                for meta in videos
                if meta.origin.published_at is None
                or meta.origin.published_at >= published_after
            ]
        return snapshot._replace(videos=videos)

    def _channel_policy(self) -> library_feed.ChannelScanPolicy:
        """Build bounded discovery policy from validated persisted settings.

        Example: the default scans 50 recent entries from each channel tab.
        """

        raw_limit = self.db.setting(
            "channel_recent_limit",
            str(cfg.DEFAULT_LIBRARY_CHANNEL_RECENT_LIMIT),
        )
        try:
            requested_limit = int(raw_limit)
        except ValueError:
            requested_limit = cfg.DEFAULT_LIBRARY_CHANNEL_RECENT_LIMIT
        limit = min(
            cfg.MAX_LIBRARY_CHANNEL_RECENT_LIMIT,
            max(1, requested_limit),
        )
        published_after = None
        cutoff = self.db.setting("channel_published_after", "").strip()
        try:
            if cutoff:
                value = datetime.strptime(cutoff, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                published_after = int(value.timestamp())
        except ValueError:
            pass
        return library_feed.ChannelScanPolicy(
            limit,
            cfg.MAX_LIBRARY_CHANNEL_RECENT_LIMIT,
            published_after,
        )
