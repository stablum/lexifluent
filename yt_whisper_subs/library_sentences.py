"""Native whole-sentence translation in both directions, around captured vocabulary.

Example: translate a shopping sentence containing a saved adjective in a new superlative form.
"""

from __future__ import annotations

from PySide6 import QtCore
from PySide6 import QtWidgets

from yt_whisper_subs import grammar_retry
from yt_whisper_subs import i18n
from yt_whisper_subs import language_pairs
from yt_whisper_subs import library_grammar_retry
from yt_whisper_subs import library_written
from yt_whisper_subs import library_written_controls as written
from yt_whisper_subs import library_sentence_review
from yt_whisper_subs import library_queued_writing
from yt_whisper_subs import practice
from yt_whisper_subs import practice_tracks
from yt_whisper_subs import sentence_practice as sentences
from yt_whisper_subs import sentence_service
from yt_whisper_subs import sentence_score


class SentenceOptions(QtWidgets.QWidget):
    """Keep direction, context and target count in a native popover; e.g. settings entry never submits a draft."""

    restart_requested = QtCore.Signal()
    finish_requested = QtCore.Signal()
    editing = QtCore.Signal(bool)
    grammar_requested = QtCore.Signal()

    def __init__(self, saved: str, direction: sentences.Direction, *, grammar: bool = False) -> None:
        """Restore next-round preferences; e.g. English-to-Dutch writing is the default direction."""

        super().__init__()
        try:
            opts = sentences.Options.model_validate_json(saved) if saved else sentences.Options()
        except ValueError:
            opts = sentences.Options()
        self._direction = sentences.Direction(direction)
        self._scene = QtWidgets.QComboBox()
        for key, label in {"mixed": i18n.tr('Varied everyday situations'), **sentences.SCENES}.items():
            self._scene.addItem(i18n.tr(label), key)
        self._scene.setCurrentIndex(self._scene.findData(opts.scene))
        self._count, self._words = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        self._count.setRange(1, 50)
        self._count.setValue(opts.count)
        self._words.setRange(1, 3)
        self._words.setValue(opts.words)
        self._early = QtWidgets.QCheckBox(i18n.tr('Include words not due yet'))
        self._early.setChecked(opts.include_early)
        panel = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(panel)
        for label, widget in ((i18n.tr('Life context'), self._scene),
                              (i18n.tr('Sentences'), self._count), (i18n.tr('Maximum saved words per sentence'), self._words)):
            form.addRow(label, widget)
        form.addRow(self._early)
        note = QtWidgets.QLabel(i18n.tr('Saved words appear in new forms and situations.\nOther words are included naturally.'))
        note.setObjectName("settingsNote")
        form.addRow(note)
        restart = QtWidgets.QPushButton(i18n.tr('New sentence round'))
        restart.setAutoDefault(False)
        if self._direction == sentences.Direction.LISTEN:
            restart.setText(i18n.tr('New listening round'))
        restart.setObjectName("primaryButton")
        restart.clicked.connect(self._restart)
        form.addRow(restart)
        self.menu = QtWidgets.QMenu(self)
        fields = QtWidgets.QWidgetAction(self.menu)
        fields.setDefaultWidget(panel)
        self.menu.addAction(fields)
        self.menu.addSeparator()
        ending = i18n.tr('End this listening round') if self._direction == sentences.Direction.LISTEN else i18n.tr('End this sentence round')
        self._finish = self.menu.addAction(ending, self.finish_requested)
        if grammar:
            self.menu.addAction(i18n.tr('Practise grammar mistakes…'), self.grammar_requested.emit)
        self.menu.aboutToShow.connect(lambda: self.editing.emit(True))
        self.menu.aboutToHide.connect(lambda: self.editing.emit(False))
        button = QtWidgets.QToolButton()
        button.setObjectName("practiceOptions")
        button.setText(i18n.tr('Sentence round options'))
        if self._direction == sentences.Direction.LISTEN:
            button.setText(i18n.tr('Listening round options'))
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(self.menu)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(button)

    def _restart(self) -> None:
        """Close setup before preparing; e.g. the question is never displayed beneath a stale menu."""

        self.menu.close()
        self.restart_requested.emit()

    def options(self) -> sentences.Options:
        """Return a validated learning request; e.g. the companion-word count stays separate from the sentence count."""

        return sentences.Options(direction=self._direction, scene=self._scene.currentData(),
                                  count=self._count.value(), words=self._words.value(), include_early=self._early.isChecked())

    def set_active(self, active: bool) -> None:
        """Offer End round only for a live session; e.g. statistics access cannot invent practice history."""

        self._finish.setEnabled(active)


class SentenceCard(written.WritingCard):
    """Keep translated answers hidden until grading; e.g. practised forms appear alongside the correction afterward."""

    grammar_requested = QtCore.Signal()

    def __init__(self, pair: language_pairs.LanguagePair = language_pairs.DEFAULT, *, grammar: bool = False) -> None:
        """Use an evidence-aware answer editor; e.g. graded words reveal their local correction on hover."""

        super().__init__(editor=library_sentence_review.ReviewEdit(), source=library_sentence_review.SourceLabel())
        self._pair = pair
        self._source.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self._source.continued.connect(self.request_continue)
        self._grammar = None
        if grammar:
            self._grammar = QtWidgets.QPushButton(i18n.tr('Practise this grammar…'))
            self._grammar.setAutoDefault(False)
            self._grammar.clicked.connect(self.grammar_requested.emit)
            self.layout().insertWidget(self.layout().count() - 1, self._grammar, 0, QtCore.Qt.AlignmentFlag.AlignLeft)
            self._grammar.hide()

    def idle(self, title: str, message: str) -> None:
        """Clear the feedback retry when there is no current exercise."""

        super().idle(title, message)
        if self._grammar:
            self._grammar.hide()

    def present(self, row: dict) -> None:
        """Hide both the model answer and saved-word clues; e.g. Dutch-to-English practice cannot reveal English help first."""

        if self._grammar:
            self._grammar.hide()
        direction = practice.Direction(row["direction"])
        reverse = direction == practice.Direction.EN_NL
        code = self._pair.learning if reverse else self._pair.reference
        target = language_pairs.language_name(code, i18n.language())
        source_key = "english" if reverse else "dutch"
        self.editor.setPlaceholderText(i18n.tr('Type the complete {target} translation…', target=target))
        self.editor.setAccessibleName(i18n.tr('Your complete {target} translation', target=target))
        self.show_question(written.Question(source=row["content"][source_key],
                                            hint=f"{direction.label_for(self._pair)}  ·  {i18n.tr(sentences.SCENES[row['scene']])}",
                                            instruction=i18n.tr('Translate the whole sentence into {target}.', target=target), draft=row["answer_text"]))

    def dutch_speech(self, row: dict) -> str:
        """Read the Dutch source or the cached model answer after grading."""

        if row['outcome'] == 'invalid':
            return ''
        if row['direction'] == practice.Direction.NL_EN:
            return row['content']['dutch']
        if row['direction'] == practice.Direction.EN_NL and row['grade']:
            return row['content']['dutch']
        return ''

    def feedback(self, row: dict) -> None:
        """Explain corrections and identify practised concepts; e.g. a superlative's meaning and form stay visible after checking."""

        grade = row["grade"]
        score = sentence_score.partial(row["answer_text"], grade["corrected"])
        targets = [f"{' … '.join(word['dutch_forms'])} — {' … '.join(word['english_forms'])}" for word in row["content"]["words"]]
        self.show_feedback(written.Feedback(correct=grade["correct"], corrected=grade["corrected"],
                                            spoken_answer=self.dutch_speech(row) if row["direction"] == practice.Direction.EN_NL else "",
                                            translation=grade["corrected_meaning"], explanation=grade["explanation"],
                                            errors=grade["errors"], targets=i18n.tr('Practised: ') + ";  ".join(targets),
                                            vocabulary=grade.get("vocabulary", []), summary=i18n.tr('Partial score: {score:.0%}', score=score)))
        self._annotate(row)
        if self._grammar:
            self._grammar.setVisible(bool(grammar_retry.topics(grade)))

    def _annotate(self, row: dict) -> None:
        """Mark both sides of a translation, e.g. slimmere in the answer and cleverest in the source."""

        self.editor.annotate(row["grade"], row["direction"])
        self._source.annotate(row)


class SentencePanel(library_queued_writing.QueuedWriting):
    """Bind sentences to the common typed-practice flow; e.g. reopening retries the same pending translation."""

    def __init__(self, db, *, direction: sentences.Direction = sentences.Direction.EN_NL,
                 engine: sentence_service.SentenceService | None = None) -> None:
        """Create the view without generation; e.g. Progress and Activity can be opened without hidden sentence exposure."""

        direction = sentences.Direction(direction)
        track = practice_tracks.Track.for_options("sentence", sentences.Options(direction=direction))
        saved = db.setting(track.settings_key, db.setting("sentence_options", ""))
        grammar = direction == sentences.Direction.EN_NL and db.pair.learning == "nl"
        if direction == sentences.Direction.LISTEN:
            from yt_whisper_subs import library_listening

            card = library_listening.ListeningCard(db, audio_cache=lambda: self._engine.audio)
        else:
            card = SentenceCard(db.pair, grammar=grammar)
        options = SentenceOptions(saved, direction, grammar=grammar)
        view = written.WritingView(options, card)
        mode = library_written.Mode(key="sentence", settings_key=track.settings_key,
                                    label=i18n.tr('Listening') if direction == sentences.Direction.LISTEN else i18n.tr('Sentence translations'),
                                    tab_name=track.label_for(db.pair).replace("\n", " · "),
                                    intro=i18n.tr('Use your saved vocabulary to understand and write natural sentences in everyday situations.'),
                                    view=view, ops=library_written.SessionOps.for_db(db, "sentence", direction.value))
        super().__init__(db, mode, track=track, engine=engine or sentence_service.SentenceService(db))
        if grammar:
            options.grammar_requested.connect(self._open_grammar_retry)
            card.grammar_requested.connect(self._retry_correction)

    def _open_grammar_retry(self, source_id: int | None = None) -> None:
        """Open an optional grammar drill without changing the saved sentence position."""

        library_grammar_retry.RetryDialog(self._db, self, source_id).open()

    def _retry_correction(self) -> None:
        """Start with the selected correction's topic, e.g. repeat the article pattern in a fresh sentence."""

        if self._run.row:
            self._open_grammar_retry(self._run.row["id"])
