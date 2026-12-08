"""Verify the rollback, snapshot, and version boundaries of catalog changes."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from lexifluent import catalog_backup
from lexifluent import library_db
from lexifluent import library_schema


class CatalogMigrations(unittest.TestCase):
    """Use disposable SQLite catalogs so the live library is never touched."""

    def setUp(self) -> None:
        """Create an unversioned catalog with durable data."""

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "catalog.sqlite3"
        self.db = library_db.LibraryDb(self.path)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute("INSERT INTO settings VALUES ('language', 'nl')")
            conn.commit()

    def test_only_one_migration_snapshot_when_two_startups_race(self) -> None:
        """Serialize concurrent first opens and preserve the original version in its backup."""

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda db: db.initialize(), (self.db, library_db.LibraryDb(self.path))))
        snapshot, = self.path.parent.glob("backups/catalog-before-v1-*.sqlite3")
        with closing(sqlite3.connect(snapshot)) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT value FROM settings WHERE key='language'").fetchone()[0], "nl")
        self.assertEqual(self.db.setting("language", ""), "nl")
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_error_after_schema_script_rolls_back_tables_and_version(self) -> None:
        """Simulate a late migration fault after executescript and durable row changes."""

        original = library_schema.SchemaDbMixin._migrate_initial

        def fail(db, conn):
            """Break after the actual catalog DDL so an implicit commit would leak."""

            original(db, conn)
            conn.execute("UPDATE settings SET value='fr' WHERE key='language'")
            raise RuntimeError("interrupted migration")

        with mock.patch.object(library_schema.SchemaDbMixin, "_migrate_initial", fail):
            with self.assertRaisesRegex(RuntimeError, r"interrupted migration.*Backup:"):
                self.db.initialize()
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall(), [("settings",)])
        self.assertEqual(self.db.setting("language", ""), "nl")

    def test_failed_backup_and_newer_catalog_prevent_migration(self) -> None:
        """Require a usable backup and reject a newer schema before table writes."""

        with mock.patch.object(catalog_backup, "publish", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(RuntimeError, "disk full"):
                self.db.initialize()
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            conn.execute("PRAGMA user_version = 9")
        with self.assertRaisesRegex(RuntimeError, "requires a newer lexifluent"):
            self.db.initialize()
        self.assertEqual(self.db.setting("language", ""), "nl")
