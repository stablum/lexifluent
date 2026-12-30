"""Practice whole Dutch conjugation tables, from the checked draft to the marked cells.

Example: `python -m unittest tests.test_verb_tables` types seven forms with real Qt events and no API calls.
"""

import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtTest
from PySide6 import QtWidgets
import shiboken6

from tests import practice_fixtures
from lexifluent import exercise_options
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_exercise_options
from lexifluent import library_practice
from lexifluent import practice_activity
from lexifluent import practice_ready
from lexifluent import practice_score
from lexifluent import practice_service
from lexifluent import practice_tracks
from lexifluent import pronunciation_stock
from lexifluent import verb_forms
from lexifluent import verb_generate
from lexifluent import verb_practice as verbs
from lexifluent import verb_service
from lexifluent import verb_stats
from lexifluent import verb_tables


_TRACK = practice_tracks.Track.VERB_TABLE
_KEYS = QtCore.Qt.Key


def _table(target_id: int, *answers: str, u: tuple[str, ...] = ()) -> dict:
    """Write one draft table with optional extra forms for u, e.g. ‘heeft’ beside ‘hebt’."""

    forms = {person: {"answer": answer, "alternatives": list(u) if person == "u" else []}
             for person, answer in zip(verb_tables.PERSONS, answers, strict=True)}
    return {"target_id": target_id, "forms": forms, "explanation": "Hebben is irregular in the singular.", "notes": ""}


_HEBBEN = ("heb", "hebt", "hebt", "heeft", "hebben", "hebben", "hebben")


class TableRules(unittest.TestCase):
    """Check drafts and grades without a catalog or a window."""

    def test_a_draft_needs_a_bare_form_for_every_person(self) -> None:
        """Refuse subjects and missing persons, but drop a repeated alternative, e.g. from a careless writer."""

        draft = verb_tables.Draft(**_table(1, *_HEBBEN, u=("hebt", "heeft", "Heeft")))
        self.assertEqual(draft.forms.u.alternatives, ["heeft"])
        with self.assertRaises(ValueError):
            verb_tables.Draft(**_table(1, "ik heb", *_HEBBEN[1:]))
        incomplete = _table(1, *_HEBBEN)
        del incomplete["forms"]["jullie"]
        with self.assertRaises(ValueError):
            verb_tables.Draft(**incomplete)

    def test_each_cell_is_graded_for_its_own_person(self) -> None:
        """Accept a checked variant only where it belongs, e.g. heeft for u but not for jij."""

        content = _table(1, *_HEBBEN, u=("heeft",))
        answer = "Heb\nheeft\nheeft\nheeft\n\nhebben\nhebben"
        grade = verb_tables.Grade.assess(answer, content)
        grade.check(answer)
        self.assertEqual((grade.correct, grade.partial), (False, 5 / 7))
        self.assertEqual(grade.corrected.split("\n"), ["heb", "hebt", "heeft", "heeft", "hebben", "hebben", "hebben"])
        self.assertEqual(verb_tables.matches(answer, grade.corrected), [True, False, True, True, False, True, True])
        with self.assertRaises(ValueError):
            grade.model_copy(update={"correct": True}).check(answer)

    def test_options_offer_no_person(self) -> None:
        """Leave out the subject choice, which a table with every person does not have."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        for track, expected in ((_TRACK, False), (practice_tracks.Track.VERB_FORMS, True)):
            fields = library_exercise_options.Fields(track, "nl")
            self.assertEqual("subject" in fields._inputs, expected)
        self.assertEqual(practice_tracks.Track.for_options("verb", _TRACK.defaults), _TRACK)
        app.processEvents()


class TableFlow(unittest.TestCase):
    """Play a prepared round in the native window."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share the Qt application with the other native tests."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Stage two checked tables in a temporary catalog, through the real writer and audit path."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        catalog = [row for row in self.db.lexicon.verbs() if row["lemma"] == "hebben"]
        self.enterContext(mock.patch.object(self.db.lexicon, "verbs", return_value=catalog))
        self.options = verb_tables.Options(count=2, source="starter", focus="everyday")
        self.db.set_setting(_TRACK.settings_key, self.options.model_dump_json())
        self.provider = verb_generate.VerbGenerator(pair=language_pairs.DEFAULT)
        self.engine = verb_service.VerbService(self.db, self.provider)
        with mock.patch.object(self.provider, "_request", side_effect=self._reply) as api:
            self.engine.start(self.options, lambda _: None, background=True)
        self.assertEqual(api.call_count, 2)
        self.enterContext(mock.patch.object(self.provider, "_request", side_effect=AssertionError("Unexpected API request")))

    def _reply(self, schema, _prompt, document):
        """Write the same table for both tenses and approve it, since only the flow matters here."""

        targets = document["targets"]
        self.assertEqual({(row["lemma"], row["subject"], row["structure"]) for row in targets}, {("hebben", "all", "table")})
        self.assertEqual(len({row["tense"] for row in targets}), 2)
        if schema is verb_tables.Drafts:
            return schema(questions=[_table(row["target_id"], *_HEBBEN, u=("heeft",)) for row in targets])
        self.assertIs(schema, verbs.Verdicts)
        return schema(verdicts=[verbs.Verdict(target_id=row["target_id"], valid=True, reason="Checked") for row in targets])

    def _open(self):
        """Show the exercise and wait for its first table."""

        vocab = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        view = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=vocab)
        self.addCleanup(self._close, view)
        view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        view.resize(1160, 900)
        panel = view._panels[library_practice.Page.VERB_TABLE]
        panel._engine = self.engine
        view.show_page(True)
        view.show()
        view.activateWindow()
        self.app.setActiveWindow(view)
        view._nav._buttons.button(library_practice.Page.VERB_TABLE).click()
        self._wait(lambda: panel._run.row is not None)
        return view, panel

    def _close(self, view) -> None:
        """Finish background work before the temporary catalog disappears."""

        if shiboken6.isValid(view):
            view.close()
        QtCore.QThreadPool.globalInstance().waitForDone(5000)

    def _wait(self, predicate) -> None:
        """Dispatch Qt events until a worker has delivered its result."""

        deadline = time.monotonic() + 5
        while not predicate() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(predicate())

    def _type(self, *forms: str) -> None:
        """Type into whichever cell has the focus and press Enter after each form."""

        for form in forms:
            QtTest.QTest.keyClicks(self.app.focusWidget(), form)
            QtTest.QTest.keyClick(self.app.focusWidget(), _KEYS.Key_Return)

    def test_a_table_is_typed_checked_and_marked_per_person(self) -> None:
        """Skip a cell by accident, repair it, then see one mistake beside its own row."""

        policy = practice_ready.question_policy(self.engine)
        self.assertEqual(len(self.db.stock.questions(_TRACK, self.options, policy)), 2)
        texts = pronunciation_stock.Stock(self.db, audio=mock.Mock())._questions(_TRACK, self.options, self.engine)
        self.assertEqual(texts[0], "ik heb, jij hebt, u hebt, hij heeft, wij hebben, jullie hebben, zij hebben")

        view, panel = self._open()
        card, table = panel._view.card, panel._view.card.editor
        self.assertEqual((card._source.text(), panel._view.action.text()), ("hebben", "Check table"))
        self.assertFalse(panel._view.action.isEnabled())
        self.assertIs(self.app.focusWidget(), table._cells[0])

        self._type("heb", "", "heeft", "heeft", "hebben", "hebben", "hebben")
        self.assertIsNone(panel._run.row["answer_text"])  # The empty row keeps Enter from checking.
        self.assertIs(self.app.focusWidget(), table._cells[1])
        QtTest.QTest.keyClick(table._cells[1], _KEYS.Key_Up)
        self.assertIs(self.app.focusWidget(), table._cells[0])
        QtTest.QTest.keyClick(table._cells[0], _KEYS.Key_Down)
        QtTest.QTest.keyClicks(self.app.focusWidget(), "heb")
        table._cells[-1].setFocus()
        QtTest.QTest.keyClick(table._cells[-1], _KEYS.Key_Return)
        self._wait(lambda: panel._run.row["outcome"] is not None)

        self.assertEqual(panel._run.row["answer_text"], "heb\nheb\nheeft\nheeft\nhebben\nhebben\nhebben")
        self.assertEqual([label.text() for label in table._corrections], ["✓", "hebt", "✓", "✓", "✓", "✓", "✓"])
        self.assertEqual([cell.property("mark") for cell in table._cells], ["right", "wrong"] + ["right"] * 5)
        self.assertEqual(table._cells[1].accessibleDescription(), "Correction: hebt")
        self.assertIn("6 of 7 forms correct", card._verdict.text())
        self.assertFalse(card._correction.isVisible())
        self.assertEqual(card._translation.text(), "hebben — to have")
        self.assertTrue(table.isReadOnly())
        self.assertEqual(view._spoken[library_practice.Page.VERB_TABLE][1],
                         "ik heb, jij hebt, u heeft, hij heeft, wij hebben, jullie hebben, zij hebben")

        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 30)
        panel._view.action.click()
        self._wait(lambda: panel._run.row["outcome"] is None)
        self.assertEqual((table.toPlainText().strip(), table.isReadOnly()), ("", False))
        self.assertEqual({label.text() for label in table._corrections}, {""})
        self.assertFalse(card._translation.isVisible())
        self.assertIs(self.app.focusWidget(), table._cells[0])
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 30)
        self._type("heb", "hebt", "hebt", "heeft", "hebben", "hebben", "hebben")
        self._wait(lambda: panel._run.row["outcome"] == "correct")
        self.assertEqual(card._verdict.text(), "Correct")

        self.assertEqual(practice_activity.day_states(self.db, datetime.now()), {_TRACK: practice_activity.DayStatus.COMPLETED})
        day = practice_activity.read(self.db).week[-1]
        self.assertEqual((day.verb_tables, day.verb_forms, day.verbs, day.verb_lemmas), (2, 0, 0, 1))
        mode, = practice_score.daily(self.db)[-1].modes
        self.assertEqual((mode.track, mode.answers), (_TRACK, 2))
        self.assertAlmostEqual(mode.score, (6 / 7 + 1) / 2)
        self.assertEqual([row["variant"] for row in verb_stats.snapshot(self.db)["daily"]], ["table"])

    def test_typing_after_a_click_elsewhere_returns_to_the_last_cell(self) -> None:
        """Continue in the same row after using a button, and paste a line break without moving other answers."""

        view, panel = self._open()
        table = panel._view.card.editor
        self._type("heb", "hebt")
        panel._view.action.setFocus()
        QtTest.QTest.keyClick(view.window().windowHandle(), _KEYS.Key_H, QtCore.Qt.KeyboardModifier.NoModifier)
        self.assertIs(self.app.focusWidget(), table._cells[2])
        self.assertEqual(table._cells[2].text().lower(), "h")
        table._cells[2].setText("hebt\n")
        self.assertEqual(table.toPlainText(), "heb\nhebt\nhebt\n\n\n\n")

    def test_a_half_filled_table_survives_a_shorter_round(self) -> None:
        """Change the number of tables while typing, e.g. from two to one."""

        _view, panel = self._open()
        session, ident = panel.round_id, panel._run.row["id"]
        self._type("heb", "hebt")
        exercise_options.Store(self.db, _TRACK).change(self.options.model_copy(update={"count": 1}))
        panel._view.options.reload()
        panel.renew()
        self._wait(lambda: panel._run.row is not None)
        self.assertEqual((panel.round_id, panel._run.row["id"]), (session, ident))
        self.assertEqual(self.db.verb.summary(session)["planned"], 1)
        self.assertEqual(panel._view.card.editor.toPlainText(), "heb\nhebt\n\n\n\n\n")

    def test_a_saved_attempt_survives_a_restart(self) -> None:
        """Reopen a submitted table that was not graded yet, e.g. after the app was closed."""

        session = self.db.verb.create(self.options, self.db.stock.questions(
            _TRACK, self.options, practice_ready.question_policy(self.engine)), "{}")
        row = self.db.verb.current(session)
        self.db.verb.submit(row["id"], "\nhebt\n\n\n\n\n", 900)
        _view, panel = self._open()
        table = panel._view.card.editor
        self.assertEqual([cell.text() for cell in table._cells], ["", "hebt", "", "", "", "", ""])
        self.assertTrue(table.isReadOnly())
        self.assertEqual(panel._view.action.text(), "Retry checking")

    def test_forms_and_tables_keep_separate_rounds(self) -> None:
        """Start a table round beside an open round of single forms, since both use the same tables in the catalog."""

        def reply(schema, _prompt, document):
            """Offer one form for the only single-form target."""

            target, = document["targets"]
            if schema is verb_forms.Drafts:
                return schema(questions=[verb_forms.Draft(target_id=target["target_id"], answer="heb", alternatives=[],
                                                         explanation="First person.")])
            return schema(verdicts=[verbs.Verdict(target_id=target["target_id"], valid=True, reason="Checked")])

        single = verb_forms.Options(count=1, source="starter", subject="ik", focus="present")
        with mock.patch.object(self.provider, "_request", side_effect=reply):
            forms_id = self.engine.start(single, lambda _: None)
        table_id = self.engine.start(self.options, lambda _: None)
        self.assertEqual((self.db.verb.active("forms"), self.db.verb.active("table")), (forms_id, table_id))
        self.assertEqual(self.db.verb.current(table_id)["content"]["forms"]["hij"]["answer"], "heeft")


if __name__ == "__main__":
    unittest.main()
