"""Exercise individual additions against disposable SQLite catalogs, e.g. shared Shorts."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import library_feed
from lexifluent import library_service
from lexifluent import library_types as types


class SingleVideoTests(unittest.TestCase):
    """Keep the real catalog and downloader queue, substituting only YouTube responses."""

    def setUp(self) -> None:
        """Use an older upload, e.g. a lesson published before the channel cutoff."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self._root = Path(tmp.name)
        self._feed = mock.Mock(spec=library_feed.YtDlpFeed)
        self._service = library_service.LibraryService(self._root, {"python": Path(sys.executable)}, feed=self._feed)
        self._db = self._service.db
        self._id = "AbC-12_xYz0"
        document = {"id": self._id, "title": "Lesson", "channel": "Teacher", "timestamp": 100}
        self._meta = library_feed.video_meta(document)
        self._feed.video_info.return_value = types.VideoInfo(self._meta, document)

    def test_only_one_lookup_and_job_for_multiple_link_forms(self) -> None:
        """Discard playlist and timestamp data, e.g. when sharing a watch page."""

        self._service.add_video(f" https://www.youtube.com/watch?list=PL123&v={self._id}&t=20 ")
        self.assertEqual(self._db.pipeline_jobs(), [])
        self.assertEqual(self._db.channels(), [])
        self.assertIsNone(self._db.video(self._id).subscription_id)
        for link in (self._id, f"youtu.be/{self._id}?si=xyz", f"https://m.youtube.com/shorts/{self._id}"):
            self.assertEqual(self._service.add_video(link, download=True), self._id)
        self._feed.video_info.assert_called_once_with(f"https://www.youtube.com/watch?v={self._id}")
        self._feed.channel.assert_not_called()
        self.assertEqual(len(self._db.videos()), 1)
        job, = self._db.pipeline_jobs()
        self.assertEqual((job.video_id, job.kind), (self._id, types.PipelineKind.DOWNLOAD))
        self.assertTrue((self._root / "metadata" / f"{self._id}.info.json").is_file())

    def test_failed_or_wrong_lookup_leaves_no_rows(self) -> None:
        """Reject invalid inputs and mismatched extractor results before creating download work."""

        for value in ("", "@teacher", "youtube.com/playlist?list=123", f"https://example.org/watch?v={self._id}",
                      "https://[bad", "https://youtu.be/short"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self._service.add_video(value, download=True)
        self._feed.video_info.assert_not_called()
        with self.assertRaises(ValueError):
            self._service.add_video("bbbbbbbbbbb", download=True)
        self._feed.video_info.side_effect = RuntimeError("Unavailable")
        with self.assertRaisesRegex(RuntimeError, "Unavailable"):
            self._service.add_video(self._id, download=True)
        self.assertFalse(self._service.metadata_dir.exists())
        self.assertEqual(self._db.videos(), [])
        self.assertEqual(self._db.pipeline_jobs(), [])

    def test_manual_video_survives_retention_and_untracking(self) -> None:
        """Keep the personal list across restart, e.g. after the channel drops this upload."""

        self._db.set_setting("channel_published_after", "2026-04-01")
        self._service.add_video(self._id)
        self._service.scan_local()
        self._db.initialize()
        channel = self._service.track_channel("@teacher", True)
        empty = types.ChannelSnapshot(channel.url, "UC1", "Teacher", [], True)
        self._db.store_snapshot(channel.channel_id, empty)
        result = self._db.store_snapshot(channel.channel_id, empty._replace(videos=[self._meta]))
        self.assertEqual(result.new_ids, [])
        self.assertEqual(result.queued, [])
        self.assertEqual(self._db.store_snapshot(channel.channel_id, empty).pruned, 0)
        self.assertEqual(self._db.video(self._id).subscription_id, channel.channel_id)
        self._db.remove_channel(channel.channel_id)
        self.assertTrue(self._db.video(self._id).manually_added)
        self.assertIsNone(self._db.video(self._id).subscription_id)
        self._db.forget_added_video(self._id)
        self.assertIsNone(self._db.video(self._id))
        self._service.add_video(self._id)
        self._feed.video_info.assert_called_once()

    def test_existing_download_preserves_history_and_subscription(self) -> None:
        """Reuse an existing row offline, e.g. adding a watched channel video to the list."""

        channel = self._service.track_channel("@teacher", False)
        self._db.upsert_video(self._meta, channel.channel_id)
        self._service.video_dir.mkdir()
        video = self._service.video_dir / f"{self._id}.mkv"
        video.write_bytes(b"video")
        self._service.scan_local()
        self._db.mark_watched(self._id)
        before = self._db.video(self._id)
        self._service.add_video(self._id, download=True)
        self.assertEqual(self._db.video(self._id), before._replace(manually_added=True))
        self.assertEqual(self._db.pipeline_jobs(), [])
        self._db.forget_added_video(self._id)
        self.assertEqual(self._db.video(self._id), before)
        self.assertTrue(video.is_file())
        self._feed.video_info.assert_not_called()
