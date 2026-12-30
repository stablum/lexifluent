"""Verify first-run sound preparation before navigation, including a change of voice."""

import collections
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
from lexifluent import language_pairs, sound_pairs
from tests import listening_fixtures, practice_fixtures


class SoundPreparationTests(unittest.TestCase):
    """Run real Qt workers against an isolated catalog, e.g. before the first quiz opens."""

    def test_native_warnings_do_not_replace_phonemes(self):
        """Recover the worker's result even when a Linux runtime logs extra output."""
        def noisy_worker(cmd, **kwargs):
            """Model a successful eSpeak call alongside a native diagnostic."""
            Path(cmd[-1]).write_text('{"huis": "hœys"}', encoding="utf-8")
            return mock.Mock(stdout="Native device warning\n")

        with (
            mock.patch.object(sound_pairs.importlib.util, "find_spec", return_value=True),
            mock.patch.object(sound_pairs.proc, "run", side_effect=noisy_worker) as run,
        ):
            self.assertEqual(sound_pairs.transcribe(["huis"], "nl"), {"huis": "hœys"})
            self.assertFalse(Path(run.call_args.args[0][-1]).exists())

    def test_german_contrasts(self):
        """Check all playable directions with eSpeak, including umlauts and ß."""
        pair = language_pairs.LanguagePair.parse("de-it")
        words = list(sound_pairs.available(pair))
        phones = sound_pairs.transcribe(words, "de")
        self.assertEqual(len(words), 99)
        for word in words:
            draft = sound_pairs.reviewed(1, word, pair)["draft"]
            options = [word, *(d["text"].lower() for d in draft["distractors"])]
            self.assertEqual(len(set(options)), 3)
            self.assertFalse(sound_pairs.rejection(options, phones), word)
        self.assertIn("kette", sound_pairs.hints("Kutte", "de"))
        self.assertIsNone(sound_pairs.reviewed(1, "Kutte", language_pairs.LanguagePair.parse("de-fr")))

    def test_german_first_round_without_text_requests(self):
        """Replay the laptop's 14 captured forms with a cold catalog and unavailable provider."""
        words = ("Gänsehaut Kutte überstehen bettelten Vermummten harten erklingen Stil "
                 "Damals herbeikommen drin nasse kriegen miterlebst").split()
        pair = language_pairs.LanguagePair.parse("de-it")
        with tempfile.TemporaryDirectory() as root:
            db = library_db.LibraryDb(pair.root(Path(root)) / "library" / "catalog.sqlite3")
            db.initialize()
            practice_fixtures.seed(db, [(word, "prova", word) for word in words])
            provider = practice_fixtures.FakeGenerator()
            provider.available = False
            speech = listening_fixtures.Speech()
            audio = pronunciation.Audio(db, speech=speech)
            engine = practice_service.PracticeService(db, provider, audio=audio)
            opts = practice.RoundOptions(direction=practice.Direction.SOUND, count=10)
            engine.start(opts, lambda _: None, background=True, cached_first=True)
            speech.available = False
            session = engine.start(opts, lambda _: None, cached_only=True)
            self.assertEqual(db.practice.summary(session)["planned"], 10)
            self.assertEqual(len(speech.calls), 10)
            self.assertFalse(provider.calls)

    def test_new_groups_reopen_quota_failure_only_once(self):
        """Recover from an old cloud cooldown without resetting every retry on startup."""
        pair = language_pairs.LanguagePair.parse("de-it")
        track = practice_tracks.Track.SOUND.value
        with tempfile.TemporaryDirectory() as root:
            db = library_db.LibraryDb(pair.root(Path(root)) / "library" / "catalog.sqlite3")
            db.initialize()
            with db._connect() as conn:
                conn.execute("DELETE FROM settings WHERE key='german_sound_groups'")
            for first in (True, False):
                self.assertTrue(db.prep.claim(track, "test"))
                db.prep.done(track, "test", "HTTP 429")
                db.initialize()
                self.assertEqual(db.prep.status(track)["next_at"] == 0, first)

    @mock.patch.object(listening_voices, "available", return_value=True)
    def test_guided_start_prepares_sound_and_repairs_audio(self, _available):
        """Stay on the first mode while all four quizzes prepare, then enter sound offline; dictation asks no provider."""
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
            # Keep production direction discovery, isolating the four word quizzes.
            ready._modes = {"practice": (opts, engine)}
            ready._speech = None
            ready._check_verb_index = lambda: None
            try:
                policy = practice_ready.question_policy(engine, track.direction)
                for voice in ("first", "replacement"):
                    speech.profile = voice
                    ready.check()
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        QtTest.QTest.qWait(20)
                        rows = db.stock.questions(track, opts, policy)
                        if rows and engine.sound_ready(rows) and not ready._tasks and not ready._scan:
                            break
                    else:
                        self.fail(str(db.prep.status(track.value)))
                    self.assertEqual(practice_sequence.Cursor.read(db).track, practice_tracks.Track.WORD_TO_REFERENCE)
                    self.assertIsNone(db.practice.active(track.direction.value))
                    provider.available = False
                self.assertCountEqual([direction for _, direction in provider.calls],
                                      [d for d in practice.Direction if d != practice.Direction.WORD_DICTATION])
                # Dictation may choose the same words, so count the recordings of each word: one per voice.
                takes = collections.Counter(text for text, _ in speech.calls)
                self.assertEqual(set(takes.values()), {2})
                self.assertLessEqual(set(engine._sound_texts(rows)), takes.keys())
                recorded = len(speech.calls)
                speech.available = False
                session = ready.load_round(track, opts, engine, lambda _: None, fresh=True)
                self.assertEqual(db.practice.summary(session)["planned"], 2)
                self.assertEqual(len(speech.calls), recorded)
                speech.profile = "third"
                speech.available = True
                self.assertTrue(ready._missing(track, opts, engine, fresh=True))
                ready.prepare(lambda _: None)
                self.assertFalse(ready._missing(track, opts, engine, fresh=True))
                self.assertEqual(db.prep.ready_round(track.kind, opts, policy), session)
                again = collections.Counter(text for text, _ in speech.calls[recorded:])
                self.assertEqual(set(again.values()), {1})
                self.assertLessEqual(set(engine._sound_texts(rows)), again.keys())
            finally:
                ready.stop()
                ready._pool.waitForDone()
                app.processEvents()
