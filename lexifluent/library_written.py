"""Shared native lifecycle for durable typed practice, using injected domain operations.

Example: verb forms grade locally, while full-sentence modes use a background queue.
"""

from __future__ import annotations

import sqlite3
import time
import functools
from collections import abc

import pydantic as pd
from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import practice_round
from lexifluent import practice_tracks
from lexifluent import library_preparation
from lexifluent import library_workers


class SessionOps(pd.BaseModel):
    """Inject a coherent persistence strategy; e.g. sentence and verb transactions retain their own domain rules."""

    model_config = pd.ConfigDict(arbitrary_types_allowed=True)
    active: abc.Callable
    current: abc.Callable
    submit: abc.Callable
    summary: abc.Callable
    flag: abc.Callable
    finish: abc.Callable

    @classmethod
    def for_db(cls, db, kind: str, direction: str | None = None) -> SessionOps:
        """Bind the explicit operation family once; e.g. changing a mode cannot accidentally submit into another history."""

        operations = {name: db.practice_op(kind, name) for name in cls.model_fields}
        if direction:
            operations["active"] = functools.partial(operations["active"], direction)
        return cls(**operations)


class Mode(pd.BaseModel):
    """Group the domain's identity, native view and transactional strategy; e.g. shared flow never formats grammar-specific prompts."""

    model_config = pd.ConfigDict(arbitrary_types_allowed=True)
    key: str
    track: practice_tracks.Track
    label: str
    tab_name: str
    intro: str
    view: object
    ops: SessionOps
    check_label: str = pd.Field(default_factory=lambda: i18n.tr('Check sentence'))


class _Run(pd.BaseModel):
    """Group transient round state separately from widgets; e.g. pending answers stay represented by the DB row."""

    session: str | None = None
    row: dict | None = None
    started: float = 0
    guard_until: float = 0
    pending: bool = True
    closed: bool = False
    operation: str = ""
    restart_after_grade: bool = False
    fresh: bool = False
    empty: str = ""



class WrittenPanel(QtWidgets.QWidget):
    """Coordinate round preparation and typed input, with immediate feedback for verb forms."""

    activity_changed = QtCore.Signal()
    round_prepared = QtCore.Signal(str)
    round_reviewed = QtCore.Signal()
    speech_changed = QtCore.Signal(int, str)

    def __init__(self, db, mode: Mode, *, engine) -> None:
        """Construct without exposure or provider calls; e.g. statistics can open without starting a paid round."""

        super().__init__()
        self._db, self._mode, self._engine = db, mode, engine
        self._run = _Run(session=mode.ops.active())
        self._task: library_workers.BackgroundTask | None = None
        self.before_question = None
        self.load_round = None
        self._view = mode.view
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._view)
        self._view.action.clicked.connect(self._action)
        self._view.card.submitted.connect(self._submit)
        self._view.card.editor.textChanged.connect(self._input_changed)
        self._view.card.continued.connect(lambda: self._advance(guard=True))
        self._view.flag.clicked.connect(self._report)
        self._view.cancel.clicked.connect(self._stop)
        self._view.options.restart_requested.connect(self._prepare)
        self._view.options.resize_requested.connect(self.renew)
        self._view.options.finish_requested.connect(self._stop)
        self._view.options.editing.connect(self._editing)
        self._idle(mode.label, mode.intro, i18n.tr('Continue'))
        self._view.action.hide()

    @property
    def _active(self) -> bool:
        """Protect against hidden question exposure; e.g. preparation may finish while viewing the calendar."""

        return not self._run.closed and self.isVisible()

    @property
    def round_id(self) -> str | None:
        """Identify the saved round for a guided checkpoint, e.g. after submitting a verb answer."""

        return self._run.session

    def enter_sequence(self, round_id: str | None) -> None:
        """Prepare a full round or reopen its saved position, e.g. resume a typed draft."""

        if not self._active:
            return
        if self._task:
            self._run.restart_after_grade = round_id is None and self._run.operation == "grade"
        elif round_id is None:
            self._prepare(cached_first=True, fresh=True, automatic=True)
        else:
            if self._run.session != round_id:
                self._run.session, self._run.row, self._run.pending = round_id, None, True
            self.activate()

    def renew(self) -> None:
        """Let the open round follow its changed settings, e.g. replace it for another life context."""

        self._prepare(cached_first=True, automatic=True)

    def activate(self) -> None:
        """Automatically open the first visible question once; e.g. switching tabs needs no Start round click."""

        if not self._active or self._task or self._view.options.menu.isVisible():
            return
        if self._run.row:
            answered = self._run.row["outcome"] is not None
            self._view.action.setDefault(answered)
            if answered:
                self._view.action.setFocus()
            return
        if not self._run.pending:
            return
        self._run.pending = False
        if self._run.session:
            self._advance()
        else:
            self._prepare(cached_first=True, automatic=True)

    def _idle(self, title: str, message: str, action: str) -> None:
        """Show a recoverable resting state; e.g. completion does not silently generate another paid round."""

        self._run.row = None
        self.speech_changed.emit(0, '')
        self._view.problem.set_error(None)
        self._view.card.idle(title, message)
        self._view.status.setText(i18n.tr('{label} · close anytime to pause', label=self._mode.label))
        self._view.bar.hide()
        self._view.flag.hide()
        self._view.cancel.hide()
        self._view.options.setEnabled(True)
        self._view.options.set_active(self._run.session is not None)
        self._view.action.setText(action)
        self._view.action.setEnabled(True)
        self._view.action.setDefault(False)
        self._view.action.show()

    def _prepare(self, *, cached_first: bool = False, early: bool = False, fresh: bool = False,
                 automatic: bool = False) -> None:
        """Prepare checked content off the GUI thread; e.g. generation failure preserves an earlier round."""

        if self._task or self._run.closed:
            return
        self._run.fresh = self._run.fresh or fresh
        cached_first = cached_first or self._run.fresh
        saved = opts = self._view.options.save()
        if early:
            opts = opts.model_copy(update={"include_early": True})
        fresh = self._run.fresh
        self._run.pending = False
        self._run.empty = ""
        self._idle(i18n.tr('Preparing {value}…', value=self._mode.label.lower()),
                   i18n.tr('Preparing and checking your exercises.'), i18n.tr('Preparing…'))

        def prepare(report):
            """Return healthy empty states as data; e.g. incompatible filters are different from a network failure."""

            try:
                if automatic and self.load_round:
                    return self.load_round(opts, self._engine, report, fresh=fresh)
                start = functools.partial(self._engine.start, opts, report, cached_first=cached_first)
                return self._view.options.prefs.begin(saved, start, replace=fresh or not automatic)
            except practice_round.NothingToPractice as empty:
                return empty

        self._start_task(prepare, "prepare", self._prepared)

    def _start_task(self, fn, operation: str, finished) -> None:
        """Share preparation and correction worker wiring; e.g. cancellation always leaves durable evidence intact."""

        self._run.operation = operation
        self._view.options.setEnabled(False)
        self._view.action.setEnabled(False)
        self._view.action.setDefault(False)
        self._view.flag.setEnabled(False)
        self._view.cancel.setEnabled(True)
        self._view.cancel.show()
        self._view.bar.setRange(0, 0)
        self._view.bar.show()
        task = library_workers.BackgroundTask(fn)
        self._task = task
        if operation == "prepare":
            library_preparation.Preparation(task, self._view.status, self._db, self._mode.track.value)
        else:
            task.signals.progress.connect(self._view.status.setText)
        task.signals.finished.connect(finished)
        task.signals.failed.connect(self._failed)
        task.signals.cancelled.connect(self._cancelled)
        QtCore.QThreadPool.globalInstance().start(task)

    def _prepared(self, result) -> None:
        """Defer exposure until the exercise page is visible; e.g. inspecting insights during loading adds no presentation."""

        if self._run.closed:
            return
        if self._task and self._task.cancel_requested:
            self._cancelled()
            return
        self._task = None
        if isinstance(result, practice_round.NothingToPractice):
            self._run.empty = result.reason
            self._run.session = None if self._run.fresh else self._mode.ops.active()
            action = i18n.tr('Resume round') if self._run.session else (i18n.tr('Practice early') if result.reason == "not_due" else i18n.tr('Try again'))
            self._idle(i18n.tr('All caught up') if result.reason == "not_due" else i18n.tr('Adjust your round'), str(result), action)
            return
        self._run.session = result
        self._run.fresh = False
        self.round_prepared.emit(result)
        self._run.pending = True
        self._idle(i18n.tr('Your round is ready'), i18n.tr('Return to {tab_name} to continue.', tab_name=self._mode.tab_name), i18n.tr('Continue round'))
        self.activate()

    def _advance(self, *, guard: bool = False) -> None:
        """Expose one next question with a fresh input; e.g. one continuation gesture cannot submit an empty answer."""

        if not self._active or not self._run.session or self._task:
            return
        if self.before_question and not self.before_question(self._run.session, lambda: self._advance(guard=guard)):
            self._run.pending = self._run.row is None
            return
        self._run.pending = False
        row = self._mode.ops.current(self._run.session)
        if row is None:
            self._finish()
            return
        self._present(row, guard=guard)

    def _present(self, row: dict, *, guard: bool = False) -> None:
        """Render a selected saved exercise consistently; e.g. a sentence history view can reuse normal question and footer controls."""

        self._run.row = row
        self._run.started = time.monotonic()
        self._run.guard_until = time.monotonic() + QtWidgets.QApplication.doubleClickInterval() / 1000 if guard else 0
        self._view.problem.set_error(None)
        self._view.card.present(row)
        summary = self._mode.ops.summary(self._run.session)
        self._view.status.setText(i18n.tr(
            '{label}    ·    {ordinal} / {planned}    ·    {correct} correct',
            label=self._mode.label,
            ordinal=row['ordinal'],
            planned=summary['planned'],
            correct=summary['correct'],
        ))
        self._view.bar.setRange(0, summary["planned"])
        self._view.bar.setValue(row["ordinal"] - 1)
        self._view.bar.show()
        self._view.options.setEnabled(True)
        self._view.options.set_active(True)
        self._view.cancel.hide()
        self._view.flag.setEnabled(True)
        self._view.flag.show()
        self._view.action.setText(i18n.tr('Retry checking') if row["answer_text"] is not None else self._mode.check_label)
        self._view.action.setDefault(False)
        self._view.action.show()
        self._input_changed()
        if row["answer_text"] is not None:
            self._view.card.message(i18n.tr('Your first attempt is saved. Retry checking it to get the correction.'))
        self.speech_changed.emit(row['id'], self._view.card.learning_speech(row))

    def _input_changed(self) -> None:
        """Enable checking only for bounded nonempty input; e.g. whitespace cannot become a failed attempt."""

        text = self._view.card.editor.toPlainText()
        self._view.action.setEnabled(not self._task and bool(text.strip()) and len(text) <= 2000)

    def _submit(self) -> None:
        """Persist a first attempt before starting correction; e.g. repeated Enter signals cannot duplicate activity."""

        row = self._run.row
        if not self._active or self._task or not row or row["outcome"] is not None:
            return
        if self._view.options.menu.isVisible() or time.monotonic() < self._run.guard_until:
            return
        try:
            elapsed = max(0, round((time.monotonic() - self._run.started) * 1000))
            saved = self._mode.ops.submit(row["id"], self._view.card.editor.toPlainText(), elapsed)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self._view.problem.report(i18n.tr('Could not save your answer'), str(exc))
            return
        self._view.problem.set_error(None)
        self._run.row = saved
        self._view.card.editor.setReadOnly(True)
        if saved["outcome"] is not None:
            self._graded(saved)
            return
        self.activity_changed.emit()
        self._view.card.message(i18n.tr('Checking…'))
        self._start_task(lambda report: self._engine.check(saved["id"], report), "grade", self._graded)

    def _graded(self, row: dict) -> None:
        """Reveal correction without advancing; e.g. a fresh click or Enter lets the learner read the explanation first."""

        if self._run.closed:
            return
        self._task = None
        self._run.row = row
        self._view.cancel.hide()
        self._view.options.setEnabled(True)
        self._view.flag.setEnabled(True)
        self._view.bar.setRange(0, self._mode.ops.summary(self._run.session)["planned"])
        self._view.bar.setValue(row["ordinal"])
        if row["outcome"] == "invalid":
            self._view.card.idle(i18n.tr('Exercise reported'), i18n.tr('Excluded from grading and adaptive review.'))
            self._view.card.arm()
            self._view.flag.setEnabled(False)
        else:
            self._view.card.feedback(row)
        self._view.status.setText(i18n.tr('Correction saved · read it, then click Continue or press Enter'))
        self._view.action.setText(i18n.tr('Continue →'))
        self._view.action.setEnabled(True)
        self._view.action.setDefault(self._active)
        if self._active:
            self._view.action.setFocus()
        self.speech_changed.emit(row['id'], self._view.card.learning_speech(row))
        self.activity_changed.emit()
        if self._run.restart_after_grade:
            self._run.restart_after_grade = False
            self._prepare(cached_first=True, fresh=True, automatic=True)

    def _action(self) -> None:
        """Route the primary action from saved state; e.g. a retry grades the same immutable sentence."""

        if not self._active or self._task or self._view.options.menu.isVisible():
            return
        if self._run.row:
            if self._run.row["outcome"] is None:
                self._submit()
            else:
                self._view.card.request_continue()
        elif self._run.session:
            self._advance()
        else:
            self._prepare(early=self._run.empty == "not_due")

    def _failed(self, message: str, trace: str) -> None:
        """Explain why no round or correction arrived, e.g. without an internet connection."""

        grading = self._run.operation == "grade" and self._run.row
        title = i18n.tr('Could not check your answer') if grading else i18n.tr('Could not prepare this round')
        if self._halt(title, i18n.tr('Your first attempt is saved.') if grading else ''):
            self._view.problem.report(title, message, trace)

    def _halt(self, title: str, note: str) -> bool:
        """Retain typed evidence after stopped work, or return False if a new round replaces it.

        A retry then records neither a second attempt nor a false failure.
        """

        if self._run.closed:
            return False
        self._task = None
        if self._run.operation == "grade" and self._run.row:
            if self._run.restart_after_grade:
                self._run.restart_after_grade = False
                self._prepare(cached_first=True, fresh=True, automatic=True)
                return False
            self._view.card.message(f"{title}. {note}")
            self._view.action.setText(i18n.tr('Retry checking'))
            self._view.action.setEnabled(True)
            self._view.action.setDefault(False)
            self._view.options.setEnabled(True)
            self._view.flag.setEnabled(True)
            self._view.cancel.hide()
            self._view.bar.hide()
        else:
            self._run.session = None if self._run.fresh else self._mode.ops.active()
            self._idle(title, note, i18n.tr('Resume round') if self._run.session else i18n.tr('Try again'))
        return True

    def _cancelled(self) -> None:
        """Leave cancellation paused; e.g. it must not immediately restart a paid request."""

        if self._run.operation == "grade":
            self._halt(i18n.tr('Checking cancelled'), i18n.tr('Your first attempt is saved.'))
        else:
            self._halt(i18n.tr('Preparation paused'), i18n.tr('Completed parts remain available.'))

    def _report(self) -> None:
        """Remove defective content from every skill estimate; e.g. report a disputed AI correction after reading it."""

        if not self._run.row or self._task or not self._active:
            return
        self._mode.ops.flag(self._run.row["id"])
        self._run.row["outcome"] = "invalid"
        self.speech_changed.emit(0, '')
        self._view.card.idle(i18n.tr('Exercise reported'), i18n.tr('Excluded from grading and adaptive review. Your submitted effort stays recorded.'))
        self._view.card.arm()
        self._view.flag.setEnabled(False)
        self._view.action.setText(i18n.tr('Continue →'))
        self._view.action.setEnabled(True)
        self._view.action.setDefault(True)
        self._view.action.setFocus()
        self.activity_changed.emit()

    def _stop(self) -> None:
        """Cancel a worker or explicitly finish a round; e.g. simply closing the window continues to mean pause."""

        self._view.options.menu.close()
        if self._task:
            self._task.cancel()
            self._view.cancel.setEnabled(False)
            self._view.status.setText(i18n.tr('Cancelling after the current request…'))
        elif self._run.session:
            self._finish()

    def _finish(self) -> None:
        """Show actual results without counting unseen questions as failures; e.g. a partial round keeps its history."""

        result = self._mode.ops.finish(self._run.session)
        complete = result["correct"] + result["wrong"] + result["invalid"] == result["planned"]
        self._run.session = None
        self._run.pending = False
        self._run.empty = ""
        message = i18n.tr('{correct} correct · {wrong} to revisit · {submitted} submitted', correct=result['correct'], wrong=result['wrong'], submitted=result['submitted'])
        self._idle(i18n.tr(
            '{value} round complete',
            value=self._mode.key.capitalize(),
        ) if complete else i18n.tr(
            '{value} round saved',
            value=self._mode.key.capitalize(),
        ), message, i18n.tr(
            'Another {key} round',
            key=self._mode.key,
        ))
        if complete:
            self.round_reviewed.emit()

    def _editing(self, editing: bool) -> None:
        """Suspend dialog action keys during setup; e.g. Enter in round length cannot advance an answered sentence."""

        self._view.action.setDefault(False)
        if not editing:
            QtCore.QTimer.singleShot(0, self, self.activate)

    def showEvent(self, event) -> None:
        """Paint before automatic preparation; e.g. hidden construction does not initiate API work."""

        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self, self.activate)

    def hideEvent(self, event) -> None:
        """Release dialog-default keys when hidden; e.g. Enter in vocabulary cannot advance a verb exercise."""

        self._view.action.setDefault(False)
        super().hideEvent(event)

    def shutdown(self) -> None:
        """Cancel cooperatively without awaiting HTTP; e.g. Escape closes immediately with the typed attempt durable."""

        self._run.closed = True
        if self._task:
            self._task.cancel()
