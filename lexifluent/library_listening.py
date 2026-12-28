"""Native listening controls with a concealed script and reusable local audio.

Example: listen, replay slowly if needed, type Dutch, then inspect Dutch corrections and English meaning.
"""

import json
import sys

from PySide6 import QtCore
from PySide6 import QtWidgets
import shiboken6

from lexifluent import library_theme
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_practice_controls
from lexifluent import library_problem_view as problem_view
from lexifluent import library_sentences
from lexifluent import library_workers
from lexifluent import library_written_controls as written
from lexifluent import listening_grade
from lexifluent import listening_glosses
from lexifluent import listening_tts
from lexifluent import listening_voices
from lexifluent import sentence_practice as sentences
from lexifluent import verb_practice


class WavePlayer(QtCore.QObject):
    """Play a cached WAV asynchronously, e.g. while the learner types a transcription."""

    finished = QtCore.Signal()

    def __init__(self, parent=None) -> None:
        """Own only the current playback timer; e.g. switching practice pages stops speech immediately."""

        super().__init__(parent)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.finished)
        self._effect = None
        if sys.platform != "win32":
            from PySide6 import QtMultimedia

            self._effect = QtMultimedia.QSoundEffect(self)
            self._effect.playingChanged.connect(self._playing_changed)

    def play(self, path, seconds: float) -> None:
        """Start an already validated recording; e.g. no TTS or subprocess runs on the UI thread."""

        if self._effect is not None:
            self.stop()
            self._effect.setSource(QtCore.QUrl.fromLocalFile(str(path.resolve())))
            self._effect.play()
            self._timer.start(round(seconds * 1000) + 1500)
            return

        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self._timer.start(round(seconds * 1000) + 100)

    def stop(self) -> None:
        """Release native playback on navigation; e.g. hidden listening questions never keep speaking over a word quiz."""

        if self._effect is not None:
            self._timer.stop()
            self._effect.stop()
            return

        if self._timer.isActive():
            import winsound

            winsound.PlaySound(None, 0)
            self._timer.stop()

    def _playing_changed(self) -> None:
        """Finish Qt playback at the actual end, e.g. after the sound device opens."""

        if self._timer.isActive() and not self._effect.isPlaying():
            self._timer.stop()
            self.finished.emit()


class SpeechRenderMixin:
    """Own one speech render and gray out the controls that need it, e.g. Listen while a new voice is prepared."""

    _task = None
    _playable = ()  # Controls that need the finished recording.

    def _own(self, task) -> None:
        """Let the controls follow the render, e.g. None after a failure allows another try."""

        self._task = task
        for control in self._playable:
            control.setEnabled(task is None)

    def _abandon(self) -> None:
        """Cancel an unfinished render, e.g. after leaving the page."""

        if self._task:
            self._task.cancel()
            self._own(None)


class ListeningCard(SpeechRenderMixin, library_sentences.SentenceCard):
    """Share draft, feedback and correction-hover behavior while concealing both texts; e.g. accessible labels cannot expose the script early."""

    def __init__(self, db, *, player=None, audio_cache=None) -> None:
        """Attach lightweight playback controls to the shared card; e.g. native tests inject a silent player."""

        super().__init__(db.pair)
        self._db = db
        self._player = player or WavePlayer(self)
        self._row = None
        self._gloss_task = None
        self._cache = audio_cache or (lambda: listening_tts.AudioCache(db))
        self._preset = listening_voices.read(db).selected
        self._speed = "normal"
        self._requested = None
        self._replay = library_practice_controls.HelperButton(i18n.tr('Listen again · Alt+P'))
        self._replay.setShortcut("Alt+P")
        self._slow = library_practice_controls.HelperButton(i18n.tr('Listen slowly · Alt+L'))
        self._slow.setShortcut("Alt+L")
        self._playable = self._replay, self._slow
        self._stop = library_practice_controls.HelperButton(i18n.tr('Stop'))
        self._audio_note = QtWidgets.QLabel()
        self._audio_note.setWordWrap(True)
        self._audio_note.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        library_theme.style_widget(self._audio_note, "font-size:12pt;color:#b8c7d9;")
        self._controls = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(self._controls)
        layout.setContentsMargins(0, 0, 0, 0)
        for button in (self._replay, self._slow, self._stop):
            library_theme.style_widget(button, "font-size:12pt;padding:6px 12px;")
            layout.addWidget(button)
        layout.addStretch()
        self.layout().insertWidget(1, self._controls)
        self.layout().insertWidget(2, self._audio_note)
        self._replay.clicked.connect(lambda: self._play("normal"))
        self._slow.clicked.connect(lambda: self._play("slow"))
        self._stop.clicked.connect(self._stopped)
        self._player.finished.connect(self._playback_finished)

    def idle(self, title: str, message: str) -> None:
        """Clear audio identity as well as text on completion; e.g. a round summary cannot replay a stale question."""

        self.shutdown()
        self._row = None
        self._controls.hide()
        self._audio_note.hide()
        super().idle(title, message)

    def present(self, row: dict) -> None:
        """Show a listening task without placing Dutch or English in any label; e.g. pending feedback cannot leak the answer."""

        changed = self._row is None or self._row["id"] != row["id"]
        if changed:
            self.shutdown()
        self._row = row
        self._preset = listening_voices.read(self._db).selected
        pair = self._db.pair
        self.editor.setPlaceholderText(i18n.tr('Type the sentence you hear…'))
        self.editor.setAccessibleName(i18n.tr('Your transcription'))
        scene = i18n.tr(sentences.SCENES[row['scene']])
        direction = sentences.Direction.DICTATION.label_for(pair)
        self.show_question(written.Question(source=i18n.tr('Listen and type what you hear'),
                                            hint=f"{direction}  ·  {scene}",
                                            instruction=i18n.tr('Write the complete sentence. You can listen again or slow it down.'),
                                            draft=row["answer_text"]))
        self._controls.show()
        self._audio_note.show()
        reference = language_pairs.language_name(pair.reference, i18n.language())
        self._audio_note.setText(i18n.tr('The {language} translation appears with the correction.', language=reference))
        if changed and row["answer_text"] is None and row["outcome"] is None:
            QtCore.QTimer.singleShot(0, self, lambda: self._autoplay(row["id"]))
        elif changed:
            try:
                if not self._recording():
                    self._repair_audio()
            except (OSError, ValueError) as exc:
                self._explain(str(exc))

    def voice_changed(self) -> None:
        """Use the shared preset for the same sentence, e.g. switching voices preserves the draft."""

        preset = listening_voices.read(self._db).selected
        if self._preset != preset:
            self.shutdown()
            self._preset = preset
            self._play(self._speed)

    def _autoplay(self, presentation_id: int) -> None:
        """Avoid late playback after navigation or submission; e.g. a scheduled first listen cannot speak behind Activity."""

        if self.isVisible() and not self.window().isMinimized() and self._row and self._row["id"] == presentation_id and self._row["answer_text"] is None:
            self._play("normal")

    def _play(self, speed: str) -> None:
        """Replay cached speech and persist assistance separately; e.g. three listens remain one submitted practice answer."""

        if not self._row or not self.isVisible():
            return
        try:
            self._speed = speed
            self._requested = self._row["id"]
            if not (audio := self._recording()):
                self._repair_audio()
                return
            path = self._db.listening.paths(audio["cache_key"])[speed]
            self._player.play(path, audio[f"{speed}_seconds"])
            self._db.listening.play(self._row["id"], speed, cache_key=audio["cache_key"])
            self._requested = None
            self._stop.setEnabled(True)
            self._audio_note.setText(i18n.tr('Playing slowly…') if speed == "slow" else i18n.tr('Playing…'))
        except (OSError, ValueError, RuntimeError) as exc:
            self._explain(str(exc))

    def _explain(self, message: str) -> None:
        """Say under the buttons why nothing is heard, e.g. without speakers. A failed voice is not a wrong answer."""

        self._audio_note.setText(problem_view.report(self, i18n.tr('Read aloud'), message).brief())

    def _recording(self) -> dict | None:
        """Resolve verified audio for the selected voice; e.g. a changed preset cannot play an old cache entry."""

        profile = self._cache().engine(self._preset.config).profile
        audio = self._db.listening.audio(self._row['question_id'], profile)
        return audio if audio and self._db.listening.audio_valid(audio) else None

    def _repair_audio(self) -> None:
        """Rebuild missing speech off the GUI thread without changing drafts; e.g. clearing a cache is recoverable inside an active round."""

        if self._task:
            return
        row = self._row
        preset = self._preset
        questions = [{"id": row["question_id"], "body_json": json.dumps(row["content"])}]
        self._audio_note.setText(i18n.tr('Preparing {name} for this sentence…', name=preset.name))
        task = library_workers.BackgroundTask(lambda report: self._cache().prepare(questions, report, preset=preset))
        self._own(task)
        task.signals.finished.connect(lambda _: self._repaired(task))
        task.signals.failed.connect(lambda message, _: self._repair_failed(task, message))
        library_workers.Pool.SPEECH.pool().start(task)

    def _repaired(self, task) -> None:
        """Replay only the repaired question still on screen; e.g. a late completion cannot speak the previous exercise."""

        if shiboken6.isValid(self) and self._task is task:
            self._own(None)
            self._audio_note.setText(i18n.tr('Listen again if you need to.'))
            if self._row and self._row["id"] == self._requested:
                self._play(self._speed)

    def _repair_failed(self, task, message: str) -> None:
        """Offer a local retry without losing typed text; e.g. a voice download failure is not a wrong answer."""

        if shiboken6.isValid(self) and self._task is task:
            self._own(None)
            self._explain(message)

    def _stopped(self) -> None:
        """Stop only owned playback; e.g. switching sentences cannot leave overlapping voices."""

        self._player.stop()
        self._requested = None
        self._stop.setEnabled(False)

    def _playback_finished(self) -> None:
        """Keep playback status truthful after the clip ends; e.g. the learner can keep typing without a stale Playing indicator."""

        self._stop.setEnabled(False)
        self._audio_note.setText(i18n.tr('Listen again if you need to.'))

    def feedback(self, row: dict) -> None:
        """Reveal the transcript and reference translation after submission, e.g. on hover."""

        grade = dict(row['grade'], explanation=listening_grade.feedback_note(self._db.pair.reference))
        super().feedback(dict(row, grade=grade))
        self._source.setText(i18n.tr('The sentence you heard'))
        if not self._task:  # Keep the preparation note while the buttons are gray.
            self._audio_note.setText(i18n.tr('Listen again while comparing your transcription.'))

    def _annotate(self, row: dict, *, lookup: bool = True) -> None:
        """Show a reference-language gloss beneath a spoken correction, e.g. for a misheard word."""

        grade = row["grade"]
        errors = grade["errors"]
        spoken = dict.fromkeys(error["correction"] for error in errors if error["evidence"] and error["source_forms"])
        notes = {}
        if spoken:
            known = listening_glosses.known(row)
            cached = self._db.listening.glosses(row["question_id"])
            for span in spoken:
                if span in cached:
                    notes[span] = cached[span]
                elif (key := verb_practice.normalized(span)) in known:
                    notes[span] = known[key]
            missing = [span for span in spoken if span not in notes]
            if missing and lookup:
                if self._gloss_task is None:
                    self._fetch_glosses(row, missing)
                notes.update(dict.fromkeys(missing, i18n.tr('Translating…')))
        hover_errors = []
        for error in errors:
            correction = error['correction']
            if error['kind'] == 'extra_content':
                correction = i18n.tr('Remove this extra text.', locale=self._db.pair.reference)
            hover_errors.append(dict(error, correction=correction, explanation=notes.get(error['correction'], '')))
        self.editor.annotate(dict(grade, errors=hover_errors), row["direction"])

    def _fetch_glosses(self, row: dict, spans: list[str]) -> None:
        """Resolve missing meanings off-thread, e.g. a saved round can still reveal a supporting word."""

        db, question_id = self._db, row["question_id"]

        def fetch(_report) -> None:
            """Cache a full validated batch, e.g. reopening an answer can use it offline."""

            glosses = listening_glosses.Translator(pair=self._db.pair).translate(row["content"], spans)
            db.listening.save_glosses(question_id, glosses)

        task = library_workers.BackgroundTask(fetch)
        self._gloss_task = task
        task.signals.finished.connect(lambda _: self._glosses_done(row["id"]))
        task.signals.failed.connect(lambda *_: self._glosses_done(row["id"]))
        QtCore.QThreadPool.globalInstance().start(task)

    def _glosses_done(self, presentation_id: int) -> None:
        """Refresh only current feedback, e.g. a late gloss can't overwrite the next question's draft."""

        if not shiboken6.isValid(self):
            return
        self._gloss_task = None
        row = self._row
        if self.isVisible() and row and row["outcome"] == "wrong":
            shown = QtWidgets.QToolTip.isVisible()
            self._annotate(row, lookup=row["id"] != presentation_id)
            if shown:
                self.editor.refresh_hover()

    def hideEvent(self, event) -> None:
        """Silence hidden questions; e.g. closing the practice dialog never leaves speech playing."""

        self.shutdown()
        super().hideEvent(event)

    def shutdown(self) -> None:
        """Cancel background repair and playback, e.g. the voice editor can preview privately."""

        self._stopped()
        self._abandon()
