"""Persist anonymous local resource counters shared by the GUI and CLI."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from lexifluent import legacy_roles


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


class Performance(NamedTuple):
    """Separate delivery from draft quality, e.g. a valid reply with two of four questions approved."""

    attempts: int = 0
    usable: int = 0
    invalid: int = 0
    limited: int = 0
    elapsed_ms: int = 0
    checked: int = 0
    approved: int = 0

    def __add__(self, other: Performance) -> Performance:
        """Combine counts before computing percentages, e.g. across days."""
        return Performance(*(a + b for a, b in zip(self, other, strict=True)))


class Result(NamedTuple):
    """Keep only public model identity and task totals, e.g. German word order generation."""

    day: date
    task: str
    provider: str
    model: str
    stats: Performance


class _Series:
    """Share daily atomic increments across ledgers, e.g. simultaneous GUI and CLI calls."""

    def __init__(self, table: str, dimension: str, counters: type[Usage] | type[Performance]):
        """Build statements once from fixed counter names, e.g. daily token totals."""
        self.table = table
        key = f"day, {dimension}, provider, model"
        fields = counters._fields
        columns = ", ".join(f"{name} INTEGER NOT NULL" for name in fields)
        update = ", ".join(f"{name} = {name} + excluded.{name}" for name in fields)
        params = ", ".join("?" for _ in range(4 + len(fields)))
        names = key + ", " + ", ".join(fields)
        self.create = f"""
            CREATE TABLE IF NOT EXISTS {table} (
                day TEXT NOT NULL, {dimension} TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
                {columns}, PRIMARY KEY ({key})
            ) WITHOUT ROWID
        """
        self.upsert = f"INSERT INTO {table} ({names}) VALUES ({params}) ON CONFLICT ({key}) DO UPDATE SET {update}"
        self.select = f"SELECT {names} FROM {table} ORDER BY day"


_USAGE = _Series("daily", "kind", Usage)
_PERFORMANCE = _Series("performance", "task", Performance)


class Ledger:
    """Keep usage separate from learning history, for example alongside the app catalog."""

    def __init__(self, root: Path) -> None:
        """Share one ledger across all language pairs under the selected output root."""

        self.path = root / "library" / "resource-usage.sqlite3"

    def add(self, entry: Entry | Result) -> None:
        """Atomically increment a daily row, e.g. an inference result arriving during a download."""
        series = _USAGE if isinstance(entry, Entry) else _PERFORMANCE
        day, key, provider, model, values = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(series.create)
            conn.execute(series.upsert, (day.isoformat(), key, provider, model, *values))

    @contextmanager
    def _connect(self):
        """Upgrade legacy task names on first contact, e.g. a sentence grading task recorded by an older release."""
        with closing(sqlite3.connect(self.path, timeout=2)) as conn, conn:
            legacy_roles.upgrade_tasks(conn, _PERFORMANCE.table)
            yield conn

    def _rows(self, series: _Series) -> list:
        """Never create a ledger just to read it, e.g. before the first model call."""
        if not self.path.is_file():
            return []
        with self._connect() as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (series.table,)).fetchone():
                return []
            return conn.execute(series.select).fetchall()

    def entries(self) -> tuple[Entry, ...]:
        """Read a consistent history, e.g. after a background video download."""
        return tuple(Entry(date.fromisoformat(day), Kind(kind), provider, model, Usage(*values))
                     for day, kind, provider, model, *values in self._rows(_USAGE))

    def results(self) -> tuple[Result, ...]:
        """Read model outcomes independently of token reports, e.g. after a rate limit."""
        return tuple(Result(date.fromisoformat(day), task, provider, model, Performance(*values))
                     for day, task, provider, model, *values in self._rows(_PERFORMANCE))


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

    if enabled() and any(counts.values()):
        save(Entry(date.today(), kind, provider, model, Usage(**counts)))


def save(entry: Entry | Result) -> None:
    """Keep monitoring best effort, e.g. a locked ledger cannot interrupt a lesson."""
    if (ledger := _ledger) is not None:
        try:
            ledger.add(entry)
        except (OSError, OverflowError, sqlite3.Error) as exc:
            logging.getLogger(__name__).warning("Could not record resource usage: %s", exc)
