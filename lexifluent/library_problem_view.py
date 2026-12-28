"""Show plain explanations of failures with a way out, e.g. a Try again button after a lost connection.

A page or dialog finds the main window by itself. The original error goes to the Activity trace there.
"""

from datetime import datetime

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_problems as problems
from lexifluent import library_types as types


# These remedies open a tab, so they work on every page and without a selected video.
_TABS = {problems.Fix.SETTINGS, problems.Fix.PROVIDERS}


def _host(widget: QtWidgets.QWidget | None) -> ProblemActionsMixin | None:
    """Find the main window around a page or dialog, e.g. none while the app is still starting."""

    while isinstance(widget, QtWidgets.QWidget) and not isinstance(widget, ProblemActionsMixin):
        widget = widget.parentWidget()
    return widget if isinstance(widget, ProblemActionsMixin) else None


def report(widget: QtWidgets.QWidget, label: str, message: str, trace: str = "") -> problems.Problem:
    """Log a page's original error and return the explanation, e.g. for the status line under a Listen button."""

    if window := _host(widget):
        window.log_failure(label, message, trace)
    return problems.explain(message, video=False)


def line(widget: QtWidgets.QWidget, heading: str, message: str, trace: str = "") -> str:
    """Report a failure in one line of text, e.g. "Could not save the settings. Disk is full. Make room…"."""

    return f"{heading.rstrip('.')}. {report(widget, heading, message, trace).brief()}"


def box(widget: QtWidgets.QWidget | None, heading: str, message: str, problem: problems.Problem, *,
        label: str = "") -> QtWidgets.QMessageBox:
    """Build a message box with the explanation, e.g. titled "Could not save the theme"."""

    buttons = QtWidgets.QMessageBox
    result = buttons(buttons.Icon.Warning, heading, problem.title, buttons.StandardButton.Ok, widget)
    result.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
    result.setInformativeText(problem.text())
    window = _host(widget)
    # The tabs cannot be reached from a dialog, or while the app is starting. The box itself holds the details then.
    if window is None or widget.window() is not window:
        result.setDetailedText(message)
        return result
    if problem.fix in _TABS:
        fix = result.addButton(i18n.tr(problem.fix.value), buttons.ButtonRole.ActionRole)
        fix.clicked.connect(lambda: window.fix_problem(problem.fix))
    details = result.addButton(i18n.tr("Technical details"), buttons.ButtonRole.ActionRole)
    details.clicked.connect(lambda: window.show_trace(message, label or heading))
    return result


def warn(widget: QtWidgets.QWidget, heading: str, message: str, trace: str = "") -> problems.Problem:
    """Log and explain a failure outside the video library, e.g. when a profile cannot be opened."""

    problem = report(widget, heading, message, trace)
    box(widget, heading, message, problem).open()
    return problem


class ProblemCard(QtWidgets.QFrame):
    """Explain what stopped the selected video or the current page, and offer the remedy."""

    def __init__(self, *, video: bool = True) -> None:
        """Place the ways out beside the advice, e.g. to keep both in view in a low details panel.

        Pages without videos pass `video=False`. They have a Try again button of their own.
        """

        super().__init__()
        self.setObjectName("problemCard")
        self._video = video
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
        self.fix.setObjectName("primaryButton" if video else "")
        self.fix.clicked.connect(lambda: _host(self).fix_problem(self._explain().fix))
        self.details = QtWidgets.QPushButton(i18n.tr("Technical details"))
        self.details.setToolTip(i18n.tr("Show the original error in the Activity trace"))
        self.details.clicked.connect(lambda: _host(self).show_trace(self._error, self._subject))
        for button in (self.fix, self.details):
            button.setAutoDefault(False)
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

    def report(self, label: str, message: str, trace: str = "") -> None:
        """Log a new failure of this page and explain it here, e.g. under "Could not prepare this round"."""

        report(self, label, message, trace)
        self.set_error(message, label)

    def set_error(self, error: str | None, subject: str = "") -> None:
        """Explain a saved error of one video or page, e.g. `set_error(None)` when nothing is wrong."""

        self._error, self._subject = error or "", subject
        self._render()

    def set_job(self, busy: bool, retry_at: int | None = None) -> None:
        """Hide the card during a new attempt and announce a scheduled one, e.g. at 15:42."""

        self._busy, self._retry_at = busy, retry_at
        self._render()

    def _explain(self) -> problems.Problem:
        """Explain the error in the current interface language, e.g. after the user switched to Dutch."""

        return problems.explain(self._error, self._subject, video=self._video)

    def _render(self) -> None:
        """Show the current explanation, or nothing during a new attempt."""

        self.setVisible(bool(self._error) and not self._busy)
        if not self._error:
            self.title.clear()
            self.advice.clear()
            return
        problem = self._explain()
        text = problem.text()
        if self._retry_at is not None:
            when = i18n.date_text(datetime.fromtimestamp(self._retry_at).astimezone(), "%a %H:%M")
            text += "\n" + i18n.tr("Lexifluent will also try again by itself ({when}).", when=when)
        self.title.setText(problem.title)
        self.advice.setText(text)
        self.fix.setVisible(problem.fix is not None and (self._video or problem.fix in _TABS))
        if problem.fix is not None:
            self.fix.setText(i18n.tr(problem.fix.value))


class ProblemActionsMixin:
    """Give every failure in the app the same explanation and ways out, e.g. for a failed task."""

    def log_failure(self, label: str, message: str, trace: str = "") -> None:
        """Keep the original error for whoever helps the user, e.g. with its Python traceback."""

        self._ui.trace.append_message(f"✗ {label} · {message}")
        self._ui.trace.append_message(trace)

    def _report_failure(self, label: str, message: str, trace: str, *, heading: str = "", subject: str = "") -> None:
        """Log a failed library task and explain it, e.g. in a box titled `heading` when no video row can show it."""

        self.log_failure(label, message, trace)
        problem = problems.explain(message, subject)
        if not self._busy:
            self.statusBar().showMessage(f"{problem.title} · {problem.cause}", 10_000)
        if heading:
            box(self, heading, message, problem, label=label).open()

    def fix_problem(self, fix: problems.Fix) -> None:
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
