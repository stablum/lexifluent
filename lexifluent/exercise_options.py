"""Keep each exercise's settings in one place for its rounds, the Exercise settings tab and background preparation.

Example: after a change to ten questions, the open round of five gets five more. Another topic starts a new round.
"""

from collections import abc

import pydantic as pd

from lexifluent import practice_tracks


class _Start(pd.BaseModel):
    """Record the settings that a round began with, e.g. an early-practice round still follows the saved ones."""

    round: str = ""
    options: dict = pd.Field(default_factory=dict)


class Store:
    """Load, save and compare one exercise's settings, e.g. `Store(db, Track.GRAMMAR).load().count`."""

    def __init__(self, db, track: practice_tracks.Track) -> None:
        """Bind the learner's catalog, because every language pair keeps its own exercise settings."""

        self._db, self._track = db, track
        self._round_key = track.value + "_round"

    def load(self, default=None):
        """Read the saved options, or the defaults when they are missing or invalid, e.g. after a manual edit."""

        default = default or self._track.defaults
        # Word and sentence directions shared one entry per kind in early versions, before Word dictation existed.
        shared = self._track.kind in {"practice", "sentence"} and self._track != practice_tracks.Track.WORD_DICTATION
        legacy = self._db.setting(self._track.kind + "_options", "") if shared else ""
        saved = self._db.setting(self._track.settings_key, legacy)
        try:
            return self._track.bound(type(default).model_validate_json(saved) if saved else default)
        except ValueError:
            return self._track.bound(default)

    def save(self, opts) -> None:
        """Keep the options for this and later rounds, e.g. when New round is chosen."""

        self._db.set_setting(self._track.settings_key, opts.model_dump_json())

    def started(self, round_id: str, opts) -> str:
        """Record a new round's settings and pass its id on, so that a later change can be recognized."""

        start = _Start(round=round_id, options=opts.model_dump(mode="json"))
        self._db.set_setting(self._round_key, start.model_dump_json())
        return round_id

    def changed(self, opts) -> bool:
        """Compare settings with those of the last round, e.g. after choosing another topic."""

        return self._start.options != opts.model_dump(mode="json")

    def resizable(self, opts) -> str | None:
        """Name the unfinished round that differs from these settings in its length at most, if there is one."""

        start, options = self._start, opts.model_dump(mode="json")
        same = "count" in options and {**start.options, "count": options["count"]} == options
        return start.round if same and self._open(start.round) else None

    def fit(self, opts) -> str | None:
        """Continue the open round if it has enough questions for these settings, e.g. three instead of five while offline."""

        round_id = self.resizable(opts)
        if round_id and self._db.resize.shorten(self._track.kind, round_id, opts.count):
            return self.started(round_id, opts)
        return None

    def begin(self, opts, start: abc.Callable[[], str | None], *, replace: bool) -> str | None:
        """Continue the open round if only its length changed, otherwise open the one that `start` prepares.

        With `replace`, always open a new round, e.g. for the New round button.
        """

        if not replace and (round_id := self.fit(opts)):
            return round_id
        current = None if replace else self.resizable(opts)
        round_id = start()
        if current and round_id not in {None, current}:
            self._db.resize.extend(self._track.kind, current, round_id, opts.count)
            round_id = current
        return self.started(round_id, opts) if round_id else None

    def change(self, opts) -> None:
        """Save options edited outside the exercise and let them reach a round that is already open."""

        current = self.load()
        # A round from an earlier version has no record yet.
        if not self._open(self._start.round) and (active := self.active(current)):
            self.started(active, current)
        self.save(opts)
        # A failure or an empty selection may no longer apply, e.g. after choosing fewer questions.
        self._db.prep.reconsider(self._track.value)

    @property
    def outdated(self) -> str | None:
        """Name the unfinished round that no longer follows the saved settings, if there is one."""

        round_id = self._start.round
        return round_id if self.changed(self.load()) and self._open(round_id) else None

    def active(self, opts=None) -> str | None:
        """Find the unfinished round in this exercise's own scope, e.g. the chosen grammar topic."""

        find = self._db.practice_op(self._track.kind, "active")
        if self._track == practice_tracks.Track.GRAMMAR:
            return find((opts or self.load()).topic)
        scope = self._track.session_filter
        return find(scope[1]) if scope else find()

    @property
    def _start(self) -> _Start:
        """Read the last recorded round, e.g. nothing before the first visit."""

        try:
            return _Start.model_validate_json(self._db.setting(self._round_key, "{}"))
        except ValueError:
            return _Start()

    def _open(self, round_id: str) -> bool:
        """Leave fully answered rounds alone, e.g. while their corrections are still being read."""

        return bool(round_id) and self._db.prep.round_open(self._track.kind, round_id)
