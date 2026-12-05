"""Save guided progress through the existing independent rounds.

Example: the reminder can resume Dutch dictation after the earlier modes were completed.
"""

import pydantic as pd
from PySide6 import QtCore
from PySide6 import QtWidgets

from yt_whisper_subs import i18n
from yt_whisper_subs import practice_tracks


_TRACKS = tuple(practice_tracks.Track)
_KEY = 'practice_sequence'


class Cursor(pd.BaseModel):
    """Track position and the rounds opened since the start of this run."""

    completed: int = pd.Field(default=0, ge=0)
    skipped: int = pd.Field(default=0, ge=0)
    rounds: dict[practice_tracks.Track, str] = pd.Field(default_factory=dict)
    order: tuple[practice_tracks.Track, ...] = _TRACKS

    @property
    def track(self) -> practice_tracks.Track | None:
        """Follow the same order as the practice buttons, from vocabulary to comprehension."""

        return self.track_at_offset(0)

    def track_at_offset(self, offset: int) -> practice_tracks.Track | None:
        """Look ahead from the cursor, e.g. show where a recovered completion will resume."""

        idx = self.completed + self.skipped + offset
        return self.order[idx] if idx < len(self.order) else None

    def pending(self, track: practice_tracks.Track) -> bool:
        """Include modes reachable from here, e.g. the reverse quiz opened directly in the sidebar."""

        return track in self.order[self.completed + self.skipped:]

    def round_reviewed(self, db, track: practice_tracks.Track) -> bool:
        """Recover a reviewed round, e.g. finish a later mode in the sidebar before reaching it in order."""

        round_id = self.rounds.get(track)
        if not round_id or db.practice_round_stopped(track, round_id):
            return False
        if track.kind == 'sentence' or track == practice_tracks.Track.VERBS:
            rows = db.written_history(track.kind, round_id)
            return bool(rows) and all(r['outcome'] == 'invalid' or (r['outcome'] and r['viewed_at'] is not None) for r in rows)
        summary = getattr(db, f'{track.kind}_summary')(round_id)
        return (summary['planned'] > 0 and summary['planned'] == summary['correct'] + summary['wrong'] + summary['invalid']
                and not summary.get('unseen'))

    def reviewed_offset(self, db) -> int:
        """Count consecutive reviewed modes, e.g. recover a handoff after closing the window."""

        offset = 0
        while (track := self.track_at_offset(offset)) is not None and self.round_reviewed(db, track):
            offset += 1
        return offset


class SequenceBar(QtWidgets.QWidget):
    """Show the current mode and keep sequence navigation separate from answering exercises."""

    requested = QtCore.Signal(object)
    position_changed = QtCore.Signal()

    def __init__(self, db) -> None:
        """Restore a saved cursor without opening a round until Full practice is selected."""

        super().__init__()
        self._db = db
        try:
            self._cursor = Cursor.model_validate_json(db.setting(_KEY, 'null'))
        except ValueError:
            self._cursor = None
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

        return self._cursor is not None and self._cursor.pending(track)

    def round_for(self, track: practice_tracks.Track) -> str | None:
        """Resume a round opened in this run unless it was subsequently stopped."""

        round_id = self._cursor.rounds.get(track) if self._cursor else None
        if round_id and not self._db.practice_round_stopped(track, round_id):
            return round_id
        return None

    def start(self) -> None:
        """Resume a saved mode, including a round completed immediately before closing."""

        if not self._cursor or not self._cursor.track:
            self.restart()
            return
        self._publish()

    def restart(self) -> None:
        """Start at the first mode with no round attached, e.g. replace a half-finished run."""

        self._cursor = Cursor(order=practice_tracks.for_pair(self._db.pair))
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
            self._save()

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

    def _save(self) -> None:
        """Keep the sequence cursor durable in the same catalog as its rounds."""

        self._db.set_setting(_KEY, self._cursor.model_dump_json())

    def _publish(self) -> None:
        """Save a transition before requesting the next page, including when the final mode ends."""

        self._cursor.completed += self._cursor.reviewed_offset(self._db)
        self._save()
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
