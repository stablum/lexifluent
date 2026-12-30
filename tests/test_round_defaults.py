"""Compare native round settings with startup preparation, e.g. on a fresh install."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets

from lexifluent import library_db, library_practice, library_practice_ready
from lexifluent import listening_voices, practice_tracks, word_order


class RoundDefaultsTests(unittest.TestCase):
    """Check all destinations without generating questions or downloading voices."""

    @classmethod
    def setUpClass(cls):
        """Share Qt with other native tests, e.g. the practice navigation suite."""
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        """Isolate preferences, e.g. a previous ten-question round must be explicit."""
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.db = library_db.LibraryDb(Path(tmp) / "catalog.sqlite3")
        self.db.initialize()
        self.enterContext(mock.patch.object(listening_voices, "available", return_value=True))
        self.ready = library_practice_ready.PracticeReady(self.db)
        self.addCleanup(self.ready.stop)

    def test_fresh_rounds_match_preparation(self):
        """Verify question totals and the passage shape, e.g. two paragraphs with two open answers."""
        view = library_practice.PracticeView(SimpleNamespace(db=self.db))
        self.addCleanup(view.close)
        requests = {track: opts for track, opts, _ in self.ready._requests()}
        tracks = practice_tracks.Track
        self.assertEqual(set(requests), set(tracks) - {tracks.GRAMMAR})
        counts = dict.fromkeys(tracks, 3)
        counts |= dict.fromkeys((tracks.READ_COMPREHENSION, tracks.LISTEN_COMPREHENSION), 4)
        five = tracks.SOUND, tracks.WORD_DICTATION, tracks.VERB_FORMS, tracks.WORD_ORDER, tracks.PHRASE_ORDER
        counts |= dict.fromkeys(five, 5)
        counts |= dict.fromkeys((tracks.WORD_TO_REFERENCE, tracks.WORD_TO_LEARNING, tracks.GRAMMAR), 7)
        for track in tracks:
            with self.subTest(track=track):
                panel = view._panels[library_practice.Page.for_track(track)]
                if track.kind == "practice":
                    count = panel._controls.fields.options().count
                elif track.kind == "word_order":
                    count = panel._options.fields.options().count
                    for opts in (requests[track], panel._options.fields.options()):
                        self.assertEqual(opts.extras, 3)
                else:
                    count = panel._view.options.fields.options().count
                self.assertEqual(count, counts[track])
                if track in requests:
                    self.assertEqual(requests[track].count, count)
                if track.kind == "comprehension":
                    for opts in (requests[track], panel._view.options.fields.options()):
                        self.assertEqual((opts.paragraphs, opts.mc, opts.open), (2, 2, 2))

    def test_saved_word_order_size_stays_local(self):
        """Keep an existing ten-question preference without applying it to phrase order."""
        tracks = practice_tracks.Track
        self.db.set_setting(tracks.WORD_ORDER.settings_key, word_order.Options(count=10).model_dump_json())
        counts = {track: opts.count for track, opts, _ in self.ready._requests()}
        self.assertEqual(counts[tracks.WORD_ORDER], 10)
        self.assertEqual(counts[tracks.PHRASE_ORDER], 5)
