"""Native conjugation tables: seven short answers that are checked together.

Example: type loop, Enter, loopt, Enter and so on; Enter in the last row checks the complete table.
"""

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_practice_controls as controls
from lexifluent import library_theme
from lexifluent import library_verb_forms
from lexifluent import library_written_controls as written
from lexifluent import practice_tracks
from lexifluent import verb_practice as verbs
from lexifluent import verb_tables


_STYLE = f"""
QLineEdit {{ {written.FIELD_STYLE} padding: 3px 8px; }}
QLineEdit:focus {{ border-color: #4ea1f3; }}
QLineEdit[mark="right"] {{ color: #83e5af; }}
QLineEdit[mark="wrong"] {{ color: #ff8b8b; }}
QLabel {{ font-size: 12pt; color: #dce6f2; }}
QLabel#tableCorrection {{ font-weight: 600; color: #83e5af; }}
"""


class _Cell(QtWidgets.QLineEdit):
    """Take one person's form and stay the table's typing position, e.g. after a click on the tense."""

    def focusInEvent(self, event: QtGui.QFocusEvent) -> None:
        """Let the table pass later focus requests on to the cell that was used last."""

        super().focusInEvent(event)
        self.parentWidget().setFocusProxy(self)


class TableEdit(controls.AnswerField, QtWidgets.QWidget):
    """Act as one answer editor whose text holds one line per person, e.g. ‘loop\\nloopt\\n…’."""

    submitted = QtCore.Signal()
    textChanged = QtCore.Signal()

    def __init__(self) -> None:
        """Give each person a labelled cell, with room beside it for the correction."""

        super().__init__()
        self._cells, self._corrections = [], []
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        for row, label in enumerate(verb_tables.LABELS.values()):
            person, cell, correction = QtWidgets.QLabel(i18n.tr(label)), _Cell(), QtWidgets.QLabel()
            cell.setMaxLength(120)
            cell.setAccessibleName(person.text())
            cell.textChanged.connect(lambda _text: self.textChanged.emit())
            correction.setObjectName("tableCorrection")
            correction.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            for text in (person, correction):
                text.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            for column, widget in enumerate((person, cell, correction)):
                grid.addWidget(widget, row, column)
            self._cells.append(cell)
            self._corrections.append(correction)
        self.setFocusProxy(self._cells[0])

    def toPlainText(self) -> str:
        """Join the cells in reading order; pasted line breaks cannot shift an answer to the next person."""

        return "\n".join(" ".join(cell.text().split()) for cell in self._cells)

    def setPlainText(self, text: str) -> None:
        """Open a new or saved table at its first row, without marks from the previous one."""

        for cell, form in zip(self._cells, verb_tables.cells(text), strict=True):
            cell.setText(form)
        self._mark([("", "")] * len(self._cells))
        self.setFocusProxy(self._cells[0])

    def isReadOnly(self) -> bool:
        """Report the shared state of all cells, e.g. after submission."""

        return self._cells[0].isReadOnly()

    def setReadOnly(self, locked: bool) -> None:
        """Lock or open the whole table at once."""

        for cell in self._cells:
            cell.setReadOnly(locked)

    def inputMethodQuery(self, query: QtCore.Qt.InputMethodQuery):
        """Describe the text at the typing position, e.g. so that Space can continue ‘heb gewerkt’."""

        return self.focusProxy().inputMethodQuery(query)

    def reveal(self, corrected: str) -> None:
        """Color each answer and write the right form beside a mistake."""

        answer = self.toPlainText()
        rows = zip(verb_tables.matches(answer, corrected), verb_tables.cells(corrected), strict=True)
        self._mark([("right", "✓") if right else ("wrong", form) for right, form in rows])

    def _mark(self, marks: list[tuple[str, str]]) -> None:
        """Apply one state and note per row, and tell screen readers what the color shows."""

        spoken = {"": "", "right": i18n.tr('Correct'), "wrong": i18n.tr('Correction')}
        for cell, label, (mark, note) in zip(self._cells, self._corrections, marks, strict=True):
            cell.setProperty("mark", mark)
            cell.style().unpolish(cell)
            cell.style().polish(cell)
            label.setText(note)
            cell.setAccessibleDescription(f"{spoken[mark]}: {note}" if mark == "wrong" else spoken[mark])

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Move between rows with Enter and the arrow keys; Enter in the last row checks a complete table."""

        keys = QtCore.Qt.Key
        enter = event.key() in (keys.Key_Return, keys.Key_Enter)
        if self.isReadOnly() or event.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier \
                or not (enter or event.key() in (keys.Key_Up, keys.Key_Down)):
            super().keyPressEvent(event)
            return
        event.accept()
        row = self._cells.index(self.focusProxy())
        last = row == len(self._cells) - 1
        if event.key() == keys.Key_Up:
            if row:
                self.focusPreviousChild()
        elif not last:
            if not (enter and event.isAutoRepeat()):
                self.focusNextChild()  # Unlike setFocus, this also scrolls the row into view.
        elif enter and not event.isAutoRepeat():
            blank = next((cell for cell in self._cells if not cell.text().strip()), None)
            if blank:
                blank.setFocus()
            else:
                self.submitted.emit()


class TableCard(written.WritingCard):
    """Show one infinitive and tense above its empty table, e.g. opbellen in the present perfect."""

    def __init__(self) -> None:
        """Replace the single answer field with one cell per person."""

        super().__init__(editor=TableEdit())
        library_theme.style_widget(self.editor, _STYLE)

    def present(self, row: dict) -> None:
        """Name the verb and tense and explain what belongs in a cell."""

        instruction = i18n.tr(
            'Write the verb form for every person. Leave out the subject and include any auxiliary, separable '
            'particle or reflexive pronoun. Press Enter to go to the next person.'
        )
        self.show_question(written.Question(source=row["lemma"], hint=verbs.Tense(row["tense"]).label,
                                            instruction=instruction, draft=row["answer_text"]))

    def feedback(self, row: dict) -> None:
        """Correct mistakes beside their own cells, then give the verb's meaning and the pattern of the table below."""

        grade = row["grade"]
        right = verb_tables.matches(row["answer_text"], grade["corrected"])
        summary = "" if grade["correct"] else i18n.tr('{right} of {total} forms correct', right=sum(right), total=len(right))
        self.show_feedback(written.Feedback(correct=grade["correct"], corrected="",
                                            translation=library_verb_forms.meaning(row),
                                            explanation=grade["explanation"], errors=[], summary=summary))
        self.editor.reveal(grade["corrected"])
        self._instruction.hide()  # Leave its room to the explanation below the table.

    def learning_speech(self, row: dict) -> str:
        """Read the corrected table with its subjects once the learner has answered."""

        return verb_tables.spoken(row["grade"]["corrected"]) if row["grade"] and row["outcome"] != "invalid" else ""


class TablePanel(library_verb_forms.FormPanel):
    """Practice whole tables with their own settings, rounds and review schedule."""

    _track = practice_tracks.Track.VERB_TABLE
    _card = TableCard
    _intro = i18n.mark('Conjugate a Dutch verb in one tense for every person.')
    _check = i18n.mark('Check table')
