"""Save guided progress through the existing independent rounds.

Example: the reminder can resume Dutch dictation after the earlier modes were completed.
"""

from PySide6 import QtCore
from PySide6 import QtWidgets

from yt_whisper_subs import i18n
from yt_whisper_subs import practice_sequence
from yt_whisper_subs import practice_tracks


class SequenceBar(QtWidgets.QWidget):
    """Show the current mode and keep sequence navigation separate from answering exercises."""

    requested = QtCore.Signal(object)
    position_changed = QtCore.Signal()

    def __init__(self, db) -> None:
        """Restore a saved cursor without opening a round until Full practice is selected."""

        super().__init__()
        self._db = db
        self._cursor = practice_sequence.Cursor.read(db)
        self._following = False
        self._status = QtWidgets.QLabel()
        self._status.setWordWrap(True)
        self._start = QtWidgets.QPushButton()
        self._start.setObjectName('primaryButton')
        self._restart = QtWidgets.QPushButton(i18n.tr('Restart full practice'))
        self._skip = QtWidgets.QPushButton(i18n.tr('Skip mode'))
        self._pause = QtWidgets.QPushButton(i18n.tr('Pause full practice'))
        self._start.clicked.connect(self.start)
        self._restart.clicked.connect(self.restart)
        self._skip.clicked.connect(lambda: self._step(skipped=True))
        self._pause.clicked.connect(self.pause)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._status, 1)
        for button in (self._start, self._restart, self._skip, self._pause):
            button.setAutoDefault(False)
            layout.addWidget(button)
        self.refresh_position()

    @property
    def current(self) -> practice_tracks.Track | None:
        """Return a track only while following the sequence in the dialog."""

        return self._cursor.track if self._following and self._cursor else None

    @property
    def round_id(self) -> str | None:
        """Identify the round this visit owns, e.g. resume the same question after pausing."""

        return self._cursor.rounds.get(self.current) if self.current else None

    def pending(self, track: practice_tracks.Track) -> bool:
        """Apply the reset to pending modes reached through the sidebar as well as guided navigation."""

        return self._cursor is not None and track in self._cursor.remaining

    def round_for(self, track: practice_tracks.Track) -> str | None:
        """Resume a round opened in this run unless it was subsequently stopped."""

        return self._cursor.round_for(self._db, track) if self._cursor else None

    def start(self) -> None:
        """Resume a saved mode, including a round completed immediately before closing."""

        if not self._cursor or not self._cursor.track:
            self.restart()
            return
        self._publish()

    def restart(self) -> None:
        """Start at the first mode with no round attached, e.g. replace a half-finished run."""

        self._cursor = practice_sequence.Cursor(order=practice_tracks.for_pair(self._db.pair))
        self._publish()

    def pause(self) -> None:
        """Let the learner switch tabs and return to the same sequence position later."""

        if self._following:
            self._following = False
            self.refresh_position()
            self.position_changed.emit()

    def bind(self, track, round_id: str) -> None:
        """Checkpoint a prepared round before its first answer, e.g. pause and resume question one."""

        if self.pending(track) and self._cursor.rounds.get(track) != round_id:
            self._cursor.rounds[track] = round_id
            self._cursor.save(self._db)

    def reviewed(self, track) -> None:
        """Advance only when feedback for the active mode has been reviewed."""

        if self.current == track and self.round_id:
            self._step()

    def _step(self, *, skipped=False) -> None:
        """Close one mode without changing any underlying round or its answers."""

        if self.current is None:
            return
        self._cursor.skipped += int(skipped)
        self._cursor.completed += int(not skipped)
        self._publish()

    def _publish(self) -> None:
        """Save a transition before requesting the next page, including when the final mode ends."""

        self._cursor.completed += self._cursor.reviewed_offset(self._db)
        self._cursor.save(self._db)
        self._following = self._cursor.track is not None
        self.refresh_position()
        self.position_changed.emit()
        if self.current is not None:
            self.requested.emit(self.current)

    def refresh_position(self) -> practice_tracks.Track | None:
        """Use the same resume destination in the header and sidebar, including after a recovered handoff."""

        track = self._cursor.track if self._cursor else None
        self._start.setText(i18n.tr('Resume full practice') if track else i18n.tr('Full practice'))
        self._start.setVisible(not self._following)
        self._restart.setVisible(track is not None)
        self._skip.setVisible(self._following)
        self._pause.setVisible(self._following)
        resume = track
        if track:
            offset = 0 if self._following else self._cursor.reviewed_offset(self._db)
            resume = self._cursor.track_at_offset(offset)
            number = min(self._cursor.completed + self._cursor.skipped + 1 + offset, len(self._cursor.order))
            mode = (resume or track).label_for(self._db.pair).replace('\n', ' · ')
            self._status.setText(i18n.tr('Full practice {number}/{total} · {mode}', number=number, total=len(self._cursor.order), mode=mode))
        elif self._cursor:
            self._status.setText(i18n.tr('Full practice finished · {completed} completed · {skipped} skipped',
                                         completed=self._cursor.completed, skipped=self._cursor.skipped))
        else:
            self._status.clear()
        return resume
