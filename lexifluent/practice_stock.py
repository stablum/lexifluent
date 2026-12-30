"""Relational, ordered standby rounds independent from active practice history.

Example: preparing the next round cannot stop the current one or count questions as presented.
"""

import json
import time

from lexifluent import catalog
from lexifluent import practice_ready, practice_tracks


SCHEMA = "\n".join(f"""
CREATE TABLE IF NOT EXISTS {kind}_stock (
    direction TEXT PRIMARY KEY,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS {kind}_stock_questions (
    direction TEXT NOT NULL REFERENCES {kind}_stock(direction) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    question_id INTEGER NOT NULL REFERENCES {kind}_questions(id),
    display_json TEXT NOT NULL,
    PRIMARY KEY(direction,ordinal),
    UNIQUE(direction,question_id)
);
""" for kind in practice_tracks.QUESTION_KINDS)


# What a question practises. A round never asks about the same word, verb form or gap twice.
_WORD = "(SELECT l.word_id FROM vocab_lookups l WHERE l.id=q.lookup_id)"
TARGETS = {"practice": _WORD, "word_order": _WORD, "sentence": "q.anchor_word_id", "verb": "q.target_id", "grammar": "q.id"}


class StockDb(catalog.Repo):
    """Keep one bounded spare per destination; e.g. unused approvals survive option changes and remain reusable question stock."""

    def reserved(self, kind: str, opts) -> set[int]:
        """Exclude questions already assigned to an active round from background stock; e.g. its unseen last question is not also next round's first."""

        track = practice_tracks.Track.for_options(kind, opts)
        scope = track.session_filter
        where = f" AND s.{scope[0]}=?" if scope else ""
        params = (scope[1],) if scope else ()
        with self._connect() as conn:
            return {row[0] for row in conn.execute(f"SELECT p.question_id FROM {kind}_presentations p "
                    f"JOIN {kind}_sessions s ON s.id=p.session_id WHERE s.status='active'{where}", params)}

    def spare_candidates(self, kind: str, opts, rows: list[dict]) -> list[dict]:
        """Prefer different targets for the next round when enough are eligible; e.g. preparing while typing cannot immediately repeat the current ten anchors."""

        track = practice_tracks.Track.for_options(kind, opts)
        scope = track.session_filter
        where = f" AND s.{scope[0]}=?" if scope else ""
        params = (scope[1],) if scope else ()
        with self._connect() as conn:
            active = {row[0] for row in conn.execute(f"SELECT {TARGETS[kind]} FROM {kind}_presentations p "
                      f"JOIN {kind}_questions q ON q.id=p.question_id JOIN {kind}_sessions s ON s.id=p.session_id "
                      f"WHERE s.status='active'{where}", params)}
        key = "target_id" if kind == "verb" else "word_id"
        fresh = [row for row in rows if row.get(key) not in active]
        now = time.time()
        eligible = sum(not row["card_json"] or row["due_at"] <= now or opts.include_early for row in fresh)
        return fresh if eligible >= opts.count else rows

    def stage(self, kind: str, opts, questions: list[dict], *, refill_key: str | None = None) -> str:
        """Stage complete checked content without sessions or exposures; e.g. pending sentence corrections can finish while the next round is ready."""

        track = practice_tracks.Track.for_options(kind, opts)
        direction = track.stock_key
        if len(questions) != opts.count or len({row["id"] for row in questions}) != opts.count:
            raise ValueError("A standby round needs its full requested number of distinct questions")
        options = opts.model_dump(mode="json")
        if refill_key is not None:
            options["_refill"] = refill_key
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(f"DELETE FROM {kind}_stock WHERE direction=?", (direction,))
            conn.execute(f"INSERT INTO {kind}_stock VALUES(?,?,?)", (direction, json.dumps(options), time.time()))
            displays = [json.dumps({key: row[key] for key in ("choices", "correct_idx")} if kind == "practice" else {}) for row in questions]
            conn.executemany(f"INSERT INTO {kind}_stock_questions VALUES(?,?,?,?)",
                             [(direction, idx, row["id"], display) for idx, (row, display) in enumerate(zip(questions, displays), 1)])
        return track.value

    def questions(self, track: practice_tracks.Track, opts, policy: dict, *,
                       refill_key: str | None = None, allow_refills: bool = False) -> list[dict]:
        """Read matching, still-approved questions in stored order; e.g. a disputed question cannot remain playable in a ready round."""

        kind = track.kind
        direction = track.stock_key
        scope = track.session_filter
        with self._connect() as conn:
            row = conn.execute(f"SELECT options_json FROM {kind}_stock WHERE direction=?", (direction,)).fetchone()
            if row is None:
                return []
            options = json.loads(row[0])
            saved_refill = options.pop("_refill", None)
            expected = opts.model_dump(mode="json")
            if options != expected or (not allow_refills and saved_refill != refill_key):
                return []
            # Verb mode is part of the grammar target key, while session and stock lookups are scoped by variant.
            fields = ",iif(t.structure IN ('forms','table'),t.structure,'') AS variant" if kind == "verb" else ""
            join = "JOIN verb_targets t ON t.id=q.target_id " if kind == "verb" else ""
            rows = conn.execute(f"SELECT q.*,p.display_json{fields} FROM {kind}_stock_questions p "
                                f"JOIN {kind}_questions q ON q.id=p.question_id {join}"
                                "WHERE p.direction=? ORDER BY p.ordinal", (direction,)).fetchall()
            valid = len(rows) == expected["count"] and all(row["flagged_at"] is None and (not scope or row[scope[0]] == scope[1])
                                                   and practice_ready.approved(row, policy) for row in rows)
            return [{**dict(row), **json.loads(row["display_json"])} for row in rows] if valid else []

    def saved_bodies(self, kind: str, sessions: tuple) -> list[str]:
        """Read an active and a review round without exposing them, e.g. unanswered active questions come first."""

        with self._connect() as conn:
            return [row[0] for row in conn.execute(
                f"SELECT q.body_json FROM {kind}_presentations p "
                f"JOIN {kind}_questions q ON q.id=p.question_id "
                "WHERE p.session_id IN (?,?) AND q.flagged_at IS NULL AND p.outcome IS NOT 'invalid' "
                "ORDER BY p.session_id IS NOT ?,p.outcome IS NOT NULL,p.ordinal", (*sessions, sessions[0]))]

    @staticmethod
    def consume(conn, kind: str, direction: str = "") -> None:
        """Consume a standby round in the session creation transaction; e.g. a crash cannot play the same spare twice."""

        conn.execute(f"DELETE FROM {kind}_stock WHERE direction=?", (direction,))
