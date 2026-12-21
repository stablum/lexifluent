"""Relational practice history and transactional review state in the vocabulary catalog.

Example: planned questions do not count as presentations until `practice_current()` displays them.
"""

from __future__ import annotations

import json
import time
import uuid

from lexifluent import vocabulary_db


_RECALL_COLUMNS = {
    "practice_sessions": {
        "typed": "INTEGER NOT NULL DEFAULT 0 CHECK(typed=0 OR (typed=1 AND direction='to_learning'))",
    },
    "practice_presentations": {
        "answer_text": "TEXT CHECK(answer_text IS NULL OR LENGTH(TRIM(answer_text)) BETWEEN 1 AND 2000)",
        "draft_text": "TEXT NOT NULL DEFAULT '' CHECK(LENGTH(draft_text)<=2000)",
    },
}

# Add the same constraints to new and existing catalogs.
_SESSION_RECALL, _PRESENTATION_RECALL = (
    ",\n    ".join(f"{name} {decl}" for name, decl in columns.items()) for columns in _RECALL_COLUMNS.values()
)
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS practice_questions (
    id INTEGER PRIMARY KEY,
    lookup_id INTEGER NOT NULL REFERENCES vocab_lookups(id),
    direction TEXT NOT NULL CHECK(direction IN ('to_reference','to_learning','sound_alike')),
    body_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    model TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    created_at REAL NOT NULL,
    flagged_at REAL
);
CREATE INDEX IF NOT EXISTS idx_practice_questions ON practice_questions(lookup_id,direction,flagged_at);
CREATE TABLE IF NOT EXISTS practice_sessions (
    id TEXT PRIMARY KEY,
    direction TEXT NOT NULL CHECK(direction IN ('to_reference','to_learning','sound_alike')),
    requested_count INTEGER NOT NULL CHECK(requested_count BETWEEN 1 AND 50),
    include_early INTEGER NOT NULL CHECK(include_early IN (0,1)),
    created_at REAL NOT NULL,
    finished_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped')),
    scheduler_json TEXT NOT NULL,
    {_SESSION_RECALL}
);
CREATE TABLE IF NOT EXISTS practice_presentations (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES practice_sessions(id),
    question_id INTEGER NOT NULL REFERENCES practice_questions(id),
    ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
    choices_json TEXT NOT NULL,
    correct_idx INTEGER NOT NULL CHECK(correct_idx BETWEEN 0 AND 2),
    shown_at REAL,
    answered_at REAL,
    selected_idx INTEGER CHECK(selected_idx BETWEEN 0 AND 2),
    {_PRESENTATION_RECALL},
    elapsed_ms INTEGER CHECK(elapsed_ms >= 0),
    unsure INTEGER CHECK(unsure IN (0,1)),
    outcome TEXT CHECK(outcome IN ('correct','wrong','skipped','invalid')),
    rating INTEGER CHECK(rating BETWEEN 1 AND 4),
    recall REAL CHECK(recall BETWEEN 0 AND 1),
    due_at REAL,
    before_json TEXT,
    after_json TEXT,
    log_json TEXT,
    UNIQUE(session_id,ordinal)
);
CREATE INDEX IF NOT EXISTS idx_practice_presentations_question ON practice_presentations(question_id);
CREATE INDEX IF NOT EXISTS idx_practice_presentations_date ON practice_presentations(shown_at);
CREATE TABLE IF NOT EXISTS practice_states (
    word_id INTEGER NOT NULL REFERENCES vocab_words(id),
    direction TEXT NOT NULL CHECK(direction IN ('to_reference','to_learning','sound_alike')),
    card_json TEXT NOT NULL,
    due_at REAL NOT NULL,
    PRIMARY KEY(word_id,direction)
);
"""

PRESENTATION = """
SELECT p.*,q.body_json,q.lookup_id,l.word_id,s.direction,s.status,s.scheduler_json,s.requested_count,s.typed
FROM practice_presentations p JOIN practice_questions q ON q.id=p.question_id
JOIN vocab_lookups l ON l.id=q.lookup_id JOIN practice_sessions s ON s.id=p.session_id
"""

# The track keys match practice_tracks.Track; answer expressions require durable submission evidence.
_DAY_SOURCES = (
    ('practice', "'practice:' || s.direction", 'COALESCE(p.answer_text,p.selected_idx)'),
    ('verb', "CASE s.variant WHEN 'forms' THEN 'verb:forms' ELSE 'verb' END", 'p.answer_text'),
    ('sentence', "'sentence:' || s.direction", 'p.answer_text'),
    ('word_order', "CASE s.variant WHEN 'phrases' THEN 'word_order:phrases' ELSE 'word_order' END", 'p.answer_json'),
    ('comprehension', "'comprehension:' || s.direction", 'p.answer_text'),
    ('grammar', "'grammar'", 'p.answer_text'),
)

# Reuse the grading evidence exposed by each exercise's own progress page.
_PARTIAL = {
    'sentence': ("NULL", "json_extract(p.grade_json,'$.corrected')"),
    'word_order': ("json_extract(p.grade_json,'$.partial')", "NULL"),
    'comprehension': ("p.score", "NULL"),
}


def upgrade(conn) -> None:
    """Keep earlier choice rounds intact while adding typed submissions and drafts."""

    for table, columns in _RECALL_COLUMNS.items():
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for column, decl in columns.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    conn.execute("DROP INDEX IF EXISTS idx_practice_answers")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_practice_submissions ON practice_presentations(answered_at) "
                 "WHERE answered_at IS NOT NULL AND COALESCE(answer_text,selected_idx) IS NOT NULL")


class PracticeDbMixin:
    """Keep immutable question/answer evidence alongside a rebuildable scheduling cache."""

    def practice_has_candidates(self) -> bool:
        """Check eligibility without loading the scheduler; e.g. avoid reminders before any Dutch words are saved."""

        with self._connect() as conn:
            return bool(conn.execute(f"SELECT EXISTS(SELECT 1 {vocabulary_db.READY_LOOKUPS})").fetchone()[0])

    def practice_last_answer(self, until: float) -> float | None:
        """Use the answer index for cheap reminder checks; e.g. reporting an unanswered question is not practice."""

        with self._connect() as conn:
            row = conn.execute("SELECT MAX(stamp) FROM (SELECT (SELECT answered_at FROM practice_presentations "
                               "WHERE answered_at IS NOT NULL AND COALESCE(answer_text,selected_idx) IS NOT NULL AND answered_at<=? "
                               "ORDER BY answered_at DESC LIMIT 1) AS stamp UNION ALL "
                               "SELECT (SELECT answered_at FROM verb_presentations WHERE answered_at IS NOT NULL "
                               "AND answer_text IS NOT NULL AND answered_at<=? ORDER BY answered_at DESC LIMIT 1) UNION ALL "
                               "SELECT (SELECT answered_at FROM sentence_presentations WHERE answered_at IS NOT NULL "
                               "AND answer_text IS NOT NULL AND answered_at<=? ORDER BY answered_at DESC LIMIT 1) UNION ALL "
                               "SELECT (SELECT answered_at FROM comprehension_presentations WHERE answer_text IS NOT NULL "
                               "AND answered_at<=? ORDER BY answered_at DESC LIMIT 1) UNION ALL "
                               "SELECT (SELECT answered_at FROM word_order_presentations WHERE answer_json IS NOT NULL "
                               "AND answered_at<=? ORDER BY answered_at DESC LIMIT 1) UNION ALL "
                               "SELECT (SELECT answered_at FROM grammar_presentations WHERE answered_at<=? "
                               "ORDER BY answered_at DESC LIMIT 1))",
                               (until,) * 6).fetchone()
        return row[0]

    def practice_activity_rows(self, since: float, until: float) -> list[dict]:
        """Read real answer events in a bounded interval; e.g. seven days for a reminder's chart."""

        with self._connect() as conn:
            rows = conn.execute("SELECT p.answered_at,p.selected_idx,p.answer_text,p.outcome,s.direction,l.word_id,NULL AS word_ids_json "
                                "FROM practice_presentations p JOIN practice_sessions s ON s.id=p.session_id "
                                "JOIN practice_questions q ON q.id=p.question_id JOIN vocab_lookups l ON l.id=q.lookup_id "
                                "WHERE p.answered_at IS NOT NULL AND COALESCE(p.answer_text,p.selected_idx) IS NOT NULL "
                                "AND p.answered_at>=? AND p.answered_at<=? UNION ALL "
                                "SELECT p.answered_at,NULL,p.answer_text,p.outcome,"
                                "CASE s.variant WHEN 'forms' THEN 'verb_forms' ELSE 'verbs' END,t.verb_id,NULL "
                                "FROM verb_presentations p JOIN verb_questions q ON q.id=p.question_id "
                                "JOIN verb_sessions s ON s.id=p.session_id "
                                "JOIN verb_targets t ON t.id=q.target_id WHERE p.answer_text IS NOT NULL "
                                "AND p.answered_at>=? AND p.answered_at<=? UNION ALL "
                                "SELECT p.answered_at,NULL,p.answer_text,p.outcome,'sentence_'||q.direction,q.anchor_word_id,"
                                "(SELECT json_group_array(l.word_id) FROM sentence_question_words w "
                                "JOIN vocab_lookups l ON l.id=w.lookup_id WHERE w.question_id=q.id) "
                                "FROM sentence_presentations p JOIN sentence_questions q ON q.id=p.question_id "
                                "WHERE p.answer_text IS NOT NULL AND p.answered_at>=? AND p.answered_at<=? UNION ALL "
                                "SELECT p.answered_at,p.selected_idx,p.answer_text,p.outcome,'comprehension_'||s.direction,0,"
                                "json_extract(q.body_json,'$.word_ids') FROM comprehension_presentations p "
                                "JOIN comprehension_sessions s ON s.id=p.session_id JOIN comprehension_questions q ON q.id=p.question_id "
                                "WHERE p.answer_text IS NOT NULL AND p.answered_at>=? AND p.answered_at<=? UNION ALL "
                                "SELECT p.answered_at,NULL,p.answer_json,p.outcome,"
                                "CASE q.variant WHEN 'phrases' THEN 'phrase_order' ELSE 'word_order' END,l.word_id,NULL "
                                "FROM word_order_presentations p JOIN word_order_questions q ON q.id=p.question_id "
                                "JOIN vocab_lookups l ON l.id=q.lookup_id WHERE p.answer_json IS NOT NULL "
                                "AND p.answered_at>=? AND p.answered_at<=? UNION ALL "
                                "SELECT p.answered_at,NULL,p.answer_text,p.outcome,'grammar',0,'[]' "
                                "FROM grammar_presentations p WHERE p.answered_at BETWEEN ? AND ? ORDER BY answered_at",
                                (since, until) * 6)
            return [dict(row) for row in rows]

    def practice_day_states(self, since: float, until: float) -> dict[str, int]:
        """Count finished rounds by attempted track; e.g. answers in an early stop contribute zero completions."""

        events = '\nUNION ALL\n'.join(f"""
            SELECT {track} AS track, 0 AS completed
            FROM {kind}_presentations p JOIN {kind}_sessions s ON s.id=p.session_id
            WHERE p.answered_at BETWEEN :since AND :until AND {answer} IS NOT NULL
            UNION ALL
            SELECT {track}, 1 FROM {kind}_sessions s
            WHERE s.finished_at BETWEEN :since AND :until AND s.status='completed'
              AND EXISTS(SELECT 1 FROM {kind}_presentations p
                         WHERE p.session_id=s.id AND {answer} IS NOT NULL)
        """ for kind, track, answer in _DAY_SOURCES)
        with self._connect() as conn:
            rows = conn.execute(f"SELECT track, SUM(completed) FROM ({events}) GROUP BY track",
                                {'since': since, 'until': until})
            return dict(rows)

    def practice_score_rows(self, until: float) -> list[dict]:
        """Return one row per graded submission; e.g. an assessed vocabulary word adds no second answer."""

        queries = []
        for kind, track, answer in _DAY_SOURCES:
            partial, corrected = _PARTIAL.get(kind, ("NULL", "NULL"))
            queries.append(f"""
                SELECT p.answered_at, {track} AS track, p.outcome, {answer} AS answer,
                       {partial} AS partial, {corrected} AS corrected
                FROM {kind}_presentations p JOIN {kind}_sessions s ON s.id=p.session_id
                WHERE p.answered_at <= :until AND {answer} IS NOT NULL
                  AND p.outcome IN ('correct', 'wrong')
            """)
        with self._connect() as conn:
            rows = conn.execute("\nUNION ALL\n".join(queries), {'until': until})
            return [dict(row) for row in rows]

    def practice_cached(self, lookup_ids: list[int], direction: str, policy: dict) -> dict[int, list[dict]]:
        """Read a whole selection together, e.g. get prior forms and least-used variants in one snapshot."""

        params = dict(policy, lookup_ids=json.dumps(lookup_ids), direction=direction)
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT q.*,COUNT(p.shown_at) AS uses FROM practice_questions q
                LEFT JOIN practice_presentations p ON p.question_id=q.id
                WHERE q.lookup_id IN (SELECT value FROM json_each(:lookup_ids)) AND q.direction=:direction
                AND q.prompt_version=:prompt_version AND includes_models(q.model,:model) AND q.reasoning=:reasoning
                AND q.flagged_at IS NULL GROUP BY q.id ORDER BY uses,q.id DESC
            """, params)
            pools = {key: [] for key in lookup_ids}
            for row in rows:
                pools[row["lookup_id"]].append(dict(row))
            return pools

    def practice_refill_rows(self, direction: str) -> list[dict]:
        """Find the quiz being replaced, including its unanswered current question and answered word IDs."""

        with self._connect() as conn:
            rows = conn.execute("""
                SELECT q.*, s.id AS round_id, l.word_id, p.outcome,
                       COALESCE(p.answer_text,p.selected_idx) IS NOT NULL AS submitted
                FROM practice_presentations p JOIN practice_sessions s ON s.id=p.session_id
                JOIN practice_questions q ON q.id=p.question_id JOIN vocab_lookups l ON l.id=q.lookup_id
                WHERE s.direction=? AND s.status='active'
                  AND EXISTS(SELECT 1 FROM practice_presentations v WHERE v.session_id=s.id AND v.shown_at IS NOT NULL)
                ORDER BY p.ordinal
            """, (direction,))
            return [dict(row) for row in rows]

    def practice_cache(self, items: list[dict]) -> dict[int, dict]:
        """Commit each reviewed batch together, e.g. six new forms need only one write transaction."""

        if not items:
            return {}
        sql = """
            INSERT INTO practice_questions
            (lookup_id,direction,body_json,validation_json,model,reasoning,prompt_version,created_at)
            VALUES(:lookup_id,:direction,:body_json,:validation_json,:model,:reasoning,:prompt_version,:created_at)
            RETURNING *
        """
        with self._connect() as conn:
            saved = {}
            for item in items:
                row = conn.execute(sql, dict(item, created_at=time.time())).fetchone()
                saved[row["lookup_id"]] = dict(row)
            return saved

    def practice_create(self, opts: dict, questions: list[dict], scheduler_json: str) -> str:
        """Create a complete round atomically; e.g. an API error never leaves half a playable round."""

        if len(questions) != opts["count"]:
            raise ValueError("A word-quiz round must contain its requested number of approved questions")
        session_id = uuid.uuid4().hex
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE practice_sessions SET status='stopped',finished_at=? WHERE status='active' AND direction=?",
                         (time.time(), opts["direction"]))
            self._practice_consume_stock(conn, "practice", opts["direction"])
            conn.execute("INSERT INTO practice_sessions "
                         "(id,direction,requested_count,include_early,created_at,status,scheduler_json,typed) VALUES(?,?,?,?,?,?,?,?)",
                         (session_id, opts["direction"], opts["count"], int(opts["include_early"]),
                          time.time(), "active", scheduler_json, int(opts.get("typed", False))))
            for idx, row in enumerate(questions, 1):
                conn.execute("INSERT INTO practice_presentations "
                             "(session_id,question_id,ordinal,choices_json,correct_idx) VALUES(?,?,?,?,?)",
                             (session_id, row["id"], idx, json.dumps(row["choices"], ensure_ascii=False), row["correct_idx"]))
        return session_id

    @staticmethod
    def _practice_row(row) -> dict | None:
        """Decode a stored presentation in one place; e.g. retain exactly the choices originally displayed."""

        if row is None:
            return None
        result = dict(row)
        result["content"] = json.loads(result.pop("body_json"))
        result["choices"] = json.loads(result.pop("choices_json"))
        return result

    def practice_active(self, direction: str | None = None) -> str | None:
        """Find a resumable round without altering it; e.g. the app closed between questions."""

        with self._connect() as conn:
            row = conn.execute("SELECT id FROM practice_sessions WHERE status='active' AND (? IS NULL OR direction=?) "
                               "ORDER BY created_at DESC LIMIT 1", (direction, direction)).fetchone()
            return row[0] if row else None

    def practice_current(self, session_id: str) -> dict | None:
        """Count a question only when shown and preserve its first display time; e.g. resume after a crash."""

        from lexifluent import practice

        query = (PRESENTATION + " WHERE p.session_id=? AND p.outcome IS NULL "
                 "AND s.status='active' ORDER BY p.ordinal LIMIT 1")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            skipped = False
            while row := conn.execute(query, (session_id,)).fetchone():
                current = self._practice_row(row)
                try:
                    choices = practice.display_choices(current["choices"], self.pair, practice.Direction(current["direction"]))
                except ValueError:
                    # A saved set can only be offered if its visible choices still pass local checks.
                    conn.execute("UPDATE practice_presentations SET outcome='invalid' WHERE id=?", (row["id"],))
                    skipped = True
                    continue
                display = row["choices_json"] if choices == current["choices"] else json.dumps(choices, ensure_ascii=False)
                current["choices"] = choices
                current["shown_at"] = row["shown_at"] if row["shown_at"] is not None else time.time()
                conn.execute("UPDATE practice_presentations SET shown_at=?,choices_json=? WHERE id=?",
                             (current["shown_at"], display, row["id"]))
                return current
            if skipped:
                self._practice_complete(conn)
            return None

    @staticmethod
    def _practice_state(conn, row: dict, result: dict) -> None:
        """Update the derived schedule in the answer transaction; e.g. simultaneous players cannot lose reviews."""

        conn.execute("INSERT INTO practice_states VALUES(?,?,?,?) ON CONFLICT(word_id,direction) "
                     "DO UPDATE SET card_json=excluded.card_json,due_at=excluded.due_at",
                     (row["word_id"], row["direction"], result["after_json"], result["due_at"]))

    @staticmethod
    def _practice_complete(conn) -> None:
        """Finish rounds when their last item is resolved; e.g. closing on final feedback still leaves a completed result."""

        conn.execute("UPDATE practice_sessions SET status='completed',finished_at=? WHERE status='active' "
                     "AND NOT EXISTS(SELECT 1 FROM practice_presentations p "
                     "WHERE p.session_id=practice_sessions.id AND p.outcome IS NULL)", (time.time(),))

    def practice_save_draft(self, presentation_id: int, text: str) -> None:
        """Restore unfinished typed recall, e.g. switching modes cannot overwrite a submitted answer."""

        with self._connect() as conn:
            conn.execute("UPDATE practice_presentations SET draft_text=? WHERE id=? AND shown_at IS NOT NULL AND outcome IS NULL "
                         "AND session_id IN (SELECT id FROM practice_sessions WHERE typed=1 AND status='active')",
                         (text, presentation_id))

    def practice_answer(self, presentation_id: int, choice: int | str, unsure: bool, elapsed_ms: int) -> dict:
        """Commit one answer and its FSRS state together; e.g. duplicate button signals are idempotent."""

        from lexifluent import practice

        typed = isinstance(choice, str)
        if typed:
            choice = choice.strip()
        valid = 1 <= len(choice) <= 2000 if typed else type(choice) is int and choice in range(3)
        if not valid or type(elapsed_ms) is not int or elapsed_ms < 0:
            raise ValueError("Invalid practice answer")
        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(PRESENTATION + " WHERE p.id=?", (presentation_id,)).fetchone()
            if row is None or row["shown_at"] is None:
                raise ValueError("This question has not been presented")
            if bool(row["typed"]) != typed:
                raise ValueError("This answer does not match the round format")
            if row["outcome"] is not None:
                return self._practice_row(row)
            if row["status"] != "active":
                raise ValueError("This practice round has ended")
            state = conn.execute("SELECT card_json FROM practice_states WHERE word_id=? AND direction=?",
                                 (row["word_id"], row["direction"])).fetchone()
            answer_text = choice if typed else None
            selected_idx = None if typed else choice
            correct = (practice.recall_key(choice) == practice.recall_key(json.loads(row["body_json"])["answer"])
                       if typed else selected_idx == row["correct_idx"])
            card_id = practice.ReviewPolicy.word_card_id(row["word_id"], row["direction"])
            card_json = state[0] if state else practice.ReviewPolicy.new_card(card_id, now)
            result = practice.ReviewPolicy(row["scheduler_json"]).answer(
                card_json, correct=correct, unsure=bool(unsure), now=now, elapsed_ms=elapsed_ms)
            self._practice_state(conn, row, result)
            conn.execute("UPDATE practice_presentations SET answered_at=?,selected_idx=?,answer_text=?,draft_text='',elapsed_ms=?,unsure=?,"
                         "outcome=?,rating=?,recall=?,due_at=?,before_json=?,after_json=?,log_json=? WHERE id=?",
                         (now, selected_idx, answer_text, elapsed_ms, int(unsure), "correct" if correct else "wrong", result["rating"],
                          result["recall"], result["due_at"], result["before_json"], result["after_json"],
                          result["log_json"], presentation_id))
            self._practice_complete(conn)
            completed = conn.execute(PRESENTATION + " WHERE p.id=?", (presentation_id,)).fetchone()
            self._accretion_mistake(conn, "quiz", dict(completed))
            return self._practice_row(completed)

    def practice_flag(self, presentation_id: int) -> None:
        """Quarantine an unclear question and remove its grading influence; e.g. report an AI synonym error."""

        from lexifluent import practice

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(PRESENTATION + " WHERE p.id=?", (presentation_id,)).fetchone()
            if row is None or row["shown_at"] is None:
                raise ValueError("This question has not been presented")
            conn.execute("UPDATE practice_questions SET flagged_at=? WHERE id=?", (time.time(), row["question_id"]))
            # Every use of a defective question is excluded, preserving the original answer evidence.
            conn.execute("UPDATE practice_presentations SET outcome='invalid',"
                         "answered_at=CASE WHEN shown_at IS NOT NULL THEN COALESCE(answered_at,?) ELSE answered_at END "
                         "WHERE question_id=?", (time.time(), row["question_id"]))
            self._word_replay(conn, row["word_id"], row["direction"])
            self._accretion_unlink(conn, "quiz", row["question_id"])
            self._practice_complete(conn)

    def practice_finish(self, session_id: str) -> dict:
        """Finish or stop without inventing answers for unseen terms; e.g. end a round early."""

        with self._connect() as conn:
            remaining = conn.execute("SELECT COUNT(*) FROM practice_presentations WHERE session_id=? AND outcome IS NULL",
                                     (session_id,)).fetchone()[0]
            conn.execute("UPDATE practice_sessions SET status=?,finished_at=? WHERE id=? AND status='active'",
                         ("stopped" if remaining else "completed", time.time(), session_id))
        return self.practice_summary(session_id)

    def practice_summary(self, session_id: str) -> dict:
        """Derive results from actual presentations; e.g. skipped/invalid items never count as failures."""

        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS planned,COUNT(shown_at) AS shown,"
                               "COALESCE(SUM(outcome='correct'),0) AS correct,COALESCE(SUM(outcome='wrong'),0) AS wrong,"
                               "COALESCE(SUM(outcome='invalid'),0) AS invalid FROM practice_presentations WHERE session_id=?",
                               (session_id,)).fetchone()
            return dict(row)
