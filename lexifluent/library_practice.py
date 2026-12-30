"""Compose top-level direction-specific practice and separate progress pages.

Example: Word quiz and Sentences each expose Dutch-to-English and English-to-Dutch directly.
"""

from __future__ import annotations

import enum
from datetime import datetime, time, timedelta
from functools import partial

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import library_theme
from lexifluent import exercise_options
from lexifluent import i18n
from lexifluent import library_checks
from lexifluent import library_exercise_options
from lexifluent import library_practice_activity
from lexifluent import library_practice_nav
from lexifluent import library_practice_progress
from lexifluent import library_practice_sequence
from lexifluent import library_practice_voices
from lexifluent import library_pronunciation
from lexifluent import library_sentence_progress
from lexifluent import library_sentences
from lexifluent import library_verb_progress
from lexifluent import library_verb_forms
from lexifluent import library_verb_tables
from lexifluent import library_verbs
from lexifluent import library_word_quiz
from lexifluent import library_word_order
from lexifluent import library_grammar
from lexifluent import library_order_progress
from lexifluent import practice
from lexifluent import practice_activity
from lexifluent import practice_tracks
from lexifluent import sentence_practice
from lexifluent import word_order
from lexifluent import comprehension
from lexifluent import library_comprehension
from lexifluent import library_comprehension_progress


_STYLE = """
QLabel#practicePrompt { font-size: 14pt; font-weight: 600; color: #ffd166; padding: 4px; }
QLabel#practiceContext { font-size: 12pt; color: #b8c7d9; padding: 2px; }
QLabel#practiceResult { font-size: 12pt; font-weight: 600; color: #dce6f2; padding: 4px 0; }
QLineEdit#practiceRecall { font-size: 12pt; }
QPushButton#practiceChoice {
  font-size: 12pt; text-align: left; min-height: 26px; padding: 7px 12px;
  border: 2px solid #3a424f; border-radius: 10px;
}
QPushButton#practiceChoice[answerState=""]:pressed,
QPushButton#practiceChoice[answerState="pending"] { background: #243f60; border-color: #83b6ef; color: #eaf4ff; }
QPushButton#practiceChoice[answerState="correct"] { background: #214b3d; border: 2px solid #75dba4; color: #d2ffe5; }
QPushButton#practiceChoice[answerState="wrong"] { background: #552f39; border: 2px solid #ed8594; color: #ffe2e6; }
QToolButton#practiceOptions, QToolButton#practiceDetails { background: #2b313c; border: 1px solid #3a424f; padding: 5px 10px; border-radius: 6px; }
"""


class Page(enum.IntEnum):
    """Name visible page positions centrally; e.g. shortcuts and reminders select the same direct destination as its button."""

    WORD_TO_REFERENCE = 0
    WORD_TO_LEARNING = 1
    SOUND = 2
    WORD_DICTATION = 3
    VERBS = 4
    VERB_FORMS = 5
    VERB_TABLE = 6
    SENTENCE_TO_REFERENCE = 7
    SENTENCE_TO_LEARNING = 8
    WORD_ORDER = 9
    PHRASE_ORDER = 10
    GRAMMAR = 11
    LISTENING = 12
    READ_COMPREHENSION = 13
    LISTEN_COMPREHENSION = 14
    PROGRESS = 15
    ACTIVITY = 16

    @classmethod
    def for_track(cls, track: practice_tracks.Track) -> Page:
        """Map the shared destination order to its page; e.g. native Ctrl+Tab includes both translation directions."""

        return cls(list(practice_tracks.Track).index(track))


class PracticeView(QtWidgets.QWidget):
    """Compose the library's embedded practice page; e.g. leaving it preserves the current exercise."""

    activity_changed = QtCore.Signal()
    voice_changed = QtCore.Signal()
    preparation_requested = QtCore.Signal()
    track_changed = QtCore.Signal(object)

    def __init__(self, service, parent=None, *, engine=None, preparation=None) -> None:
        """Construct direct practice destinations with one native page state; e.g. each direction keeps its draft when another is selected."""

        super().__init__(parent)
        self._db = service.db
        self._renewed = {}  # The last settings change applied to each exercise's open round.
        tracks = practice_tracks.for_pair(self._db.pair)
        quiz_directions = [track.direction for track in tracks if track.kind == "practice"]
        self._quizzes = {direction: library_word_quiz.WordQuiz(self._db, direction, engine=engine) for direction in quiz_directions}
        self._sentences = {direction: library_sentences.SentencePanel(self._db, direction=direction)
                           for direction in (practice.Direction.TO_REFERENCE, practice.Direction.TO_LEARNING)}
        self._orders = {variant: library_word_order.Panel(self._db, variant=variant) for variant in word_order.Variant}
        read = comprehension.Direction.READ
        self._comprehension = {read: library_comprehension.Panel(self._db, read)}
        self._panels = {Page.WORD_TO_REFERENCE: self._quizzes[practice.Direction.TO_REFERENCE],
                        Page.WORD_TO_LEARNING: self._quizzes[practice.Direction.TO_LEARNING],
                        Page.SENTENCE_TO_LEARNING: self._sentences[practice.Direction.TO_LEARNING],
                        Page.SENTENCE_TO_REFERENCE: self._sentences[practice.Direction.TO_REFERENCE],
                        Page.WORD_ORDER: self._orders[word_order.Variant.WORDS],
                        Page.PHRASE_ORDER: self._orders[word_order.Variant.PHRASES],
                        Page.READ_COMPREHENSION: self._comprehension[read]}
        self._grammar = library_grammar.GrammarPanel(self._db)
        self._panels[Page.GRAMMAR] = self._grammar
        self._sentences[practice.Direction.TO_LEARNING].grammar_requested.connect(self._open_grammar)
        if practice_tracks.Track.VERBS in tracks:
            self._verbs = library_verbs.VerbPanel(self._db)
            self._panels.update({Page.VERBS: self._verbs, Page.VERB_FORMS: library_verb_forms.FormPanel(self._db),
                                 Page.VERB_TABLE: library_verb_tables.TablePanel(self._db)})
        self._listening = library_sentences.SentencePanel(self._db, direction=sentence_practice.Direction.DICTATION)
        listen = comprehension.Direction.LISTEN
        self._comprehension[listen] = library_comprehension.Panel(self._db, listen)
        self._panels.update({Page.SOUND: self._quizzes[practice.Direction.SOUND],
                             Page.WORD_DICTATION: self._quizzes[practice.Direction.WORD_DICTATION],
                             Page.LISTENING: self._listening, Page.LISTEN_COMPREHENSION: self._comprehension[listen]})
        self._listeners = (self._listening._view.card, self._comprehension[listen]._view.source.audio)
        self._tabs = QtWidgets.QTabWidget()
        self._pronunciation = library_pronunciation.Controls(self._db)
        self._pronunciation.playback_started.connect(self._heard)
        self._pronunciation.round_opened.connect(self.preparation_requested)
        self._voice_bar = library_practice_voices.VoiceBar(self._db)
        self._voice_bar.changed.connect(self._change_voice)
        self._voice_bar.configuring.connect(self._stop_audio)
        self._spoken = {page: (0, '') for page in self._panels
                        if page not in {Page.GRAMMAR, Page.LISTENING, Page.LISTEN_COMPREHENSION}}
        self._comprehension[read].passage_requested.connect(self._pronunciation.read)
        source = self._comprehension[read]._view.source
        source.passage_changed.connect(self._pronunciation.gate(*source.read_buttons).offer)
        if preparation:
            preparation.speech_advanced.connect(self._pronunciation.follow_preparation)
            self._pronunciation.follow_preparation(preparation.speech_pending)
        self._sequence = library_practice_sequence.SequenceBar(self._db)
        self._sequence.requested.connect(self._show_sequence_track)
        for track in practice_tracks.Track:
            page = Page.for_track(track)
            panel = self._panels.get(page)
            if panel is None:
                # Stable page indices also key saved rounds and keyboard navigation.
                idx = self._tabs.addTab(QtWidgets.QWidget(), "")
                self._tabs.setTabVisible(idx, False)
                continue
            panel.activity_changed.connect(self._record_activity)
            panel.round_prepared.connect(partial(self._sequence.bind, track))
            panel.round_reviewed.connect(partial(self._sequence.reviewed, track))
            panel.round_reviewed.connect(self._schedule_nav_refresh)
            if preparation:
                panel.load_round = partial(preparation.load_round, track)
            panel.findChild(library_exercise_options.RoundMenu).resize_requested.connect(self.preparation_requested)
            if page in self._spoken:
                panel.round_prepared.connect(partial(self._pronunciation.round_prepared, track))
                panel.before_question = partial(self._pronunciation.before_question, track)
                panel.speech_changed.connect(partial(self._offer_pronunciation, page))
            self._tabs.addTab(panel, track.label_for(self._db.pair))
            library_theme.style_exercise(panel, _STYLE)
        self._arrange_tracking()
        short_labels = {Page.for_track(track): track.label_for(self._db.pair, compact=True) for track in tracks}
        groups = [(title, tuple(map(Page.for_track, members))) for title, members in practice_tracks.groups_for(self._db.pair)]
        groups.append((i18n.mark('Tracking'), (Page.PROGRESS, Page.ACTIVITY)))
        self._nav = library_practice_nav.PracticeNav(self._tabs, groups, short_labels)
        self._nav_timer = QtCore.QTimer(self)
        self._nav_timer.setSingleShot(True)
        self._nav_timer.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
        self._nav_timer.timeout.connect(self._refresh_nav)
        self._sequence.position_changed.connect(self._schedule_nav_refresh)
        self._sequence.position_changed.connect(self.preparation_requested)
        # Corrections can arrive while Progress is open and the exercise page is inactive.
        for checks in library_checks.Checks.for_catalog(self._db):
            checks.changed.connect(self._schedule_nav_refresh)
        self._tabs.currentChanged.connect(self._tab_changed)
        content = QtWidgets.QVBoxLayout()
        content.setContentsMargins(12, 6, 12, 6)
        content.setSpacing(6)
        content.addWidget(library_practice_voices.Header(self._voice_bar, self._pronunciation, self._sequence))
        content.addWidget(self._tabs, 1)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._nav)
        layout.addLayout(content, 1)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self._shutdown)

    def retranslate_ui(self) -> None:
        """Update directional labels without rebuilding active exercises."""

        for track in practice_tracks.for_pair(self._db.pair):
            idx = Page.for_track(track)
            title = track.label_for(self._db.pair)
            self._tabs.setTabText(idx, title)
            self._nav.rename(idx, track.label_for(self._db.pair, compact=True), title)

    def _arrange_tracking(self) -> None:
        """Keep analytics separate from exercise controllers; e.g. progress reads all directions without generating questions."""

        self._overall = library_practice_progress.OverallProgress(self._db)
        self._progress = library_practice_progress.ProgressPanel(self._db)
        self._sentence_progress = library_sentence_progress.SentenceProgress(self._db)
        self._order_progress = {variant: library_order_progress.Progress(self._db, variant) for variant in word_order.Variant}
        self._comprehension_progress = {direction: library_comprehension_progress.Progress(self._db, direction)
                                        for direction in self._comprehension}
        self._progress_tabs = QtWidgets.QTabWidget()
        panels = [(self._overall, i18n.tr('Overall')), (self._progress, i18n.tr('Vocabulary'))]
        if Page.VERBS in self._panels:
            self._verb_progress = library_verb_progress.VerbProgress(self._db)
            panels.append((self._verb_progress, i18n.tr('Verbs')))
        self._listening_progress = library_sentence_progress.SentenceProgress(self._db, listening=True)
        panels.append((self._sentence_progress, i18n.tr('Sentences')))
        self._grammar_progress = library_grammar.Progress(self._db)
        panels.append((self._grammar_progress, practice_tracks.Track.GRAMMAR.label_for(self._db.pair)))
        panels.append((self._listening_progress, i18n.tr('Listening')))
        panels.extend((panel, direction.label) for direction, panel in self._comprehension_progress.items())
        panels.extend((panel, variant.label) for variant, panel in self._order_progress.items())
        for panel, label in panels:
            self._progress_tabs.addTab(panel, label)
        self._progress_tabs.currentChanged.connect(self._refresh_progress)
        self._activity = library_practice_activity.ActivityPanel(self._db)
        # Hidden chart minimums must not force exercises taller than a laptop screen.
        for page, title in ((self._progress_tabs, i18n.tr('Progress')), (self._activity, i18n.tr('Activity'))):
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self._tabs.addTab(scroll, title)

    def _tab_changed(self, idx: int) -> None:
        """Activate only the selected destination; e.g. opening a reverse quiz cannot expose its sibling's next question."""

        self.track_changed.emit(list(practice_tracks.Track)[idx] if idx in self._panels else None)
        self._pronunciation.stop()
        self._pronunciation.listening_question(idx in {Page.SOUND, Page.WORD_DICTATION})
        self._voice_bar.setVisible(idx in self._panels)
        self._pronunciation.setVisible(idx in self._spoken)
        ident, text = self._spoken.get(idx, (0, ''))
        self._pronunciation.prompt((idx, ident), text)
        guided = self._sequence.current
        if guided is not None and idx != Page.for_track(guided):
            self._sequence.pause()
        if idx in self._panels:
            track = list(practice_tracks.Track)[idx]
            self._db.set_setting("practice_last_track", track.value)
            self.preparation_requested.emit()
            if idx in self._spoken:
                self._pronunciation.bind_round(track, self._panels[idx].round_id)
            self._enter_track(track)
            if not self._sequence.pending(track):
                self._panels[idx].activate()
        elif idx == Page.PROGRESS:
            self._open_progress()
        else:
            self._activity.refresh()

    def _open_progress(self) -> None:
        """Keep Overall selected, or follow the last exercise when viewing detailed progress."""

        current = self._progress_tabs.currentWidget()
        if current is self._overall:
            self._overall.refresh()
            return
        track = self._last_track()
        if track.kind == "comprehension":
            target = self._comprehension_progress[track.direction]
        elif track.variant:
            target = self._order_progress[track.variant]
        elif track == practice_tracks.Track.LISTENING:
            target = self._listening_progress
        elif track == practice_tracks.Track.GRAMMAR:
            target = self._grammar_progress
        else:
            if track.kind == "verb":
                target = self._verb_progress
            else:
                target = self._progress if track.kind == "practice" else self._sentence_progress
        if current is target:
            target.refresh()
        else:
            self._progress_tabs.setCurrentWidget(target)

    def _open_grammar(self, target) -> None:
        """Open a correction's topic without discarding the translation or mixed grammar round."""

        self._grammar.focus(target)
        self._tabs.setCurrentIndex(Page.GRAMMAR)

    def _offer_pronunciation(self, page: Page, ident: int, text: str) -> None:
        """Keep playback on the visible page, e.g. background grading cannot interrupt another exercise."""

        self._spoken[page] = ident, text
        if self._tabs.currentIndex() == page:
            self._pronunciation.prompt((page, ident), text)

    def _heard(self, cue: tuple) -> None:
        """Unlock only the audible question whose recording started, including after a replay."""

        page, ident = cue
        if page == Page.SOUND and self._tabs.currentIndex() == page:
            self._panels[page].heard(ident)

    def _stop_audio(self) -> None:
        """Silence every player before opening a voice preview or minimizing Practice."""

        self._pronunciation.stop()
        for listener in self._listeners:
            listener.shutdown()

    def _change_voice(self) -> None:
        """Apply the saved voice to playback and wake background preparation."""

        for listener in self._listeners:
            listener.voice_changed()
        self._pronunciation.voice_changed()
        self.voice_changed.emit()

    def _last_track(self) -> practice_tracks.Track:
        """Restore the last explicit direction; e.g. a practice reminder resumes Dutch writing rather than a generic category."""

        try:
            track = practice_tracks.Track(self._db.setting("practice_last_track", practice_tracks.Track.WORD_TO_REFERENCE.value))
            if Page.for_track(track) in self._panels:
                return track
        except ValueError:
            pass
        return practice_tracks.Track.WORD_TO_REFERENCE

    def _record_activity(self) -> None:
        """Refresh activity after an answer or grade, e.g. update the Today marker."""

        self._schedule_nav_refresh()
        self.activity_changed.emit()

    def _schedule_nav_refresh(self) -> None:
        """Coalesce answer and guided-sequence signals; e.g. grade and review can arrive together."""

        if self.isVisible():
            self._nav_timer.start(0)

    def _refresh_nav(self) -> None:
        """Sync markers with saved history and the resume position, then refresh again at local midnight."""

        now = datetime.now()
        statuses = {Page.for_track(track): status for track, status in practice_activity.day_states(self._db, now).items()}
        resume = self._sequence.refresh_position()
        self._nav.mark(statuses, Page.for_track(resume) if resume else None)
        if self._tabs.currentIndex() == Page.PROGRESS and self._progress_tabs.currentWidget() is self._overall:
            self._overall.refresh()
        midnight = datetime.combine(now.date() + timedelta(days=1), time.min)
        delay_ms = int((midnight.timestamp() - now.timestamp()) * 1000) + 1
        self._nav_timer.start(delay_ms)

    def _show_sequence_track(self, track: practice_tracks.Track) -> None:
        """Select the same practice page used by manual navigation before opening the mode."""

        page = Page.for_track(track)
        if self._tabs.currentIndex() == page:
            self._enter_track(track)
        else:
            self._tabs.setCurrentIndex(page)

    def _enter_track(self, track: practice_tracks.Track) -> None:
        """Apply the current run's reset, or settings changed since the open round began, to the mode being opened."""

        if not self.isVisible():
            return
        panel = self._panels[Page.for_track(track)]
        guided = self._sequence.pending(track)
        current = self._sequence.round_for(track) if guided else panel.round_id
        if guided and current is None:
            panel.enter_sequence(None)
            return
        prefs = exercise_options.Store(self._db, track)
        outdated = prefs.outdated
        change = outdated, prefs.load()
        # Try once per change, e.g. a learner who resumes the old round offline keeps it.
        if outdated and current in {None, outdated} and self._renewed.get(track) != change:
            self._renewed[track] = change
            panel.renew()
        elif guided:
            panel.enter_sequence(current)

    def reload_options(self, track: practice_tracks.Track) -> None:
        """Show settings saved elsewhere in the exercise's own menu, e.g. ten questions from the Exercise settings tab."""

        self._panels[Page.for_track(track)].findChild(library_exercise_options.RoundMenu).reload()

    def showEvent(self, event) -> None:
        """Refresh the returned page; e.g. Activity includes answers saved while browsing the Library."""

        super().showEvent(event)
        self._schedule_nav_refresh()
        idx = self._tabs.currentIndex()
        self.track_changed.emit(list(practice_tracks.Track)[idx] if idx in self._panels else None)
        if idx == Page.ACTIVITY:
            self._activity.refresh()
        elif idx == Page.PROGRESS:
            self._refresh_progress()
        elif idx in self._spoken:
            track = list(practice_tracks.Track)[idx]
            self._pronunciation.bind_round(track, self._panels[idx].round_id)
        if idx in self._panels:
            self._enter_track(list(practice_tracks.Track)[idx])

    def hideEvent(self, event) -> None:
        """Stop playback when leaving Practice or minimizing the main window."""

        self._nav_timer.stop()
        self.track_changed.emit(None)
        self._stop_audio()
        super().hideEvent(event)

    def show_page(self, activity: bool = False, *, sequence: bool = False) -> None:
        """Route initial and reminder entry points directly; e.g. Activity opens without starting a round."""

        if sequence and not activity:
            self._sequence.start()
            return
        page = Page.ACTIVITY if activity else Page.for_track(self._last_track())
        if self._tabs.currentIndex() == page:
            self._tab_changed(page)
        else:
            self._tabs.setCurrentIndex(page)

    def _refresh_progress(self, *_args) -> None:
        """Refresh only visible analytics; e.g. sentence writing history remains independent of word-choice state."""

        panel = self._progress_tabs.currentWidget()
        if panel is not None:
            panel.refresh()

    def _shutdown(self) -> None:
        """Release view-owned work at exit while retaining drafts and queued corrections."""

        self._stop_audio()
        for panel in self._panels.values():
            panel.shutdown()

    def closeEvent(self, event) -> None:
        """Release the page when its owner closes it; e.g. cancel a pending preparation."""

        self._shutdown()
        super().closeEvent(event)
