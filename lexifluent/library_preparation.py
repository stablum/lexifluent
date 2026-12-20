"""Live feedback for practice panels, e.g. while joining a standby round."""

import time

from PySide6 import QtCore

from lexifluent import i18n, practice_ready


class Preparation(QtCore.QTimer):
    """Keep elapsed wait time independent of worker updates, e.g. during slow synthesis."""

    def __init__(self, task, label, db=None, track="") -> None:
        """Bind one timer to one task and its label, e.g. switching panels keeps time."""
        super().__init__(label)
        job = practice_ready.current(db, track) if db is not None else None
        self._offset = int((time.monotonic() - job.started) * 1000) if job else 0
        self._prefix = i18n.tr("Background") + " · " if job else ""
        self._clock = QtCore.QElapsedTimer()
        self._clock.start()
        self._task = task
        self._message = (job and job.message) or label.text() or i18n.tr('Preparing…')
        self.timeout.connect(self._refresh)
        task.signals.progress.connect(self._update)
        for signal in (task.signals.finished, task.signals.failed, task.signals.cancelled):
            signal.connect(self._end)
        self.start(250)
        self._refresh()

    @QtCore.Slot(str)
    def _update(self, message: str) -> None:
        """Keep the original start time across stages, e.g. checking then recording."""
        self._message = message
        self._refresh()

    @QtCore.Slot()
    def _refresh(self) -> None:
        """Use monotonic minutes and seconds, e.g. a delayed repaint catches up."""
        if self._task.cancel_requested:
            return
        minutes, seconds = divmod((self._offset + self._clock.elapsed()) // 1000, 60)
        text = f'{self._prefix}{minutes:02}:{seconds:02} · {self._message}'
        if self.parent().text() != text:
            self.parent().setText(text)

    @QtCore.Slot()
    def _end(self) -> None:
        """Release before result handlers reuse the label, e.g. after a failed round."""
        self.stop()
        self.deleteLater()
