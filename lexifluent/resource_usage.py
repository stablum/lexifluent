"""Persist anonymous local resource counters shared by the GUI and CLI."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple


class Kind(StrEnum):
    """Identify a measured operation, for example hosted transcription."""

    MEDIA = "media"
    METADATA = "metadata"
    MODEL = "model"
    TEXT = "text"
    TRANSCRIPTION = "transcription"
    SPEECH = "speech"


class Usage(NamedTuple):
    """Add counters without conflating bytes, tokens, audio time, or characters."""

    received: int = 0
    sent: int = 0
    attempts: int = 0
    responses: int = 0
    reports: int = 0
    input_reports: int = 0
    cache_reports: int = 0
    output_reports: int = 0
    reasoning_reports: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    tokens: int = 0
    audio_ms: int = 0
    characters: int = 0

    def __add__(self, other: Usage) -> Usage:
        """Sum like counters, for example two requests to the same provider."""

        return Usage(*(a + b for a, b in zip(self, other, strict=True)))

    @classmethod
    def token_counts(cls, data: object) -> Usage:
        """Normalize reported Responses and Chat Completions token fields."""

        if not isinstance(data, dict):
            return cls()
        incoming = data.get("input_tokens", data.get("prompt_tokens"))
        outgoing = data.get("output_tokens", data.get("completion_tokens"))
        total = data.get("total_tokens")
        input_details = data.get("input_tokens_details", data.get("prompt_tokens_details"))
        output_details = data.get("output_tokens_details", data.get("completion_tokens_details"))
        cached = input_details.get("cached_tokens") if isinstance(input_details, dict) else None
        reasoning = output_details.get("reasoning_tokens") if isinstance(output_details, dict) else None
        values = (incoming, outgoing, cached, reasoning, total)
        reported = tuple(type(value) is int and value >= 0 for value in values)
        has_input, has_output, has_cache, has_reasoning, has_total = reported
        if not (has_input or has_output or has_total):
            return cls()
        input_tokens, output_tokens, cached_tokens, reasoning_tokens, tokens = (
            value if available else 0 for value, available in zip(values, reported, strict=True)
        )
        return cls(
            input_reports=int(has_input), output_reports=int(has_output), cache_reports=int(has_cache),
            reasoning_reports=int(has_reasoning),
            reports=1, input_tokens=input_tokens, output_tokens=output_tokens, cached_tokens=cached_tokens,
            reasoning_tokens=reasoning_tokens, tokens=tokens if has_total else input_tokens + output_tokens,
        )


class Entry(NamedTuple):
    """Identify one local calendar day's counters for a provider and model."""

    day: date
    kind: Kind
    provider: str
    model: str
    usage: Usage


_METRICS = ", ".join(Usage._fields)
_KEY = "day, kind, provider, model"
_COLUMNS = ", ".join(f"{name} INTEGER NOT NULL" for name in Usage._fields)
_INCREMENT = ", ".join(f"{name} = {name} + excluded.{name}" for name in Usage._fields)
_UPSERT = f"""
    INSERT INTO daily ({_KEY}, {_METRICS})
    VALUES ({", ".join("?" for _ in range(4 + len(Usage._fields)))})
    ON CONFLICT ({_KEY}) DO UPDATE SET {_INCREMENT}
"""


class Ledger:
    """Keep usage separate from learning history, for example alongside the app catalog."""

    def __init__(self, root: Path) -> None:
        """Share one ledger across all language pairs under the selected output root."""

        self.path = root / "library" / "resource-usage.sqlite3"

    def add(self, entry: Entry) -> None:
        """Atomically increment the row so GUI and pipeline writers can overlap."""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=2)) as conn, conn:
            conn.execute(f"""
                CREATE TABLE IF NOT EXISTS daily (
                    day TEXT NOT NULL, kind TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
                    {_COLUMNS}, PRIMARY KEY ({_KEY})
                ) WITHOUT ROWID
            """)
            conn.execute(_UPSERT, (entry.day.isoformat(), entry.kind, entry.provider, entry.model, *entry.usage))

    def entries(self) -> tuple[Entry, ...]:
        """Read a consistent history without creating a ledger before the first event."""

        if not self.path.is_file():
            return ()
        with closing(sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'daily'").fetchone():
                return ()
            rows = conn.execute(f"SELECT {_KEY}, {_METRICS} FROM daily ORDER BY day").fetchall()
        return tuple(Entry(date.fromisoformat(day), Kind(kind), provider, model, Usage(*values))
                     for day, kind, provider, model, *values in rows)


_ledger: Ledger | None = None


@contextmanager
def track(root: Path):
    """Enable measurement across the current process, including its Qt worker threads."""

    global _ledger
    prev, _ledger = _ledger, Ledger(root)
    try:
        yield
    finally:
        _ledger = prev


def enabled() -> bool:
    """Indicate whether optional telemetry work is needed, e.g. for download progress."""

    return _ledger is not None


def record(kind: Kind, provider: str, model: str = "", **counts: int) -> None:
    """Record aggregate measurements without recording prompts, URLs, or credentials."""

    if (ledger := _ledger) is not None and any(counts.values()):
        try:
            ledger.add(Entry(date.today(), kind, provider, model, Usage(**counts)))
        except (OSError, OverflowError, sqlite3.Error) as exc:
            logging.getLogger(__name__).warning("Could not record resource usage: %s", exc)
