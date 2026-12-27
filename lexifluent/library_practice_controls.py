"""Focused native controls for configuring, answering and continuing practice.

Example: one answer click reveals feedback, then a separate click continues.
"""

from __future__ import annotations

from contextlib import contextmanager

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets
import shiboken6

from lexifluent import i18n
from lexifluent import practice


class PracticeButton(QtWidgets.QPushButton):
    """Require fresh key presses for study actions; e.g. holding Enter cannot launch the next round."""

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Ignore system key repeats; e.g. one held Space is one deliberate action."""

        if event.isAutoRepeat():
            event.accept()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QtGui.QKeyEvent) -> None:
        """Ignore synthetic repeat releases too; e.g. Space activates only on its actual release."""

        if event.isAutoRepeat():
            event.accept()
        else:
            super().keyReleaseEvent(event)


class ContinueButton(PracticeButton):
    """Handle continuation keys explicitly; e.g. do not depend on dialog-default focus restoration after feedback."""

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Use one fresh Space/Enter press as one action; e.g. ignore system repeats while moving between cards."""

        if event.key() in (QtCore.Qt.Key.Key_Space, QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
            event.accept()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QtGui.QKeyEvent) -> None:
        """Consume the matching release without a second activation; e.g. a Space press already continued."""

        if event.key() in (QtCore.Qt.Key.Key_Space, QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            event.accept()
        else:
            super().keyReleaseEvent(event)


class HelperButton(QtWidgets.QPushButton):
    """Assist an answer without taking its caret, e.g. Listen slowly in the middle of a sentence."""

    def __init__(self, text: str) -> None:
        """Stay reachable with Tab, while a click leaves the focus where it was."""

        super().__init__(text)
        self.setAutoDefault(False)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)


class ExerciseScroll(QtWidgets.QScrollArea):
    """Scroll an exercise without taking the caret, e.g. when the question text is clicked."""

    def __init__(self, content: QtWidgets.QWidget) -> None:
        """Decline click focus, which Qt also offers for the labels and helper buttons inside."""

        super().__init__()
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.setWidgetResizable(True)
        self.setWidget(content)


class AnswerField:
    """Let a text field receive typing from its whole window, e.g. after a click on the passage."""

    _clicked = True  # Whether the mouse, rather than Tab, chose the focused control.

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """Watch the native window, which sees each key before the focused widget can use it."""

        super().showEvent(event)
        self._clicked = True
        self.window().windowHandle().installEventFilter(self)

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        """Stop watching when another exercise or tab opens; at exit the native window may already be gone."""

        host = self.window().windowHandle()
        if host and shiboken6.isValid(host):
            host.removeEventFilter(self)
        super().hideEvent(event)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        """Take focus just before Qt delivers a key, so the first letter lands here too."""

        if event.type() == QtCore.QEvent.Type.MouseButtonPress:
            self._clicked = True
        elif event.type() == QtCore.QEvent.Type.KeyPress:
            if event.key() in (QtCore.Qt.Key.Key_Tab, QtCore.Qt.Key.Key_Backtab):
                self._clicked = False
            elif self._wants(event):
                self.setFocus()
        return super().eventFilter(watched, event)

    def _wants(self, event: QtGui.QKeyEvent) -> bool:
        """Accept writing but leave controls their own keys, e.g. digits in a number box or Ctrl+C in a passage."""

        # A held key may still belong to the previous question.
        if self.isReadOnly() or event.isAutoRepeat() or QtWidgets.QApplication.activePopupWidget():
            return False
        focus = self.window().focusWidget()
        # Only editable widgets accept input methods; buttons, lists and read-only text do not.
        if focus and focus.testAttribute(QtCore.Qt.WidgetAttribute.WA_InputMethodEnabled):
            return False
        keys = QtCore.Qt.KeyboardModifier
        ctrl_alt = keys.ControlModifier | keys.AltModifier  # Windows reports AltGr this way, e.g. for €.
        if event.modifiers() & (ctrl_alt | keys.MetaModifier) not in (keys.NoModifier, ctrl_alt):
            return False
        if event.key() == QtCore.Qt.Key.Key_Space:
            # Space presses a button reached with Tab, but after a click it separates the next word.
            return self._clicked and bool(self.inputMethodQuery(QtCore.Qt.InputMethodQuery.ImTextBeforeCursor))
        text = event.text()
        return event.key() == QtCore.Qt.Key.Key_Backspace or bool(text) and text.isprintable()


class RecallEdit(AnswerField, QtWidgets.QLineEdit):
    """Submit a word with a fresh Enter, e.g. a held key cannot skip feedback."""

    submitted = QtCore.Signal()

    def __init__(self) -> None:
        """Label typed recall consistently for keyboard and screen reader users, e.g. reverse quiz."""

        super().__init__()
        prompt = i18n.tr('Write your answer…')
        self.setPlaceholderText(prompt)
        self.setAccessibleName(prompt)
        self.setMaxLength(2000)

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Consume Enter here so a dialog default cannot submit the same answer twice."""

        if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            if not event.isAutoRepeat() and not self.isReadOnly():
                self.submitted.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class RoundControls(QtWidgets.QWidget):
    """Keep occasional setup outside the question path; e.g. adjust the next round in a native popover."""

    restart_requested = QtCore.Signal()
    finish_requested = QtCore.Signal()
    editing = QtCore.Signal(bool)

    def __init__(self, direction: practice.Direction) -> None:
        """Offer settings and explicit restart together; e.g. count entry never triggers answer shortcuts."""

        super().__init__()
        self._direction = direction
        self.count = QtWidgets.QSpinBox()
        self.count.setRange(1, 50)
        self.count.setValue(practice.RoundOptions(direction=direction).count)
        self.count.setSuffix("")
        self.early = QtWidgets.QCheckBox(i18n.tr('Include words not due yet'))
        self.typed = None
        apply = QtWidgets.QPushButton(i18n.tr('New round'))
        apply.setAutoDefault(False)
        apply.setObjectName("primaryButton")
        apply.clicked.connect(self._restart)
        note = QtWidgets.QLabel(i18n.tr('Use these settings for a new round. Your answers so far stay saved.'))
        note.setObjectName("settingsNote")
        note.setWordWrap(True)
        panel = QtWidgets.QWidget()
        panel.setMinimumWidth(330)
        form = QtWidgets.QFormLayout(panel)
        form.addRow(i18n.tr('Round length'), self.count)
        form.addRow(self.early)
        if direction == practice.Direction.TO_LEARNING:
            self.typed = QtWidgets.QCheckBox(i18n.tr('Type answers instead of choosing'))
            form.addRow(self.typed)
        form.addRow(note)
        form.addRow(apply)
        self.menu = QtWidgets.QMenu(self)
        fields = QtWidgets.QWidgetAction(self.menu)
        fields.setDefaultWidget(panel)
        self.menu.addAction(fields)
        self.menu.addSeparator()
        self._finish = self.menu.addAction(i18n.tr('End this round'), self.finish_requested)
        self._finish.setEnabled(False)
        self.menu.aboutToShow.connect(lambda: self.editing.emit(True))
        self.menu.aboutToHide.connect(lambda: self.editing.emit(False))
        button = QtWidgets.QToolButton()
        button.setObjectName("practiceOptions")
        button.setText(i18n.tr('Round options'))
        button.setMinimumHeight(32)
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(self.menu)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(button)

    def _restart(self) -> None:
        """Close the editor before changing rounds; e.g. preserve focus and avoid a popup over the next question."""

        self.menu.close()
        self.restart_requested.emit()

    def set_active(self, active: bool) -> None:
        """Enable explicit ending only for a live round; e.g. no meaningless End action on a summary."""

        self._finish.setEnabled(active)

    def options(self) -> practice.RoundOptions:
        """Validate the native controls as one value; e.g. a twelve-term reverse round."""

        typed = self.typed is not None and self.typed.isChecked()
        return practice.RoundOptions(direction=self._direction, count=self.count.value(),
                                     include_early=self.early.isChecked(), typed=typed)

    def restore(self, document: str) -> None:
        """Restore saved defaults independently of a resumable round; e.g. retain its original direction and choices."""

        try:
            opts = practice.RoundOptions.model_validate_json(document)
        except ValueError:
            return
        self.count.setValue(opts.count)
        self.early.setChecked(opts.include_early)
        if self.typed is not None:
            self.typed.setChecked(opts.typed)


class _ChoiceButton(PracticeButton):
    """Wrap answers to the available pane, e.g. after moving the reading splitter."""

    _answer = ""

    def __init__(self) -> None:
        """Let the viewport dictate width even for a long first answer."""

        super().__init__()
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)

    def present(self, answer: str) -> None:
        """Retain the unwrapped answer for later font changes."""

        self._answer = answer
        self._wrap()

    def resizeEvent(self, event) -> None:
        """Reflow when the user narrows a pane."""

        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._wrap()

    def changeEvent(self, event) -> None:
        """Reflow an open question after an exercise scale change."""

        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange:
            self._wrap()

    def _wrap(self) -> None:
        """Measure actual glyphs and preserve numeric shortcuts across setText calls."""

        if not self._answer:
            return
        option = QtWidgets.QStyleOptionButton()
        self.initStyleOption(option)
        rect = self.style().subElementRect(QtWidgets.QStyle.SubElement.SE_PushButtonContents, option, self)
        layout = QtGui.QTextLayout(self._answer, self.font())
        options = QtGui.QTextOption()
        options.setWrapMode(QtGui.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(options)
        layout.beginLayout()
        lines = []
        # Qt line offsets count UTF-16 units, including surrogate pairs.
        raw = self._answer.encode("utf-16-le")
        while (line := layout.createLine()).isValid():
            line.setLineWidth(max(1, rect.width() - 4))
            start = line.textStart() * 2
            lines.append(raw[start:start + line.textLength() * 2].decode("utf-16-le").rstrip())
        layout.endLayout()
        text = "\n".join(lines)
        if text != self.text():
            shortcut = self.shortcut()
            self.setText(text)
            self.setShortcut(shortcut)


class AnswerButtons(QtWidgets.QWidget):
    """Keep answer targets usable during feedback; e.g. click the same large button again to continue."""

    selected = QtCore.Signal(int)

    def __init__(self, count: int = 3) -> None:
        """Tie numeric access to actual buttons; e.g. remove answer shortcuts while editing settings or reading feedback."""

        super().__init__()
        self._guard = QtCore.QElapsedTimer()
        self._buttons = [_ChoiceButton() for _ in range(count)]
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for idx, button in enumerate(self._buttons):
            button.setObjectName("practiceChoice")
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, choice=idx: self._select(choice))
            layout.addWidget(button)

    def _select(self, idx: int) -> None:
        """Reject a leftover click after continuation; e.g. its double-click cannot answer the newly shown word."""

        if not self._guard.isValid() or self._guard.elapsed() >= QtWidgets.QApplication.doubleClickInterval():
            self.selected.emit(idx)

    def shortcuts(self, enabled: bool) -> None:
        """Separate answer keys from continuation; e.g. holding 1 cannot answer another question after feedback."""

        for idx, button in enumerate(self._buttons, 1):
            button.setShortcut(QtGui.QKeySequence(str(idx) if enabled else ""))

    def present(self, choices: list[dict], *, guard: bool = False) -> None:
        """Reset colors without changing stored ordering; e.g. reopening shows the same question."""

        self.setEnabled(True)
        self._guard.invalidate()
        if guard:
            self._guard.start()
        self.shortcuts(True)
        for idx, button in enumerate(self._buttons):
            button.present(f"{idx + 1}    {choices[idx]['text']}")
            self._style(button, "")
        self.show()

    def reveal(self, correct: int, selected: int) -> None:
        """Highlight feedback while retaining clickable targets; e.g. the correct choice stays green."""

        self.shortcuts(False)
        for idx, button in enumerate(self._buttons):
            self._style(button, "correct" if idx == correct else ("wrong" if idx == selected else ""))

    @contextmanager
    def checking(self, idx: int):
        """Show the chosen answer during a synchronous save, then clear it if saving fails."""

        button = self._buttons[idx]
        self._style(button, "pending")
        # Flush the cue before SQLite can block this click handler.
        button.repaint()
        try:
            yield
        finally:
            if button.property("answerState") == "pending":
                self._style(button, "")

    @staticmethod
    def _style(button: QtWidgets.QPushButton, state: str) -> None:
        """Refresh dynamic Qt styling for each card; e.g. clear the previous green answer."""

        button.setProperty("answerState", state)
        button.style().unpolish(button)
        button.style().polish(button)
        button.update()


class ContinueSurface(QtWidgets.QWidget):
    """Turn the reading area into a guarded continue target; e.g. a double-click must not skip feedback."""

    continued = QtCore.Signal()

    def __init__(self) -> None:
        """Use the system's double-click interval as a short input guard; e.g. separate choosing from continuing."""

        super().__init__()
        self._guard = QtCore.QElapsedTimer()

    def reset(self) -> None:
        """Disarm continuation before the next question; e.g. an old click cannot select its first answer."""

        self._guard.invalidate()
        self.unsetCursor()

    def arm(self) -> None:
        """Require a fresh click after revealing feedback; e.g. preserve time to see the correct answer."""

        self._guard.start()
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def request_continue(self) -> None:
        """Accept one deliberate continuation; e.g. answer buttons and the footer share this gate."""

        if self._guard.isValid() and self._guard.elapsed() >= QtWidgets.QApplication.doubleClickInterval():
            self.reset()
            self.continued.emit()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        """Allow clicking the card background after feedback; e.g. avoid finding a smaller navigation button."""

        if event.button() == QtCore.Qt.MouseButton.LeftButton and self._guard.isValid():
            self.request_continue()
            event.accept()
            return
        super().mouseReleaseEvent(event)
