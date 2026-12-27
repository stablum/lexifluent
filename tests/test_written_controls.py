"""Verify that the shared answer box leaves room for corrections and receives typing from its window.

Example: a one-line translation takes one line on screen once its feedback appears.
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtTest
from PySide6 import QtWidgets

from lexifluent import library_practice_controls as controls
from lexifluent import library_theme
from lexifluent import library_written_controls as written

ANSWER = "De leerling loopt naar school."


class AnswerBoxTests(unittest.TestCase):
    """Measure the real card layout; e.g. the box grows while typing and shrinks for feedback."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share the native event loop, e.g. for layout and key events."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Restore the standard sizes afterwards, e.g. following a 200% exercise scale."""

        self.addCleanup(library_theme.apply_size, 10, exercise_scale=100)
        library_theme.apply_size(10, exercise_scale=100)

    def _view(self) -> written.WritingView:
        """Show a fresh question in a typical practice panel, e.g. a sentence translation."""

        view = written.WritingView(QtWidgets.QWidget(), written.WritingCard())
        self.addCleanup(view.close)
        library_theme.style_exercise(view, "")
        view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        view.resize(700, 460)
        view.show()
        view.card.show_question(written.Question(source="The student walks to school.", hint="Shopping",
                                                 instruction="Translate the whole sentence into Dutch."))
        self.app.processEvents()
        return view

    def _rows(self, editor: written.SentenceEdit) -> float:
        """Count the text lines that fit in the box, e.g. two in an empty translation."""

        room = editor.viewport().height() - 2 * editor.document().documentMargin()
        return room / editor.fontMetrics().lineSpacing()

    def test_box_grows_with_typing_up_to_a_limit(self) -> None:
        """Keep every line of a normal answer visible, e.g. without scrolling inside the box."""

        editor = self._view().card.editor
        self.assertEqual(int(self._rows(editor)), 2)
        for lines in range(2, 7):
            QtTest.QTest.keyClick(editor, QtCore.Qt.Key.Key_Return, QtCore.Qt.KeyboardModifier.ShiftModifier)
            QtTest.QTest.keyClicks(editor, "woord")
            self.app.processEvents()
            self.assertEqual(int(self._rows(editor)), lines)
            self.assertEqual(editor.verticalScrollBar().maximum(), 0)
        limit = editor.height()
        editor.setPlainText("\n".join([ANSWER] * 20))
        self.app.processEvents()
        self.assertEqual(editor.height(), limit)
        self.assertGreater(editor.verticalScrollBar().maximum(), 0)
        editor.clear()
        self.app.processEvents()
        self.assertEqual(int(self._rows(editor)), 2)

    def test_correction_is_visible_without_scrolling(self) -> None:
        """Drop spare lines after submission, e.g. so the correct translation fits below a short answer."""

        view = self._view()
        editor = view.card.editor
        editor.setPlainText(ANSWER)
        view.card.show_feedback(written.Feedback(correct=False, corrected=ANSWER, translation="The student walks to school.",
                                                 explanation="Use the present tense.", errors=[]))
        self.app.processEvents()
        self.assertEqual(int(self._rows(editor)), 1)
        scroll = view.findChild(QtWidgets.QScrollArea)
        self.assertEqual(scroll.verticalScrollBar().maximum(), 0)

    def test_box_refits_after_width_and_scale_changes(self) -> None:
        """Show the whole answer in a narrow pane and at 200%, e.g. beside a reading passage."""

        card = written.WritingCard(editor=written.SentenceEdit(lines=1))
        self.addCleanup(card.close)
        library_theme.style_exercise(card, "")
        card.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        card.editor.setPlainText(ANSWER)
        card.show()
        narrow, wide = 320, 600
        for width, scale, lines in ((wide, 100, 1), (narrow, 100, 2), (wide, 100, 1), (wide, 200, 2), (wide, 100, 1)):
            with self.subTest(width=width, scale=scale):
                library_theme.apply_size(10, exercise_scale=scale)
                card.resize(width, 460)
                self.app.processEvents()
                self.assertEqual(int(self._rows(card.editor)), lines)
                self.assertEqual(card.editor.verticalScrollBar().maximum(), 0)


class StrayTypingTests(unittest.TestCase):
    """Send keys to the native window, as a keyboard does, while another control has the focus."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share the native event loop, e.g. for real focus changes."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _open(self, field: QtWidgets.QWidget) -> None:
        """Surround an answer field with the kinds of controls found on a practice page."""

        self.field = field
        self.button = QtWidgets.QPushButton("Verbs")
        self.voices = QtWidgets.QComboBox()
        self.voices.addItems(["Anna", "Hugo"])
        self.rail = QtWidgets.QListWidget()
        self.rail.addItems(["01", "02"])
        self.passage = QtWidgets.QTextBrowser()
        self.passage.setPlainText("Een lange tekst. " * 400)
        self.count = QtWidgets.QSpinBox()
        self.win = QtWidgets.QWidget()
        self.addCleanup(self.win.close)
        layout = QtWidgets.QVBoxLayout(self.win)
        for widget in (self.button, self.voices, self.rail, self.passage, self.count, field):
            layout.addWidget(widget)
        self.win.resize(500, 600)
        self.win.show()
        self.app.processEvents()
        self.presses = []
        self.button.clicked.connect(lambda: self.presses.append(True))

    def _type(self, text: str) -> None:
        """Let Qt route each key from the window, e.g. to a focused list first."""

        for char in text:
            QtTest.QTest.keyClick(self.win.windowHandle(), char)

    def _click(self, widget: QtWidgets.QWidget) -> None:
        """Press the mouse at window level so the focus policy applies."""

        point = widget.mapTo(self.win, widget.rect().center())
        QtTest.QTest.mouseClick(self.win.windowHandle(), QtCore.Qt.MouseButton.LeftButton,
                                QtCore.Qt.KeyboardModifier.NoModifier, point)

    def _answer(self) -> str:
        """Read either kind of answer field, e.g. a sentence or a single word."""

        return self.field.text() if isinstance(self.field, QtWidgets.QLineEdit) else self.field.toPlainText()

    def test_typing_continues_after_clicking_elsewhere(self) -> None:
        """Keep every character, including a first Space, without operating the clicked control."""

        for make in (written.SentenceEdit, controls.RecallEdit):
            self._open(make())
            for widget in (self.button, self.rail, self.passage):
                with self.subTest(field=make.__name__, clicked=type(widget).__name__):
                    self.field.clear()
                    self._click(widget)
                    self.assertTrue(widget.hasFocus())
                    self._type("Ik ben")
                    self.assertTrue(self.field.hasFocus())
                    presses = len(self.presses) + (widget is self.button)
                    self._click(widget)
                    self._type(" naar huis")
                    self.assertEqual(self._answer(), "Ik ben naar huis")
                    self.assertEqual(len(self.presses), presses)
            self.field.clear()
            self.voices.setFocus()
            self._type("Hugo")
            self.assertEqual((self._answer(), self.voices.currentText()), ("Hugo", "Anna"))

    def test_typing_resumes_at_the_caret(self) -> None:
        """Continue where the learner was editing, e.g. a word added inside the sentence."""

        self._open(written.SentenceEdit())
        self.field.setPlainText("Ik naar huis")
        cursor = self.field.textCursor()
        cursor.setPosition(2)
        self.field.setTextCursor(cursor)
        self._click(self.button)
        self._type(" gaa")
        self._click(self.button)
        QtTest.QTest.keyClick(self.win.windowHandle(), QtCore.Qt.Key.Key_Backspace)
        self.assertEqual(self._answer(), "Ik ga naar huis")

    def test_other_controls_keep_their_own_keys(self) -> None:
        """Leave keyboard navigation, number boxes and shortcuts alone, e.g. Ctrl+C in a passage."""

        self._open(written.SentenceEdit())
        self.field.setPlainText("Ik ben")
        self.field.setFocus()
        QtTest.QTest.keyClick(self.win.windowHandle(), QtCore.Qt.Key.Key_Backtab)
        self.button.setFocus()
        self._type(" ")
        self.assertEqual(len(self.presses), 1)
        self.count.setFocus()
        self.count.selectAll()
        self._type("12")
        self.assertEqual(self.count.value(), 12)
        self.passage.setFocus()
        mods = QtCore.Qt.KeyboardModifier
        for modifier in (mods.ControlModifier, mods.AltModifier):
            QtTest.QTest.keyClick(self.win.windowHandle(), QtCore.Qt.Key.Key_C, modifier)
        self.assertTrue(self.passage.hasFocus())
        self.assertEqual(self._answer(), "Ik ben")

    def test_space_scrolls_the_passage_until_writing_starts(self) -> None:
        """Let a learner page through the text before answering."""

        self._open(written.SentenceEdit())
        self._click(self.passage)
        self._type(" ")
        self.assertGreater(self.passage.verticalScrollBar().value(), 0)
        self.assertEqual(self._answer(), "")

    def test_only_an_open_answer_takes_typing(self) -> None:
        """Ignore submitted and hidden answers, e.g. a multiple-choice question."""

        self._open(written.SentenceEdit())
        self.field.setReadOnly(True)
        self.button.setFocus()
        self._type("a")
        self.assertTrue(self.button.hasFocus())
        self.field.setReadOnly(False)
        self.field.hide()
        self._type("a")
        self.assertTrue(self.button.hasFocus())
        self.field.show()
        self._type("a")
        self.assertEqual(self._answer(), "a")

    def test_restored_draft_continues_at_its_end(self) -> None:
        """Append to saved text, but show a long submitted answer from its first line."""

        self._open(written.SentenceEdit())
        self.field.setPlainText("Ik ben")
        self._type(" thuis")
        self.assertEqual(self._answer(), "Ik ben thuis")
        card = written.WritingCard()
        self.addCleanup(card.close)
        card.show()
        card.show_question(written.Question(source="", hint="", instruction="", draft="\n".join([ANSWER] * 20)))
        self.app.processEvents()
        self.assertEqual(card.editor.verticalScrollBar().value(), 0)


if __name__ == "__main__":
    unittest.main()
