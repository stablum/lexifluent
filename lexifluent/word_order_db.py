"""Persist approved sentence builds, resumable rounds and independent grammar results."""

import json
import random
import time
import uuid
from itertools import chain, count, permutations

from lexifluent import catalog
from lexifluent import practice_stock
from lexifluent import practice_tracks
from lexifluent import word_order


def add_pending(conn) -> None:
    """Keep unfinished builds outside approved stock, e.g. a blind solution awaiting translation review."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS word_order_pending (
            lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id) ON DELETE CASCADE,
            variant TEXT NOT NULL, extras INTEGER NOT NULL,
            model TEXT NOT NULL, reasoning TEXT NOT NULL, prompt_version INTEGER NOT NULL,
            body_json TEXT NOT NULL,
            PRIMARY KEY (lookup_id, variant, extras)
        )
    """)


class _CommaCut:
    """Translate saved block IDs once commas are blocks, e.g. 'thuis,' was block 1 and becomes 1 and 2."""

    def __init__(self, draft: dict) -> None:
        """Cut a stored draft in place, without validating it, so that an odd old exercise cannot stop the app."""

        for extra in draft["extras"]:
            extra["text"] = word_order.without_commas(extra["text"])
        parts = word_order.cut_commas(draft["tiles"])
        new = count()
        self._ids = [[next(new) for _ in part] for part in (*parts, *([extra] for extra in draft["extras"]))]
        draft["tiles"] = list(chain.from_iterable(parts))
        self._draft = word_order.Draft.model_construct(tiles=draft["tiles"])

    def blocks(self, ids: list[int]) -> list[int]:
        """Keep the text that a learner built, e.g. a comma directly behind its former word."""

        return [new for old in ids for new in self._ids[old]]

    def _words(self, ids: list[int]) -> list[int]:
        """Leave the commas out, because their old place says nothing about a changed order."""

        tiles = self._draft.tiles
        return [idx for idx in self.blocks(ids) if idx >= len(tiles) or tiles[idx] != word_order.COMMA]

    def orders(self, orders: list[list[int]]) -> list[list[int]]:
        """Keep the reviewed orders whose commas have a certain place, and always the writer's sentence."""

        return self._draft.punctuate([self._words(order) for order in orders]) or [list(range(len(self._draft.tiles)))]

    def tray(self, ids: list[int]) -> list[int]:
        """Scatter the commas among the saved blocks, so that they do not show which words they followed."""

        tray = self._words(ids)
        for idx in set(self.blocks(ids)).difference(tray):
            tray.insert(random.randrange(len(tray) + 1), idx)
        return tray


def split_commas(conn) -> None:
    """Give commas in saved exercises their own blocks, e.g. in an unfinished round, without preparing it again."""

    def dump(value) -> str:
        """Store readable accents, like the exercises written by Pydantic."""
        return json.dumps(value, ensure_ascii=False)

    for key, body, validation in conn.execute("SELECT id,body_json,validation_json FROM word_order_questions").fetchall():
        draft, verdict = json.loads(body), json.loads(validation)
        cut = _CommaCut(draft)
        verdict["orders"] = cut.orders(verdict["orders"])
        conn.execute("UPDATE word_order_questions SET body_json=?,validation_json=? WHERE id=?", (dump(draft), dump(verdict), key))
        for row in conn.execute("SELECT * FROM word_order_presentations WHERE question_id=?", (key,)).fetchall():
            answer, grade = (json.loads(row[field] or "null") for field in ("answer_json", "grade_json"))
            if grade:
                grade.update({field: cut.blocks(grade[field]) for field in ("solution", "omitted", "excluded")})
            conn.execute("UPDATE word_order_presentations SET tray_json=?,draft_json=?,answer_json=?,grade_json=? WHERE id=?",
                         (dump(cut.tray(json.loads(row["tray_json"]))), dump(cut.blocks(json.loads(row["draft_json"]))),
                          answer and dump(cut.blocks(answer)), grade and dump(grade), row["id"]))
    for key, body in conn.execute("SELECT rowid,body_json FROM word_order_pending").fetchall():
        pending = json.loads(body)
        cut = _CommaCut(pending["draft"])
        if solution := pending.get("solution"):
            solution["orders"] = cut.orders(solution["orders"])
        conn.execute("UPDATE word_order_pending SET body_json=? WHERE rowid=?", (dump(pending), key))


_DROP_PENDING = "DELETE FROM word_order_pending WHERE lookup_id=? AND variant=? AND extras=?"


SCHEMA = """
CREATE TABLE IF NOT EXISTS word_order_questions (
    id INTEGER PRIMARY KEY,
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    extras INTEGER NOT NULL CHECK(extras BETWEEN 0 AND 4),
    pattern TEXT NOT NULL,
    body_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    created_at REAL NOT NULL,
    flagged_at REAL,
    variant TEXT NOT NULL DEFAULT 'words' CHECK(variant IN ('words','phrases'))
);
CREATE INDEX IF NOT EXISTS idx_word_order_lookup ON word_order_questions(lookup_id,extras,flagged_at);
CREATE TABLE IF NOT EXISTS word_order_sessions (
    id TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped')),
    variant TEXT NOT NULL DEFAULT 'words' CHECK(variant IN ('words','phrases'))
);
CREATE TABLE IF NOT EXISTS word_order_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES word_order_sessions(id),
    question_id INTEGER NOT NULL REFERENCES word_order_questions(id),
    ordinal INTEGER NOT NULL,
    tray_json TEXT NOT NULL,
    draft_json TEXT NOT NULL DEFAULT '[]',
    shown_at REAL,
    answered_at REAL,
    elapsed_ms INTEGER,
    answer_json TEXT,
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')),
    grade_json TEXT,
    viewed_at REAL,
    UNIQUE(session_id,ordinal),
    UNIQUE(session_id,question_id)
);
CREATE INDEX IF NOT EXISTS idx_word_order_answered ON word_order_presentations(answered_at);
CREATE INDEX IF NOT EXISTS idx_word_order_presented ON word_order_presentations(question_id);
"""

_PRESENTATION = """
SELECT p.*,q.body_json,q.validation_json,q.flagged_at,q.variant,s.status
FROM word_order_presentations p JOIN word_order_questions q ON q.id=p.question_id
JOIN word_order_sessions s ON s.id=p.session_id
"""


def upgrade(conn) -> None:
    """Keep original questions, drafts and stock in Word order while allowing a second active round."""

    migrated = False
    for table in ("word_order_questions", "word_order_sessions"):
        if "variant" not in {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN variant TEXT NOT NULL DEFAULT 'words' CHECK(variant IN ('words','phrases'))")
            migrated = True
    if migrated:
        conn.execute("DROP INDEX IF EXISTS idx_word_order_active")
        for table in ("word_order_sessions", "word_order_stock"):
            conn.execute(f"UPDATE {table} SET options_json=json_set(options_json,'$.variant','words') "
                         "WHERE json_type(options_json,'$.variant') IS NULL")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_word_order_active ON word_order_sessions(variant) WHERE status='active'")


class WordOrderDb(catalog.Repo):
    """Store block identities and verified solutions, e.g. restarting never reshuffles a draft."""

    def pending(self, opts, policy: dict) -> dict[int, word_order.Pending]:
        """Resume only work from this exact policy, e.g. changing the distractor count starts another bank."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT lookup_id,body_json FROM word_order_pending WHERE variant=:variant AND extras=:extras "
                "AND model=:model AND reasoning=:reasoning AND prompt_version=:prompt_version",
                dict(policy, variant=opts.variant.value, extras=opts.extras))
            return {key: word_order.Pending.model_validate_json(body) for key, body in rows}

    def checkpoint(self, opts, policy: dict, changes: dict[int, word_order.Pending | None]) -> None:
        """Commit a review stage together, e.g. retain solved banks and retire rejected ones before another call."""
        with self._connect() as conn:
            for lookup, pending in changes.items():
                key = (lookup, opts.variant.value, opts.extras)
                if pending is None:
                    conn.execute(_DROP_PENDING, key)
                else:
                    conn.execute("INSERT OR REPLACE INTO word_order_pending "
                                 "(lookup_id,variant,extras,model,reasoning,prompt_version,body_json) VALUES(?,?,?,?,?,?,?)",
                                 (*key, policy["model"], policy["reasoning"], policy["prompt_version"], pending.model_dump_json()))

    def approved(self, opts, policy: dict) -> list[dict]:
        """Prefer unseen approvals and also keep checked examples for a possible later review."""

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT q.*,COUNT(p.shown_at) AS uses FROM word_order_questions q "
                "LEFT JOIN word_order_presentations p ON p.question_id=q.id WHERE q.flagged_at IS NULL "
                "AND q.variant=:variant AND q.extras=:extras AND includes_models(q.model,:model) AND q.reasoning=:reasoning "
                "AND q.prompt_version=:prompt_version GROUP BY q.id ORDER BY uses,q.id DESC",
                {**policy, "extras": opts.extras, "variant": opts.variant.value})
            return [dict(row) for row in rows]

    def cache(self, draft, verdict, target: dict, opts, policy: dict) -> dict:
        """Cache only independently verified bilingual builds linked to their exact vocabulary sighting."""

        draft.check(target["word_id"], opts, language=self.pair.learning)
        verdict.check(draft)
        with self._connect() as conn:
            row = conn.execute("SELECT word_id FROM vocab_lookups WHERE id=?", (target["lookup_id"],)).fetchone()
            if row is None or row[0] != draft.word_id:
                raise ValueError("The source vocabulary identity changed")
            conn.execute(_DROP_PENDING, (target["lookup_id"], opts.variant.value, opts.extras))
            cursor = conn.execute(
                "INSERT INTO word_order_questions(lookup_id,extras,pattern,body_json,validation_json,model,reasoning,"
                "prompt_version,created_at,variant) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (target["lookup_id"], opts.extras, draft.pattern, draft.model_dump_json(), verdict.model_dump_json(),
                 policy["model"], policy["reasoning"], policy["prompt_version"], time.time(), opts.variant.value))
            return dict(conn.execute("SELECT * FROM word_order_questions WHERE id=?", (cursor.lastrowid,)).fetchone())

    def create(self, opts, questions: list[dict], _scheduler: str) -> str:
        """Consume the standby atomically and shuffle the bank once before opening the round."""

        ids = [q["id"] for q in questions]
        if len(ids) != opts.count or len(set(ids)) != opts.count:
            raise ValueError("A sentence builder round requires its exact distinct question count")
        session_id, now = uuid.uuid4().hex, time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            displays = []
            for idx, question_id in enumerate(ids, 1):
                q = conn.execute("SELECT body_json,validation_json FROM word_order_questions WHERE id=? "
                                 "AND extras=? AND variant=? AND flagged_at IS NULL",
                                 (question_id, opts.extras, opts.variant.value)).fetchone()
                if q is None:
                    raise ValueError("A sentence builder question is no longer available")
                draft = word_order.Draft.model_validate_json(q["body_json"])
                verdict = word_order.Verdict.model_validate_json(q["validation_json"])
                tray = list(range(len(draft.bank)))
                random.shuffle(tray)
                # Compare only words, because a solved sentence with a misplaced comma would still give the order away.
                words = draft.words
                slots = [pos for pos, block in enumerate(tray) if block in words]
                accepted = {tuple(block for block in order if block in words) for order in verdict.orders}
                mixed = next(order for order in permutations([tray[pos] for pos in slots]) if order not in accepted)
                for pos, block in zip(slots, mixed, strict=True):
                    tray[pos] = block
                displays.append((session_id, question_id, idx, json.dumps(tray)))
            self.close_rounds(conn, "stopped", opts.variant)
            track = practice_tracks.Track.for_options("word_order", opts)
            practice_stock.StockDb.consume(conn, "word_order", track.stock_key)
            conn.execute("INSERT INTO word_order_sessions(id,options_json,created_at,status,variant) VALUES(?,?,?,'active',?)",
                         (session_id, opts.model_dump_json(), now, opts.variant.value))
            conn.executemany("INSERT INTO word_order_presentations(session_id,question_id,ordinal,tray_json) VALUES(?,?,?,?)", displays)
        return session_id

    def active(self, variant: word_order.Variant = word_order.Variant.WORDS) -> str | None:
        """Read the active round without marking any question shown."""

        with self._connect() as conn:
            row = conn.execute("SELECT id FROM word_order_sessions WHERE status='active' AND variant=?", (variant,)).fetchone()
            return row[0] if row else None

    def resume(self, variant: word_order.Variant = word_order.Variant.WORDS) -> str | None:
        """Resume unfinished feedback as well as untouched questions."""

        with self._connect() as conn:
            row = conn.execute("SELECT s.id FROM word_order_sessions s WHERE s.variant=? AND (s.status='active' OR EXISTS ("
                               "SELECT 1 FROM word_order_presentations p WHERE p.session_id=s.id "
                               "AND p.outcome IN ('correct','wrong') AND p.viewed_at IS NULL)) "
                               "ORDER BY s.status='active' DESC,s.created_at DESC LIMIT 1", (variant,)).fetchone()
            return row[0] if row else None

    def current(self, session_id: str) -> dict | None:
        """Open the next question or resume its unreviewed correction."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(_PRESENTATION + " WHERE p.session_id=? AND q.flagged_at IS NULL AND p.outcome IS NOT 'invalid' "
                               "AND ((s.status='active' AND p.outcome IS NULL) OR (p.answer_json IS NOT NULL AND p.viewed_at IS NULL)) "
                               "ORDER BY p.ordinal LIMIT 1", (session_id,)).fetchone()
            if row is None:
                return None
            conn.execute("UPDATE word_order_presentations SET shown_at=COALESCE(shown_at,?) WHERE id=?", (time.time(), row["id"]))
            return dict(row)

    def save_draft(self, presentation_id: int, blocks: list[int]) -> None:
        """Keep the current arrangement on navigation and restart, e.g. a dragged tile remains in place."""

        with self._connect() as conn:
            conn.execute("UPDATE word_order_presentations SET draft_json=? WHERE id=? AND outcome IS NULL AND shown_at IS NOT NULL",
                         (json.dumps(blocks), presentation_id))

    def answer(self, presentation_id: int, blocks: list[int], elapsed_ms: int, *, valid: bool | None = None) -> dict:
        """Score and save one immutable submission, e.g. valid=True accepts an order that preparation missed."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(_PRESENTATION + " WHERE p.id=?", (presentation_id,)).fetchone()
            if row is None or row["shown_at"] is None or row["flagged_at"] is not None:
                raise ValueError("This sentence builder question is unavailable")
            if row["outcome"] in ("correct", "wrong"):
                return dict(row)
            if row["status"] != "active" or row["outcome"] is not None or elapsed_ms < 0:
                raise ValueError("This sentence builder round has ended")
            draft = word_order.Draft.model_validate_json(row["body_json"])
            verdict = word_order.Verdict.model_validate_json(row["validation_json"])
            new = verdict.leaves_open(draft, blocks)
            if new and valid:
                # One opinion covers this answer only. Stored solutions also serve as corrections, so they need a full audit.
                verdict.orders.append(blocks)
            grade = word_order.grade(draft, verdict, blocks)
            grade.unjudged = new and valid is None
            conn.execute("UPDATE word_order_presentations SET answer_json=?,answered_at=?,elapsed_ms=?,outcome=?,grade_json=? WHERE id=?",
                         (json.dumps(blocks), time.time(), elapsed_ms, "correct" if grade.correct else "wrong",
                          grade.model_dump_json(), presentation_id))
            self.close_rounds(conn, "completed")
            return dict(conn.execute(_PRESENTATION + " WHERE p.id=?", (presentation_id,)).fetchone())

    def viewed(self, presentation_id: int) -> None:
        """Acknowledge feedback only on continuing, so closing the window can resume the correction."""

        with self._connect() as conn:
            conn.execute("UPDATE word_order_presentations SET viewed_at=COALESCE(viewed_at,?) WHERE id=? AND answer_json IS NOT NULL",
                         (time.time(), presentation_id))

    def report(self, presentation_id: int) -> None:
        """Retire a disputed exercise while preserving the learner's effort history."""

        with self._connect() as conn:
            row = conn.execute("SELECT question_id FROM word_order_presentations WHERE id=? AND shown_at IS NOT NULL",
                               (presentation_id,)).fetchone()
            if row:
                conn.execute("UPDATE word_order_questions SET flagged_at=COALESCE(flagged_at,?) WHERE id=?", (time.time(), row[0]))
                conn.execute("UPDATE word_order_presentations SET outcome='invalid' WHERE question_id=?", (row[0],))
                self.close_rounds(conn, "completed")

    @staticmethod
    def close_rounds(conn, status: str, variant: word_order.Variant | None = None) -> None:
        """Complete fully resolved rounds, or stop the old round when explicitly replaced."""

        ready = "" if status == "stopped" else (
            "AND NOT EXISTS (SELECT 1 FROM word_order_presentations p WHERE p.session_id=s.id AND p.outcome IS NULL)")
        conn.execute(f"UPDATE word_order_sessions AS s SET status=?,finished_at=? WHERE s.status='active' "
                     f"AND (? IS NULL OR s.variant=?) {ready}", (status, time.time(), variant, variant))

    def summary(self, session_id: str) -> dict:
        """Supply the shared guided practice and scheduling contracts."""

        with self._connect() as conn:
            return dict(conn.execute(
                "SELECT COUNT(*) AS planned,COUNT(answer_json) AS submitted,COUNT(*) FILTER(WHERE outcome='correct') AS correct,"
                "COUNT(*) FILTER(WHERE outcome='wrong') AS wrong,COUNT(*) FILTER(WHERE outcome='invalid') AS invalid,"
                "COUNT(*) FILTER(WHERE outcome IN ('correct','wrong') AND viewed_at IS NULL) AS unseen "
                "FROM word_order_presentations WHERE session_id=?", (session_id,)).fetchone())

    def results(self, variant: word_order.Variant) -> list[dict]:
        """Read non-disputed scores for grammar selection and date-based progress."""

        with self._connect() as conn:
            rows = conn.execute("SELECT p.answered_at,p.outcome,q.pattern,json_extract(p.grade_json,'$.partial') AS partial "
                                "FROM word_order_presentations p JOIN word_order_questions q ON q.id=p.question_id "
                                "WHERE p.outcome IN ('correct','wrong') AND q.variant=? ORDER BY p.answered_at", (variant,))
            return [dict(row) for row in rows]
