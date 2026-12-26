"""Verify resource measurement and the native dashboard with local fixtures."""

import io
import json
import os
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from unittest import mock
from urllib import error

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtGui, QtWidgets

from lexifluent import ai_http
from lexifluent import language_pairs
from lexifluent import library_gui
from lexifluent import library_service
from lexifluent import proc
from lexifluent import resource_storage as storage
from lexifluent import resource_usage as usage
from lexifluent import vocabulary_worker
from lexifluent import youtube


class ResourceTests(unittest.TestCase):
    """Exercise exact counters before rendering them for the user."""

    def test_inventory_separates_archives_copies_backups_and_language_pairs(self) -> None:
        """Make sure shared totals include both real copies and each catalog only once."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                "videos/movie.mkv": 1000, "videos/movie.en.srt": 8, "subtitles/movie.srt": 4,
                "subtitles/movie.en.srt": 8, "subtitles/movie.en.partial.json": 9,
                "audio/movie.opus": 21, "library/catalog.sqlite3": 20,
                "library/backups/snapshot.sqlite3": 30, "library/practice-audio/voices/nl/model.onnx": 50,
                "language-pairs/es-fr/videos/movie.mkv": 250,
                "language-pairs/es-fr/subtitles/movie.fr.srt": 11,
                "language-pairs/es-fr-2/subtitles/movie.fr.srt": 13,
                "language-pairs/nl-en-2/videos/movie.mkv": 300,
                "standalone/de-transcribe/logs/run.log": 12,
            }
            for name, size in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"x" * size)

            with (
                mock.patch.object(storage.whisper_local, "whisper_cache_root", return_value=root / "absent"),
                mock.patch.object(storage.zonos_install, "root", return_value=root / "absent"),
                mock.patch.object(storage.zonos_install, "model_cache", return_value=root / "absent"),
            ):
                snapshot = storage.scan(root, None)
            all_files = snapshot.scopes[storage.ALL_OUTPUT]
            sizes = {group.bucket: group.size for group in all_files.groups}
            self.assertEqual(all_files.size, sum(files.values()))
            self.assertEqual(sizes[storage.Bucket.VIDEO], 1550)
            self.assertEqual(sizes[storage.Bucket.PRIMARY], 4)
            self.assertEqual(sizes[storage.Bucket.TRANSLATED], 32)
            self.assertEqual(sizes[storage.Bucket.SIDECARS], 8)
            self.assertEqual(sizes[storage.Bucket.CHECKPOINTS], 9)
            self.assertEqual(sizes[storage.Bucket.PIPER], 50)
            self.assertEqual(snapshot.scopes[storage.STANDALONE].size, 12)
            self.assertEqual(snapshot.scopes["es-fr"].size, 261)
            self.assertEqual(snapshot.scopes["es-fr-2"].size, 13)
            self.assertEqual(snapshot.scopes["nl-en-2"].size, 300)
            self.assertEqual(all_files.largest[0].path, root / "videos/movie.mkv")

    def test_http_counts_retries_and_reported_tokens_without_retaining_content(self) -> None:
        """Count a throttled body and one complete usage report through real transport code."""

        raw = json.dumps({"usage": {
            "prompt_tokens": 25, "completion_tokens": 10, "total_tokens": 35,
            "prompt_tokens_details": {"cached_tokens": 5}, "completion_tokens_details": {"reasoning_tokens": 4},
        }}).encode()
        retry = error.HTTPError("https://example.invalid", 429, "Rate limited", {}, io.BytesIO(b"retry"))
        with tempfile.TemporaryDirectory() as tmp, usage.track(Path(tmp)):
            req = ai_http.Request("https://example.invalid", "Fixture", "sample-key", b"sample-request",
                                  work=ai_http.Work(model="example-model"))
            with (
                mock.patch.object(ai_http.request, "urlopen", side_effect=[retry, io.BytesIO(raw)]),
                mock.patch.object(ai_http.time, "sleep"),
            ):
                req.send(timeout=1, retries=1)
            row, = usage.Ledger(Path(tmp)).entries()
            self.assertEqual(row.model, "example-model")
            self.assertEqual(row.usage, usage.Usage(
                received=len(raw) + 5, sent=2 * len(req.body), attempts=2, responses=1,
                reports=1, input_tokens=25, output_tokens=10, cached_tokens=5, reasoning_tokens=4, tokens=35,
                input_reports=1, output_reports=1, cache_reports=1, reasoning_reports=1,
            ))
            db_bytes = usage.Ledger(Path(tmp)).path.read_bytes()
            self.assertNotIn(req.token.encode(), db_bytes)
            self.assertNotIn(req.body, db_bytes)

    def test_parallel_writers_increment_the_shared_root(self) -> None:
        """Aggregate process and thread writes without losing a successful response."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pair_root = language_pairs.LanguagePair.parse("es-fr").root(root)
            self.assertEqual(language_pairs.output_base(pair_root), root)
            with usage.track(root):
                with ThreadPoolExecutor(max_workers=4) as threads:
                    list(threads.map(lambda _: usage.record(usage.Kind.TEXT, "Provider", tokens=3), range(32)))
                script = ("from pathlib import Path; from lexifluent import resource_usage as u; "
                          "u.Ledger(Path(__import__('sys').argv[1])).add("
                          "u.Entry(u.date.today(), u.Kind.TEXT, 'Provider', '', u.Usage(tokens=4)))")
                proc.run([sys.executable, "-c", script, str(root)], quiet=True)
            row, = usage.Ledger(root).entries()
            self.assertEqual(row.usage.tokens, 100)

    def test_media_progress_subtracts_part_and_keeps_human_output(self) -> None:
        """Meter resumed bytes from complete subprocess records without polluting the trace."""

        video_id = "aaaaaaaaaaa"
        with tempfile.TemporaryDirectory() as tmp, usage.track(Path(tmp)):
            directory = Path(tmp)
            name = video_id + ".f251.webm"
            (directory / (name + ".part")).write_bytes(b"x" * 100)
            meter = youtube.DownloadMeter((directory,), video_id, force=False)
            fields = "\t".join((json.dumps(name), "140", "downloading"))
            visible = "[download] 30% ETA 00:01"
            line = visible + youtube._METER_MARK + fields
            result = proc.run(
                [sys.executable, "-c", f"print({line!r})"],
                quiet=True, capture_stdout=True, output_filter=meter.filter,
            )
            self.assertEqual(result.stdout.strip(), visible)
            meter.filter(visible + youtube._METER_MARK + "\t".join((json.dumps(name), "180", "finished")))
            meter.flush()
            row, = usage.Ledger(directory).entries()
            self.assertEqual(row.usage.received, 80)

    def test_resources_tab_loads_fixture_counters_and_reuses_its_view(self) -> None:
        """Open the real tab, render nonempty charts, and return after visiting Library."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(vocabulary_worker.VocabularyService, "start"):
            root = Path(tmp)
            usage.Ledger(root).add(usage.Entry(
                date.today(), usage.Kind.TEXT, "Provider", "test-model",
                usage.Usage(received=2048, sent=1024, attempts=1, responses=1, reports=1,
                            input_reports=1, input_tokens=3, tokens=3),
            ))
            usage.Ledger(root).add(usage.Entry(
                date.today() - timedelta(days=40), usage.Kind.TEXT, "Provider", "test-model",
                usage.Usage(reports=1, responses=1, tokens=6),
            ))
            for age, task, model, stats in (
                (0, "word_order/de-it/generate", "first", usage.Performance(3, 2, 1, 0, 900, 4, 3)),
                (0, "word_order/de-it/generate", "second", usage.Performance(1, 1, 0, 0, 100, 2, 0)),
                (40, "word_order/de-it/generate", "first", usage.Performance(1, 0, 0, 1)),
                (0, "word_order/de-it/review", "first", usage.Performance(1, 1)),
            ):
                usage.Ledger(root).add(usage.Result(date.today() - timedelta(days=age), task, "Groq", model, stats))
            service = library_service.LibraryService(root, {"python": Path(sys.executable)})
            window = library_gui.LibraryWindow(service)
            self.addCleanup(window.deleteLater)
            try:
                profiles = language_pairs.Registry(root)
                learner = profiles.next_profile(language_pairs.DEFAULT)
                profiles.select(learner, "Ada")
                window.set_pair_menu(lambda: None, profiles)
                window._media_timer.stop()
                window._pipeline_timer.stop()
                window._timer.stop()
                window.show()
                tabs = window._workspace_tabs
                idx = next(i for i in range(tabs.count()) if tabs.tabText(i) == "Resources")
                scopes = {key: storage.Breakdown((), ()) for key in ("nl-en", "nl-en-2")}
                with mock.patch.object(storage, "scan", return_value=storage.Snapshot(scopes, 100, 50, 0)):
                    tabs.setCurrentIndex(idx)
                    page = window._workspaces.currentWidget()
                    deadline = time.monotonic() + 5
                    while page._task is not None and time.monotonic() < deadline:
                        app.processEvents()
                        time.sleep(.01)
                self.assertIs(page.window(), window)
                scope = page._disk._scope
                self.assertEqual(scope.itemText(scope.findData("nl-en")), "Dutch · English (1)")
                scope.setCurrentIndex(scope.findData("nl-en-2"))
                self.assertEqual(scope.currentText(), "Dutch · English — Ada")
                profiles.select(learner, "Lea")
                window.refresh_profiles()
                self.assertEqual(scope.currentData(), "nl-en-2")
                self.assertEqual(scope.currentText(), "Dutch · English — Lea")
                self.assertEqual([card.text() for card in page._cards], ["0 B", "2.0 KiB", "1.0 KiB", "3"])
                inner = page.findChild(QtWidgets.QTabWidget)
                for subtab in (1, 2, 3):
                    inner.setCurrentIndex(subtab)
                    app.processEvents()
                    self.assertIsInstance(page.grab(), QtGui.QPixmap)
                self.assertEqual(page._activity._ai_table.item(0, 1).text(), "test-model")
                self.assertEqual(page._activity._ai_table.item(0, 4).text(), "—")
                task, table = page._performance._task, page._performance._table
                task.setCurrentIndex(task.findData("word_order/de-it/review"))
                self.assertEqual(table.item(0, 2).text(), "—")
                task.setCurrentIndex(task.findData("word_order/de-it/generate"))
                self.assertIn("second", table.item(0, 0).text())
                self.assertIn("3/4", table.item(1, 2).text())
                self.assertIn("2/3", table.item(1, 1).text())
                page._period.setCurrentIndex(page._period.findData(0))
                self.assertIn("2/4", table.item(1, 1).text())
                self.assertEqual(table.item(1, 4).text(), "1")
                self.assertEqual(page._cards[3].text(), "9")
                tabs.setCurrentIndex(0)
                tabs.setCurrentIndex(idx)
                self.assertIs(window._workspaces.currentWidget(), page)
            finally:
                window._prepare_to_quit()
                window.hide()
