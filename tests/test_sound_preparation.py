"""Verify first-run sound preparation before navigation, including a change of voice."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtTest, QtWidgets

from lexifluent import library_db, library_practice_ready, listening_voices
from lexifluent import practice, practice_ready, practice_sequence, practice_service
from lexifluent import practice_tracks, pronunciation
from tests import listening_fixtures, practice_fixtures


class SoundPreparationTests(unittest.TestCase):
    """Run real Qt workers against an isolated catalog, e.g. before the first quiz opens."""

    @mock.patch.object(listening_voices, "available", return_value=True)
    def test_guided_start_prepares_sound_and_repairs_audio(self, _available):
        """Stay on the first mode while all three quizzes prepare, then enter sound offline."""
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with tempfile.TemporaryDirectory() as root:
            db = library_db.LibraryDb(Path(root) / "catalog.sqlite3")
            db.initialize()
            practice_fixtures.seed(db)
            provider = practice_fixtures.FakeGenerator()
            speech = listening_fixtures.Speech()
            audio = pronunciation.Audio(db, speech=speech)
            engine = practice_service.PracticeService(db, provider, audio=audio)
            track = practice_tracks.Track.SOUND
            opts = practice.RoundOptions(direction=track.direction, count=2)
            db.set_setting("practice_options", opts.model_dump_json())
            practice_sequence.Cursor().save(db)
            ready = library_practice_ready.PracticeReady(db)
            # Keep production direction discovery, isolating the three word quizzes.
            ready._modes = {"practice": (opts, engine)}
            ready._speech = None
            ready._check_verb_index = lambda: None
            try:
                policy = practice_ready.question_policy(engine)
                for voice in ("first", "replacement"):
                    speech.profile = voice
                    ready.check()
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        QtTest.QTest.qWait(20)
                        rows = db.practice_stock(track, opts, policy)
                        if rows and engine.sound_ready(rows) and not ready._tasks and not ready._scan:
                            break
                    else:
                        self.fail(str(db.practice_prepare_status(track.value)))
                    self.assertEqual(practice_sequence.Cursor.read(db).track, practice_tracks.Track.WORD_NL_EN)
                    self.assertIsNone(db.practice_active(track.direction.value))
                    provider.available = False
                self.assertCountEqual([direction for _, direction in provider.calls], list(practice.Direction))
                self.assertEqual(len(speech.calls), 4)
                speech.available = False
                session = ready.load_round(track, opts, engine, lambda _: None, fresh=True)
                self.assertEqual(db.practice_summary(session)["planned"], 2)
                self.assertEqual(len(speech.calls), 4)
                speech.profile = "third"
                speech.available = True
                self.assertTrue(ready._missing(track, opts, engine, fresh=True))
                ready.prepare(lambda _: None)
                self.assertFalse(ready._missing(track, opts, engine, fresh=True))
                self.assertEqual(db.practice_ready(track.kind, opts, policy), session)
                self.assertEqual(len(speech.calls), 6)
            finally:
                ready.stop()
                ready._pool.waitForDone()
                app.processEvents()
