"""Use the native written-practice flow for grammar gaps, which are built in or written ahead by AI."""

import functools
import sqlite3
from datetime import datetime

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import grammar_practice as grammar
from lexifluent import grammar_service
from lexifluent import i18n
from lexifluent import library_exercise_options
from lexifluent import library_practice_tables as tables
from lexifluent import library_written
from lexifluent import library_written_controls as written
from lexifluent import practice_round
from lexifluent import practice_tracks


class RoundMenu(library_exercise_options.RoundMenu):
    """Let learners return to another topic's unfinished round, e.g. mixed gaps after a focus on articles."""

    resume_requested = QtCore.Signal()

    def __init__(self, db) -> None:
        """Offer Resume round above ending one, for the topic chosen in the form."""

        super().__init__(db, practice_tracks.Track.GRAMMAR)
        resume = QtGui.QAction(i18n.tr('Resume round'), self.menu)
        resume.triggered.connect(self.resume_requested)
        self.menu.insertAction(self._finish, resume)

    def select(self, topic: str) -> None:
        """Choose the topic requested by a sentence correction."""

        topics = self.fields["topic"]
        topics.setCurrentIndex(max(0, topics.findData(topic)))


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

        # A gap written by a model needs its translation, e.g. to tell 'the' from 'a'. A built-in one keeps it for the feedback.
        meaning = row["translation"] if row["model"] else ""
        hint = "\n".join(filter(None, (meaning, grammar.label(row["topic"]))))
        with QtCore.QSignalBlocker(self.editor):
            self.show_question(written.Question(source=row["prompt"], hint=hint, instruction=grammar.instruction(row["topic"])))
            self.editor.setPlainText(row["draft_text"])

    def feedback(self, row: dict) -> None:
        """Show the completed sentence, its meaning unless the question gave it, the explanation and the scheduled review."""

        corrected = grammar.completed(row["prompt"], row["answer"])
        due = i18n.date_text(datetime.fromtimestamp(row["due_at"]), '%d %b, %H:%M')
        explanation = i18n.tr('{explanation}\nNext review: {due}', explanation=row["explanation"], due=due)
        self.show_feedback(written.Feedback(correct=row["outcome"] == "correct", corrected=corrected,
                                            translation="" if row["model"] else row["translation"],
                                            explanation=explanation, errors=[]))


class GrammarPanel(library_written.WrittenPanel):
    """Provide persistent mixed and focused grammar rounds, opened at once whenever enough gaps are stored."""

    def __init__(self, db, *, engine: grammar_service.Service | None = None) -> None:
        """Bind grammar to the usual written-practice actions and save drafts by presentation."""

        track = practice_tracks.Track.GRAMMAR
        self._focus = None
        options = RoundMenu(db)
        ops = library_written.SessionOps.for_db(db, track.kind).model_copy(
            update={"active": lambda: db.grammar.active(options.fields.options().topic)})
        label = track.label_for(db.pair)
        mode = library_written.Mode(key=i18n.tr('grammar'), track=track, label=label,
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
        opts = self._view.options.save()
        self._run.session = self._mode.ops.active()
        if self._run.session:
            self._view.options.prefs.started(self._run.session, opts)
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
        saved = opts = self._view.options.fields.options()
        if self._engine and self._engine.needs(opts):
            self._focus = None  # The topic itself stays selected.
            super()._prepare(cached_first=cached_first, early=early, fresh=fresh, automatic=automatic)
            return
        self._run.fresh = self._run.fresh or fresh
        self._view.options.save()
        if early:
            opts = opts.model_copy(update={"include_early": True})
        self._run.pending = False
        self._run.empty = ""
        self._run.operation = "prepare"
        try:
            start = functools.partial(self._db.grammar.start, opts, focus=self._focus, require_full=self._run.fresh)
            session = self._view.options.prefs.begin(saved, start, replace=self._run.fresh or not automatic)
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
                self._view.problem.report(i18n.tr('Could not save your answer'), str(exc))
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
