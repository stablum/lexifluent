"""Share one catalog file between independent areas of SQL.

Example: grammar rounds and pipeline jobs open the same database without inheriting from each other.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from lexifluent import ai_profiles
from lexifluent import language_pairs


def rewrite_table(conn: sqlite3.Connection, table: str, edit: Callable[[str], str]) -> bool:
    """Apply a DDL text edit by table copy, since SQLite cannot alter constraints; e.g. widen a CHECK list."""

    sql = conn.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (table,)).fetchone()[0]
    if (new_sql := edit(sql)) == sql:
        return False
    indices = [edit(row[0]) for row in conn.execute(
        "SELECT sql FROM sqlite_schema WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
    # Create-copy-drop-rename keeps every child FK pointed at the original table name.
    conn.execute(new_sql.replace(table, table + "_upgrade", 1))
    conn.execute(f'INSERT INTO "{table}_upgrade" SELECT * FROM "{table}"')
    conn.execute(f'DROP TABLE "{table}"')
    conn.execute(f'ALTER TABLE "{table}_upgrade" RENAME TO "{table}"')
    for index in indices:
        conn.execute(index)
    return True


class Catalog:
    """Own the file, its course pair and the connection settings, e.g. every area enforces foreign keys."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.profile = language_pairs.Profile.nested_at_root(path.parent.parent) or language_pairs.ORIGINAL

    @classmethod
    def at_root(cls, root: Path) -> Catalog:
        """Own the file's location, e.g. the app, its loading screen and the CLI open the same one for an output root."""

        return cls(root / "library" / "catalog.sqlite3")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a short-lived WAL connection safe for background tasks.

        Example: `with db.catalog.connect() as conn: ...` commits on success.
        """

        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.create_function("learning_language", 0, lambda: self.profile.pair.learning, deterministic=True)
        conn.create_function("includes_models", 2, ai_profiles.includes_models, deterministic=True)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


class Repo:
    """Base for one area of catalog SQL, e.g. `db.grammar` owns only grammar rounds.

    Methods that take `conn` join the caller's transaction. All others open their own.
    """

    def __init__(self, catalog: Catalog) -> None:
        self.catalog = catalog

    @property
    def path(self) -> Path:
        """Locate files stored beside the catalog, e.g. practice recordings."""

        return self.catalog.path

    @property
    def pair(self) -> language_pairs.LanguagePair:
        """Read the course this catalog belongs to, e.g. grammar topics depend on the learning language."""

        return self.catalog.profile.pair

    def _connect(self):
        """Open a connection for this area's own queries, e.g. `with self._connect() as conn`."""

        return self.catalog.connect()

    def setting(self, key: str, default: str) -> str:
        """Read a persisted preference that any area may need, e.g. `db.setting("check_hours", "12")`."""

        with self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return str(row[0]) if row else default

    def set_setting(self, key: str, value: str | int | float | bool) -> None:
        """Persist one small GUI or scheduler preference, e.g. `db.set_setting("check_hours", 12)`."""

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                (key, str(value)),
            )
