"""Use the native written-practice flow for grammar gaps, which are built in or written ahead by AI."""

import sqlite3
from datetime import datetime

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import grammar_practice as grammar
from lexifluent import grammar_service
from lexifluent import i18n
from lexifluent import library_practice_tables as tables
from lexifluent import library_written
from lexifluent import library_written_controls as written
from lexifluent import practice_round
from lexifluent import practice_tracks


class RoundOptions(QtWidgets.QWidget):
    """Offer mixed or topic rounds and let learners resume either from the same page."""

    restart_requested = QtCore.Signal()
    resume_requested = QtCore.Signal()
    finish_requested = QtCore.Signal()
    editing = QtCore.Signal(bool)

    def __init__(self, saved: str, language: str) -> None:
        """Restore the selected topic, exercise limit and early-review preference, e.g. cases only where they exist."""

        super().__init__()
        try:
            opts = grammar.Options.model_validate_json(saved)
        except ValueError:
            opts = grammar.Options()
        self._topics = QtWidgets.QComboBox()
        self._topics.addItem(i18n.tr('Mixed'), "")
        for topic in grammar.topics(language):
            self._topics.addItem(grammar.label(topic), topic)
        self.select(opts.topic)
        self._count = QtWidgets.QSpinBox()
        self._count.setRange(1, 20)
        self._count.setValue(opts.count)
        self._early = QtWidgets.QCheckBox(i18n.tr('Include forms not due yet'))
        self._early.setChecked(opts.include_early)
        panel = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(panel)
        form.addRow(i18n.tr('Focus'), self._topics)
        form.addRow(i18n.tr('Exercises'), self._count)
        form.addRow(self._early)
        self.menu = QtWidgets.QMenu(self)
        fields = QtWidgets.QWidgetAction(self.menu)
        fields.setDefaultWidget(panel)
        self.menu.addAction(fields)
        self.menu.addSeparator()
        self.menu.addAction(i18n.tr('Resume round'), self.resume_requested.emit)
        self.menu.addAction(i18n.tr('New round'), self.restart_requested.emit)
        self._finish = self.menu.addAction(i18n.tr('End this round'), self.finish_requested.emit)
        self.menu.aboutToShow.connect(lambda: self.editing.emit(True))
        self.menu.aboutToHide.connect(lambda: self.editing.emit(False))
        button = QtWidgets.QToolButton()
        button.setObjectName("practiceOptions")
        button.setText(i18n.tr('Round options'))
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(self.menu)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(button)

    def select(self, topic: str) -> None:
        """Select the topic requested by a sentence correction or the round menu."""

        self._topics.setCurrentIndex(max(0, self._topics.findData(topic)))

    def options(self) -> grammar.Options:
        """Read the configured round scope without changing an active round."""

        return grammar.Options(topic=self._topics.currentData(), count=self._count.value(), include_early=self._early.isChecked())

    def set_active(self, active: bool) -> None:
        """Offer to end only a round that is currently open."""

        self._finish.setEnabled(active)


class GrammarCard(written.WritingCard):
    """Display a short gap and immediate feedback with its next review."""

    def __init__(self) -> None:
        """Keep the editor sized for a word or short phrase."""

        super().__init__(editor=written.SentenceEdit(lines=1))
        prompt = i18n.tr('Type the missing word or phrase')
        self.editor.setPlaceholderText(prompt)
        self.editor.setAccessibleName(prompt)

    def present(self, row: dict) -> None:
        """Restore draft text while keeping the answer hidden."""

        # A generated gap needs its translation, e.g. to tell 'the' from 'a'.
        hint = "\n".join(filter(None, (row["translation"], grammar.label(row["topic"]))))
        with QtCore.QSignalBlocker(self.editor):
            self.show_question(written.Question(source=row["prompt"], hint=hint, instruction=grammar.instruction(row["topic"])))
            self.editor.setPlainText(row["draft_text"])

    def feedback(self, row: dict) -> None:
        """Show the completed sentence, explanation and scheduled review."""

        corrected = grammar.completed(row["prompt"], row["answer"])
        due = i18n.date_text(datetime.fromtimestamp(row["due_at"]), '%d %b, %H:%M')
        explanation = i18n.tr('{explanation}\nNext review: {due}', explanation=row["explanation"], due=due)
        self.show_feedback(written.Feedback(correct=row["outcome"] == "correct", corrected=corrected,
                                            translation="", explanation=explanation, errors=[]))


class GrammarPanel(library_written.WrittenPanel):
    """Provide persistent mixed and focused grammar rounds, opened at once whenever enough gaps are stored."""

    def __init__(self, db, *, engine: grammar_service.Service | None = None) -> None:
        """Bind grammar to the usual written-practice actions and save drafts by presentation."""

        track = practice_tracks.Track.GRAMMAR
        self._focus = None
        options = RoundOptions(db.setting(track.settings_key, ""), db.pair.learning)
        ops = library_written.SessionOps.for_db(db, track.kind).model_copy(
            update={"active": lambda: db.grammar.active(options.options().topic)})
        label = track.label_for(db.pair)
        mode = library_written.Mode(key=i18n.tr('grammar'), settings_key=track.settings_key, label=label,
                                    tab_name=label, intro=i18n.tr('Fill gaps in sentences and review recurring grammar mistakes.'),
                                    view=written.WritingView(options, GrammarCard()), check_label=i18n.tr('Check answer'), ops=ops)
        super().__init__(db, mode, engine=engine or grammar_service.Service.for_db(db))
        options.resume_requested.connect(self._resume)

    def focus(self, target: grammar.Target) -> None:
        """Open a correction's topic while preserving any mixed round in the catalog."""

        self._focus = target
        self._view.options.select(target.topic)
        self._resume()

    def _resume(self) -> None:
        """Restore the chosen scope, or prepare it on activation if it has no active round."""

        self._view.options.menu.close()
        opts = self._view.options.options()
        self._db.set_setting(self._mode.settings_key, opts.model_dump_json())
        self._run.session = self._mode.ops.active()
        if self._focus and self._focus.topic != opts.topic:
            self._focus = None
        self._run.row = None
        self._run.fresh = False
        self._run.pending = True
        self.activate()

    def _prepare(self, *, cached_first: bool = False, early: bool = False, fresh: bool = False,
                 automatic: bool = False) -> None:
        """Build the round from stored gaps when opened, or wait for new ones, e.g. on the first visit in German."""

        if not self._active or self._task:
            return
        self._view.options.menu.close()
        opts = self._view.options.options()
        if self._engine and self._engine.needs(opts):
            self._focus = None  # The topic itself stays selected.
            super()._prepare(cached_first=cached_first, early=early, fresh=fresh, automatic=automatic)
            return
        self._run.fresh = self._run.fresh or fresh
        self._db.set_setting(self._mode.settings_key, opts.model_dump_json())
        if early:
            opts = opts.model_copy(update={"include_early": True})
        self._run.pending = False
        self._run.empty = ""
        self._run.operation = "prepare"
        try:
            session = self._db.grammar.start(opts, focus=self._focus, require_full=self._run.fresh)
        except practice_round.NothingToPractice as empty:
            self._prepared(empty)
            return
        except (ValueError, sqlite3.Error) as exc:
            self._failed(str(exc), "")
            return
        self._focus = None
        if session:
            self._prepared(session)
            # Local selection is synchronous. Keep its result visible on the first gap.
            planned = self._mode.ops.summary(session)['planned']
            checked = practice_round.Progress.label(planned, opts.count)
            self._view.status.setText(f'{self._view.status.text()} · {checked}')
        else:
            empty = practice_round.NothingToPractice("not_due", i18n.tr('No grammar exercises are due for this topic.'))
            self._prepared(empty)

    def _input_changed(self) -> None:
        """Save editable drafts without touching either a submitted answer or another topic."""

        super()._input_changed()
        row = self._run.row
        editor = self._view.card.editor
        if not row or row["outcome"] is not None or editor.isReadOnly():
            return
        text = editor.toPlainText()
        if text != row["draft_text"]:
            try:
                self._db.grammar.save_draft(row["id"], text)
            except sqlite3.Error as exc:
                self._view.card.message(i18n.tr('Could not save your answer: {exc}', exc=exc))
                return
            row["draft_text"] = text


class Progress(QtWidgets.QWidget):
    """Show answer accuracy and review availability for each grammar topic."""

    def __init__(self, db) -> None:
        """Reuse the sortable practice table for topic progress."""

        super().__init__()
        self._db = db
        cols = [i18n.tr('Focus'), i18n.tr('Answers'), i18n.tr('Accuracy'), i18n.tr('Due now'),
                i18n.tr('New exercises'), i18n.tr('Next review')]
        self._table = tables.StatsTables({"Grammar": cols})
        self._table.tabBar().hide()
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self._table)

    def refresh(self) -> None:
        """Read grammar outcomes independently of vocabulary and sentence scores."""

        rows = []
        for row in self._db.grammar.progress():
            accuracy = row["correct"] / row["answers"] if row["answers"] else None
            percent = (i18n.number(accuracy, '.0%'), accuracy) if accuracy is not None else ("—", float("-inf"))
            stamp = row["next_due"]
            date = (i18n.date_text(datetime.fromtimestamp(stamp), '%d %b, %H:%M'), stamp) if stamp else ("—", 0)
            rows.append([grammar.label(row["topic"]), row["answers"], percent, row["due"], row["new"], date])
        self._table.fill("Grammar", rows)
