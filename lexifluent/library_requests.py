"""Show concurrent practice requests without mixing them into question progress."""

import contextlib
import time

from PySide6 import QtCore

from lexifluent import ai_http, i18n


class Job:
    """Keep distinct identities for overlapping workers, e.g. two correction queues."""

    def __init__(self, label, track=None):
        """Associate a request with its exercise, e.g. Word order versus Phrase order."""
        self.label = label
        self.track = track

    @contextlib.contextmanager
    def observe(self, signal, *, correction=None):
        """Relay safe HTTP metadata independently of panel progress, e.g. during an audit."""
        number = 0
        route = ""

        def network(phase, *, provider="", model=""):
            """Keep the request number across heartbeats, e.g. until a fallback starts."""
            nonlocal number, route
            if provider:
                number += 1
                route = " · ".join(filter(None, (provider, model)))
            prefix = f"{self.label} #{number}" if self.track else f"{self.label}.{number}"
            signal.emit(self, " · ".join(filter(None, (prefix, route, phase))))

        phase = i18n.tr("Correction") if correction else i18n.tr("Preparing")
        summary = f"{phase} · {correction or self.label}"
        try:
            with ai_http.progress.set(network), ai_http.exercise.set(summary):
                yield
        finally:
            if number:
                signal.emit(self, "")


class Activity(QtCore.QObject):
    """Keep the selected exercise visible while other workers report, e.g. four standby rounds."""

    def __init__(self, bar):
        """Scope activity to one language-pair window, e.g. German → Italian."""
        super().__init__(bar)
        self._active = {}
        self._track = None
        self._message = ""
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh)

    @QtCore.Slot(object)
    def select(self, track):
        """Switch immediately to an in-flight request, e.g. after sidebar navigation."""
        self._track = track
        self._refresh()

    @QtCore.Slot(object, str)
    def update(self, job, message):
        """Drop completed jobs even on cancellation, e.g. after changing providers."""
        if message:
            self._active[job] = (message, time.monotonic())
        else:
            self._active.pop(job, None)
        self._refresh()

    def _refresh(self):
        """Expire quiet jobs during local work, e.g. audio processing after generation."""
        bar = self.parent()
        cutoff = time.monotonic() - 3
        self._active = {job: entry for job, entry in self._active.items() if entry[1] > cutoff}
        # Stable insertion order avoids flicker as background workers take turns.
        jobs = sorted(self._active, key=lambda job: (job.track != self._track, job.track is not None))
        lines = [self._active[job][0] for job in jobs]
        hint = i18n.tr("Check for updates")
        bar.setToolTip("\n".join([*lines, hint]))
        if not jobs:
            self._timer.stop()
            if self._message and bar.currentMessage() == self._message:
                bar.clearMessage()
            self._message = ""
            return
        if not self._timer.isActive():
            self._timer.start()
        if bar.currentMessage() not in ("", self._message, i18n.tr("Ready")):
            return  # Preserve unrelated messages, e.g. an active video download.
        more = f"  (+{len(lines) - 1})" if len(lines) > 1 else ""
        self._message = lines[0] + more
        bar.showMessage(self._message)
