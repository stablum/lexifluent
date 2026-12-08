"""Check for stable releases away from the Qt event loop."""

from PySide6 import QtCore

from lexifluent import library_workers
from lexifluent import releases


class UpdateCheck(QtCore.QObject):
    """Check once after startup and daily while the desktop app stays open."""

    available = QtCore.Signal(object)

    def __init__(self, parent: QtCore.QCoreApplication) -> None:
        """Delay the first network request until startup settles."""

        super().__init__(parent)
        self._stopped = False
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._check)
        self._timer.start(20_000)
        parent.aboutToQuit.connect(self._stop)

    def _stop(self) -> None:
        """Prevent a late HTTP result from starting another timer during shutdown."""

        self._stopped = True
        self._timer.stop()

    def _check(self) -> None:
        """Start a small independent worker so update checks never delay playback."""

        task = library_workers.BackgroundTask(self._latest)
        task.signals.finished.connect(self._finished)
        QtCore.QThreadPool.globalInstance().start(task)

    @staticmethod
    def _latest(_report) -> releases.Release | None:
        """Keep offline and rate-limited launches quiet."""

        try:
            return releases.latest()
        except RuntimeError:
            return None

    @QtCore.Slot(object)
    def _finished(self, release: releases.Release | None) -> None:
        """Publish a successful result without clearing an existing notice on network errors."""

        if self._stopped:
            return
        if release:
            self.available.emit(release)
        self._timer.start(24 * 60 * 60 * 1000)
