"""Verify that the shared answer box leaves room for corrections.

Example: a one-line translation takes one line on screen once its feedback appears.
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtTest
from PySide6 import QtWidgets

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


if __name__ == "__main__":
    unittest.main()
