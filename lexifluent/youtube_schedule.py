"""Share YouTube pacing across profiles, e.g. a channel worker and the CLI downloading a video."""

from __future__ import annotations

import math
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from lexifluent import language_pairs
from lexifluent import task_cancel


# Space requests made inside each yt-dlp extraction too, e.g. the watch page and player API.
EXTRACTOR_PACING = (
    "--sleep-requests", "1", "--retry-sleep", "extractor:exp=2:20",
    "--retry-sleep", "http:exp=2:20", "--retry-sleep", "fragment:exp=2:20",
)

# Match the challenge, not a generic sign-in prompt (which may mean an age restriction).
_ROBOT = re.compile(
    r"not a (?:bot|robot)\b|captcha challenge|geen (?:bot|robot)\b|kein (?:bot|roboter)\b|"
    r"pas (?:un |une )?(?:robot|bot)\b|non (?:sei|è|essere) un (?:robot|bot)\b|"
    r"no (?:eres|es|sos) un (?:robot|bot)\b|não (?:é|és) um (?:robô|bot)\b|"
    r"не (?:робот|бот)\b|nie jesteś (?:robotem|botem)|机器人|機器人|ロボットではない|로봇이 아님",
    re.IGNORECASE,
)
_LIMIT = re.compile(r"http error 429\b|too many requests|rate[- ]limited", re.IGNORECASE)
_CHALLENGE = "YouTube CAPTCHA challenge"


def rate_limit(message: str) -> bool:
    """Detect explicit throttling, e.g. HTTP 429 even if a later error only reports missing formats."""

    return bool(_LIMIT.search(message))


def robot_check(message: str) -> bool:
    """Recognize translated checks locally, e.g. Dutch 'geen bot' in an old download log."""

    return bool(_ROBOT.search(message))


class Cooldown(RuntimeError):
    """Stop a batch immediately, e.g. even when the optional Streams tab was refused."""


class Schedule:
    """Reserve start times in short SQLite transactions, e.g. between two independent processes."""

    REQUEST_GAP = 2
    CHANNEL_GAP = 10
    FIRST_DELAY = 300
    MAX_DELAY = 3600

    def __init__(self, root: Path) -> None:
        """Use one small clock per library, e.g. for its Dutch and German profiles together."""

        base = language_pairs.output_base(root.resolve())
        self._path = base / "library" / "youtube-schedule.sqlite3"
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._path)) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schedule (
                    id INTEGER PRIMARY KEY CHECK(id=1), request_at REAL DEFAULT 0, channel_at REAL DEFAULT 0,
                    retry_at INTEGER DEFAULT 0, delay INTEGER DEFAULT 0, reason TEXT DEFAULT ''
                )
            """)
            conn.execute("INSERT OR IGNORE INTO schedule(id) VALUES(1)")
            # Keep only pending one-shot retries, without recording video IDs or URLs.
            conn.execute("CREATE TABLE IF NOT EXISTS player_retries (request BLOB PRIMARY KEY)")

    def retry_at(self) -> int:
        """Return the shared deadline or zero, e.g. to arm the desktop queue timer."""

        with closing(sqlite3.connect(self._path)) as conn:
            deadline, = conn.execute("SELECT retry_at FROM schedule").fetchone()
        return deadline if deadline > time.time() else 0

    def wait(self, *, channel: bool = False, embedded: bytes | None = None) -> bool:
        """Reserve a start and return whether to use regular players, e.g. for a refused guest download."""

        column, gap = ("channel_at", self.CHANNEL_GAP) if channel else ("request_at", self.REQUEST_GAP)
        control = task_cancel.current()
        while True:
            if control:
                control.checkpoint()
            with closing(sqlite3.connect(self._path)) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                ready, retry, reason = conn.execute(f"SELECT {column}, retry_at, reason FROM schedule").fetchone()
                now = time.time()
                if retry > now:
                    when = time.strftime("%H:%M:%S", time.localtime(retry))
                    raise Cooldown(f"YouTube paused until {when} · {reason}")
                # Ignore obsolete reservations after a backwards system clock adjustment.
                if not 0 < ready - now <= gap:
                    conn.execute(f"UPDATE schedule SET {column}=?", (now + gap,))
                    if embedded is None:
                        return False
                    # Claim the fallback only when this exact request can start, even across processes.
                    return bool(conn.execute("DELETE FROM player_retries WHERE request=?", (embedded,)).rowcount)
            while 0 < (remaining := ready - time.time()) <= gap:
                if control:
                    control.checkpoint()
                time.sleep(min(remaining, 0.2) if control else remaining)

    def check_error(self, message: str, *, embedded: bytes | None = None) -> None:
        """Back off once per refusal window, e.g. two in-flight refusals share the same five minutes."""

        if rate_limit(message):
            reason = "YouTube rate-limited"
        elif robot_check(message):
            reason = _CHALLENGE
        else:
            return
        with closing(sqlite3.connect(self._path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if embedded is not None and reason == _CHALLENGE:
                conn.execute("INSERT OR IGNORE INTO player_retries(request) VALUES(?)", (embedded,))
            retry, delay = conn.execute("SELECT retry_at, delay FROM schedule").fetchone()
            now = time.time()
            if retry <= now:
                if now - retry >= self.MAX_DELAY:
                    delay = 0
                delay = min(self.MAX_DELAY, max(self.FIRST_DELAY, 2 * delay))
                conn.execute(
                    "UPDATE schedule SET retry_at=?, delay=?, reason=?",
                    (math.ceil(now + delay), delay, reason),
                )
        raise Cooldown(message)

    def downloaded(self) -> None:
        """Reset escalation after a successful media probe, never on a public feed response."""

        with closing(sqlite3.connect(self._path)) as conn, conn:
            conn.execute("UPDATE schedule SET delay=0 WHERE retry_at<=? AND delay>0", (time.time(),))
