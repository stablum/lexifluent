"""Persist grammar gaps, rounds and independent review cards in the catalog."""

import json
import time
import uuid
from collections import Counter
from typing import NamedTuple

from lexifluent import catalog
from lexifluent import grammar_practice as grammar
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import practice
from lexifluent import practice_round


SCHEMA = """
CREATE TABLE IF NOT EXISTS grammar_questions (
    id INTEGER PRIMARY KEY,
    topic TEXT NOT NULL,
    pattern TEXT NOT NULL,
    prompt TEXT NOT NULL,
    answer TEXT NOT NULL,
    explanation TEXT NOT NULL,
    flagged_at REAL,
    UNIQUE(prompt,answer)
);
CREATE TABLE IF NOT EXISTS grammar_sessions (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    scheduler_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_grammar_active ON grammar_sessions(topic) WHERE status='active';
CREATE TABLE IF NOT EXISTS grammar_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES grammar_sessions(id),
    question_id INTEGER NOT NULL REFERENCES grammar_questions(id),
    ordinal INTEGER NOT NULL,
    shown_at REAL,
    draft_text TEXT NOT NULL DEFAULT '',
    answer_text TEXT,
    answered_at REAL,
    outcome TEXT CHECK(outcome IN ('correct','wrong','invalid')),
    due_at REAL,
    UNIQUE(session_id,ordinal),
    UNIQUE(session_id,question_id),
    CHECK((answer_text IS NULL)=(answered_at IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_grammar_answers ON grammar_presentations(answered_at) WHERE answered_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_grammar_question_uses ON grammar_presentations(question_id);
CREATE TABLE IF NOT EXISTS grammar_states (
    question_id INTEGER PRIMARY KEY REFERENCES grammar_questions(id),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS grammar_retries (
    prompt TEXT PRIMARY KEY,
    last_at REAL NOT NULL
);
"""

_PRESENTATION = """
SELECT p.*,q.topic,q.pattern,q.prompt,q.answer,q.explanation,q.translation,q.model,s.status,s.scheduler_json
FROM grammar_presentations p JOIN grammar_questions q ON q.id=p.question_id
JOIN grammar_sessions s ON s.id=p.session_id
"""


def add_generated(conn) -> None:
    """Hold gaps written by AI beside the built-in ones, e.g. with the translation that settles their meaning."""

    columns = {row["name"] for row in conn.execute("PRAGMA table_info(grammar_questions)")}
    if "translation" not in columns:
        for column in ("translation TEXT NOT NULL DEFAULT ''", "model TEXT NOT NULL DEFAULT ''",
                       "prompt_version INTEGER NOT NULL DEFAULT 0"):
            conn.execute(f"ALTER TABLE grammar_questions ADD COLUMN {column}")


def seed(conn, pair: language_pairs.LanguagePair) -> None:
    """Keep local prompts and solutions stable across catalog restarts, and give earlier gaps their translation."""

    conn.executemany(
        "INSERT INTO grammar_questions(topic,pattern,prompt,answer,explanation,translation) VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(prompt,answer) DO UPDATE SET translation=excluded.translation WHERE translation<>excluded.translation",
        [(topic, gap.pattern, gap.text, gap.answer, gap.explanation, gap.translation) for topic, gap in grammar.built_in(pair)])


class Material(NamedTuple):
    """Tell a writer what exists and what goes wrong, e.g. eight article gaps and a missed 'auf'."""

    made: Counter
    missed: Counter
    recent: list[str]
    corrections: list[dict]


class GrammarDb(catalog.Repo):
    """Manage stored gaps, round scope, answer transactions and topic-level progress."""

    def active(self, topic: str = "") -> str | None:
        """Resume a scope independently, for example a focused round beside a mixed draft."""

        with self._connect() as conn:
            row = conn.execute("SELECT id FROM grammar_sessions WHERE topic=? AND status='active'", (topic,)).fetchone()
            return row[0] if row else None

    def has_history(self) -> bool:
        """Enable reminders for learners who use grammar before capturing vocabulary."""

        with self._connect() as conn:
            return bool(conn.execute("SELECT EXISTS(SELECT 1 FROM grammar_sessions)").fetchone()[0])

    def _mistakes(self, conn) -> list[dict]:
        """Rank topics from recent valid translations without changing their grades."""

        rows = conn.execute(
            "SELECT p.question_id,p.grade_json FROM sentence_presentations p "
            "JOIN sentence_questions q ON q.id=p.question_id WHERE p.outcome='wrong' "
            "AND p.grade_json IS NOT NULL AND q.direction='to_learning' AND q.flagged_at IS NULL "
            "ORDER BY p.answered_at DESC,p.id DESC LIMIT 60")
        grades = [(row["question_id"], json.loads(row["grade_json"])) for row in rows]
        return [{"question_id": ident, "targets": grammar.targets(grade, self.pair.learning),
                 "corrections": grammar.corrections(grade, self.pair.learning)} for ident, grade in grades]

    def _plan(self, conn, opts: grammar.Options, focus: grammar.Target | None, now: float) -> tuple[list[int], int]:
        """Choose a round and count its gaps that no other open round holds, e.g. to decide if more must be written."""

        rows = [dict(row) for row in conn.execute("""
            SELECT q.id,q.topic,q.pattern,s.due_at,
                   EXISTS(SELECT 1 FROM grammar_presentations p2 JOIN grammar_sessions s2 ON s2.id=p2.session_id
                          WHERE p2.question_id=q.id AND p2.outcome IS NULL AND s2.status='active' AND s2.topic<>?) AS reserved,
                   MAX(COALESCE(r.last_at,0),COALESCE(MAX(COALESCE(p.answered_at,p.shown_at)),0)) AS last_seen
            FROM grammar_questions q LEFT JOIN grammar_states s ON s.question_id=q.id
            LEFT JOIN grammar_presentations p ON p.question_id=q.id
            LEFT JOIN grammar_retries r ON r.prompt=q.prompt
            WHERE q.flagged_at IS NULL GROUP BY q.id
        """, (opts.topic,))]
        chosen = grammar.plan(rows, opts, self._mistakes(conn), now=now, focus=focus)
        reserved = {row["id"] for row in rows if row["reserved"]}
        return chosen, len(set(chosen) - reserved)

    def ready(self, opts: grammar.Options) -> int:
        """Count the gaps a new round could use now, e.g. three of five after a day of practice."""

        with self._connect() as conn:
            return self._plan(conn, opts, None, time.time())[1]

    def material(self) -> Material:
        """Summarize stored gaps and recent mistakes for the next batch."""

        with self._connect() as conn:
            rows = conn.execute("SELECT topic,prompt FROM grammar_questions ORDER BY id DESC").fetchall()
            mistakes = self._mistakes(conn)
        missed = Counter(target.topic for row in mistakes for target in row["targets"])
        return Material(made=Counter(row["topic"] for row in rows), missed=missed, recent=[row["prompt"] for row in rows],
                        corrections=[item for row in mistakes for item in row["corrections"]])

    def add(self, gaps: list[tuple[str, grammar.Gap]], *, model: str, version: int) -> int:
        """Store checked gaps by topic and report how many are new, e.g. a repeated sentence adds nothing."""

        with self._connect() as conn:
            before = conn.total_changes
            conn.executemany(
                "INSERT OR IGNORE INTO grammar_questions(topic,pattern,prompt,answer,explanation,translation,model,prompt_version) "
                "VALUES(?,?,?,?,?,?,?,?)",
                [(topic, gap.pattern, gap.text, gap.answer, gap.explanation, gap.translation, model, version) for topic, gap in gaps])
            return conn.total_changes - before

    def start(self, opts: grammar.Options, *, focus: grammar.Target | None = None, require_full: bool = False) -> str | None:
        """Publish a complete plan before replacing the old round in the same scope."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = time.time()
            questions, _ = self._plan(conn, opts, focus, now)
            if not questions:
                return None
            if require_full and len(questions) < opts.count:
                message = i18n.tr('Only {count} grammar exercises are ready. Choose a smaller round or enable early review.',
                                  count=len(questions))
                raise practice_round.NothingToPractice("not_enough", message)
            conn.execute("UPDATE grammar_sessions SET status='stopped',finished_at=? WHERE topic=? AND status='active'",
                         (now, opts.topic))
            session = uuid.uuid4().hex
            conn.execute("INSERT INTO grammar_sessions(id,topic,scheduler_json,created_at,status) VALUES(?,?,?,?,'active')",
                         (session, opts.topic, practice.ReviewPolicy().document(), now))
            conn.executemany("INSERT INTO grammar_presentations(session_id,question_id,ordinal) VALUES(?,?,?)",
                             [(session, question, idx) for idx, question in enumerate(questions, 1)])
            return session

    def current(self, session: str) -> dict | None:
        """Expose the next unresolved gap only when its page opens."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(_PRESENTATION + " WHERE p.session_id=? AND s.status='active' "
                               "AND p.outcome IS NULL ORDER BY p.ordinal LIMIT 1", (session,)).fetchone()
            if row is None:
                return None
            conn.execute("UPDATE grammar_presentations SET shown_at=? WHERE id=? AND shown_at IS NULL", (time.time(), row["id"]))
            return dict(row)

    def save_draft(self, ident: int, text: str) -> None:
        """Keep unfinished typing through navigation or app restart."""

        with self._connect() as conn:
            conn.execute("UPDATE grammar_presentations SET draft_text=? WHERE id=? AND shown_at IS NOT NULL "
                         "AND outcome IS NULL AND session_id IN (SELECT id FROM grammar_sessions WHERE status='active')",
                         (text[:2000], ident))

    def submit(self, ident: int, answer: str, elapsed_ms: int) -> dict:
        """Grade locally and update the gap's independent FSRS card exactly once."""

        answer = answer.strip()
        if not 1 <= len(answer) <= 2000 or elapsed_ms < 0:
            raise ValueError("Invalid grammar answer")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(_PRESENTATION + " WHERE p.id=?", (ident,)).fetchone()
            if row is None or row["shown_at"] is None:
                raise ValueError("This grammar gap has not been presented")
            if row["outcome"] is not None:
                return dict(row)
            if row["status"] != "active":
                raise ValueError("This grammar round has ended")
            question = row["question_id"]
            state = conn.execute("SELECT card_json FROM grammar_states WHERE question_id=?", (question,)).fetchone()
            now = time.time()
            correct = practice.recall_key(answer) == practice.recall_key(row["answer"])
            card = state[0] if state else practice.ReviewPolicy.new_card(question, now)
            review = practice.ReviewPolicy(row["scheduler_json"]).answer(
                card, correct=correct, unsure=False, now=now, elapsed_ms=elapsed_ms)
            conn.execute("INSERT INTO grammar_states VALUES(?,?,?) ON CONFLICT(question_id) DO UPDATE SET "
                         "card_json=excluded.card_json,due_at=excluded.due_at", (question, review["after_json"], review["due_at"]))
            conn.execute("UPDATE grammar_presentations SET answer_text=?,draft_text='',answered_at=?,outcome=?,due_at=? WHERE id=?",
                         (answer, now, "correct" if correct else "wrong", review["due_at"], ident))
            self._complete(conn, now)
            return dict(conn.execute(_PRESENTATION + " WHERE p.id=?", (ident,)).fetchone())

    def flag(self, ident: int) -> None:
        """Quarantine the gap and remove its schedule while retaining submitted effort."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT question_id FROM grammar_presentations WHERE id=? AND shown_at IS NOT NULL", (ident,)).fetchone()
            if row is None:
                raise ValueError("This grammar gap has not been presented")
            question = row["question_id"]
            conn.execute("UPDATE grammar_questions SET flagged_at=? WHERE id=?", (time.time(), question))
            conn.execute("UPDATE grammar_presentations SET outcome='invalid' WHERE question_id=?", (question,))
            conn.execute("DELETE FROM grammar_states WHERE question_id=?", (question,))
            self._complete(conn, time.time())

    @staticmethod
    def _complete(conn, now: float) -> None:
        """Close resolved rounds even if the learner leaves on the final correction."""

        conn.execute("UPDATE grammar_sessions SET status='completed',finished_at=? WHERE status='active' AND NOT EXISTS "
                     "(SELECT 1 FROM grammar_presentations WHERE session_id=grammar_sessions.id AND outcome IS NULL)", (now,))

    @staticmethod
    def _summary(conn, session: str) -> dict:
        """Count only submitted answers and resolved gaps in a round."""

        return dict(conn.execute("""
            SELECT COUNT(*) AS planned,COUNT(answered_at) AS submitted,
                   COUNT(*) FILTER(WHERE outcome='correct') AS correct,
                   COUNT(*) FILTER(WHERE outcome='wrong') AS wrong,
                   COUNT(*) FILTER(WHERE outcome='invalid') AS invalid
            FROM grammar_presentations WHERE session_id=?
        """, (session,)).fetchone())

    def summary(self, session: str) -> dict:
        """Read a round for its progress header or a guided checkpoint."""

        with self._connect() as conn:
            return self._summary(conn, session)

    def finish(self, session: str) -> dict:
        """Finish a fully resolved round or save a partial round's actual results."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            result = self._summary(conn, session)
            complete = result["planned"] == result["correct"] + result["wrong"] + result["invalid"]
            conn.execute("UPDATE grammar_sessions SET status=?,finished_at=? WHERE id=? AND status='active'",
                         ("completed" if complete else "stopped", time.time(), session))
            return result

    def progress(self) -> list[dict]:
        """Return topic accuracy, new gaps and independent due counts."""

        with self._connect() as conn:
            rows = conn.execute("""
                WITH answers AS (
                    SELECT question_id,COUNT(*) AS answers,SUM(outcome='correct') AS correct
                    FROM grammar_presentations WHERE outcome IN ('correct','wrong') GROUP BY question_id
                )
                SELECT q.topic,COALESCE(SUM(a.answers),0) AS answers,COALESCE(SUM(a.correct),0) AS correct,
                       COUNT(*) FILTER(WHERE s.due_at IS NOT NULL AND s.due_at<=?) AS due,
                       COUNT(*) FILTER(WHERE s.due_at IS NULL) AS new,MIN(s.due_at) AS next_due
                FROM grammar_questions q LEFT JOIN grammar_states s ON s.question_id=q.id
                LEFT JOIN answers a ON a.question_id=q.id WHERE q.flagged_at IS NULL GROUP BY q.topic
            """, (time.time(),))
            return [dict(row) for row in rows]
