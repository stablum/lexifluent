"""Lease durable correction jobs independently from their native views.

Example: translated sentences and comprehension answers share recovery semantics while local dictation keeps its own lane.
"""

import time

from lexifluent import practice_ready


# Seconds before each automatic retry of an outage, limit or timeout. A timed-out request may
# still use quota, so afterwards the learner decides.
_PAUSES = (60, 300, 1800, 7200)
# Expose a waiting retry to the practice pages, where p is a presentation and c its check, e.g. "next try at 14:30".
RETRY_AT = "CASE WHEN p.outcome IS NULL AND c.state='queued' AND c.lease_until>0 THEN c.lease_until END AS retry_at"


class Queue:
    """Bind trusted table names to one correction strategy; e.g. a refused grade waits for explicit retry rather than spending tokens repeatedly."""

    def __init__(self, db, kind="sentence", *, local=False) -> None:
        """Choose the immutable answer family once; e.g. local=True selects only dictation answers."""

        if kind not in {"sentence", "comprehension", "verb"} or local and kind != "sentence":
            raise ValueError("Unknown correction lane")
        self._db, self._kind = db, kind
        scope = {"sentence": "(q.direction='dictation')=?", "comprehension": "q.kind='open'", "verb": "s.variant=''"}[kind]
        # A queued row's lease_until is the earliest time of its next try, or 0 for at once.
        self._queued = (f"FROM {kind}_presentations p JOIN {kind}_checks c ON c.presentation_id=p.id "
                        f"JOIN {kind}_questions q ON q.id=p.question_id JOIN {kind}_sessions s ON s.id=p.session_id "
                        f"WHERE c.state='queued' AND p.outcome IS NULL AND {scope}")
        self._params = (local,) if kind == "sentence" else ()

    def claim(self, owner: str) -> dict | None:
        """Claim the oldest due answer and recover dead owners; e.g. reopening a dialog cannot duplicate an in-flight correction."""

        kind, now = self._kind, time.time()
        pending = "p.answer_text IS NOT NULL AND p.outcome IS NULL"
        if kind == "verb":
            pending += " AND s.variant=''"
        with self._db.catalog.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(f"INSERT OR IGNORE INTO {kind}_checks(presentation_id,state) SELECT p.id,'queued' "
                         f"FROM {kind}_presentations p JOIN {kind}_sessions s ON s.id=p.session_id WHERE {pending}")
            conn.execute(f"UPDATE {kind}_checks SET state='done',owner=NULL,lease_until=0 WHERE state<>'done' AND EXISTS "
                         f"(SELECT 1 FROM {kind}_presentations p WHERE p.id=presentation_id AND p.outcome IS NOT NULL)")
            for row in conn.execute(f"SELECT presentation_id,owner,lease_until FROM {kind}_checks WHERE state='checking'").fetchall():
                if row['lease_until'] <= now or not practice_ready.owner_alive(row['owner']):
                    conn.execute(f"UPDATE {kind}_checks SET state='queued',owner=NULL,lease_until=0 WHERE presentation_id=?", (row['presentation_id'],))
            track = "'verb'" if kind == "verb" else f"'{kind}:' || s.direction"
            row = conn.execute(f"SELECT p.id, {track} AS track {self._queued} AND c.lease_until<=? "
                               "ORDER BY p.answered_at,p.id LIMIT 1", (*self._params, now)).fetchone()
            if row is None:
                return None
            conn.execute(f"UPDATE {kind}_checks SET state='checking',owner=?,lease_until=?,attempts=attempts+1,error='' "
                         "WHERE presentation_id=?", (owner, now + 900, row['id']))
            return dict(row)

    def pause(self) -> float | None:
        """Tell an idle worker when the next retry is due, e.g. in 60 seconds, or None if nothing waits."""

        with self._db.catalog.connect() as conn:
            due = conn.execute(f"SELECT MIN(c.lease_until) {self._queued}", self._params).fetchone()[0]
            return None if due is None else max(0, due - time.time())

    def touch(self, presentation_id: int, owner: str) -> None:
        """Renew ownership between provider operations; e.g. lexical metadata repair stays within the same job."""

        with self._db.catalog.connect() as conn:
            cursor = conn.execute(f"UPDATE {self._kind}_checks SET lease_until=? WHERE presentation_id=? AND owner=? AND state='checking'",
                                  (time.time() + 900, presentation_id, owner))
            if cursor.rowcount != 1:
                raise RuntimeError("Another worker owns this correction")

    def done(self, presentation_id: int, owner: str, *, error="", recovery: float | None = None, cancelled=False) -> None:
        """Keep operational failure distinct from an incorrect answer; e.g. cancellation leaves the first attempt queued.

        recovery is the least number of seconds that a provider fault needs, e.g. until its limit ends. Without it,
        a failure waits for the learner.
        """

        with self._db.catalog.connect() as conn:
            row = conn.execute(f"SELECT p.outcome,c.attempts FROM {self._kind}_presentations p JOIN {self._kind}_checks c "
                               "ON c.presentation_id=p.id WHERE p.id=?", (presentation_id,)).fetchone()
            if row is None:
                return
            state, due = 'done', 0
            if not row['outcome']:
                if cancelled:
                    state = 'queued'
                elif error and recovery is not None and row['attempts'] <= len(_PAUSES):
                    state, due = 'queued', time.time() + max(recovery, _PAUSES[row['attempts'] - 1])
                elif error:
                    state = 'failed'
            # Closing the app is no failed attempt, so it leaves every automatic retry available.
            conn.execute(f"UPDATE {self._kind}_checks SET state=?,error=?,owner=NULL,lease_until=?,attempts=attempts-? "
                         "WHERE presentation_id=? AND owner=?", (state, error[:2000], due, cancelled, presentation_id, owner))

    def retry(self, presentation_id: int) -> None:
        """Retry only a failed saved answer; e.g. pressing Retry never adds another activity event."""

        with self._db.catalog.connect() as conn:
            conn.execute(f"UPDATE {self._kind}_checks SET state='queued',error='',attempts=0 WHERE presentation_id=? AND state='failed' "
                         f"AND EXISTS(SELECT 1 FROM {self._kind}_presentations p WHERE p.id=presentation_id AND p.outcome IS NULL)", (presentation_id,))

    def reconsider(self) -> None:
        """Drop waits caused by earlier providers, e.g. after the learner adds one that still has quota."""

        with self._db.catalog.connect() as conn:
            conn.execute(f"UPDATE {self._kind}_checks SET lease_until=0,attempts=0 WHERE state='queued' AND lease_until>0")
