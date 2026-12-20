"""Run durable practice corrections independently of their windows.

Example: remote translations queue behind one worker, while local dictation runs independently.
"""

import os
import uuid

import psutil
from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import ai_http
from lexifluent import library_workers
from lexifluent import practice_tracks
from lexifluent import sentence_service
from lexifluent import task_cancel
from lexifluent import correction_queue


class Checks(QtCore.QObject):
    """Own one correction lane per catalog and task type; e.g. local dictation never waits for a translation API timeout."""

    status = QtCore.Signal(str)
    changed = QtCore.Signal(int)

    @classmethod
    def for_catalog(cls, db) -> tuple["Checks", ...]:
        """Expose the correction lanes together, e.g. startup resumes them and Progress observes them."""

        lanes = [("sentence", False), ("sentence", True), ("comprehension", False)]
        if practice_tracks.Track.VERBS in practice_tracks.for_pair(db.pair):
            lanes.append(("verb", False))
        return tuple(cls.shared(db, kind=kind, local=local) for kind, local in lanes)

    @classmethod
    def shared(cls, db, *, kind: str = "sentence", local: bool = False):
        """Keep lifetime with QApplication rather than a dialog; e.g. submitted answers continue correcting while practice is closed."""

        app = QtWidgets.QApplication.instance()
        key = os.path.normcase(str(db.path.resolve())) + f":{kind}:" + ("local" if local else "remote")
        for worker in app.findChildren(cls):
            if worker.objectName() == key:
                return worker
        worker = cls(db, app, kind=kind, local=local)
        worker.setObjectName(key)
        app.aboutToQuit.connect(worker.stop)
        return worker

    def __init__(self, db, parent=None, *, kind: str = "sentence", local: bool = False) -> None:
        """Construct without starting paid work; e.g. statistics-only tests and views remain read-only."""

        super().__init__(parent)
        self._db = db
        self._queue = correction_queue.Queue(db, kind, local=local)
        if kind == "comprehension":
            from lexifluent import comprehension_service

            self._engine = comprehension_service.ComprehensionService(db)
        elif kind == "verb":
            from lexifluent import verb_service

            self._engine = verb_service.VerbService(db)
        else:
            self._engine = sentence_service.SentenceService(db)
        self._owner = f"{os.getpid()}:{psutil.Process().create_time()}:{uuid.uuid4().hex}"
        self._task = None
        self._job = None
        self._stopped = False
        self._wake = QtCore.QTimer(self)
        self._wake.setSingleShot(True)
        self._wake.timeout.connect(self._pump)

    def resume(self, engine=None) -> None:
        """Kick durable pending work without duplicating it; e.g. startup resumes a queued answer after a crash."""

        if engine is not None:
            self._engine = engine
        if not self._stopped:
            self._wake.start(0)

    def retry(self, presentation_id: int, engine) -> None:
        """Retry only on an explicit gesture; e.g. network failure never changes the immutable answer."""

        self._queue.retry(presentation_id)
        self.changed.emit(presentation_id)
        self.resume(engine)

    def _pump(self) -> None:
        """Take one oldest pending answer at a time; e.g. several quick submissions queue instead of issuing a burst of requests."""

        if self._stopped or self._task:
            return
        if not self._db.path.exists():
            self.stop()
            return
        self._job = self._queue.claim(self._owner)
        if self._job is None:
            return
        presentation_id, engine = self._job["id"], self._engine

        def check(report):
            """Finalize ownership in the worker even after UI closure; e.g. a late response cannot strand its job in checking state."""

            def progress(message):
                """Keep the lease alive at provider milestones; e.g. independent vocabulary repair needs no second worker."""

                self._queue.touch(presentation_id, self._owner)
                report(message)

            request_no = 0
            route = ""

            def network(phase, *, provider="", model=""):
                """Keep request identity across heartbeats, e.g. after a quota fallback."""
                nonlocal request_no, route
                if provider:
                    request_no += 1
                    route = f"{provider} \u00b7 {model}"
                report(f"#{presentation_id}.{request_no} \u00b7 {route} \u00b7 {phase}")

            try:
                with ai_http.progress.set(network), ai_http.budget(90):
                    engine.check(presentation_id, progress)
            except task_cancel.CancelledError:
                self._queue.done(presentation_id, self._owner, cancelled=True)
                raise
            except Exception as exc:
                self._queue.done(presentation_id, self._owner, error=str(exc))
                raise
            else:
                self._queue.done(presentation_id, self._owner)
            return presentation_id

        task = library_workers.BackgroundTask(check)
        self._task = task
        task.signals.progress.connect(self.status.emit)
        task.signals.finished.connect(self._done)
        task.signals.failed.connect(self._done)
        task.signals.cancelled.connect(self._done)
        self.changed.emit(presentation_id)
        QtCore.QThreadPool.globalInstance().start(task)

    def _done(self, *_args) -> None:
        """Notify only identity and reread authoritative state; e.g. reporting during HTTP wins over a late correction."""

        presentation_id = self._job["id"]
        self._task, self._job = None, None
        self.changed.emit(presentation_id)
        if not self._stopped:
            self._wake.start(0)

    def stop(self) -> None:
        """Leave pending work durable at application exit; e.g. no GUI shutdown waits for an HTTP timeout."""

        self._stopped = True
        self._wake.stop()
        if self._task:
            self._task.cancel()
