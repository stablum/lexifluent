"""Read visible learning-language text without blocking input or revealing answers."""

from collections import deque

from PySide6 import QtCore
from PySide6 import QtWidgets
import shiboken6

from lexifluent import i18n
from lexifluent import library_listening
from lexifluent import library_practice_controls
from lexifluent import library_problem_view as problem_view
from lexifluent import library_workers
from lexifluent import pronunciation
from lexifluent import pronunciation_stock


SETTING = 'practice_auto_read'


class RoundAudio(QtCore.QObject):
    """Prepare one round before exposure, independently of its playback requests."""

    progress = QtCore.Signal(str)
    finished = QtCore.Signal(str)
    busy_changed = QtCore.Signal()

    def __init__(self, db, audio, parent) -> None:
        """Bind the same cache used by replay, e.g. warm standby clips require no synthesis here."""

        super().__init__(parent)
        self._db, self._audio = db, audio
        self._round = None
        self._task = None
        self._done = False
        self._resume = None
        self.error = ''  # Why this round has no recordings, e.g. a failed voice download.

    @property
    def busy(self) -> bool:
        """Indicate that playback can join the preparation already underway."""

        return self._task is not None

    def _own(self, task) -> None:
        """Announce the start and end of preparation, e.g. to gray out Read aloud meanwhile."""

        self._task = task
        self.busy_changed.emit()

    def bind(self, track, session) -> bool:
        """Switch rounds without allowing a stale callback to expose a hidden question."""

        key = (track, session) if session else None
        if key == self._round:
            return False
        self.invalidate()
        self._round, self._resume = key, None
        return True

    def renew(self, track, session) -> None:
        """Record again for a round that kept its identity, e.g. after five words joined the open quiz."""

        if self._round == (track, session):
            self.invalidate()

    def invalidate(self) -> None:
        """Discard an obsolete render while keeping its already published cache entries."""

        if self._task:
            self._task.cancel()
            self._own(None)
        self._done, self.error = False, ''

    def ensure(self, resume=None) -> bool:
        """Return whether practice can proceed, otherwise resume after preparing the round."""

        if self._round is None or self._done:
            return True
        if resume is not None:
            self._resume = resume
        if self._task is None:
            track, session = self._round
            stock = pronunciation_stock.Stock(self._db, audio=self._audio())
            task = library_workers.BackgroundTask(lambda report: stock.prepare_session(track, session, report))
            self._own(task)
            task.signals.progress.connect(self._progress)
            task.signals.finished.connect(lambda _: self._complete(task, ''))
            task.signals.failed.connect(lambda message, _: self._complete(task, message))
            task.signals.cancelled.connect(lambda: self._complete(task, ''))
            self.progress.emit(i18n.tr('Preparing listening audio…'))
            library_workers.Pool.SPEECH.pool().start(task, 1)
        return False

    @QtCore.Slot(str)
    def _progress(self, message: str) -> None:
        """Ignore obsolete audio reports after switching rounds or voices."""
        if self._task and self.sender() is self._task.signals:
            self.progress.emit(message)

    def _complete(self, task, message: str) -> None:
        """Let optional audio errors leave text practice usable."""

        if shiboken6.isValid(self) and self._task is task:
            self._done, self.error = True, message
            self._own(None)
            self.resume()
            self.finished.emit(message)

    def resume(self) -> None:
        """Release the pending question, e.g. turning autoplay off starts the text exercise."""

        callback, self._resume = self._resume, None
        if callback:
            callback()


class ReadyGate(QtCore.QObject):
    """Gray out listen buttons while their clips are being made, e.g. Read passage aloud on a new article."""

    def __init__(self, normal, slow, audio) -> None:
        """Take the player's cache as a callable, like RoundAudio, so both always use the same one."""

        super().__init__(normal)
        self._buttons = {False: normal, True: slow}  # Keyed by slow speed.
        self._audio = audio
        self._texts, self._tip = [], ''
        self._held = self._pending = False
        self._missing = set()
        self._task = None
        self._apply()

    def offer(self, texts: list[str], tip: str = '') -> None:
        """Show new text as playable until the cache disagrees, e.g. warmed questions never flicker."""

        self._texts, self._tip = texts, tip
        self._missing = set()
        self._check()

    def refresh(self, *, held: bool, pending: bool) -> None:
        """Follow round and background preparation, e.g. recheck after another clip was recorded."""

        self._held, self._pending = held, pending
        self._check()

    def _check(self) -> None:
        """Look for both speeds off the GUI thread, but only while a missing clip can still arrive."""

        self._task = None
        if self._pending and self._texts:
            audio, texts = self._audio(), self._texts
            task = library_workers.BackgroundTask(
                lambda _: {slow for slow in (False, True) if not audio.cached(texts, slow=slow)})
            self._task = task
            task.signals.finished.connect(lambda missing: self._checked(task, missing))
            # With a broken voice the buttons stay usable, so a click can still report the problem.
            task.signals.failed.connect(lambda *_: self._checked(task, set()))
            library_workers.Pool.UTILITY.pool().start(task, 1)
        else:
            self._missing = set()
        self._apply()

    def _checked(self, task, missing: set[bool]) -> None:
        """Ignore an answer about earlier text, e.g. after moving to the next question."""

        if shiboken6.isValid(self) and self._task is task:
            self._task, self._missing = None, missing
            self._apply()

    def _apply(self) -> None:
        """Explain a temporarily unavailable button in its tooltip."""

        for slow, button in self._buttons.items():
            waiting = bool(self._texts) and (self._held or slow in self._missing)
            button.setEnabled(bool(self._texts) and not waiting)
            tip = '' if slow else self._tip
            button.setToolTip(i18n.tr('Preparing listening audio…') if waiting else tip)


class _SpeechStatus(QtWidgets.QLabel):
    """Reserve a second line only for live feedback, e.g. audio preparation."""

    def setText(self, text: str) -> None:
        """Release the row once a preparation message expires."""

        super().setText(text)
        self.setVisible(bool(text))

    def clear(self) -> None:
        """Collapse the row on cancellation, e.g. leaving dictation."""

        self.setText('')


class Controls(QtWidgets.QWidget):
    """Share one player across the visible modes, e.g. leaving a tab cancels its optional speech."""

    round_opened = QtCore.Signal()
    playback_started = QtCore.Signal(object)

    def __init__(self, db, *, audio=None, player=None) -> None:
        """Restore the saved autoplay preference and leave manual replay available."""

        super().__init__()
        self._db = db
        self._audio = audio or pronunciation.Audio(db)
        self._round = RoundAudio(db, lambda: self._audio, self)
        self._player = player or library_listening.WavePlayer(self)
        self._player.finished.connect(self._next)
        self._prompt = None
        self._reading = None
        self._required = False
        self._repair_on_replay = False
        self._task = None
        self._clips = deque()
        self._wake = QtCore.QTimer(self)
        self._wake.setSingleShot(True)
        self._wake.timeout.connect(self._repeat)
        label = i18n.tr('Auto-read')
        self._auto = QtWidgets.QCheckBox(label)
        self._auto.setChecked(db.setting(SETTING, '0') == '1')
        self._auto.toggled.connect(self._toggle)
        self._auto.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self._listen = library_practice_controls.HelperButton(i18n.tr('Read aloud'))
        self._listen.clicked.connect(self._repeat)
        self._slow = library_practice_controls.HelperButton(i18n.tr('Listen slowly · Alt+L'))
        self._slow.setShortcut("Alt+L")
        self._slow.clicked.connect(lambda: self._repeat(slow=True))
        self._stop = library_practice_controls.HelperButton(i18n.tr('Stop'))
        self._stop.setEnabled(False)
        self._stop.clicked.connect(self.stop)
        self._status = _SpeechStatus()
        self._status.hide()
        self._status.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self._status.setWordWrap(True)
        self._round.progress.connect(self._status.setText)
        self._round.finished.connect(self._round_finished)
        self._round.busy_changed.connect(self._refresh_gates)
        self._pending = False
        self._gates = []
        self._gate = self.gate(self._listen, self._slow)
        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(self._auto)
        for button in (self._listen, self._slow, self._stop):
            actions.addWidget(button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(actions)
        layout.addWidget(self._status)

    def gate(self, normal, slow) -> ReadyGate:
        """Tie a pair of buttons to this player's recordings, e.g. those that read a whole passage."""

        gate = ReadyGate(normal, slow, lambda: self._audio)
        self._gates.append(gate)
        return gate

    def follow_preparation(self, pending: bool) -> None:
        """Track the background recorder, e.g. a cold question unlocks as soon as its clip exists."""

        self._pending = pending
        self._refresh_gates()

    def _refresh_gates(self) -> None:
        """Hold every button while the open round records, then ask the cache."""

        for gate in self._gates:
            gate.refresh(held=self._round.busy, pending=self._pending)

    def prompt(self, key, text: str) -> None:
        """Speak once when the visible text changes, e.g. rerendering an old answer stays quiet."""

        cue = (key, text) if text else None
        if self._prompt == cue:
            return
        self.stop()
        self._repair_on_replay = False
        self._prompt = cue
        self._gate.offer([text] if cue else [], tip='' if self._required else text)
        if cue and self.isVisible() and self._autoplay:
            self._wake.start(0)

    def listening_question(self, required: bool) -> None:
        """Conceal the spoken target and enable replay when listening is the question."""

        self._required = required
        self._auto.setVisible(not required)
        self._listen.setText(i18n.tr('Replay word') if required else i18n.tr('Read aloud'))

    @property
    def _autoplay(self) -> bool:
        """Always play an auditory prompt while respecting optional speech elsewhere."""

        return self._required or self._auto.isChecked()

    def _toggle(self, enabled: bool) -> None:
        """Apply one durable preference across all pronunciation-enabled modes."""

        self._db.set_setting(SETTING, int(enabled))
        if enabled:
            if not self._round.busy:
                self._round.invalidate()
            self._round.ensure()
            self._repeat()
        else:
            self.stop()
            self._round.resume()

    def bind_round(self, track, session) -> None:
        """Keep read-aloud tied to the visible round even if it already has an open question."""

        if self._round.bind(track, session) and session:
            self.round_opened.emit()

    def round_prepared(self, track, session) -> None:
        """Include the questions that a longer round has gained, e.g. before reading them automatically."""

        self._round.renew(track, session)

    def before_question(self, track, session, resume) -> bool:
        """With autoplay on, require both prompt and answer audio before a question appears."""

        self.bind_round(track, session)
        return not self._autoplay or self._round.ensure(resume)

    def _round_finished(self, message: str) -> None:
        """Play a queued request from cache once the selected round has prepared."""

        if self._reading:
            self.read(*self._reading)
        elif message:
            self._explain(message)
        else:
            self._status.clear()

    def _repeat(self, *, slow: bool = False) -> None:
        """Replay the current visible prompt or correction without changing practice progress."""

        if self._prompt:
            if self._required and self._repair_on_replay:
                self._repair_on_replay = False
                self._round.invalidate()
                self._round.ensure()
            self.read([self._prompt[1]], slow)

    def voice_changed(self) -> None:
        """Replay the visible request with the new preset, e.g. an article keeps using the chosen voice."""

        reading = self._reading
        self.stop()
        self._round.invalidate()
        if reading or (self.isVisible() and self._autoplay):
            self._round.ensure()
        if reading:
            self.read(*reading)
        elif self._autoplay and self.isVisible():
            self._repeat()

    def read(self, paragraphs: list[str], slow: bool = False) -> None:
        """Queue playback of prepared clips, e.g. reviewing a correction never starts TTS."""

        if not self.isVisible() or self.window().isMinimized() or not paragraphs:
            return
        self.stop()
        self._reading = paragraphs, slow
        self._stop.setEnabled(True)
        if self._round.busy:
            self._status.setText(i18n.tr('Preparing listening audio…'))
            return
        task = library_workers.BackgroundTask(lambda _: self._audio.cached(paragraphs, slow=slow))
        self._task = task
        task.signals.finished.connect(lambda clips: self._prepared(task, clips))
        task.signals.failed.connect(lambda message, _trace: self._failed(task, message))
        task.signals.cancelled.connect(lambda: self._cancelled(task))
        library_workers.Pool.UTILITY.pool().start(task, 1)

    def _cancelled(self, task) -> None:
        """Clear the preparing indicator after a cancellation from the speech worker."""

        if shiboken6.isValid(self) and self._task is task:
            self.stop()

    def _prepared(self, task, clips: list[pronunciation.Clip] | None) -> None:
        """Play the current cached result, e.g. a missing clip leaves manual replay available."""

        if not clips:
            # Waiting only helps if the recording can still arrive, so name an earlier failure first.
            self._failed(task, self._round.error or 'No cached recording is ready for this text.')
            return
        if shiboken6.isValid(self) and self._task is task:
            self._task = None
            self._clips.extend(clips)
            self._status.clear()
            self._next()

    def _failed(self, task, message) -> None:
        """Keep audio failures separate from practice, e.g. a cache miss leaves Read aloud enabled."""

        if shiboken6.isValid(self) and self._task is task:
            self.stop()
            self._repair_on_replay = self._required
            self._explain(message)

    def _explain(self, message: str) -> None:
        """Say below the buttons why nothing is heard, e.g. while the recording is still being made."""

        self._status.setText(problem_view.report(self, i18n.tr('Read aloud'), message).brief())

    def _next(self) -> None:
        """Play consecutive clips while this page is still visible, e.g. a whole article reads in order."""

        if self._clips and self.isVisible() and not self.window().isMinimized():
            try:
                self._player.play(*self._clips.popleft())
                if self._required and self._prompt:
                    self.playback_started.emit(self._prompt[0])
                return
            except (OSError, RuntimeError) as exc:
                self.stop()
                self._explain(str(exc))
                return
        self.stop()

    def stop(self) -> None:
        """Silence playback and cancel obsolete work, e.g. switching to dictation cannot play two voices."""

        self._wake.stop()
        self._reading = None
        if self._task:
            self._task.cancel()
            self._task = None
        self._clips.clear()
        self._player.stop()
        self._stop.setEnabled(False)
        self._status.clear()
        self._status.setToolTip('')

    def hideEvent(self, event) -> None:
        """Cancel speech when the practice window or controls are hidden."""

        self.stop()
        self.bind_round(None, None)
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        """Follow Auto-read as last saved on any page, then start a visible prompt, e.g. after opening Practice from the tray."""

        super().showEvent(event)
        self._auto.setChecked(self._db.setting(SETTING, '0') == '1')
        if self._prompt and self._autoplay:
            self._wake.start(0)
