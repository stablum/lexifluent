"""Exercise native vocabulary counts, complete terms, and occurrence replay without network.

Example: `python -m unittest tests.test_library_vocabulary` uses Qt offscreen.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtTest
from PySide6 import QtWidgets

from lexifluent import library_service
from lexifluent import library_theme
from lexifluent import library_vocabulary
from lexifluent import vocabulary as words
from lexifluent import vocabulary_translate


class VocabularyViewTests(unittest.TestCase):
    """Verify the displayed view reflects the relational history; e.g. repeated inflections."""

    @classmethod
    def setUpClass(cls) -> None:
        """Keep one QApplication for all native widget tests; e.g. queued selection signals."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Seed real captured events with deterministic translations; e.g. two source videos."""

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self._service = library_service.LibraryService(root, {"python": Path(sys.executable)}, feed=mock.Mock())
        self._service.vocabulary = mock.Mock()
        self._translator = vocabulary_translate.WordTranslator()
        for idx, (surface, title) in enumerate((("liep", "Dutch news"), ("liep", "Dutch conversation"), ("lopen", "Dutch news"))):
            text = f"Ik {surface} naar huis."
            token = words.Token(surface, 3, 3 + len(surface))
            cue = words.Cue(1000, 4000, text, [token])
            ctx = words.Context("nl", cue, token, "", "", "I walked home.", "en")
            source = words.Source(title, title, title, "https://youtu.be/example", str(root / "sample.mkv"))
            selection = words.Selection(source, ctx, 2, time.time() + idx, str(idx))
            self._service.db.vocab.save(selection, self._translator.cache_identity(ctx.document()))
        while row := self._service.db.vocab.claim_lookup("test"):
            meaning = words.Meaning("walked", "lopen", "to walk", "verb", "Past tense", "", False)
            self._service.db.vocab.finish_lookup(row["id"], "test", meaning)
        self._view = library_vocabulary.VocabularyView(self._service)
        self._view.resize(1180, 760)
        self._view.setStyleSheet(library_theme.STYLE)
        self._view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self._view.show()
        self.addCleanup(self._view.close)

    def test_headers_fit_until_manually_resized(self) -> None:
        """Fit the Linux font on first display, then respect a narrower Language column."""

        for table in (self._view._words, self._view._history):
            header = table.horizontalHeader()
            for col in range(header.count()):
                self.assertGreaterEqual(header.sectionSize(col), header.sectionSizeHint(col))
        self._view._words.setColumnWidth(1, 60)
        self._view.hide()
        self._view.show()
        self.assertEqual(self._view._words.columnWidth(1), 60)

    def test_counts_and_immutable_occurrence_replay(self) -> None:
        """Show one term with its clicked forms and both counts, without losing any occurrence."""

        dialog = self._view
        self.assertEqual(dialog._words.rowCount(), 1)
        self.assertEqual([dialog._words.item(0, col).text() for col in range(4)], ["lopen", "nl", "liep", "to walk"])
        self.assertEqual(dialog._words.item(0, 4).data(QtCore.Qt.ItemDataRole.DisplayRole), 3)
        self.assertEqual(dialog._words.item(0, 6).data(QtCore.Qt.ItemDataRole.DisplayRole), 2)
        dialog._words.selectRow(0)
        self.assertEqual(dialog._history.rowCount(), 3)
        dialog._history.selectRow(1)
        selected = dialog._selected_event()
        calls = []
        dialog.play_requested.connect(calls.append)
        QtTest.QTest.mouseClick(dialog._play, QtCore.Qt.MouseButton.LeftButton)
        self.assertEqual(calls, [selected])
        self.assertEqual(calls[0]["title"], "Dutch conversation")
        self.assertIn("Ik liep naar huis.", dialog._detail.toPlainText())
        dialog.refresh()
        self.assertEqual(dialog._selected_event()["id"], selected["id"])

    def test_search_and_retry_do_not_change_history(self) -> None:
        """Filter derived rows and reschedule failed lookups; e.g. no artificial extra clicks."""

        dialog = self._view
        dialog._search.setText("nothing matches")
        self.assertEqual(dialog._words.rowCount(), 0)
        self.assertEqual(dialog._history.rowCount(), 0)
        dialog._search.setText("liep")
        self.assertEqual(dialog._words.rowCount(), 1)
        dialog._search.clear()
        self.assertEqual(dialog._words.rowCount(), 1)
        dialog._retry()
        self._service.vocabulary.retry.assert_called_once_with()
        self.assertEqual(sum(row["clicks"] for row in self._service.db.vocab.summary()), 3)

    def test_failed_translation_is_explained(self) -> None:
        """Say what to do about a word without a meaning, e.g. after the AI service refused the key."""

        dialog, vocab = self._view, self._service.db.vocab
        token = words.Token("fiets", 4, 9)
        cue = words.Cue(1000, 4000, "Een fiets.", [token])
        ctx = words.Context("nl", cue, token, "", "", "A bicycle.", "en")
        source = words.Source("third", "Dutch news", "Dutch news", "https://youtu.be/example", "sample.mkv")
        vocab.save(words.Selection(source, ctx, 2, time.time(), "third"), self._translator.cache_identity(ctx.document()))
        vocab.finish_lookup(vocab.claim_lookup("test")["id"], "test", "OpenAI request failed with HTTP 401: Incorrect API key")
        dialog.refresh()
        items = {dialog._words.item(row, 0).text(): row for row in range(dialog._words.rowCount())}
        dialog._words.selectRow(items["fiets"])
        self.assertEqual(dialog._words.item(items["fiets"], 9).text(), "Failed · 1")
        self.assertEqual(dialog._history.item(0, 5).text(), "Failed")
        self.assertTrue(dialog._detail.toPlainText().startswith("fiets → Failed"))
        self.assertTrue(dialog._problem.isVisible())
        self.assertEqual(dialog._problem.title.text(), "AI service refused access")
        self.assertFalse(dialog._problem.fix.isHidden())
        self.assertNotIn("HTTP", dialog._problem.advice.text() + dialog._detail.toPlainText())
        dialog._words.selectRow(items["lopen"])
        self.assertFalse(dialog._problem.isVisible())

    @mock.patch("lexifluent.playback.play_video")
    def test_replay_finds_an_active_source_outside_catalog(self, play) -> None:
        """Reuse an already opened CLI-only source; e.g. avoid duplicate replay windows."""

        event = self._service.db.vocab.history("nl", "lopen")[0]
        event.update(video_id="second", source_key="youtube:second")
        self._service._playback = mock.Mock()
        self._service._playback.seek.side_effect = (False, True)
        self._service.play_occurrence(event)
        self.assertEqual(self._service._playback.seek.call_args_list,
                         [mock.call("second", 1), mock.call("youtube:second", 1)])
        play.assert_not_called()

    def test_render_preview(self) -> None:
        """Optionally capture the actual widget for visual QA; e.g. a review artifact."""

        if path := os.environ.get("LEXIFLUENT_VOCAB_PREVIEW"):
            self._view._words.selectRow(0)
            self._app.processEvents()
            self.assertTrue(self._view.grab().save(path))
