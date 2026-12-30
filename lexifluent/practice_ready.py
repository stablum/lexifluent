"""Coordinate durable ready rounds and single-owner generation across practice modes.

Example: opening Sentences during background preparation waits for that job instead of paying for a second batch.
"""

from __future__ import annotations

import functools
import contextlib
import json
import os
import threading
import time
import uuid
from typing import NamedTuple

import psutil

from lexifluent import ai_http, ai_profiles
from lexifluent import catalog
from lexifluent import i18n
from lexifluent import openai_client
from lexifluent import practice
from lexifluent import practice_round
from lexifluent import practice_tracks
from lexifluent import task_cancel
from lexifluent import word_dictation


SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_preparation (
    track TEXT PRIMARY KEY,
    owner TEXT,
    lease_until REAL NOT NULL DEFAULT 0,
    next_at REAL NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    failures INTEGER NOT NULL DEFAULT 0
);
"""

_RETRY_SOON = 3
_RECOVERABLE_REASONS = {"incomplete", "transient"}


def upgrade_preparation_reasons(conn) -> None:
    """Keep existing leases and backoff records when adding the failure reason."""

    columns = {row["name"] for row in conn.execute("PRAGMA table_info(practice_preparation)")}
    if "reason" not in columns:
        conn.execute("ALTER TABLE practice_preparation ADD COLUMN reason TEXT NOT NULL DEFAULT ''")


def first_retry(reason: str, failures: int) -> bool:
    """Recognize a recoverable first failure, e.g. a second shortfall should use normal backoff."""

    return failures == 1 and reason in _RECOVERABLE_REASONS


class RoundNotReady(RuntimeError):
    """Keep cache-only entry from generating, e.g. if another process consumes its standby."""

    def __init__(self) -> None:
        """Report a recoverable cache miss, e.g. after changing the round settings."""
        super().__init__('This round is still being prepared.')


def approved(row, policy: dict) -> bool:
    """Match checked exercises to the current models and exact review policy, e.g. after reordering."""
    return all(ai_profiles.includes_models(row[key], value) if key == "model" else row[key] == value
               for key, value in policy.items())


class PrepDb(catalog.Repo):
    """Own preparation leases separately from answer history; e.g. waiting and caching add no learning activity."""

    @staticmethod
    def upgrade(conn) -> None:
        """Upgrade ephemeral preparation locks and direction indexes without changing answers; e.g. opposite directions can both stay active."""

        columns = {row["name"] for row in conn.execute("PRAGMA table_info(practice_preparation)")}
        if "track" not in columns:
            conn.execute("DROP TABLE practice_preparation")
            conn.execute(SCHEMA)
        for kind in ("practice", "sentence"):
            name = f"idx_{kind}_active"
            row = conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name=?", (name,)).fetchone()
            if row and f"{kind}_sessions(direction)" not in row[0].replace(" ", ""):
                conn.execute(f"DROP INDEX {name}")
            conn.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON {kind}_sessions(direction) WHERE status='active'")
        if conn.execute("SELECT 1 FROM settings WHERE key='practice_last_track'").fetchone() is None:
            row = conn.execute("SELECT value FROM settings WHERE key='practice_last_mode'").fetchone()
            kind = {"sentences": "sentence", "verbs": "verb"}.get(row[0] if row else "", "practice")
            saved = conn.execute("SELECT value FROM settings WHERE key=?", (kind + "_options",)).fetchone()
            try:
                direction = json.loads(saved[0]).get("direction") if saved else None
                track = practice_tracks.Track(kind if kind == "verb" else f"{kind}:{direction or ('to_learning' if kind == 'sentence' else 'to_reference')}")
            except (ValueError, TypeError):
                track = practice_tracks.Track.WORD_TO_REFERENCE
            conn.execute("INSERT INTO settings VALUES('practice_last_track',?)", (track.value,))
        row = conn.execute("SELECT value FROM settings WHERE key='sentence_cursor'").fetchone()
        try:
            cursor = json.loads(row[0]) if row else {}
            session = conn.execute("SELECT direction FROM sentence_sessions WHERE id=?", (cursor.get("session"),)).fetchone()
            if session:
                key = f"sentence:{session[0]}_cursor"
                conn.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (key, row[0]))
        except (ValueError, TypeError, AttributeError):
            pass

    def claim(self, track: str, owner: str) -> bool:
        """Elect one generator atomically; e.g. the foreground and startup worker cannot prepare duplicate rounds."""

        now = time.time()
        with self._connect() as conn:
            row = conn.execute("SELECT owner FROM practice_preparation WHERE track=? AND lease_until>?", (track, now)).fetchone()
            if row and row[0] and not owner_alive(row[0]):
                conn.execute("UPDATE practice_preparation SET lease_until=0 WHERE track=? AND owner=?", (track, row[0]))
            cursor = conn.execute("INSERT INTO practice_preparation(track,owner,lease_until) VALUES(?,?,?) "
                                  "ON CONFLICT(track) DO UPDATE SET owner=excluded.owner,lease_until=excluded.lease_until "
                                  "WHERE practice_preparation.lease_until<=?", (track, owner, now + 900, now))
            return cursor.rowcount == 1

    def touch(self, track: str, owner: str) -> bool:
        """Renew on actual work milestones; e.g. a long checked round retains ownership between bounded API calls."""

        with self._connect() as conn:
            cursor = conn.execute("UPDATE practice_preparation SET lease_until=? WHERE track=? AND owner=?", (time.time() + 900, track, owner))
            return cursor.rowcount == 1

    def done(self, track: str, owner: str, error: str, *, delay: int = 0, reason: str = "") -> None:
        """Release ownership with persistent failure backoff; e.g. a provider outage cannot trigger paid retries every minute."""

        with self._connect() as conn:
            row = conn.execute("SELECT failures FROM practice_preparation WHERE track=? AND owner=?", (track, owner)).fetchone()
            if row is None:
                return
            failures = row[0] + 1 if error and not delay else 0
            if first_retry(reason, failures):
                backoff = _RETRY_SOON
            else:
                backoff = min(1800, 120 * 2 ** min(failures - 1, 4)) if failures else delay
            conn.execute("UPDATE practice_preparation SET owner=NULL,lease_until=0,next_at=?,error=?,reason=?,failures=? "
                         "WHERE track=? AND owner=?", (time.time() + backoff, error[:2000], reason, failures, track, owner))

    def status(self, track: str) -> dict:
        """Read readiness without doing work; e.g. startup respects a failed request's cooldown after a restart."""

        with self._connect() as conn:
            row = conn.execute("SELECT * FROM practice_preparation WHERE track=?", (track,)).fetchone()
            return dict(row) if row else {"next_at": 0, "lease_until": 0, "error": ""}

    def reconsider(self, track: str) -> None:
        """Wake a delayed round after its vocabulary changes, without interrupting an active owner."""

        with self._connect() as conn:
            conn.execute("UPDATE practice_preparation SET next_at=0 WHERE track=? AND owner IS NULL", (track,))

    def reconsider_failures(self) -> None:
        """Clear backoff from an earlier provider, e.g. after the learner saves their first profile."""
        with self._connect() as conn:
            conn.execute("UPDATE practice_preparation SET next_at=0,failures=0 WHERE owner IS NULL AND failures>0")

    def ready_round(self, kind: str, opts, policy: dict) -> str | None:
        """Reuse a matching unexposed round; e.g. prefetch never marks a question shown or shuffles its saved choices."""

        if kind not in practice_tracks.QUESTION_KINDS:
            raise ValueError("Unknown practice mode")
        with self._connect() as conn:
            scope = practice_tracks.Track.for_options(kind, opts).session_filter
            where = f" AND {scope[0]}=?" if scope else ""
            params = (scope[1],) if scope else ()
            row = conn.execute(f"SELECT * FROM {kind}_sessions WHERE status='active'{where} ORDER BY created_at DESC LIMIT 1", params).fetchone()
            if row is None:
                return None
            if self._session_options(kind, row) != opts.model_dump(mode="json"):
                return None
            rows = conn.execute(f"SELECT p.shown_at,q.model,q.reasoning,q.prompt_version,q.flagged_at FROM {kind}_presentations p "
                                f"JOIN {kind}_questions q ON q.id=p.question_id WHERE p.session_id=?", (row["id"],)).fetchall()
            healthy = len(rows) == opts.count and all(item["shown_at"] is None and item["flagged_at"] is None
                                   and approved(item, policy) for item in rows)
            return row["id"] if healthy else None

    def session_questions(self, kind: str, session: str) -> list[dict]:
        """Read prompts without marking them shown, e.g. to verify an unopened sound quiz."""
        if kind not in practice_tracks.QUESTION_KINDS:
            raise ValueError("Unknown practice mode")
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(
                f"SELECT q.* FROM {kind}_questions q JOIN {kind}_presentations p ON p.question_id=q.id "
                "WHERE p.session_id=? ORDER BY p.ordinal", (session,))]

    def round_available(self, track: practice_tracks.Track, round_id: str) -> bool:
        """Check that a guided round belongs to its track, e.g. resume the Italian → English quiz."""

        scope = track.session_filter
        where = f" AND {scope[0]}=?" if scope else ""
        params = (round_id, scope[1]) if scope else (round_id,)
        with self._connect() as conn:
            row = conn.execute(f"SELECT 1 FROM {track.kind}_sessions WHERE id=? AND status<>'stopped'{where}", params).fetchone()
        return row is not None

    def round_open(self, kind: str, round_id: str) -> bool:
        """Check for questions still to answer, e.g. a round that only waits for corrections has none."""

        query = (f"SELECT 1 FROM {kind}_sessions s JOIN {kind}_presentations p ON p.session_id=s.id "
                 "WHERE s.id=? AND s.status='active' AND p.answered_at IS NULL AND p.outcome IS NULL LIMIT 1")
        with self._connect() as conn:
            return conn.execute(query, (round_id,)).fetchone() is not None

    def session_matches(self, kind: str, session_id: str, opts) -> bool:
        """Check whether an active round covers the request, e.g. a saved ten-question round does not cover six."""

        if kind not in practice_tracks.QUESTION_KINDS:
            raise ValueError("Unknown practice mode")
        with self._connect() as conn:
            row = conn.execute(f"SELECT * FROM {kind}_sessions WHERE id=? AND status='active'", (session_id,)).fetchone()
        return row is not None and self._session_options(kind, row) == opts.model_dump(mode="json")

    @staticmethod
    def _session_options(kind: str, row) -> dict:
        """Read the frozen options regardless of the relational shape of the session table."""

        if kind == "practice":
            options = {"direction": row["direction"], "count": row["requested_count"], "include_early": bool(row["include_early"])}
            if row["typed"]:
                options["typed"] = True
            return options
        return json.loads(row["options_json"])

    @staticmethod
    def check_rounds(conn) -> None:
        """Return incomplete unused rounds to their cached stock; e.g. startup never offers a 34-question ready round requested as 35."""

        for kind in practice_tracks.QUESTION_KINDS:
            count = "s.requested_count" if kind == "practice" else "json_extract(s.options_json,'$.count')"
            conn.execute(f"UPDATE {kind}_sessions AS s SET status='stopped',finished_at=? WHERE s.status='active' "
                         f"AND (SELECT COUNT(*) FROM {kind}_presentations p WHERE p.session_id=s.id)<>{count} "
                         f"AND NOT EXISTS(SELECT 1 FROM {kind}_presentations p WHERE p.session_id=s.id AND p.shown_at IS NOT NULL)",
                         (time.time(),))

    def unused(self, kind: str, policy: dict, *, reserved: set[int]) -> set[int]:
        """Locate approved questions never presented; e.g. stopping a round returns its unseen questions to useful stock."""

        key = {"practice": "lookup_id", "verb": "target_id"}[kind]
        where = " AND ".join("includes_models(q.model,:model)" if name == "model" else f"q.{name}=:{name}"
                             for name in policy)
        with self._connect() as conn:
            rows = conn.execute(f"SELECT q.{key} FROM {kind}_questions q LEFT JOIN {kind}_presentations p ON p.question_id=q.id "
                                f"WHERE q.flagged_at IS NULL AND {where} AND q.id NOT IN (SELECT value FROM json_each(:reserved)) "
                                "GROUP BY q.id HAVING COUNT(p.shown_at)=0", {**policy, "reserved": json.dumps(sorted(reserved))})
            return {row[0] for row in rows}


def owner_alive(owner: str) -> bool:
    """Check PID and process birth time together; e.g. a crash or recycled PID cannot block preparation until lease expiry."""

    try:
        pid, born, _ = owner.split(":", 2)
        return abs(psutil.Process(int(pid)).create_time() - float(born)) < 0.01
    except psutil.NoSuchProcess:
        return False
    except (ValueError, psutil.AccessDenied):
        return True


def question_policy(engine, direction=None) -> dict:
    """Identify checked question stock, e.g. speech uses the same round as the foreground."""

    if direction == practice.Direction.WORD_DICTATION:
        return word_dictation.POLICY
    provider = engine._provider
    version = engine.start.prompt_version
    if direction == practice.Direction.SOUND:
        from lexifluent import practice_generate

        version = practice_generate.SOUND_VERSION
    return dict(model=provider.model, reasoning=provider.reasoning, prompt_version=version)


class _Live(NamedTuple):
    """Keep an attempt's original clock even after progress renews its SQLite lease."""
    path: object
    track: str
    started: float
    message: str = ""


_live: dict[str, _Live] = {}
_live_lock = threading.Lock()


def current(db, track: str) -> _Live | None:
    """Let a panel join its own catalog's worker without reading SQLite on the UI thread."""
    with _live_lock:
        return next((job for job in reversed(_live.values()) if job.path == db.path and job.track == track), None)


def waiting(status: dict) -> str:
    """Follow the lease owner even when a manual restart joins a Full Practice job."""
    with _live_lock:
        job = _live.get(status.get("owner"))
    return (job and job.message) or i18n.tr("Waiting for background preparation to finish…")


@contextlib.contextmanager
def preparing(db, track: str, report):
    """Share generation ownership, cancellation and cooldown across round shapes; e.g. a passage audit cannot race a second foreground request."""

    owner = f"{os.getpid()}:{psutil.Process().create_time()}:{uuid.uuid4().hex}"
    while not db.prep.claim(track, owner):
        report(waiting(db.prep.status(track)))
        time.sleep(.25)
    error, reason, delay = '', '', 0
    job = _Live(db.path, track, time.monotonic())
    with _live_lock:
        _live[owner] = job

    def progress(message):
        """Renew only the current lease at worker milestones; e.g. a cancelled task cannot publish readiness for another owner."""

        with _live_lock:
            _live[owner] = job._replace(message=message)
        report(message)
        if not db.prep.touch(track, owner):
            raise RuntimeError('A newer preparation owns this mode.')

    try:
        with ai_http.preparing.set(True):
            yield progress
    except Exception as exc:
        error = '' if isinstance(exc, (task_cancel.CancelledError, RoundNotReady)) else str(exc)
        if isinstance(exc, practice_round.IncompleteRound):
            reason = "incomplete"
        elif isinstance(exc, practice_round.NothingToPractice):
            reason = exc.reason
            delay = 60 if reason in {'not_due', 'no_words', 'not_enough'} else 0
        elif isinstance(exc, openai_client.StructuredOutputError) or (isinstance(exc, ai_http.RequestError) and exc.outage):
            reason = "transient"
        elif isinstance(exc, ai_http.RequestError) and exc.status:
            reason = str(exc.status)  # Lets a page name the cause later, e.g. a rate limit or a refused key.
        raise
    finally:
        with _live_lock:
            _live.pop(owner, None)
        db.prep.done(track, owner, error, delay=delay, reason=reason)


def serialized(kind: str, version: int, *, materialize: str | None = None):
    """Wrap paid preparation with shared ownership; e.g. each mode keeps its own linguistic strategy and SQL transactions."""

    def decorate(fn):
        """Preserve the service signature for normal callers; e.g. injected providers still exercise real coordination."""

        @functools.wraps(fn)
        def prepare(engine, opts, report, *, background: bool = False, cached_only: bool = False, **kwargs):
            """Wait cooperatively and reuse ready work; e.g. cancellation cannot unlock another worker's generation lease."""

            db = engine._db
            track = practice_tracks.Track.for_options(kind, opts)
            policy = question_policy(engine, track.direction)
            with preparing(db, track.value, report) as notify:
                progress = practice_round.Progress(notify, opts.count)
                # Recheck under ownership: the learner may have opened a round while this job waited.
                if session := db.prep.ready_round(kind, opts, policy):
                    progress.checked(opts.count)
                    if materialize:
                        rows = db.prep.session_questions(kind, session)
                        getattr(engine, materialize)(opts, rows, progress)
                    progress(i18n.tr("Loading your prepared round…"))
                    return session
                if questions := db.stock.questions(track, opts, policy):
                    progress.checked(len(questions))
                    if materialize:
                        getattr(engine, materialize)(opts, questions, progress)
                    if background:
                        return track.value
                    progress(i18n.tr("Loading your prepared round…"))
                    options = opts.model_dump(mode="json") if kind == "practice" else opts
                    return db.practice_op(kind, "create")(options, questions, practice.ReviewPolicy().document())

                if cached_only:
                    raise RoundNotReady()
                progress(i18n.tr("Preparing…"))
                return fn(engine, opts, progress, background=background, **kwargs)

        prepare.prompt_version = version
        return prepare

    return decorate
