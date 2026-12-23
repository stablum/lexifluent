"""Persist the guided run shared by Practice navigation and background preparation."""

import pydantic as pd

from lexifluent import practice_tracks


_KEY = 'practice_sequence'


class Cursor(pd.BaseModel):
    """Track position and the rounds opened since the start of this run."""

    completed: int = pd.Field(default=0, ge=0)
    skipped: int = pd.Field(default=0, ge=0)
    rounds: dict[practice_tracks.Track, str] = pd.Field(default_factory=dict)
    order: tuple[practice_tracks.Track, ...] = tuple(practice_tracks.Track)

    @classmethod
    def read(cls, db) -> 'Cursor | None':
        """Recover the run after closing the library, including one still preparing."""

        saved = db.setting(_KEY, '')
        if not saved or saved == 'null':
            return None
        try:
            return cls.model_validate_json(saved)
        except ValueError:
            return None

    def save(self, db) -> None:
        """Persist the cursor before requesting work, e.g. a restart changes every pending mode."""

        db.set_setting(_KEY, self.model_dump_json())

    @property
    def remaining(self) -> tuple[practice_tracks.Track, ...]:
        """List the current and upcoming modes in the order they will be needed."""

        return self.order[self.completed + self.skipped:]

    @property
    def track(self) -> practice_tracks.Track | None:
        """Follow the same order as the practice buttons, from vocabulary to comprehension."""

        return self.track_at_offset(0)

    def track_at_offset(self, offset: int) -> practice_tracks.Track | None:
        """Look ahead, e.g. show where a recovered completion will resume."""

        idx = self.completed + self.skipped + offset
        return self.order[idx] if idx < len(self.order) else None

    def round_for(self, db, track: practice_tracks.Track) -> str | None:
        """Resume a round saved for this exact mode, e.g. skip a stale link to the opposite quiz."""

        round_id = self.rounds.get(track)
        if round_id and db.practice_round_available(track, round_id):
            return round_id
        return None

    def round_reviewed(self, db, track: practice_tracks.Track) -> bool:
        """Recover a reviewed round, e.g. a later mode completed from the sidebar."""

        round_id = self.round_for(db, track)
        if not round_id:
            return False
        if track.kind == 'sentence' or track == practice_tracks.Track.VERBS:
            rows = db.written.history(track.kind, round_id)
            return bool(rows) and all(r['outcome'] == 'invalid' or (r['outcome'] and r['viewed_at'] is not None) for r in rows)
        summary = db.practice_op(track.kind, 'summary')(round_id)
        return (summary['planned'] > 0 and summary['planned'] == summary['correct'] + summary['wrong'] + summary['invalid']
                and not summary.get('unseen'))

    def reviewed_offset(self, db) -> int:
        """Count consecutive reviewed modes, e.g. recover a handoff after closing the window."""

        offset = 0
        while (track := self.track_at_offset(offset)) is not None and self.round_reviewed(db, track):
            offset += 1
        return offset
