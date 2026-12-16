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


def _structure(conn: sqlite3.Connection) -> dict:
    """Compare schema objects and their fields without requiring identical column order."""

    objects = {}
    for kind, name, sql in conn.execute(
        "SELECT type, name, sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
    ):
        if kind == "table":
            cols = conn.execute("SELECT name,type,\"notnull\",dflt_value,pk,hidden FROM pragma_table_xinfo(?)", (name,))
            refs = conn.execute("SELECT * FROM pragma_foreign_key_list(?)", (name,))
            objects[kind, name] = (set(cols), set(refs))
        else:
            objects[kind, name] = " ".join(sql.split())
    return objects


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
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 4)
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_shipped_catalogs_converge_with_fresh_schema(self) -> None:
        """Upgrade shipped schemas, e.g. a v3 catalog with no individual video list."""

        fixture = (Path(__file__).parent / "fixtures/catalog-v1.sql").read_text(encoding="utf-8")
        fresh = library_db.LibraryDb(self.path.parent / "fresh" / "library/catalog.sqlite3")
        fresh.initialize()
        with closing(sqlite3.connect(fresh.path)) as conn:
            expected = _structure(conn)
        for version, reason in ((1, ""), (2, ""), (2, "not_due"), (3, "not_due")):
            with self.subTest(version=version, reason=reason):
                db = library_db.LibraryDb(self.path.parent / f"{version}-{reason}" / "library/catalog.sqlite3")
                db.path.parent.mkdir(parents=True)
                with closing(sqlite3.connect(db.path)) as conn, conn:
                    conn.executescript(fixture)
                    if version >= 2:
                        conn.execute("ALTER TABLE vocab_lookups ADD COLUMN reference_tokens TEXT NOT NULL DEFAULT '[]'")
                        conn.execute(f"PRAGMA user_version = {version}")
                    conn.execute(
                        "INSERT INTO videos(video_id,url,title,channel_title,discovered_at) "
                        "VALUES ('abcdefghijk','https://youtu.be/abcdefghijk','Earlier video','Channel',1)"
                    )
                    conn.execute(
                        "INSERT INTO practice_sessions(id,direction,requested_count,include_early,created_at,status,scheduler_json)"
                        " VALUES ('finished','nl_en',5,0,1,'completed','{}')"
                    )
                    conn.execute("INSERT INTO vocab_words VALUES(1,'nl','boek')")
                    conn.execute(
                        "INSERT INTO vocab_lookups(id,cache_key,word_id,context_json,model,reasoning,prompt_version,updated_at)"
                        " VALUES(1,'fixture',1,'{}','fixture','',1,1)"
                    )
                    conn.execute(
                        "INSERT INTO practice_questions(id,lookup_id,direction,body_json,validation_json,model,reasoning,prompt_version,created_at)"
                        " VALUES(1,1,'nl_en','{}','{}','fixture','',1,1)"
                    )
                    conn.execute(
                        "INSERT INTO practice_presentations(session_id,question_id,ordinal,choices_json,correct_idx,answered_at,outcome)"
                        " VALUES('finished',1,1,'[]',0,2,'correct')"
                    )
                    conn.execute(
                        "INSERT INTO practice_preparation(track,owner,lease_until,next_at,error,failures)"
                        " VALUES ('practice:nl_en','987654321:0:old',9999999999,123,'Earlier failure',2)"
                    )
                    if reason:
                        conn.execute("ALTER TABLE practice_preparation ADD COLUMN reason TEXT NOT NULL DEFAULT ''")
                        conn.execute("UPDATE practice_preparation SET reason=?", (reason,))
                with ThreadPoolExecutor(max_workers=2) as pool:
                    list(pool.map(lambda db: db.initialize(), (db, library_db.LibraryDb(db.path))))
                with closing(sqlite3.connect(db.path)) as conn:
                    self.assertEqual(_structure(conn), expected)
                    self.assertFalse(db.video("abcdefghijk").manually_added)
                    answer = conn.execute("SELECT session_id, outcome, answered_at FROM practice_presentations").fetchone()
                    self.assertEqual(answer, ("finished", "correct", 2))
                snapshot, = db.path.parent.glob(f"backups/catalog-before-v{version + 1}-*.sqlite3")
                with closing(sqlite3.connect(snapshot)) as conn:
                    self.assertEqual(conn.execute("PRAGMA user_version").fetchone(), (version,))
                    self.assertEqual(bool(reason), ("reason",) in conn.execute(
                        "SELECT name FROM pragma_table_info('practice_preparation')"
                    ).fetchall())
                status = db.practice_prepare_status("practice:nl_en")
                self.assertEqual((status["error"], status["reason"], status["failures"], status["next_at"]),
                                 ("Earlier failure", reason, 2, 123))
                self.assertTrue(db.practice_prepare_claim("practice:nl_en", "replacement"))
                db.practice_prepare_done("practice:nl_en", "replacement", "Retry", reason="transient")
                self.assertEqual(db.practice_prepare_status("practice:nl_en")["reason"], "transient")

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
