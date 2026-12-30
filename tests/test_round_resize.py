"""Change the length of open rounds and check that the answers stay in them.

Example: `python -m unittest tests.test_round_resize` uses injected question providers and no API key.
"""

import functools
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtWidgets

from tests import practice_fixtures
from tests import sentence_fixtures
from tests import test_word_order
from tests import verb_fixtures
from lexifluent import exercise_options
from lexifluent import library_db
from lexifluent import library_exercise_options
from lexifluent import library_practice
from lexifluent import practice_service
from lexifluent import practice_stock
from lexifluent import practice_tracks
from lexifluent import sentence_service
from lexifluent import verb_service
from lexifluent import word_order_service


_NOUNS = [{"surface": f"woord{idx}", "lemma": f"woord{idx}", "pos": "noun", "meaning": f"term {idx}"} for idx in range(4)]

# Written answers need more columns than a choice or an order of blocks.
_GRADED = ",answer_text='answer',elapsed_ms=900,graded_at=3,grade_json='{}'"
_ANSWERS = {"verb": _GRADED, "sentence": _GRADED, "grammar": ",answer_text='answer'"}


def _catalog(case: unittest.TestCase) -> library_db.LibraryDb:
    """Open an isolated catalog with four saved nouns, one more than the first rounds use."""

    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    db = library_db.LibraryDb(Path(folder.name) / "catalog.sqlite3")
    db.initialize()
    verb_fixtures.seed_vocab(db, _NOUNS)
    return db


class StoreTests(unittest.TestCase):
    """Resize real rounds of every kind without the pages around them."""

    def setUp(self) -> None:
        """Share one catalog and local question writers."""

        self.db = _catalog(self)
        self.engines = {"practice": practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator()),
                        "verb": verb_service.VerbService(self.db, verb_fixtures.FakeVerbProvider()),
                        "sentence": sentence_service.SentenceService(self.db, sentence_fixtures.SimpleSentenceProvider()),
                        "word_order": word_order_service.Service(self.db, test_word_order.Provider())}

    def _begin(self, track, opts, *, replace: bool = False) -> str:
        """Start or continue a round as its page does, e.g. with four questions instead of three."""

        if track == practice_tracks.Track.GRAMMAR:
            start = functools.partial(self.db.grammar.start, opts)
        else:
            start = functools.partial(self.engines[track.kind].start, opts, lambda _: None)
        return exercise_options.Store(self.db, track).begin(opts, start, replace=replace)

    @staticmethod
    def _options(track, count: int, **changes):
        """Ask for a short round, e.g. three verb transformations from the starter list."""

        source = {"source": "starter"} if track.kind == "verb" else {}
        return track.defaults.model_copy(update={"count": count, **source, **changes})

    def _rows(self, track, session: str) -> list[dict]:
        """Read a round's questions in order together with what each one practises."""

        with self.db.catalog.connect() as conn:
            return [dict(row) for row in conn.execute(
                f"SELECT p.*,{practice_stock.TARGETS[track.kind]} AS target FROM {track.kind}_presentations p "
                f"JOIN {track.kind}_questions q ON q.id=p.question_id WHERE p.session_id=? ORDER BY p.ordinal", (session,))]

    def _answer(self, track, session: str) -> int:
        """Record a correct answer to the first open question, and return its id."""

        ident = next(row["id"] for row in self._rows(track, session) if row["outcome"] is None)
        with self.db.catalog.connect() as conn:
            conn.execute(f"UPDATE {track.kind}_presentations SET shown_at=1,answered_at=2,outcome='correct'"
                         f"{_ANSWERS.get(track.kind, '')} WHERE id=?", (ident,))
        return ident

    def _states(self, track) -> dict[str, str]:
        """Read every stored round of an exercise with its status."""

        with self.db.catalog.connect() as conn:
            return dict(conn.execute(f"SELECT id,status FROM {track.kind}_sessions").fetchall())

    def test_every_exercise_grows_and_shrinks_around_its_answers(self) -> None:
        """Keep the round, the answer and the order of the open questions in all exercises with a length."""

        tracks = practice_tracks.Track
        refuse = mock.Mock(side_effect=AssertionError("Fewer questions need no preparation"))
        for track in (tracks.WORD_TO_REFERENCE, tracks.WORD_TO_LEARNING, tracks.VERBS, tracks.SENTENCE_TO_LEARNING, tracks.WORD_ORDER,
                      tracks.PHRASE_ORDER, tracks.GRAMMAR):
            with self.subTest(track=track):
                others = self._states(track)
                session = self._begin(track, self._options(track, 3))
                answered = self._answer(track, session)
                before = self._rows(track, session)
                self.assertEqual(self._begin(track, self._options(track, 4)), session)
                rows = self._rows(track, session)
                self.assertEqual([row["id"] for row in rows[:3]], [row["id"] for row in before])
                self.assertEqual([row["ordinal"] for row in rows], [before[0]["ordinal"] + idx for idx in range(4)])
                self.assertEqual(len({row["target"] for row in rows}), 4)
                self.assertEqual(self._states(track), others | {session: "active"})
                prefs, opts = exercise_options.Store(self.db, track), self._options(track, 2)
                self.assertEqual(prefs.begin(opts, refuse, replace=False), session)
                self.assertEqual([row["id"] for row in self._rows(track, session)], [answered, before[1]["id"]])
                if track.kind in practice_tracks.QUESTION_KINDS:
                    self.assertTrue(self.db.prep.session_matches(track.kind, session, opts))
        with self.db.catalog.connect() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_round_cut_to_its_answers_is_complete(self) -> None:
        """End a round of three after two answers and forget the draft of the third."""

        track = practice_tracks.Track.SENTENCE_TO_LEARNING
        session = self._begin(track, self._options(track, 3))
        for _ in range(2):
            self._answer(track, session)
        last = self._rows(track, session)[2]["id"]
        self.db.written.open(track.kind, last)
        self.db.written.save_draft(track.kind, last, "Ik leer", 900)
        self.assertEqual(self._begin(track, self._options(track, 1)), session)
        self.assertEqual([row["outcome"] for row in self._rows(track, session)], ["correct", "correct"])
        self.assertEqual(self._states(track), {session: "completed"})

    def test_other_changes_and_explicit_requests_start_a_new_round(self) -> None:
        """Replace the round for new content settings, or when the learner asks for a new one."""

        track = practice_tracks.Track.WORD_ORDER
        first = self._begin(track, self._options(track, 2, extras=0))
        self._answer(track, first)
        second = self._begin(track, self._options(track, 3, extras=1))
        self.assertEqual(self._states(track), {first: "stopped", second: "active"})
        third = self._begin(track, self._options(track, 2, extras=1), replace=True)
        self.assertEqual(self._states(track), {first: "stopped", second: "stopped", third: "active"})
        self.assertEqual([len(self._rows(track, session)) for session in (first, second, third)], [2, 3, 2])

    def test_failed_preparation_leaves_the_round_alone(self) -> None:
        """Keep three questions available when the fourth cannot be written."""

        track = practice_tracks.Track.WORD_ORDER
        session = self._begin(track, self._options(track, 3))
        self._answer(track, session)
        prefs, failure = exercise_options.Store(self.db, track), mock.Mock(side_effect=OSError("offline"))
        with self.assertRaises(OSError):
            prefs.begin(self._options(track, 4), failure, replace=False)
        self.assertEqual((len(self._rows(track, session)), self._states(track)), (3, {session: "active"}))
        # Returning to the original length needs no questions either.
        self.assertEqual(prefs.begin(self._options(track, 3), failure, replace=False), session)


class WordOrderPageTests(unittest.TestCase):
    """Answer a question in the real Practice page, then change the round length."""

    def setUp(self) -> None:
        """Open Word order with three questions about four saved words."""

        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.app.setQuitOnLastWindowClosed(False)
        self.db = _catalog(self)
        track = practice_tracks.Track.WORD_ORDER
        self.prefs = exercise_options.Store(self.db, track)
        self.prefs.save(self.prefs.load().model_copy(update={"count": 3}))
        self.db.set_setting("practice_last_track", track.value)
        self.view = library_practice.PracticeView(SimpleNamespace(db=self.db))
        self.addCleanup(self._close)
        self.panel = self.view._panels[library_practice.Page.WORD_ORDER]
        self.panel._engine = word_order_service.Service(self.db, test_word_order.Provider())
        self.view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.view.resize(1160, 900)
        self.view.show()
        self.view.show_page()
        self._wait("0 / 3 answered")
        self.db.word_order.answer(self.panel._row["id"], [0, 1, 2, 3, 4], 900)
        self.db.word_order.viewed(self.panel._row["id"])
        self.panel._open_question()
        self._wait("1 / 3 answered")

    def _close(self) -> None:
        """Finish background work before the catalog is deleted."""

        self.view.close()
        QtCore.QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def _wait(self, counter: str) -> None:
        """Dispatch events until the counter shows the expected progress."""

        deadline = time.monotonic() + 10
        while self.panel._counter.text() != counter and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertEqual(self.panel._counter.text(), counter, self.panel._prompt.text())

    def _change(self, **update) -> None:
        """Save settings while Practice is hidden, as the Exercise settings tab does, and return."""

        self.view.hide()
        self.prefs.change(self.prefs.load().model_copy(update=update))
        self.view.reload_options(practice_tracks.Track.WORD_ORDER)
        self.view.show()

    def test_counter_keeps_the_answers_when_only_the_length_changes(self) -> None:
        """Continue at the same question with the same half-built sentence, in a longer and then a shorter round."""

        first, row = self.panel.round_id, self.panel._row["id"]
        self.panel._board.changed.emit([2, 0])
        self._change(count=4)
        self._wait("1 / 4 answered")
        self._change(count=2)
        self._wait("1 / 2 answered")
        self.assertEqual((self.panel.round_id, self.panel._row["id"], self.panel._board.selected), (first, row, [2, 0]))

    def test_round_options_resize_the_open_round(self) -> None:
        """Offer the button for another length only, then continue the same round with it."""

        first = self.panel.round_id
        options = self.panel.findChild(library_exercise_options.RoundMenu)
        buttons = options.menu.findChildren(QtWidgets.QPushButton)
        apply = next(button for button in buttons if button.text() == "Apply to this round")
        options.menu.aboutToShow.emit()
        self.assertFalse(apply.isEnabled())
        options.fields["count"].setValue(4)
        self.assertTrue(apply.isEnabled())
        extras = options.fields["extras"]
        extras.stepUp()
        self.assertFalse(apply.isEnabled())
        extras.stepDown()
        apply.click()
        self._wait("1 / 4 answered")
        self.assertEqual((self.panel.round_id, self.prefs.load().count), (first, 4))


if __name__ == "__main__":
    unittest.main()
