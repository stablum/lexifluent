"""Publish verified SQLite snapshots with no dependency on the desktop UI."""

from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
import sqlite3
import time

from lexifluent import task_cancel


TIMEOUT_SECONDS = 120


def timestamp() -> str:
    """Return a sortable UTC suffix, e.g. for the name of a catalog snapshot."""

    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")


def discard(path: Path) -> None:
    """Remove an incomplete snapshot and any SQLite companion files."""

    for suffix in ("", "-journal", "-wal", "-shm"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)


def publish(source: Path, target: Path, *, started: Callable[[], None] = lambda: None) -> Path:
    """Publish a verified standalone snapshot, e.g. before changing a catalog schema."""

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    partial.touch(exist_ok=False)
    try:
        started()
        _copy(source, partial)
        partial.rename(target)
    finally:
        discard(partial)
    return target


def _copy(source: Path, partial: Path) -> None:
    """Copy committed WAL pages and bound verification time, including on shutdown."""

    control = task_cancel.current()
    deadline = time.monotonic() + TIMEOUT_SECONDS

    def checkpoint(*_progress: int) -> None:
        """Check cancellation at the next page batch or lock retry."""

        if control:
            control.checkpoint()
        if time.monotonic() > deadline:
            raise TimeoutError("Catalog backup exceeded two minutes")

    checkpoint()
    uri = source.resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as src:
            with closing(sqlite3.connect(partial)) as dst:
                src.backup(dst, pages=256, progress=checkpoint, sleep=0.1)
                dst.execute("PRAGMA journal_mode=DELETE")
                dst.set_progress_handler(
                    lambda: bool(control and control.cancelled) or time.monotonic() > deadline,
                    1000,
                )
                integrity = dst.execute("PRAGMA integrity_check").fetchall()
                if integrity != [("ok",)]:
                    raise RuntimeError(f"Catalog backup failed integrity check: {integrity}")
    except sqlite3.OperationalError:
        checkpoint()
        raise
    checkpoint()
