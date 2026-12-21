"""Upgrade data saved under the original Dutch–English names to language roles.

Every language pair once reused keys such as `dutch` and directions such as `en_nl`, so a French sentence
was stored under `dutch`. Only this upgrade module still knows those legacy names.
Example: `legacy_roles.upgrade_catalog(conn)` during the catalog migration of an older installation.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable

# Legacy document key → language-role key, e.g. the learning-language sentence of a bilingual pair.
FIELDS = {
    "dutch": "learning_text", "english": "reference_text",
    "dutch_forms": "learning_forms", "english_forms": "reference_forms",
    "corrected_english": "reference_translation",
}
# Legacy direction → role direction; nl_en showed the learning language and asked for the reference one.
DIRECTIONS = {"nl_en": "to_reference", "en_nl": "to_learning", "listen_nl": "dictation", "sound_nl": "sound_alike"}
# Legacy relational columns, per table.
COLUMNS = {
    "vocab_errors": {"dutch": "learning_text", "english": "reference_text"},
    "listening_glosses": {"dutch": "learning_text", "english": "reference_text"},
}
_SETTINGS = {"practice_auto_read_dutch": "practice_auto_read"}
_NAMES = "|".join(DIRECTIONS)
# A bare direction, a track (sentence:en_nl), a settings key (…_options, …_cursor) or a routing task (…/nl-en/grade).
_TRACK = re.compile(rf"^((?:\w+:)?)({_NAMES})(?=$|_|/)")
_QUOTED = re.compile(rf"'({_NAMES})'")
# Cheap SQL prefilter: only rows mentioning a legacy name need decoding.
_TOKENS = ("dutch", "english", *DIRECTIONS)


def renamed(text: str) -> str:
    """Rename a legacy direction or setting name, e.g. `sentence:en_nl_cursor` → `sentence:to_learning_cursor`."""

    text = _SETTINGS.get(text, text)
    return _TRACK.sub(lambda match: match[1] + DIRECTIONS[match[2]], text)


def _mentions(column: str) -> str:
    """Build the SQL prefilter for rows naming a legacy key or direction, e.g. in `body_json`."""

    return " OR ".join(f"instr(\"{column}\",'{token}')>0" for token in _TOKENS)


def _document(value):
    """Rename keys and directions throughout a stored document, e.g. the corrections inside a grade."""

    match value:
        case dict():
            doc = {}
            for key, item in value.items():
                # Archived rows nest their own JSON columns as text, e.g. a repaired lookup's context_json.
                nested = key.endswith("_json") and isinstance(item, str)
                doc[FIELDS.get(key) or renamed(key)] = _upgraded(item, True) if nested else _document(item)
            return doc
        case list():
            return [_document(item) for item in value]
        case str():
            return renamed(value)
    return value


def _upgraded(text: str, structured: bool) -> str:
    """Rewrite one stored value, decoding JSON when the column holds documents, e.g. `body_json`."""

    if structured:
        try:
            doc = json.loads(text)
        except json.JSONDecodeError:
            return renamed(text)
        new = _document(doc)
        return text if new == doc else json.dumps(new, ensure_ascii=False)
    return renamed(text)


def _rewrite_table(conn: sqlite3.Connection, table: str, edit: Callable[[str], str]) -> bool:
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


def _role_literals(sql: str) -> str:
    """Rename quoted legacy directions in DDL, e.g. CHECK(direction IN ('nl_en','en_nl'))."""

    return _QUOTED.sub(lambda match: f"'{DIRECTIONS[match[1]]}'", sql)


def widen_skills(conn: sqlite3.Connection) -> None:
    """Add the dictation and sound-alike skills to catalogs older than them, before any renaming."""

    sessions = False
    for family, skill in (("sentence", "listen_nl"), ("practice", "sound_nl")):
        role = DIRECTIONS[skill]

        def widened(sql: str) -> str:
            """Append the skill under whichever naming the constraint uses, e.g. 'nl_en','en_nl','listen_nl'."""
            sql = sql.replace("'nl_en','en_nl'", f"'nl_en','en_nl','{skill}'")
            return sql.replace("'to_reference','to_learning'", f"'to_reference','to_learning','{role}'")

        for suffix in ("questions", "sessions", "states"):
            table = f"{family}_{suffix}"
            row = conn.execute("SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (table,)).fetchone()
            if not row or f"'{skill}'" in row[0] or f"'{role}'" in row[0]:
                continue
            if not _rewrite_table(conn, table, widened):
                raise RuntimeError(f"Unknown practice skill constraint in {table}")
            sessions |= table == "practice_sessions"
    if sessions:
        # A saved full-practice position refers to the order in which that run began.
        order = ["practice:nl_en", "practice:en_nl", "verb", "sentence:en_nl", "sentence:nl_en",
                 "sentence:listen_nl", "comprehension:read", "comprehension:listen"]
        conn.execute("UPDATE settings SET value=json_set(value,'$.order',json(?)) WHERE key='practice_sequence' "
                     "AND json_valid(value) AND json_type(value)='object' AND json_type(value,'$.order') IS NULL",
                     (json.dumps(order),))


def _rename_values(conn: sqlite3.Connection, table: str) -> None:
    """Rename legacy names in every text value and JSON document of a table, e.g. a session's direction."""

    columns = [row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')]
    for column in columns:
        structured = column.endswith("_json") or (table, column) == ("settings", "value")
        rows = conn.execute(f'SELECT rowid,"{column}" FROM "{table}" '
                            f'WHERE typeof("{column}")=\'text\' AND ({_mentions(column)})').fetchall()
        for rowid, text in rows:
            if (new := _upgraded(text, structured)) != text:
                conn.execute(f'UPDATE OR REPLACE "{table}" SET "{column}"=? WHERE rowid=?', (new, rowid))


def rekey(conn: sqlite3.Connection, table: str, column: str, digest: Callable[[dict, sqlite3.Row], str]) -> None:
    """Keep content-addressed caches hitting after renaming, e.g. a word lookup hashed from its context document.

    Only keys that their own stored document reproduces are recomputed; run before `upgrade_catalog`.
    """

    if not conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (table,)).fetchone():
        return
    for row in conn.execute(f'SELECT rowid AS _rowid, * FROM "{table}" WHERE {_mentions(column)}').fetchall():
        old = json.loads(row[column])
        if (new := _document(old)) == old:
            continue
        try:
            if digest(old, row) != row["cache_key"]:
                continue
            key = digest(new, row)
        except (KeyError, IndexError, TypeError):
            continue  # A document shape the current recipe never hashed.
        conn.execute(f'UPDATE OR IGNORE "{table}" SET cache_key=?, "{column}"=? WHERE rowid=?',
                     (key, json.dumps(new, ensure_ascii=False), row["_rowid"]))


def upgrade_catalog(conn: sqlite3.Connection) -> None:
    """Rename legacy columns, constraints and values in place; a catalog already using roles stays unchanged."""

    tables = [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*'")]
    # Values are renamed before their constraints; the caller's quick_check verifies the final rows.
    conn.execute("PRAGMA ignore_check_constraints = ON")
    try:
        for table in tables:
            existing = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
            for old, new in COLUMNS.get(table, {}).items():
                if old in existing:
                    conn.execute(f'ALTER TABLE "{table}" RENAME COLUMN "{old}" TO "{new}"')
            _rename_values(conn, table)
            _rewrite_table(conn, table, _role_literals)
    finally:
        conn.execute("PRAGMA ignore_check_constraints = OFF")


def upgrade_tasks(conn: sqlite3.Connection, table: str) -> None:
    """Rename legacy tracks once in an app-wide ledger, e.g. `sentence:en_nl/nl-en/grade` routing evidence."""

    if conn.execute("PRAGMA user_version").fetchone()[0]:
        return
    if conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (table,)).fetchone():
        for (task,) in conn.execute(f'SELECT DISTINCT task FROM "{table}"').fetchall():
            if (new := renamed(task)) != task:
                conn.execute(f'UPDATE OR REPLACE "{table}" SET task=? WHERE task=?', (new, task))
    conn.execute("PRAGMA user_version = 1")
