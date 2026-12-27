"""Rank text and transcription profiles from recent local outcomes, e.g. a fast but flaky model."""

import collections
import contextlib
import contextvars
import hashlib
import itertools
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import NamedTuple

import numpy as np

from lexifluent import ai_http, ai_models, ai_profiles
from lexifluent import legacy_roles


_DAY = 86400
_RETENTION = 7 * _DAY
_HALF_LIFE = 600
_WINDOW = 12
_RECHECK_AFTER = 9
_RECOVERY_WINDOW = 120  # Seconds to remember consecutive failures across tasks.
FREE_SLICE = 25  # Seconds per free profile when another responsive peer is available.
_FAILURE = 60  # Seconds charged for lost work, e.g. a malformed reply.
_LIMITED = 20  # A 429 already has a cooldown, so charge less but still more than a normal reply.
_ZAI_PARALLEL = 2  # Z.ai publishes no limit. Two requests per model passed in a trial, four were refused.
_LOG = logging.getLogger(__name__)


def allowance(profile: ai_profiles.Profile) -> bool:
    """Pool free-tier routes including Groq, whose actual billing depends on the account."""
    model = ai_models.Model(profile.spec.text_model)
    if profile.provider == ai_profiles.Provider.GROQ or model.quota(profile.provider):
        return True
    pooled = {ai_profiles.Provider.CLOUDFLARE, ai_profiles.Provider.OPENROUTER, ai_profiles.Provider.ZAI}
    return profile.provider in pooled and model.free


def _key(profile: ai_profiles.Profile) -> str:
    """Isolate model and key edits without storing account details, e.g. a new credential reference."""
    identity = profile._replace(name="", model=profile.spec.text_model)
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


class Sample(NamedTuple):
    """Record only timing and outcome, e.g. a timeout after 25 seconds."""

    key: str
    task: str
    stamp: float
    elapsed: float
    status: int
    until: float
    explored: bool
    size: int = 0  # Input characters or audio milliseconds. 0 when unknown, e.g. history from before 0.8.64.


class History:
    """Share a short journal with CLI workers, e.g. between consecutive video jobs."""

    def __init__(self, root: Path | None = None):
        """Use memory alone outside a library, e.g. in isolated routing tests."""
        self._path = root / "library" / "ai-routing.sqlite3" if root else None
        self._local = collections.deque(maxlen=4096)

    @contextlib.contextmanager
    def _connect(self):
        """Keep lock waits short so a busy journal cannot stall a correction."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(self._path, timeout=0.1)) as conn, conn:
            if not self._has(conn, "samples"):
                self._create(conn)
            yield conn

    @staticmethod
    def _has(conn, table):
        """Detect which journal generation exists, e.g. attempts from before 0.8.64."""
        return conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (table,)).fetchone() is not None

    def _create(self, conn):
        """Copy old evidence and leave its table intact, e.g. for an older app still running during an update."""
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""CREATE TABLE samples (
            profile TEXT, task TEXT, stamp REAL, elapsed REAL, status INTEGER, until REAL, explored INTEGER, size INTEGER
        )""")
        legacy_roles.upgrade_tasks(conn, "attempts")
        if self._has(conn, "attempts"):
            conn.execute("INSERT INTO samples SELECT *, 0 FROM attempts ORDER BY rowid")
        conn.commit()

    def add(self, sample: Sample) -> None:
        """Append atomically and prune stale evidence, retaining longer quota blocks."""
        if self._path:
            try:
                with self._connect() as conn:
                    conn.execute("INSERT INTO samples VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sample)
                    conn.execute("""
                        DELETE FROM samples WHERE until <= ? AND (stamp < ? OR rowid IN (
                            SELECT rowid FROM samples WHERE profile = ? AND task = ?
                            ORDER BY stamp DESC, rowid DESC LIMIT -1 OFFSET ?
                        ))
                    """, (sample.stamp, sample.stamp - _RETENTION, sample.key, sample.task, _WINDOW))
                return
            except (OSError, sqlite3.Error) as exc:
                _LOG.warning("Keeping AI routing sample in memory: %s", exc)
        self._local.append(sample)

    def recent(self, task, now):
        """Include recent availability across tasks, e.g. a timeout followed by a successful review."""
        since = now - _RETENTION
        recent = now - _RECOVERY_WINDOW
        rows = [s for s in self._local if s.until > now or s.stamp >= recent or (s.task == task and s.stamp >= since)]
        if self._path and self._path.is_file():
            try:
                with self._connect() as conn:
                    query = "SELECT * FROM samples WHERE until > ? OR stamp >= ? OR (task = ? AND stamp >= ?) ORDER BY rowid"
                    rows.extend(Sample(*row) for row in conn.execute(query, (now, recent, task, since)))
            except (OSError, sqlite3.Error) as exc:
                _LOG.warning("Could not read AI routing history: %s", exc)
        # A success received last breaks the streak even on a coarse clock.
        return sorted(reversed(rows), key=lambda row: row.stamp, reverse=True)


def _standby(rows, now):
    """Keep struggling routes as backups, e.g. two consecutive five-second rate limits across exercises."""
    recent = collections.defaultdict(list)
    for sample in rows:
        if sample.stamp < now - _RECOVERY_WINDOW:
            break
        attempts = recent[sample.key]
        if len(attempts) == 2:
            continue
        # Fast schema errors and normal latency stay local to the individual task.
        stalled = sample.status == 0 and sample.elapsed >= FREE_SLICE
        attempts.append(stalled or sample.status == 429)
    return {key for key, attempts in recent.items() if len(attempts) == 2 and all(attempts)}


def _loss(sample, typical):
    """Charge comparable seconds per outcome, e.g. a slow reply to a double-size batch is not a slow model."""
    if sample.status != 200:
        return _LIMITED if sample.status == 429 else _FAILURE
    # Assume half of a typical request's time is fixed overhead and half grows with its input.
    scale = 2 / (1 + sample.size / typical) if sample.size and typical else 1
    return min(sample.elapsed * scale, 45)


def _cost(samples, now, typical=0):
    """Estimate seconds lost per attempt, e.g. reject fast errors as a speed advantage."""
    # One optimistic 5 s prior lets an unknown model compete with a slow incumbent.
    if not samples:
        return 5.0
    # w_i = 0.7^i times a mixture of two exponential decays, newest observation first.
    ages = np.array([now - s.stamp for s in samples]).clip(min=0)
    # Keep a weak baseline overnight while reacting quickly to today's traffic.
    decay = 0.9 * np.exp2(-ages / _HALF_LIFE) + 0.1 * np.exp2(-ages / _DAY)
    weights = 0.7 ** np.arange(len(samples)) * decay
    losses = [_loss(s, typical) for s in samples]
    # A successful recheck is evidence the outage ended. Retain a smaller penalty for flakiness.
    for idx, sample in enumerate(samples):
        if sample.explored and sample.status == 200:
            weights[idx + 1:] *= 0.1
            break
    return float((5 + weights @ losses) / (1 + weights.sum()))


class Choice(NamedTuple):
    """Keep fallback permissions with the reservation, e.g. after a free host fails."""

    profile: ai_profiles.Profile
    peers: tuple[ai_profiles.Profile, ...]
    explored: bool = False
    slice_seconds: int = FREE_SLICE
    size: int = 0


class Router:
    """Reserve one profile at a time so parallel practice jobs see each other's load."""

    def __init__(self, root: Path | None = None):
        """Share only completed observations across processes, e.g. after a desktop restart."""
        self._history = History(root)
        self._busy = collections.Counter()
        self._exploring = set()
        self._lock = threading.Lock()

    def pin(self, profile, size=0):
        """Reserve the only selected profile even during a cooldown, e.g. so a backup added later can outrank it."""
        with self._lock:
            self._busy[profile] += 1
            return Choice(profile, (), size=size)

    def choose(self, chain, task, *, explore, size=0):
        """Rank the first available billing group and occasionally revisit a neglected route."""
        with self._lock:
            now = time.time()
            rows = self._history.recent(task, now)
            blocked = {s.key for s in rows if s.until > now and s.status != 403}
            denied = {s.key for s in rows if s.until > now and s.status == 403}
            for _, group in itertools.groupby(chain, allowance):
                group = tuple(group)
                eligible = [p for p in group if _key(p) not in blocked]
                available = [p for p in eligible if _key(p) not in denied]
                if available:
                    break
                if eligible:
                    # A forbidden free route must never unlock a billed fallback on the next job.
                    if len(eligible) < len(group):
                        return None  # A limited peer recovers sooner, e.g. busy Z.ai beside a denied Cloudflare.
                    raise ai_http.RequestError("AI providers temporarily unavailable after HTTP 403.", status=403)
            else:
                return None
            available = [p for p in available if not self._full(p)]
            if not available:
                return None
            # Only reorder within a group. A slow free route must still precede any paid fallback.
            standby = _standby(rows, now) if allowance(available[0]) else set()
            preferred = [p for p in available if _key(p) not in standby]
            history = [s for s in rows if s.task == task]
            profile, explored = self._rank(preferred or available, history, now, explore and task not in self._exploring)
            if explored:
                self._exploring.add(task)
            self._busy[profile] += 1
            peers = tuple(p for p in available if p != profile)
            # Don't cut off a working model at 25 s just to try a repeatedly stalled backup.
            seconds = 2 * FREE_SLICE if len(preferred) == 1 and peers else FREE_SLICE
            return Choice(profile, peers, explored, seconds, size)

    def _full(self, profile) -> bool:
        """Hold preparation back before the host refuses it, e.g. a third exercise on one Z.ai model."""
        crowded = profile.provider == ai_profiles.Provider.ZAI and self._busy[profile] >= _ZAI_PARALLEL
        return crowded and ai_http.preparing.get()

    def cooldown(self, chain) -> float:
        """Count the seconds until a listed profile accepts work again, e.g. 40 after the last one hit a minute limit."""
        now = time.time()
        until = collections.defaultdict(lambda: now)
        for sample in self._history.recent("", now):
            until[sample.key] = max(until[sample.key], sample.until)
        return min(until[_key(p)] for p in chain) - now

    def _rank(self, profiles, rows, now, explore):
        """Prefer low estimated cost, breaking close calls with the user's original order."""
        if len(profiles) == 1:
            return profiles[0], False
        keys = {_key(p): p for p in profiles}
        history = {p: [] for p in profiles}
        recent = []
        for sample in rows:
            if p := keys.get(sample.key):
                if len(recent) < _RECHECK_AFTER and sample.stamp > now - 3600:
                    recent.append(sample)
                if len(history[p]) < _WINDOW:
                    history[p].append(sample)
        # Revisit the oldest idle alternative after nine attempts or ten minutes of lighter use.
        idle = [p for p in profiles if not self._busy[p]]
        stale = now - _HALF_LIFE
        due = len(recent) == _RECHECK_AFTER or any(s.stamp <= stale for s in recent)
        if explore and idle and due and not any(s.explored and s.stamp > stale for s in recent):
            oldest = min(idle, key=lambda p: history[p][0].stamp if history[p] else -1)
            _LOG.info("Rechecking %s · %s", oldest.spec.label, oldest.spec.text_model)
            return oldest, True
        sizes = [s.size for samples in history.values() for s in samples if s.size]
        typical = float(np.median(sizes)) if sizes else 0
        # Small order bias (at most 1 s), plus 5 s per concurrent request.
        costs = {p: _cost(history[p], now, typical) + min(idx * 0.25, 1) + 5 * self._busy[p]
                 for idx, p in enumerate(profiles)}
        best = min(costs, key=costs.get)
        _LOG.info("Adaptive choice %s · %s (estimated cost %.1f s)",
                  best.spec.label, best.spec.text_model, costs[best])
        return best, False

    def finish(self, choice, task, elapsed, status, until):
        """Release every reservation, skipping unobserved outcomes such as user cancellation."""
        with self._lock:
            profile = choice.profile
            if choice.explored:
                self._exploring.discard(task)
            self._busy[profile] -= 1
            if not self._busy[profile]:
                del self._busy[profile]
            if status is not None:
                self._history.add(Sample(_key(profile), task, time.time(), elapsed, status, until,
                                         choice.explored, choice.size))
            if status == 200 and (replies := _replies.get()) is not None:
                replies.add((_key(profile), task))

    def reject(self, replies):
        """Record a failure after the fact, e.g. for a quick grade that contradicts itself."""
        with self._lock:
            for key, task in replies:
                self._history.add(Sample(key, task, time.time(), 0, 0, 0, False))


current = Router()
# (profile, task) of each usable reply behind one saved answer, e.g. its grade and the independent review.
_replies = contextvars.ContextVar("correction_replies", default=None)


@contextlib.contextmanager
def correction():
    """Hold models to the finished correction, e.g. so a retry prefers another free profile."""
    replies = set()
    with _replies.set(replies):
        try:
            yield
        except ValueError:
            # Lexifluent's own checks refused the result, although each reply looked usable alone.
            current.reject(replies)
            raise


@contextlib.contextmanager
def track(root: Path):
    """Bind the shared output root for the lifetime of the app, including Qt workers."""
    global current
    previous, current = current, Router(root)
    try:
        yield
    finally:
        current = previous
