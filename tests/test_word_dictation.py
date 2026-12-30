"""Hear one word and type it: local questions, homophones, spelling checks and the native quiz.

Example: `python -m unittest tests.test_word_dictation` needs no network, voice or audio device.
"""

import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtTest, QtWidgets

from lexifluent import exercise_options, library_db, library_practice, library_workers
from lexifluent import practice, practice_activity, practice_service, practice_tracks, pronunciation, sound_pairs
from tests import listening_fixtures, practice_fixtures


_DICTATION = practice.Direction.WORD_DICTATION
_TERMS = [("hart", "heart", "Mijn hart klopt."), ("winkel", "shop", "De winkel is open."),
          ("land", "land", "Het land is groot.")]


def _twins(words, _language):
    """Replace the eSpeak check with two known pairs, e.g. hart sounds like hard."""

    return {word: {"hart": ["hard"], "land": ["landt"]}.get(word, []) for word in words}


class WordDictationTests(unittest.TestCase):
    """Use saved words and silent recordings in an isolated catalog."""

    def setUp(self) -> None:
        """Make any request to the AI provider fail, since these questions are written locally."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        practice_fixtures.seed(self.db, _TERMS)
        provider = practice_fixtures.FakeGenerator()
        provider.available = False
        self.speech = listening_fixtures.Speech()
        self.engine = practice_service.PracticeService(self.db, provider, audio=pronunciation.Audio(self.db, speech=self.speech))
        self.opts = practice.RoundOptions(direction=_DICTATION, count=3)

    def _contents(self, twins=_twins) -> dict[str, dict]:
        """Prepare a round and read its questions by word, without showing them."""

        with mock.patch.object(sound_pairs, "homophones", side_effect=twins):
            session = self.engine.start(self.opts, lambda _: None)
        rows = self.db.prep.session_questions("practice", session)
        return {body["surface"]: body for body in (json.loads(row["body_json"]) for row in rows)}

    def test_meaning_is_shown_only_when_the_sound_leaves_a_choice(self) -> None:
        """Hint at hart but not at winkel, and never print the answer itself, e.g. English 'land' for land."""

        contents = self._contents()
        self.assertEqual({word: body["cue"] for word, body in contents.items()}, {"hart": "heart", "winkel": "", "land": ""})
        self.assertEqual(len(self.speech.calls), 3)

    def test_unchecked_words_show_their_meaning(self) -> None:
        """Stay usable where pronunciations cannot be compared, e.g. in an installation without Piper."""

        for twins in (lambda *_: None, OSError("eSpeak failed")):
            with self.subTest(twins=twins), self.db._connect() as conn:
                conn.execute("DELETE FROM practice_presentations")
                conn.execute("DELETE FROM practice_questions")
            contents = self._contents(twins)
            self.assertEqual({word: body["cue"] for word, body in contents.items()}, {"hart": "heart", "winkel": "shop", "land": ""})

    @unittest.skipUnless(importlib.util.find_spec("piper"), "Piper is required for the local phoneme check")
    def test_real_pronunciations_reveal_homophones(self) -> None:
        """Compare actual Dutch phonemes, e.g. ei and ij, or a final d and t."""

        found = sound_pairs.homophones(["hart", "peil", "Winkel"], "nl")
        self.assertIn("hard", found["hart"])
        self.assertIn("pijl", found["peil"])
        self.assertEqual(found["Winkel"], [])
        # A listener expects the common word, and the word list also holds misspellings and stress marks.
        found = sound_pairs.homophones(["wij", "wei", "misschien", "dat"], "nl")
        self.assertNotIn("wei", found["wij"])
        self.assertIn("wij", found["wei"])
        self.assertNotIn("mischien", found["misschien"])
        self.assertNotIn("dát", found["dat"])
        self.assertIsNone(sound_pairs.homophones(["hart"], "xx"))

    def test_spelling_has_its_own_schedule(self) -> None:
        """Mark a homophone wrong, and leave Sound alike and both translations of the word untouched."""

        with mock.patch.object(sound_pairs, "homophones", side_effect=_twins):
            session = self.engine.start(self.opts, lambda _: None)
        outcomes = {}
        while row := self.db.practice.current(session):
            self.assertEqual((bool(row["typed"]), row["choices"]), (True, []))
            word = row["content"]["answer"]
            result = self.db.practice.answer(row["id"], "hard" if word == "hart" else f" {word.upper()} ", False, 900)
            outcomes[word] = result["outcome"]
            self.assertEqual(json.loads(result["log_json"])["card_id"], -(1 << 32) - row["word_id"])
        self.assertEqual(outcomes, {"hart": "wrong", "winkel": "correct", "land": "correct"})
        for direction in practice.Direction:
            cards = [row["card_json"] for row in self.db.reviews.candidates(direction.value)]
            self.assertEqual(all(cards), direction == _DICTATION)
            self.assertEqual(any(cards), direction == _DICTATION)
        track = practice_tracks.Track.WORD_DICTATION
        self.assertEqual(self.db.practice.day_states(0, time.time()), {track.value: 1})
        self.assertEqual(practice_activity.read(self.db).week[-1].listening, 3)

    def test_answers_are_always_typed(self) -> None:
        """Derive the format from the exercise, e.g. from settings that every word quiz once shared."""

        self.assertTrue(practice.RoundOptions(direction=_DICTATION, typed=False).typed)
        shared = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=7)
        bound = practice_tracks.Track.WORD_DICTATION.bound(shared)
        self.assertEqual((bound.direction, bound.count, bound.typed), (_DICTATION, 7, True))
        self.assertFalse(practice_tracks.Track.SOUND.bound(shared).typed)

    def test_new_exercise_ignores_settings_from_before_it_existed(self) -> None:
        """Start with five words, although an early version left a shared round length of fifty behind."""

        old = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=50)
        self.db.set_setting("practice_options", old.model_dump_json())
        tracks = practice_tracks.Track.SOUND, practice_tracks.Track.WORD_DICTATION
        self.assertEqual([exercise_options.Store(self.db, track).load().count for track in tracks], [50, 5])

    def test_quiz_plays_the_word_and_checks_the_typed_answer(self) -> None:
        """Open the exercise from the sidebar, listen again, type a homophone and read the correction."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        track = practice_tracks.Track.WORD_DICTATION
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET ambiguous=1 WHERE meaning<>'heart'")
        with mock.patch.object(sound_pairs, "homophones", side_effect=_twins):
            self.engine.start(self.opts.model_copy(update={"count": 1}), lambda _: None, background=True)
        view = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=self.engine)
        view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        controls, quiz = view._pronunciation, view._quizzes[_DICTATION]
        controls._audio = self.engine.audio
        quiz._controls.fields["count"].setValue(1)

        def wait(ready) -> None:
            """Let the workers and queued signals finish, e.g. preparing the recording."""

            deadline = time.monotonic() + 10
            while not ready() and time.monotonic() < deadline:
                QtTest.QTest.qWait(10)
            self.assertTrue(ready())

        def close() -> None:
            """Release the panels before their catalog is removed."""

            view.close()
            QtCore.QThreadPool.globalInstance().waitForDone(10000)
            for group in library_workers.Pool:
                group.pool().waitForDone(10000)
            app.processEvents()

        self.addCleanup(close)
        with mock.patch.object(controls._player, "play") as play:
            view.show_page(True)
            view.show()
            view._nav._buttons.button(library_practice.Page.for_track(track)).click()
            wait(lambda: quiz._current is not None and play.called)
            self.assertEqual((quiz._prompt.text(), quiz._context.text()), ("Type the word you hear", "Meaning: heart"))
            self.assertTrue(quiz._recall.isVisible() and not quiz._answers.isVisible())
            self.assertEqual(controls._listen.text(), "Replay word")
            self.assertFalse(controls._auto.isVisible())
            self.assertNotIn("hart", " ".join(label.text() + label.toolTip() for label in view.findChildren(QtWidgets.QLabel)
                                               if label.isVisible()))
            QtTest.QTest.keyClicks(quiz._recall, "hard")
            QtTest.QTest.keyClick(quiz._recall, QtCore.Qt.Key.Key_Return)
            self.assertEqual(quiz._result.text(), "Not quite · hart — heart")
            quiz._details.setChecked(True)
            self.assertTrue(quiz._explanation.text().startswith("Next review:"))
            self.assertTrue(quiz._recall.isReadOnly())


if __name__ == "__main__":
    unittest.main()
