"""Show plain explanations of failures with a way out, e.g. a Try again button after a lost connection.

The original error stays one click away in the Activity trace.
"""

from datetime import datetime

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_problems as problems
from lexifluent import library_types as types


class ProblemCard(QtWidgets.QFrame):
    """Explain what stopped the selected video and offer the remedy, e.g. in its details."""

    fix_requested = QtCore.Signal(object)  # problems.Fix
    details_requested = QtCore.Signal(str, str)  # The original error and the video's title.

    def __init__(self) -> None:
        """Place the ways out beside the advice, e.g. to keep both in view in a low details panel."""

        super().__init__()
        self.setObjectName("problemCard")
        self._error = self._subject = ""
        self._busy = False
        self._retry_at: int | None = None
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("problemTitle")
        self.title.setWordWrap(True)
        self.advice = QtWidgets.QLabel()
        self.advice.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.advice.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.advice.setWordWrap(True)
        self.fix = QtWidgets.QPushButton()
        self.fix.setObjectName("primaryButton")
        self.fix.clicked.connect(lambda: self.fix_requested.emit(problems.explain(self._error, self._subject).fix))
        self.details = QtWidgets.QPushButton(i18n.tr("Technical details"))
        self.details.setToolTip(i18n.tr("Show the original error in the Activity trace"))
        self.details.clicked.connect(lambda: self.details_requested.emit(self._error, self._subject))
        words = QtWidgets.QVBoxLayout()
        words.setSpacing(4)
        words.addWidget(self.title)
        words.addWidget(self.advice)
        words.addStretch(1)
        actions = QtWidgets.QVBoxLayout()
        actions.setSpacing(6)
        actions.addWidget(self.fix)
        actions.addWidget(self.details)
        actions.addStretch(1)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(14)
        layout.addLayout(words, 1)
        layout.addLayout(actions)
        self.hide()

    def set_error(self, error: str | None, subject: str = "") -> None:
        """Explain an error of one video, e.g. `set_error(None)` for a video without problems."""

        self._error, self._subject = error or "", subject
        self._render()

    def set_job(self, busy: bool, retry_at: int | None = None) -> None:
        """Hide the card during a new attempt and announce a scheduled one, e.g. at 15:42."""

        self._busy, self._retry_at = busy, retry_at
        self._render()

    def _render(self) -> None:
        """Show the current explanation, e.g. in the interface language chosen since the failure."""

        self.setVisible(bool(self._error) and not self._busy)
        if not self._error:
            self.title.clear()
            self.advice.clear()
            return
        problem = problems.explain(self._error, self._subject)
        text = problem.text()
        if self._retry_at is not None:
            when = i18n.date_text(datetime.fromtimestamp(self._retry_at).astimezone(), "%a %H:%M")
            text += "\n" + i18n.tr("Lexifluent will also try again by itself ({when}).", when=when)
        self.title.setText(problem.title)
        self.advice.setText(text)
        self.fix.setVisible(problem.fix is not None)
        if problem.fix is not None:
            self.fix.setText(i18n.tr(problem.fix.value))


class ProblemActionsMixin:
    """Give every failure in the main window the same explanation and ways out, e.g. for a failed task."""

    def _report_failure(self, label: str, message: str, trace: str, *, heading: str = "", subject: str = "") -> None:
        """Log the original error and explain it, e.g. in a box titled `heading` when no video row can show it."""

        self._ui.trace.append_message(f"✗ {label} · {message}")
        self._ui.trace.append_message(trace)
        problem = problems.explain(message, subject)
        if not self._busy:
            self.statusBar().showMessage(f"{problem.title} · {problem.cause}", 10_000)
        if not heading:
            return
        buttons = QtWidgets.QMessageBox
        box = buttons(buttons.Icon.Warning, heading, problem.title, buttons.StandardButton.Ok, self)
        box.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setInformativeText(problem.text())
        # Only these remedies work without a selected video.
        if problem.fix in {problems.Fix.SETTINGS, problems.Fix.PROVIDERS}:
            fix = box.addButton(i18n.tr(problem.fix.value), buttons.ButtonRole.ActionRole)
            fix.clicked.connect(lambda: self._fix_problem(problem.fix))
        details = box.addButton(i18n.tr("Technical details"), buttons.ButtonRole.ActionRole)
        details.clicked.connect(lambda: self._show_trace(message, label))
        box.open()

    def _fix_problem(self, fix: problems.Fix) -> None:
        """Start an offered remedy, e.g. ask YouTube again whether a broadcast has ended."""

        match fix:
            case problems.Fix.RETRY | problems.Fix.REPAIR:
                record = self._selected_record()
                live = record is not None and record.meta.details.live_status in types.LIVE_BLOCKED
                self._download_selected(force_live_check=live)
            case problems.Fix.SETTINGS:
                self._show_settings()
            case problems.Fix.PROVIDERS:
                self._show_ai_providers()
            case problems.Fix.YOUTUBE:
                self._open_selected_url()
