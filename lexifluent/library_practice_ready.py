"""Maintain a bounded standby round for each top-level practice destination.

Example: the next writing round is prepared while the current round is being answered.
"""

from __future__ import annotations

import functools
import itertools
import logging
import time

from PySide6 import QtCore

from lexifluent import ai_http
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_requests
from lexifluent import library_workers
from lexifluent import listening_voices
from lexifluent import practice_ready
from lexifluent import practice_round
from lexifluent import practice_sequence
from lexifluent import practice_tracks
from lexifluent import pronunciation_stock
from lexifluent import task_cancel
from lexifluent import verb_forms


_AUDIO_TRACKS = {practice_tracks.Track.SOUND, practice_tracks.Track.LISTENING,
                 practice_tracks.Track.LISTEN_COMPREHENSION}


class PracticeReady(QtCore.QObject):
    """Keep the next exercises ready with bounded workers and one lease per destination."""

    changed = QtCore.Signal()
    status = QtCore.Signal(object, str)
    speech_advanced = QtCore.Signal(bool)  # Emits whether more clips are still being recorded.
    _candidate = QtCore.Signal(object)

    def __init__(self, db, parent=None, *, modes=None, speech=None) -> None:
        """Start only at the application entry point; e.g. opening statistics never initiates paid work."""

        super().__init__(parent)
        self._db, self._modes = db, modes
        self._custom = modes is not None
        self._tasks = {}
        self._scan = None
        self._rescan = False
        self._stopped = False
        self._active = True
        self._provider_revision = 0
        speech_enabled = not self._custom
        self._speech = pronunciation_stock.Stock(db) if speech is None and speech_enabled else speech
        self._speech_task = None
        self.speech_pending = False
        self._speech_retry = 0.0
        self._verb_index = None
        self._pool = QtCore.QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._candidate.connect(self._schedule, QtCore.Qt.ConnectionType.QueuedConnection)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.check)
        self._timer.start()
        QtCore.QTimer.singleShot(0, self, self.check)

    def _requests(self) -> list[tuple]:
        """Resolve each destination's own preferences; e.g. reading and writing lengths can differ without hiding a direction in an options menu."""

        tracks = practice_tracks.for_pair(self._db.pair)
        if self._modes is None:
            from lexifluent import grammar_practice
            from lexifluent import grammar_service
            from lexifluent import practice
            from lexifluent import practice_service
            from lexifluent import sentence_practice
            from lexifluent import sentence_service
            from lexifluent import comprehension
            from lexifluent import comprehension_service
            from lexifluent import word_order
            from lexifluent import word_order_service

            self._modes = {"practice": (practice.RoundOptions(direction=practice.Direction.TO_REFERENCE), practice_service.PracticeService(self._db)),
                           "sentence": (sentence_practice.Options(), sentence_service.SentenceService(self._db)),
                           "word_order": (word_order.Options(), word_order_service.Service(self._db)),
                           'comprehension': (comprehension.Options(), comprehension_service.ComprehensionService(self._db))}
            if practice_tracks.Track.VERBS in tracks:
                from lexifluent import verb_practice
                from lexifluent import verb_service

                self._modes['verb'] = (verb_practice.Options(), verb_service.VerbService(self._db))
            if grammar := grammar_service.Service.for_db(self._db):
                self._modes["grammar"] = (grammar_practice.Options(), grammar)
        requests = []
        can_speak = self._custom or listening_voices.available(self._db)
        for track in tracks:
            if track.kind not in self._modes:
                continue
            if not can_speak and track in _AUDIO_TRACKS:
                continue
            defaults, engine = self._modes[track.kind]
            if self._custom and track.direction and track.direction != defaults.direction:
                continue
            if track.kind == "verb" and self._custom and defaults.variant != track.stock_key:
                continue
            if track == practice_tracks.Track.VERB_FORMS:
                defaults = defaults if isinstance(defaults, verb_forms.Options) else verb_forms.Options()
            # Only word and sentence directions inherit legacy shared settings, as in their editors.
            fallback = self._db.setting(track.kind + "_options", "") if track.kind in {"practice", "sentence"} else ""
            saved = self._db.setting(track.settings_key, fallback)
            try:
                opts = type(defaults).model_validate_json(saved) if saved else defaults
            except ValueError:
                opts = defaults
            if track.direction:
                opts = opts.model_copy(update={"direction": type(defaults.direction)(track.direction.value)})
            elif track.variant:
                opts = opts.model_copy(update={"variant": track.variant})
            requests.append((track, opts, engine))
        preferred = self._db.setting("practice_last_track", "")
        return sorted(requests, key=lambda request: request[0].value != preferred)

    def _needed(self, track, opts, engine, *, fresh: bool = False) -> bool:
        """Keep one spare once practice is underway; e.g. unopened paid rounds are consumed before another is prepared."""

        status = self._db.prep.status(track.value)
        now = time.time()
        if status["next_at"] > now:
            return False
        if status["lease_until"] > now and practice_ready.owner_alive(status["owner"]):
            return False
        return self._missing(track, opts, engine, fresh=fresh)

    def _missing(self, track, opts, engine, *, fresh: bool) -> bool:
        """Check actual cache coverage independently of scheduling delays; e.g. a leased job may still be writing a round."""
        if track.kind == 'comprehension':
            return engine.needs(opts, fresh=fresh)
        if track.kind == "grammar":
            return engine.needs(opts)
        if fresh and track.kind == "practice" and (refill := engine.refill_needed(track, opts)) is not None:
            return refill
        if not fresh and track == practice_tracks.Track.LISTENING and engine.pending_dictation_audio():
            return True
        policy = practice_ready.question_policy(engine, track.direction)
        stock = self._db.stock.questions(track, opts, policy)
        if stock:
            if track == practice_tracks.Track.SOUND:
                return not engine.sound_ready(stock)
            if track == practice_tracks.Track.LISTENING:
                return not engine.audio.ready(stock)
            return False
        if session := self._db.prep.ready_round(track.kind, opts, policy):
            if track == practice_tracks.Track.SOUND:
                return not engine.sound_ready(self._db.prep.session_questions(track.kind, session))
            if track == practice_tracks.Track.LISTENING:
                return not engine.audio.ready(self._db.listening.questions(session))
            return False
        if fresh:
            return True
        if session := self._active_round(track):
            summary = self._db.practice_op(track.kind, "summary")(session)
            answered = summary.get("submitted", summary["correct"] + summary["wrong"])
            if not answered and self._db.prep.session_matches(track.kind, session, opts):
                return False
        return True

    def load_round(self, track, opts, engine, report, *, fresh: bool) -> str:
        """Join automatic preparation before the panel loads its round, e.g. on first sidebar entry."""
        if self._needs_vocab(track, opts) and not self._db.practice.has_candidates():
            raise practice_round.NothingToPractice("no_words", i18n.tr('Save some words with translations first.'))
        if track in _AUDIO_TRACKS and not listening_voices.available(self._db):
            raise RuntimeError(i18n.tr('Choose an available voice in Configure voices.'))
        provider_revision = self._provider_revision
        previous = None
        while self._missing(track, opts, engine, fresh=fresh):
            if self._stopped or not self._active:
                raise task_cancel.CancelledError()
            if provider_revision != self._provider_revision:
                raise practice_ready.RoundNotReady()
            if fresh:
                cursor = practice_sequence.Cursor.read(self._db)
                if cursor is None or track not in cursor.remaining:
                    raise task_cancel.CancelledError()
            if control := task_cancel.current():
                control.checkpoint()
            status = self._db.prep.status(track.value)
            reason = status.get("reason", "")
            retrying = practice_ready.first_retry(reason, status.get("failures", 0))
            now = time.time()
            cooling_down = status["next_at"] > now and status["error"] and not retrying
            if cooling_down and not (status["lease_until"] > now and practice_ready.owner_alive(status["owner"])):
                if reason == "incomplete":
                    raise practice_round.NothingToPractice("no_questions", status["error"])
                if reason.isdecimal():
                    raise ai_http.RequestError(status["error"], status=int(reason))
                if reason and reason != "transient":
                    raise practice_round.NothingToPractice(reason, status["error"])
                raise RuntimeError(status["error"])
            message = practice_ready.waiting(status)
            if message != previous:
                report(message)
                previous = message
            time.sleep(.25)
        if fresh and track.kind == "practice":
            return engine.refill(opts, report, cached_only=True)
        return engine.start(opts, report, cached_first=True, fresh=fresh, cached_only=True)

    @staticmethod
    def _needs_vocab(track, opts) -> bool:
        """Identify the modes built from personal vocabulary, e.g. passages can use an empty word list."""
        return track.kind not in {"comprehension", "grammar"} and (track.kind != "verb" or opts.source == "vocabulary")

    def _active_round(self, track) -> str | None:
        """Check whether a mode has work to resume, e.g. a translation in the selected direction."""
        active = self._db.practice_op(track.kind, "active")
        scope = track.session_filter
        return active(scope[1]) if scope else active()

    def _prepare_track(self, track, opts, engine, fresh: bool, report) -> None:
        """Fill the run's pending round or a regular spare, keeping each track's preparation lease."""

        label = track.label_for(self._db.pair).replace("\n", " · ")
        try:
            with library_requests.Job(label, track).observe(self.status):
                report(i18n.tr("Preparing {value}…", value=label))
                if fresh:
                    cursor = practice_sequence.Cursor.read(self._db)
                    if cursor is None or track not in cursor.remaining or cursor.round_for(self._db, track):
                        return
                    if track.kind == "practice":
                        engine.refill(opts, report, background=True)
                        return
                elif track == practice_tracks.Track.LISTENING and engine.prepare_resumed_dictation(report):
                    return
                engine.start(opts, report, cached_first=True, background=True, fresh=fresh)
        except Exception:
            if control := task_cancel.current():
                control.checkpoint()

    def _pending(self, busy: frozenset = frozenset()):
        """Yield eligible requests in preferred order; e.g. an active listening check can inspect and hash cached recordings here."""

        cursor = practice_sequence.Cursor.read(self._db)
        waiting = (track for track in cursor.remaining if not cursor.round_for(self._db, track)) if cursor else ()
        pending = {track: idx for idx, track in enumerate(waiting)}
        has_vocab = self._db.practice.has_candidates()
        requests = [request for request in self._requests() if request[0] not in busy
                    and (has_vocab or not self._needs_vocab(*request[:2]))]

        def priority(request):
            """Queue guided rounds in order, then fill unopened modes before topping up active rounds."""
            track = request[0]
            if track in pending:
                return 0, pending[track]
            return 1, bool(self._active_round(track))

        requests.sort(key=priority)
        for track, opts, engine in requests:
            if control := task_cancel.current():
                control.checkpoint()
            fresh = track in pending
            if self._needed(track, opts, engine, fresh=fresh):
                yield track, opts, engine, fresh

    def prepare(self, report) -> None:
        """Fill eligible destinations synchronously for deterministic checks; e.g. fake providers still exercise real leases and persistence."""

        for request in self._pending():
            self._prepare_track(*request, report)

    def check(self) -> None:
        """Queue readiness without touching the catalog on the UI thread; e.g. answering a quiz can repaint while WAVs are checked."""

        if self._stopped or not self._active:
            return
        self._check_verb_index()
        self._check_speech()
        capacity = self._pool.maxThreadCount() - len(self._tasks)
        if capacity <= 0:
            return
        if self._scan is not None:
            self._rescan = True
            return
        busy = frozenset(self._tasks)

        def scan(_report):
            """Send each eligible request as it is found; e.g. preferred word practice can start while audio is still checked."""

            for request in itertools.islice(self._pending(busy), capacity):
                self._candidate.emit(request)

        task = library_workers.BackgroundTask(scan)
        self._scan = task
        task.signals.finished.connect(self._end_scan)
        task.signals.cancelled.connect(self._end_scan)
        task.signals.failed.connect(self._scan_failed)
        self._pool.start(task)

    def _check_verb_index(self) -> None:
        """Index saved verbs independently of the round-generation slots."""

        if (self._verb_index or self._db.pair != language_pairs.DEFAULT
                or (self._custom and "verb" not in self._modes)):
            return

        def index(report):
            """Honor the saved source filter while preparing new lexical evidence."""

            for track, opts, engine in self._requests():
                if track.kind == "verb" and opts.source != "starter":
                    return engine.warm_vocabulary(report)
            return False

        task = library_workers.BackgroundTask(index)
        self._verb_index = task
        task.signals.finished.connect(self._verb_index_finished)
        task.signals.failed.connect(lambda _message, _trace: self._verb_index_finished(False))
        task.signals.cancelled.connect(lambda: self._verb_index_finished(False))
        QtCore.QThreadPool.globalInstance().start(task, -1)

    @QtCore.Slot(object)
    def _verb_index_finished(self, changed) -> None:
        """Refill standby stock as soon as new mappings are available."""

        self._verb_index = None
        if changed and not self._stopped:
            QtCore.QTimer.singleShot(0, self, self.check)

    def _check_speech(self) -> None:
        """Keep one low-priority speech job outside the round-generation pool."""

        if self._stopped or self._speech is None or self._speech_task or time.monotonic() < self._speech_retry:
            return
        task = library_workers.BackgroundTask(
            lambda report: listening_voices.available(self._db) and self._speech.warm(self._requests(), report))
        self._speech_task = task
        task.signals.progress.connect(self._speech_recording)
        task.signals.finished.connect(self._speech_finished)
        task.signals.failed.connect(self._speech_failed)
        task.signals.cancelled.connect(self._speech_cancelled)
        library_workers.Pool.SPEECH.pool().start(task, -1)

    def voice_changed(self) -> None:
        """Give missing recordings for the new selection an immediate preparation turn."""

        self._speech_retry = 0
        if self._speech_task:
            self._speech_task.cancel()
        self.check()

    def provider_changed(self) -> None:
        """Reopen failed preparation after AI setup, e.g. saving the first text profile."""
        self._provider_revision += 1
        self._db.prep.reconsider_failures()
        self.check()

    @QtCore.Slot(str)
    def _speech_recording(self, _message) -> None:
        """Note each clip as it starts, since a scan that finds everything cached reports nothing."""

        self._announce_speech(True)

    def _announce_speech(self, pending: bool) -> None:
        """Let open exercises recheck their own clips, e.g. Read aloud unlocks once its word is recorded."""

        self.speech_pending = pending
        self.speech_advanced.emit(pending)

    @QtCore.Slot()
    def _speech_cancelled(self) -> None:
        """Replace the cancelled warm-up once it releases the speech engine."""

        self._speech_finished(True)

    @QtCore.Slot(object)
    def _speech_finished(self, warmed) -> None:
        """Recheck after a batch so new rounds can change the priority of the remaining clips."""

        self._speech_task = None
        self._announce_speech(bool(warmed))
        if warmed and not self._stopped:
            QtCore.QTimer.singleShot(0, self, self._check_speech)

    @QtCore.Slot(str, str)
    def _speech_failed(self, message, _trace) -> None:
        """Let text practice continue during an audio problem and retry on a later tick."""

        self._speech_task = None
        self._announce_speech(False)
        self._speech_retry = time.monotonic() + 60
        logging.getLogger(__name__).warning('Practice speech preparation failed: %s', message)

    @QtCore.Slot(object)
    def _schedule(self, request) -> None:
        """Dispatch only while capacity remains; e.g. a queued candidate cannot start after shutdown."""

        track = request[0]
        if self._stopped or not self._active or track in self._tasks or len(self._tasks) >= self._pool.maxThreadCount():
            return
        task = library_workers.BackgroundTask(functools.partial(self._prepare_track, *request))
        self._tasks[track] = task
        for signal in (task.signals.finished, task.signals.failed, task.signals.cancelled):
            signal.connect(functools.partial(self._finished, track), QtCore.Qt.ConnectionType.QueuedConnection)
        self._pool.start(task)

    @QtCore.Slot()
    def _end_scan(self) -> None:
        """Service one missed wake after a slow scan; e.g. rapid submissions never queue a scan per click."""

        self._scan = None
        again, self._rescan = self._rescan, False
        if again:
            self.check()

    @QtCore.Slot(str, str)
    def _scan_failed(self, message, _trace) -> None:
        """Release the scan slot on error so a transient catalog failure can retry on the next tick."""

        logging.getLogger(__name__).warning('Practice readiness check failed: %s', message)
        self._end_scan()

    def _finished(self, track, *_args) -> None:
        """Immediately refill free capacity rather than waiting another minute; e.g. one ready direction lets the next destination start promptly."""

        self._tasks.pop(track, None)
        self.changed.emit()
        if not self._stopped:
            QtCore.QTimer.singleShot(0, self, self.check)

    def set_active(self, active: bool) -> None:
        """Prepare new standby rounds only for the pair currently in use."""

        self._active = active
        if active:
            self.check()

    def stop(self) -> None:
        """Cancel owned work cooperatively without blocking exit; e.g. already cached approvals remain available after restart."""

        self._stopped = True
        self._timer.stop()
        if self._scan:
            self._scan.cancel()
        if self._speech_task:
            self._speech_task.cancel()
        for task in self._tasks.values():
            task.cancel()
        if self._verb_index:
            self._verb_index.cancel()
