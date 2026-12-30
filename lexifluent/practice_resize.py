"""Change the length of an open round while its answers stay in place.

Example: a round of five with two answers becomes a round of eight, and the learner continues at question three.
"""

import time

from lexifluent import catalog
from lexifluent import practice_stock
from lexifluent import written_review_db


class ResizeDb(catalog.Repo):
    """Drop or add unanswered questions, the same way for every exercise that has a number of questions."""

    def shorten(self, kind: str, round_id: str, count: int) -> bool:
        """Drop unanswered questions from the end, or return False if the round needs more, e.g. eight instead of five.

        Answers are never dropped, so a round with four answers ends when it is cut to three.
        """

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(f"SELECT id,answered_at IS NULL AND outcome IS NULL AS open FROM {kind}_presentations "
                                "WHERE session_id=? ORDER BY ordinal", (round_id,)).fetchall()
            if len(rows) < count:
                return False
            waiting = [row["id"] for row in rows if row["open"]]
            answered = len(rows) - len(waiting)
            surplus = [(ident,) for ident in waiting[max(0, count - answered):]]
            if kind in written_review_db.KINDS:
                conn.executemany(f"DELETE FROM {kind}_drafts WHERE presentation_id=?", surplus)
            conn.executemany(f"DELETE FROM {kind}_presentations WHERE id=?", surplus)
            self._set_count(conn, kind, round_id, count)
            conn.execute(f"UPDATE {kind}_sessions SET status='completed',finished_at=? WHERE id=? AND status='active' "
                         f"AND NOT EXISTS(SELECT 1 FROM {kind}_presentations WHERE session_id=? AND outcome IS NULL)",
                         (time.time(), round_id, round_id))
        return True

    def extend(self, kind: str, round_id: str, spare: str, count: int) -> None:
        """Move questions from a newly prepared round behind the open ones, then drop the rest of that round.

        The new round has `count` distinct targets, so enough remain after those that the open round already asks.
        """

        target = practice_stock.TARGETS[kind]
        asked = f"SELECT {target} FROM {kind}_presentations p JOIN {kind}_questions q ON q.id=p.question_id WHERE p.session_id=?"
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            size, last = conn.execute(f"SELECT COUNT(*),MAX(ordinal) FROM {kind}_presentations WHERE session_id=?",
                                      (round_id,)).fetchone()
            added = conn.execute(f"SELECT p.id FROM {kind}_presentations p JOIN {kind}_questions q ON q.id=p.question_id "
                                 f"WHERE p.session_id=? AND {target} NOT IN ({asked}) ORDER BY p.ordinal LIMIT ?",
                                 (spare, round_id, count - size)).fetchall()
            conn.executemany(f"UPDATE {kind}_presentations SET session_id=?,ordinal=? WHERE id=?",
                             [(round_id, last + idx, row["id"]) for idx, row in enumerate(added, 1)])
            conn.execute(f"DELETE FROM {kind}_presentations WHERE session_id=?", (spare,))
            conn.execute(f"DELETE FROM {kind}_sessions WHERE id=?", (spare,))
            self._set_count(conn, kind, round_id, count)
            # Opening the new round had stopped this one.
            conn.execute(f"UPDATE {kind}_sessions SET status='active',finished_at=NULL WHERE id=?", (round_id,))

    @staticmethod
    def _set_count(conn, kind: str, round_id: str, count: int) -> None:
        """Keep the round's own record in step with its questions. Grammar rounds do not record a length."""

        if kind != "grammar":
            change = "requested_count=?" if kind == "practice" else "options_json=json_set(options_json,'$.count',?)"
            conn.execute(f"UPDATE {kind}_sessions SET {change} WHERE id=?", (count, round_id))
