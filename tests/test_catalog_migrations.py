"""Verify the rollback, snapshot, and version boundaries of catalog changes."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from lexifluent import ai_health
from lexifluent import catalog
from lexifluent import catalog_backup
from lexifluent import legacy_roles
from lexifluent import grammar_practice
from lexifluent import library_db
from lexifluent import library_schema
from lexifluent import library_types as types
from lexifluent import resource_usage
from lexifluent import vocabulary_translate
from tests import test_library as fixtures


# A practice question and preferences as saved before language roles, e.g. by 0.8.30.
_LEGACY_BODY = {"dutch": "boek", "english": "book", "direction": "nl_en",
                "words": [{"dutch_forms": ["boek"], "english_forms": ["book"]}], "corrected_english": "A book.",
                "context_json": json.dumps({"english": "A book."})}
_ROLE_BODY = {"learning_text": "boek", "reference_text": "book", "direction": "to_reference",
              "words": [{"learning_forms": ["boek"], "reference_forms": ["book"]}], "reference_translation": "A book.",
              "context_json": json.dumps({"reference_text": "A book."})}
_LEGACY_CONTEXT = {"word": "boek", "before": "een", "after": "", "english": "a book"}
_LEGACY_SETTINGS = {
    "sentence:en_nl_options": '{"direction": "en_nl", "count": 3}',
    "sentence:listen_nl_cursor": '{"session": "s", "id": 2}',
    "practice_sequence": '{"order": ["practice:nl_en", "sentence:listen_nl", "verb"], "position": 1}',
    "practice_last_track": "practice:sound_nl",
    "practice_auto_read_dutch": "1",
}
_ROLE_SETTINGS = {
    "sentence:to_learning_options": {"direction": "to_learning", "count": 3},
    "sentence:dictation_cursor": {"session": "s", "id": 2},
    "practice_sequence": {"order": ["practice:to_reference", "sentence:dictation", "verb"], "position": 1},
    "practice_last_track": "practice:sound_alike",
    "practice_auto_read": 1,
}


def _decoded(value: str):
    """Compare JSON settings structurally, e.g. regardless of separators."""

    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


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
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 14)
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_v5_adds_unpublished_order_storage_once(self) -> None:
        """Upgrade a pre-checkpoint catalog, e.g. preserve existing preferences and the v5 snapshot."""
        self.db.initialize()
        with self.db._connect() as conn:
            conn.execute("DROP TABLE word_order_pending")
            conn.execute("PRAGMA user_version=5")
        self.db.initialize()
        self.db.initialize()
        backup, = self.path.parent.glob("backups/catalog-before-v6-*.sqlite3")
        with closing(sqlite3.connect(backup)) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertEqual(self.db.setting("language", ""), "nl")
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM word_order_pending").fetchone()[0], 0)

    def test_v6_keeps_grammar_history_when_adding_generated_gaps(self) -> None:
        """Add the translation and its origin to built-in gaps, e.g. an answered Dutch article keeps its review."""

        self.db.initialize()
        session = self.db.grammar.start(grammar_practice.Options(count=1))
        row = self.db.grammar.current(session)
        self.db.grammar.submit(row["id"], row["answer"], 900)
        with self.db._connect() as conn:
            for column in ("translation", "model", "prompt_version"):
                conn.execute(f"ALTER TABLE grammar_questions DROP COLUMN {column}")
            conn.execute("PRAGMA user_version=6")
        self.db.initialize()
        self.assertEqual(self.db.grammar.summary(session)["correct"], 1)
        self.assertEqual(sum(topic["answers"] for topic in self.db.grammar.progress()), 1)
        with self.db._connect() as conn:
            kinds = conn.execute("SELECT DISTINCT translation<>'',model,prompt_version FROM grammar_questions").fetchall()
        self.assertEqual([tuple(kind) for kind in kinds], [(1, "", 0)])

    def test_v7_files_earlier_clicks_under_their_complete_term(self) -> None:
        """Regroup saved spellings, e.g. clicks on voorop and vooropstellen become one entry with both histories."""

        self.db.initialize()
        with self.db._connect() as conn:
            conn.execute("INSERT INTO vocab_sources VALUES(1,'youtube:a','a','Video','https://youtu.be/a','a.mkv')")
            for idx, (surface, lemma) in enumerate((("voorop", "vooropstellen"), ("vooropstellen", "vooropstellen"), ("liep", "lopen")), 1):
                conn.execute("INSERT INTO vocab_words VALUES(?,'nl',?)", (idx, surface))
                conn.execute("INSERT INTO vocab_lookups(id,cache_key,word_id,context_json,model,reasoning,prompt_version,state,meaning,"
                             "lemma,lemma_norm,lemma_meaning,expression,ambiguous,updated_at) "
                             "VALUES(?,?,?,'{}','fixture','',3,'ready','x',?,?,'x','',0,1)", (idx, f"key{idx}", idx, lemma, lemma))
                conn.execute("INSERT INTO vocab_clicks VALUES(?,?,1,?,?,1,1,0,1000,0,1)", (idx, f"event{idx}", idx, surface))
            conn.execute("INSERT INTO practice_questions(id,lookup_id,direction,body_json,validation_json,model,reasoning,prompt_version,created_at) "
                         "VALUES(1,1,'sound_alike','{\"surface\":\"voorop\"}','{}','fixture','',1,1)")
            conn.execute("PRAGMA user_version=7")
        self.db.initialize()
        rows = {row["normalized"]: row for row in self.db.vocab.summary()}
        self.assertEqual({term: (row["clicks"], row["forms"]) for term, row in rows.items()},
                         {"vooropstellen": (2, ["voorop"]), "lopen": (1, ["liep"])})
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT word_id FROM vocab_lookups WHERE lemma='lopen'").fetchone()[0], 3)
            self.assertIsNotNone(conn.execute("SELECT flagged_at FROM practice_questions").fetchone()[0])

    def test_v8_waiting_jobs_continue_with_the_step_they_need(self) -> None:
        """Accept requests from before separate downloads, e.g. chapters run once and a video is still fetched."""

        self.db.initialize()
        for video_id, kind in (("a" * 11, types.PipelineKind.DOWNLOAD), ("b" * 11, types.PipelineKind.CHAPTERS)):
            self.db.upsert_video(fixtures.make_meta(video_id, video_id))
            self.db.jobs.queue((video_id,), kind)
        with self.db._connect() as conn:
            conn.execute("ALTER TABLE pipeline_jobs DROP COLUMN fetched")
            conn.execute("PRAGMA user_version=8")
        self.db.initialize()
        self.assertEqual([(job.kind, job.fetched) for job in self.db.jobs.all()],
                         [(types.PipelineKind.DOWNLOAD, False), (types.PipelineKind.CHAPTERS, True)])
        self.db.upsert_video(fixtures.make_meta("c" * 11, "New"))
        self.assertEqual(self.db.jobs.queue(("c" * 11,), types.PipelineKind.DOWNLOAD), ["c" * 11])

    def test_v10_keeps_verb_rounds_when_adding_conjugation_tables(self) -> None:
        """Widen the allowed kinds of round, e.g. an open round of single verb forms stays open."""

        self.db.initialize()
        with self.db._connect() as conn:
            fresh = _structure(conn)
            conn.execute("PRAGMA foreign_keys = OFF")
            catalog.rewrite_table(conn, "verb_sessions", lambda sql: sql.replace(",'table')", ")"))
            verb = conn.execute("INSERT INTO verb_lemmas(lemma,family,transitive) VALUES('fietsen','regular',0)").lastrowid
            conn.execute("INSERT INTO verb_targets VALUES(1,?,'present','ik','forms')", (verb,))
            conn.execute("INSERT INTO verb_questions VALUES(1,1,'{}','{}','fixture','',2,1,NULL)")
            conn.execute("INSERT INTO verb_sessions VALUES('open','{}','{}',1,NULL,'active','forms')")
            conn.execute("INSERT INTO verb_presentations(session_id,question_id,ordinal) VALUES('open',1,1)")
            conn.execute("PRAGMA user_version=10")
        insert = "INSERT INTO verb_sessions VALUES('new','{}','{}',1,NULL,'active','table')"
        with self.db._connect() as conn, self.assertRaises(sqlite3.IntegrityError):
            conn.execute(insert)
        self.db.initialize()
        self.assertEqual(self.db.verb.active("forms"), "open")
        self.assertEqual(self.db.verb.summary("open")["planned"], 1)
        with self.db._connect() as conn:
            conn.execute(insert)
            self.assertEqual(_structure(conn), fresh)
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(insert.replace("'new'", "'second'"))  # Still one open round per kind.

    def test_v11_keeps_word_rounds_when_adding_word_dictation(self) -> None:
        """Widen the allowed word exercises, e.g. a half-finished Sound alike round and its review date stay."""

        def narrowed(sql: str) -> str:
            """Restore the constraints of schema 11."""

            return sql.replace(" IN ('to_learning','word_dictation')", "='to_learning'").replace(",'word_dictation'", "")

        self.db.initialize()
        with self.db._connect() as conn:
            fresh = _structure(conn)
            conn.execute("PRAGMA foreign_keys = OFF")
            for table in ("practice_questions", "practice_sessions", "practice_states"):
                self.assertTrue(catalog.rewrite_table(conn, table, narrowed))
            conn.execute("INSERT INTO vocab_words VALUES(1,'nl','kaart')")
            conn.execute("INSERT INTO vocab_lookups(id,cache_key,word_id,context_json,model,reasoning,prompt_version,updated_at) "
                         "VALUES(1,'fixture',1,'{}','fixture','',1,1)")
            conn.execute("INSERT INTO practice_questions VALUES(1,1,'sound_alike','{}','{}','fixture','',3,1,NULL)")
            conn.execute("INSERT INTO practice_sessions VALUES('open','sound_alike',1,0,1,NULL,'active','{}',0)")
            conn.execute("INSERT INTO practice_presentations(session_id,question_id,ordinal,choices_json,correct_idx) "
                         "VALUES('open',1,1,'[]',0)")
            conn.execute("INSERT INTO practice_states VALUES(1,'sound_alike','{}',5)")
            conn.execute("PRAGMA user_version=11")
        insert = "INSERT INTO practice_sessions VALUES('new','word_dictation',1,0,1,NULL,'active','{}',1)"
        with self.db._connect() as conn, self.assertRaises(sqlite3.IntegrityError):
            conn.execute(insert)
        self.db.initialize()
        self.assertEqual(self.db.practice.active("sound_alike"), "open")
        self.assertEqual(self.db.practice.summary("open")["planned"], 1)
        with self.db._connect() as conn:
            conn.execute(insert)
            self.assertEqual(_structure(conn), fresh)
            self.assertEqual(conn.execute("SELECT due_at FROM practice_states").fetchone()[0], 5)
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(insert.replace("'new'", "'typed'").replace("word_dictation", "to_reference"))

    def test_v12_takes_punctuation_off_saved_terms(self) -> None:
        """Merge spellings of one term but leave a removed one alone, e.g. foto’s joins foto's and `toch waar?` loses its mark."""

        self.db.initialize()
        with self.db._connect() as conn:
            conn.execute("INSERT INTO vocab_sources VALUES(1,'youtube:a','a','Video','https://youtu.be/a','a.mkv')")
            for idx, term in enumerate(("foto's", "foto’s", "toch waar?", "nietwaar?", "zo’n vaart lopen"), 1):
                conn.execute("INSERT INTO vocab_words VALUES(?,'nl',?)", (idx, term))
                conn.execute("INSERT INTO vocab_lookups(id,cache_key,word_id,context_json,model,reasoning,prompt_version,state,meaning,"
                             "lemma,lemma_norm,lemma_meaning,ambiguous,updated_at) "
                             "VALUES(?,?,?,'{}','fixture','',4,'ready','x',?,?,'x',0,1)", (idx, f"key{idx}", idx, term, term))
                conn.execute("INSERT INTO vocab_clicks VALUES(?,?,1,?,'x',1,1,0,1000,0,1)", (idx, f"event{idx}", idx))
                conn.execute("INSERT INTO practice_questions(id,lookup_id,direction,body_json,validation_json,model,reasoning,prompt_version,created_at) "
                             "VALUES(?,?,'to_learning','{}','{}','fixture','',1,1)", (idx, idx))
            conn.execute("INSERT INTO vocab_exclusions VALUES('nl','nietwaar?','Misheard','[]','{}',1)")
            conn.execute("PRAGMA user_version=12")
        self.db.initialize()
        self.assertEqual({row["normalized"]: row["clicks"] for row in self.db.vocab.summary()},
                         {"foto's": 2, "toch waar": 1, "zo'n vaart lopen": 1})
        with self.db._connect() as conn:
            # A renamed term keeps its word id, which saved exercises refer to.
            self.assertEqual([row[0] for row in conn.execute("SELECT word_id FROM vocab_lookups ORDER BY id")], [1, 1, 3, 4, 5])
            retired = conn.execute("SELECT id FROM practice_questions WHERE flagged_at IS NOT NULL").fetchall()
            self.assertEqual([row[0] for row in retired], [3])

    def test_shipped_catalogs_converge_with_fresh_schema(self) -> None:
        """Upgrade shipped schemas, e.g. a v3 catalog with no individual video list."""

        fixture = (Path(__file__).parent / "fixtures/catalog-v1.sql").read_text(encoding="utf-8")
        fresh = library_db.LibraryDb(self.path.parent / "fresh" / "library/catalog.sqlite3")
        fresh.initialize()
        with closing(sqlite3.connect(fresh.path)) as conn:
            expected = _structure(conn)
        for version, reason in ((1, ""), (2, ""), (2, "not_due"), (3, "not_due"), (4, "not_due")):
            with self.subTest(version=version, reason=reason):
                db = library_db.LibraryDb(self.path.parent / f"{version}-{reason}" / "library/catalog.sqlite3")
                db.path.parent.mkdir(parents=True)
                with closing(sqlite3.connect(db.path)) as conn, conn:
                    conn.executescript(fixture)
                    if version >= 2:
                        conn.execute("ALTER TABLE vocab_lookups ADD COLUMN reference_tokens TEXT NOT NULL DEFAULT '[]'")
                        conn.execute(f"PRAGMA user_version = {version}")
                    if version >= 4:
                        conn.execute("ALTER TABLE videos ADD COLUMN manually_added INTEGER NOT NULL DEFAULT 0")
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
                        " VALUES(1,1,'nl_en',?,'{}','fixture','',1,1)", (json.dumps(_LEGACY_BODY),)
                    )
                    legacy_key = vocabulary_translate.cache_digest(_LEGACY_CONTEXT, "fixture", 3, "low")
                    conn.execute(
                        "INSERT INTO vocab_lookups(id,cache_key,word_id,context_json,model,reasoning,prompt_version,updated_at)"
                        " VALUES(2,?,1,?,'fixture','low',3,1)", (legacy_key, json.dumps(_LEGACY_CONTEXT))
                    )
                    conn.execute("INSERT INTO practice_stock VALUES('nl_en','{}',1)")
                    conn.execute("INSERT INTO practice_stock_questions VALUES('nl_en',1,1,'{}')")
                    conn.executemany("INSERT INTO settings VALUES(?,?)", _LEGACY_SETTINGS.items())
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
                    self.assertEqual(conn.execute("SELECT direction FROM practice_sessions").fetchone(), ("to_reference",))
                    direction, body = conn.execute("SELECT direction, body_json FROM practice_questions").fetchone()
                    self.assertEqual((direction, json.loads(body)), ("to_reference", _ROLE_BODY))
                    self.assertEqual(conn.execute("SELECT * FROM practice_stock_questions").fetchone(), ("to_reference", 1, 1, "{}"))
                    role_context = {**_LEGACY_CONTEXT, "reference_text": _LEGACY_CONTEXT["english"]}
                    del role_context["english"]
                    lookup = conn.execute("SELECT cache_key, context_json FROM vocab_lookups WHERE id=2").fetchone()
                    # A re-click on the same occurrence must still hit the cached lookup.
                    self.assertEqual(lookup, (vocabulary_translate.cache_digest(role_context, "fixture", 3, "low"),
                                              json.dumps(role_context)))
                    self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
                settings = {key: db.setting(key, "") for key in _ROLE_SETTINGS}
                self.assertEqual({key: _decoded(value) for key, value in settings.items()}, _ROLE_SETTINGS)
                snapshot, = db.path.parent.glob(f"backups/catalog-before-v{version + 1}-*.sqlite3")
                with closing(sqlite3.connect(snapshot)) as conn:
                    self.assertEqual(conn.execute("PRAGMA user_version").fetchone(), (version,))
                    self.assertEqual(bool(reason), ("reason",) in conn.execute(
                        "SELECT name FROM pragma_table_info('practice_preparation')"
                    ).fetchall())
                status = db.prep.status("practice:to_reference")
                self.assertEqual((status["error"], status["reason"], status["failures"], status["next_at"]),
                                 ("Earlier failure", reason, 2, 123))
                self.assertTrue(db.prep.claim("practice:to_reference", "replacement"))
                db.prep.done("practice:to_reference", "replacement", "Retry", reason="transient")
                self.assertEqual(db.prep.status("practice:to_reference")["reason"], "transient")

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
            conn.execute("PRAGMA user_version = 15")
        with self.assertRaisesRegex(RuntimeError, "requires a newer lexifluent"):
            self.db.initialize()
        self.assertEqual(self.db.setting("language", ""), "nl")

    def test_app_ledgers_rename_legacy_tracks(self) -> None:
        """Keep model statistics and routing evidence comparable after updating, e.g. sentence grading."""

        root = self.path.parent / "app"
        (root / "library").mkdir(parents=True)
        old, new = "sentence:en_nl/nl-en/grade", "sentence:to_learning/nl-en/grade"
        with closing(sqlite3.connect(root / "library/resource-usage.sqlite3")) as conn, conn:
            conn.execute(resource_usage._PERFORMANCE.create)
            conn.execute(resource_usage._PERFORMANCE.upsert, ("2026-12-20", old, "groq", "model", *resource_usage.Performance(attempts=4, usable=3)))
        with closing(sqlite3.connect(root / "library/ai-routing.sqlite3")) as conn, conn:
            conn.execute("CREATE TABLE attempts (profile TEXT, task TEXT, stamp REAL, elapsed REAL, "
                         "status INTEGER, until REAL, explored INTEGER)")
            conn.execute("INSERT INTO attempts VALUES ('key', ?, 9e9, 1, 200, 0, 0)", (old,))
        result, = resource_usage.Ledger(root).results()
        self.assertEqual((result.day, result.task), (date(2026, 12, 20), new))
        self.assertEqual([row.task for row in ai_health.History(root).recent(new, 9e9)], [new])
        self.assertEqual(legacy_roles.renamed("comprehension:read/nl-en/grade"), "comprehension:read/nl-en/grade")
