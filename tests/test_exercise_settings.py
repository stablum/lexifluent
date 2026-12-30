"""Edit exercise settings on their own tab and follow them into real rounds.

Example: `python -m unittest tests.test_exercise_settings` uses an injected question provider and no API key.
"""

import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtTest
from PySide6 import QtWidgets
import shiboken6

from tests import practice_fixtures
from lexifluent import exercise_options
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_exercise_options
from lexifluent import library_exercise_settings
from lexifluent import library_gui
from lexifluent import library_practice
from lexifluent import library_service
from lexifluent import library_theme
from lexifluent import practice_service
from lexifluent import practice_tracks


TRACK = practice_tracks.Track.WORD_TO_REFERENCE
READING = practice_tracks.Track.READ_COMPREHENSION


class _Case(unittest.TestCase):
    """Share an isolated catalog with four saved words and a local question writer."""

    @classmethod
    def setUpClass(cls) -> None:
        """Reuse one Qt application across the native pages."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        """Start with five-question defaults replaced by a round of three."""

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        path = self.root / "library" / "catalog.sqlite3"  # Where a library window looks for it.
        path.parent.mkdir()
        self.db = library_db.LibraryDb(path)
        self.db.initialize()
        practice_fixtures.seed(self.db)
        self.generator = practice_fixtures.FakeGenerator()
        self.engine = practice_service.PracticeService(self.db, self.generator)
        self.prefs = exercise_options.Store(self.db, TRACK)
        self.opts = self.prefs.load().model_copy(update={"count": 3})
        self.prefs.save(self.opts)

    def _start(self, opts) -> str:
        """Open a real round as an exercise does, e.g. with three questions."""

        return self.prefs.started(self.engine.start(opts, lambda _: None), opts)

    def _answer(self, session: str) -> bool:
        """Answer the round's next question, or report that none is left."""

        if row := self.db.practice.current(session):
            self.db.practice.answer(row["id"], row["correct_idx"], False, 900)
        return row is not None

    def _shown(self, widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
        """Render a page without opening a desktop window."""

        widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        widget.resize(1160, 900)
        widget.show()
        self.app.processEvents()
        return widget


class StoreTests(_Case):
    """Recognize rounds that no longer follow their exercise's settings."""

    def test_only_unanswered_rounds_become_outdated(self) -> None:
        """Compare with the settings a round began with, e.g. restoring them keeps the round."""

        longer = self.opts.model_copy(update={"count": 4})
        session = self._start(self.opts)
        self.assertIsNone(self.prefs.outdated)
        self.prefs.change(longer)
        self.assertEqual(self.prefs.outdated, session)
        self.prefs.change(self.opts)
        self.assertIsNone(self.prefs.outdated)
        self.prefs.change(longer)
        self.assertTrue(self._answer(session))
        self.assertEqual(self.prefs.outdated, session)
        while self._answer(session):
            pass
        self.assertIsNone(self.prefs.outdated)

    def test_round_from_an_earlier_version_is_recognized(self) -> None:
        """Give an unrecorded round the settings it was saved with before the first change."""

        session = self.engine.start(self.opts, lambda _: None)
        self.prefs.change(self.opts)
        self.assertIsNone(self.prefs.outdated)
        self.prefs.change(self.opts.model_copy(update={"include_early": True}))
        self.assertEqual(self.prefs.outdated, session)

    def test_grammar_topics_keep_separate_rounds(self) -> None:
        """Follow a new topic while the mixed round remains available to resume."""

        prefs = exercise_options.Store(self.db, practice_tracks.Track.GRAMMAR)
        mixed = prefs.load()
        session = prefs.started(self.db.grammar.start(mixed), mixed)
        self.assertEqual(prefs.active(), session)
        prefs.change(mixed.model_copy(update={"topic": "article"}))
        self.assertEqual(prefs.outdated, session)
        self.assertIsNone(prefs.active())
        self.assertEqual(self.db.grammar.active(), session)

    def test_damaged_settings_fall_back_to_the_defaults(self) -> None:
        """Keep every exercise usable after a faulty manual edit of the catalog."""

        for track in practice_tracks.Track:
            with self.subTest(track=track):
                self.db.set_setting(track.settings_key, "{broken")
                self.assertEqual(exercise_options.Store(self.db, track).load(), track.defaults)


class PageTests(_Case):
    """Edit real controls and read back what was saved."""

    def setUp(self) -> None:
        """Open the settings of the Dutch and English course."""

        super().setUp()
        self.page = library_exercise_settings.ExerciseSettingsPage(self.db, self.db)
        self.addCleanup(self.page.deleteLater)
        library_theme.style_widget(self.page, library_theme.STYLE)

    def test_every_option_of_every_exercise_has_a_field(self) -> None:
        """Fail when a new option is missing from the page, except those that define the exercise itself."""

        self.assertEqual(set(self.page.fields), set(practice_tracks.for_pair(self.db.pair)))
        for track in practice_tracks.Track:
            fields = library_exercise_options.Fields(track, "de")
            hidden = {"direction", "variant"}
            if track.kind == "practice" and track != practice_tracks.Track.WORD_TO_LEARNING:
                hidden.add("typed")  # Only answers in the learned language can be typed.
            if not getattr(track.defaults, "structures", True):
                hidden.add("structure")
            if track == practice_tracks.Track.VERB_TABLE:
                hidden.add("subject")  # A table always covers every person.
            for name in set(type(track.defaults).model_fields) - hidden:
                with self.subTest(track=track, option=name):
                    self.assertIsNotNone(fields[name])
            self.assertEqual(fields.options(), track.defaults)

    def test_courses_without_verb_lessons_hide_their_settings(self) -> None:
        """Match the Practice sidebar, e.g. for Spanish learners."""

        groups = practice_tracks.groups_for(language_pairs.LanguagePair.parse("es-fr"))
        self.assertEqual([title for title, _ in groups], ["Words", "Sentences", "Passages"])

    def test_quick_edits_are_saved_once_and_announced(self) -> None:
        """Save only the last of several steps and nothing when the value returns to the saved one."""

        changed = []
        self.page.options_changed.connect(changed.append)
        self._shown(self.page)
        count = self.page.fields[TRACK]["count"]
        self.assertEqual(count.value(), 3)
        for _ in range(4):
            count.stepUp()
        self.assertEqual(self.prefs.load().count, 3)
        QtTest.QTest.qWait(library_exercise_settings._PAUSE_MS + 200)
        self.assertEqual(self.prefs.load().count, 7)
        self.assertEqual(changed, [TRACK])
        self.assertEqual(self.page._feedback.text(), "Settings saved")
        count.stepUp()
        count.stepDown()
        self.page.save()
        self.assertEqual(changed, [TRACK])

    def test_leaving_the_page_saves_and_returning_reads_again(self) -> None:
        """Save a change made a moment before switching tabs, and show one made elsewhere."""

        self._shown(self.page)
        level = self.page.fields[READING]["level"]
        level.setCurrentIndex(level.findData("A2"))
        self.page.hide()
        prefs = exercise_options.Store(self.db, READING)
        self.assertEqual(prefs.load().level, "A2")
        prefs.save(prefs.load().model_copy(update={"level": "C1"}))
        self.page.show()
        self.assertEqual(level.currentData(), "C1")

    def test_impossible_totals_are_explained_and_not_saved(self) -> None:
        """Require at least one question about a passage."""

        self._shown(self.page)
        fields = self.page.fields[READING]
        before = exercise_options.Store(self.db, READING).load()
        fields["mc"].setValue(0)
        self.page.save()
        fields["open"].setValue(0)
        self.assertEqual(fields.problem, "Choose a total of 1–30 questions.")
        self.assertTrue(fields._problem.isVisible())
        self.page.save()
        saved = exercise_options.Store(self.db, READING).load()
        self.assertEqual((saved.mc, saved.open), (0, before.open))
        fields["open"].setValue(1)
        self.assertFalse(fields._problem.isVisible())

    def test_blocks_use_one_column_where_two_do_not_fit(self) -> None:
        """Avoid sideways scrolling, e.g. with a large interface font or in a narrow window."""

        self.addCleanup(library_theme.apply_size, library_theme.saved_size(self.db))
        library_theme.apply_size(5)  # Letters are about twice as wide as usual on the offscreen test platform.
        self._shown(self.page)
        first, second = (self.page.fields[track].parentWidget() for track in tuple(self.page.fields)[:2])
        scroll = self.page.findChild(QtWidgets.QScrollArea)
        for width, beside in ((1160, True), (480, False), (1160, True)):
            with self.subTest(width=width):
                self.page.resize(width, 900)
                self.app.processEvents()
                self.assertEqual(first.y() == second.y(), beside)
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
        self.page.hide()
        library_theme.apply_size(10)
        self.page.show()
        self.app.processEvents()
        self.assertNotEqual(first.y(), second.y())

    def test_wheel_scrolls_past_fields(self) -> None:
        """Change a value with the wheel only after selecting its field."""

        self._shown(self.page)
        count = self.page.fields[TRACK]["count"]

        def turn() -> None:
            """Send one real wheel step over the field."""

            pos = QtCore.QPointF(count.rect().center())
            event = QtGui.QWheelEvent(pos, count.mapToGlobal(pos), QtCore.QPoint(), QtCore.QPoint(0, 120),
                                      QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
                                      QtCore.Qt.ScrollPhase.NoScrollPhase, False)
            QtWidgets.QApplication.sendEvent(count, event)

        turn()
        self.assertEqual(count.value(), 3)
        with mock.patch.object(count, "hasFocus", return_value=True):
            turn()
        self.assertEqual(count.value(), 4)


class RoundTests(_Case):
    """Open Practice after a change and look at the questions a learner gets."""

    def setUp(self) -> None:
        """Prepare a Practice page with the local question writer."""

        super().setUp()
        self.db.set_setting("practice_last_track", TRACK.value)
        self.view = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=self.engine)
        self.addCleanup(self._close, self.view)
        self.quiz = self.view._panels[library_practice.Page.WORD_TO_REFERENCE]

    def _close(self, widget) -> None:
        """Finish background work before the catalog is deleted."""

        if shiboken6.isValid(widget):
            widget.close()
        QtCore.QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()

    def _wait(self, predicate) -> None:
        """Dispatch events until the page reaches the expected state."""

        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            # Release the GIL for cold worker imports such as wordfreq on Windows.
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(predicate(), self.quiz._prompt.text())

    def _change(self, **update) -> None:
        """Save settings while Practice is hidden, as the Exercise settings tab does."""

        self.view.hide()
        self.prefs.change(self.prefs.load().model_copy(update=update))
        self.view.reload_options(TRACK)

    def _open(self) -> str:
        """Show the word quiz and return the round of its first question."""

        self._shown(self.view)
        self.view.show_page()
        self._wait(lambda: self.quiz._current is not None)
        return self.quiz.round_id

    def test_open_round_follows_a_change_once(self) -> None:
        """Replace a started round after a change of its content and keep the given answer."""

        first = self._open()
        self.quiz._answers._buttons[self.quiz._current["correct_idx"]].click()
        self._change(count=2, include_early=True)
        self.assertEqual(self.quiz._controls.fields["count"].value(), 2)
        self.view.show()
        self._wait(lambda: self.quiz.round_id != first and self.quiz._current is not None)
        second = self.quiz.round_id
        self.assertEqual(self.db.practice.summary(second)["planned"], 2)
        self.assertEqual(self.db.practice.summary(first)["correct"], 1)
        self.view.hide()
        self.view.show()
        self.app.processEvents()
        self.assertEqual(self.quiz.round_id, second)

    def test_unavailable_round_leaves_the_open_one_to_resume(self) -> None:
        """Offer the earlier round after a failure and do not retry on every visit."""

        first = self._open()
        self._change(count=4)
        with mock.patch.object(self.engine, "start", side_effect=RuntimeError("offline")) as start:
            self.view.show()
            self._wait(lambda: self.quiz._next.text() == "Resume round")
            self.quiz._next.click()
            self.assertEqual(self.quiz.round_id, first)
            self.view.hide()
            self.view.show()
            self.app.processEvents()
            start.assert_called_once()
        self.assertEqual(self.quiz.round_id, first)
        self.assertIsNotNone(self.quiz._current)

    def test_full_practice_continues_with_the_new_settings(self) -> None:
        """Replace the guided run's own round, but keep it at hand while the new one is unavailable."""

        self.view._sequence.restart()
        first = self._open()
        self.assertEqual(self.view._sequence.round_for(TRACK), first)
        self._change(count=4)
        with mock.patch.object(self.engine, "start", side_effect=RuntimeError("offline")):
            self.view.show()
            self._wait(lambda: self.quiz._next.text() == "Resume round")
        self.quiz._next.click()
        self.assertEqual(self.view._sequence.round_for(TRACK), first)
        self._change(include_early=True)
        self.view.show()
        self._wait(lambda: self.quiz.round_id != first and self.quiz._current is not None)
        self.assertEqual(self.db.practice.summary(self.quiz.round_id)["planned"], 4)
        self.assertEqual(self.view._sequence.round_for(TRACK), self.quiz.round_id)

    def test_auto_read_follows_the_page(self) -> None:
        """Turn on automatic reading for the open exercise."""

        self._open()
        self.assertFalse(self.view._pronunciation._auto.isChecked())
        self.view.hide()
        page = library_exercise_settings.ExerciseSettingsPage(self.db, self.db)
        self.addCleanup(page.deleteLater)
        page._shared.auto_read.setChecked(True)
        page.save()
        with mock.patch.object(self.view._pronunciation, "_repeat"):
            self.view.show()
        self.assertTrue(self.view._pronunciation._auto.isChecked())

    @mock.patch("lexifluent.library_settings.startup.is_enabled", return_value=False)
    def test_tab_sits_beside_practice_and_reaches_its_round(self, _startup) -> None:
        """Click through the real window, e.g. change the length and return to a shorter quiz."""

        service = library_service.LibraryService(self.root, {"python": Path(sys.executable)})
        window = library_gui.LibraryWindow(service, app_settings=(self.db, service.out_dir))
        self.addCleanup(self.app.sendPostedEvents, None, QtCore.QEvent.Type.DeferredDelete)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window._prepare_to_quit)
        window._practice = self.view
        window._workspaces.addWidget(self.view)
        self._shown(window)
        tabs = window._workspace_tabs
        names = [tabs.tabText(idx) for idx in range(tabs.count())]
        self.assertEqual(names[2:5], ["Practice", "Exercise settings", "Settings"])
        tabs.setCurrentIndex(names.index("Practice"))
        self.view.show_page()
        self._wait(lambda: self.quiz._current is not None)
        first, prepared = self.quiz.round_id, mock.Mock()
        window.practice_changed.connect(prepared)
        menu = window.menuBar().actions()[0].menu()
        next(action for action in menu.actions() if action.text() == "Exercise settings…").trigger()
        page = window._exercise_settings
        self.assertIs(window._workspaces.currentWidget(), page)
        size = page._shared.sizeHint()
        library_theme.apply_size(library_theme.saved_size(self.db))
        self.assertEqual(page._shared.sizeHint(), size, "the frame should be styled from the first moment")
        page.fields[TRACK]["count"].setValue(2)
        tabs.setCurrentIndex(names.index("Practice"))
        prepared.assert_called()
        self._wait(lambda: self.db.practice.summary(first)["planned"] == 2 and self.quiz._current is not None)
        self.assertEqual(self.quiz.round_id, first)


if __name__ == "__main__":
    unittest.main()
