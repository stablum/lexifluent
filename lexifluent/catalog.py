"""Share one catalog file between independent areas of SQL.

Example: grammar rounds and pipeline jobs open the same database without inheriting from each other.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from lexifluent import ai_profiles
from lexifluent import language_pairs


class Catalog:
    """Own the file, its course pair and the connection settings, e.g. every area enforces foreign keys."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.profile = language_pairs.Profile.nested_at_root(path.parent.parent) or language_pairs.ORIGINAL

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
        """Read the course this catalog belongs to, e.g. grammar requires Dutch."""

        return self.catalog.profile.pair

    def _connect(self):
        """Open a connection for this area's own queries, e.g. `with self._connect() as conn`."""

        return self.catalog.connect()
