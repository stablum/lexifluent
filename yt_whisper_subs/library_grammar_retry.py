"""Use the same short-answer input to practise patterns from Dutch corrections."""

import sqlite3

from PySide6 import QtCore
from PySide6 import QtWidgets

from yt_whisper_subs import grammar_retry
from yt_whisper_subs import i18n
from yt_whisper_subs import library_practice_controls as controls


class RetryDialog(QtWidgets.QDialog):
    """Keep grammar gaps close to sentence feedback, e.g. close to return to the same correction."""

    def __init__(self, db, parent: QtWidgets.QWidget, source_id: int | None = None) -> None:
        """Pick up to three recent or recurring gaps without preparing another translation round."""

        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(i18n.tr('Grammar practice'))
        self.setMinimumWidth(480)
        self._db = db
        self._idx = 0
        self._guard = QtCore.QElapsedTimer()
        self._instruction = QtWidgets.QLabel()
        self._prompt = QtWidgets.QLabel()
        self._feedback = QtWidgets.QLabel()
        for label in (self._instruction, self._prompt, self._feedback):
            label.setWordWrap(True)
            label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self._prompt.setStyleSheet('font-size: 15pt; font-weight: 600;')
        self._edit = controls.RecallEdit()
        self._action = controls.ContinueButton(i18n.tr('Check answer'))
        self._action.setObjectName('primaryButton')
        self._action.setAutoDefault(False)
        close = QtWidgets.QPushButton(i18n.tr('Close'))
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        footer = QtWidgets.QHBoxLayout()
        footer.addWidget(close)
        footer.addStretch()
        footer.addWidget(self._action)
        layout = QtWidgets.QVBoxLayout(self)
        for widget in (self._instruction, self._prompt, self._edit, self._feedback):
            layout.addWidget(widget)
        layout.addLayout(footer)
        try:
            mistakes, seen = db.grammar_retry_inputs(source_id)
        except sqlite3.Error as exc:
            self._empty(i18n.tr('Could not load grammar practice: {exc}', exc=exc))
            return
        self._gaps = grammar_retry.plan(mistakes, seen, source_id)
        if not self._gaps:
            self._empty(i18n.tr('Grammar practice appears after a Dutch translation correction identifies a definite article, adjective ending, or preposition mistake.'))
            return
        self._edit.textEdited.connect(lambda text: self._action.setEnabled(bool(text.strip())))
        self._edit.submitted.connect(self._step)
        self._action.clicked.connect(self._step)
        self._present()

    def _empty(self, message: str) -> None:
        """Explain how gaps become available, e.g. finish a translation that has a supported correction."""

        self._instruction.setText(message)
        for widget in (self._prompt, self._edit, self._feedback, self._action):
            widget.hide()

    def _present(self) -> None:
        """Hide the solution and focus the new gap, e.g. beginning the next drill clears prior feedback."""

        topic, gap = self._gaps[self._idx]
        self._instruction.setText(grammar_retry.instruction(topic))
        self._prompt.setText(gap.text)
        self._edit.clear()
        self._edit.setReadOnly(False)
        self._edit.setFocus()
        self._feedback.clear()
        self._action.setText(i18n.tr('Check answer'))
        self._action.setEnabled(False)

    def _step(self) -> None:
        """Grade locally and wait for a fresh continuation, e.g. one double-click cannot pass a correction."""

        if self._edit.isReadOnly():
            if self._guard.elapsed() < QtWidgets.QApplication.doubleClickInterval():
                return
            self._idx += 1
            if self._idx == len(self._gaps):
                self.accept()
            else:
                self._present()
            return
        answer = self._edit.text()
        if not answer.strip():
            return
        _, gap = self._gaps[self._idx]
        try:
            self._db.grammar_retry_seen(gap.text)
        except sqlite3.Error as exc:
            self._feedback.setText(i18n.tr('Could not save your answer: {exc}', exc=exc))
            return
        correct = grammar_retry.check(gap, answer)
        verdict = i18n.tr('Correct') if correct else i18n.tr('Not quite')
        self._feedback.setText(f"{verdict} · {gap.text.replace('____', gap.answer)}\n{gap.explanation}")
        self._edit.setReadOnly(True)
        last = self._idx + 1 == len(self._gaps)
        self._action.setText(i18n.tr('Done') if last else i18n.tr('Continue →'))
        self._action.setFocus()
        self._guard.start()
