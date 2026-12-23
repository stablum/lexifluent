"""Coordinate rare repairs that span vocabulary and the practice modes.

Example: removing a misread subtitle word also retires its exercises, in one transaction.
"""

from __future__ import annotations

import json
import time


class MaintenanceDbMixin:
    """Let vocabulary and practice change together without knowing each other; e.g. a failed removal leaves both untouched."""

    def remove_vocabulary(self, decisions: list[dict]) -> list[str]:
        """Archive exact source links and retire cached exercises atomically; e.g. original answers and review logs survive cleanup."""

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            removed = self.vocab.exclude(conn, decisions)
            for lemma, lookup_ids in removed:
                self._retire_questions(conn, lemma, json.dumps(lookup_ids))
            for kind in ("practice", "sentence", "verb", "word_order"):
                conn.execute(f"UPDATE {kind}_presentations SET outcome='invalid' WHERE outcome IS NULL AND question_id IN ("
                             f"SELECT id FROM {kind}_questions WHERE flagged_at IS NOT NULL)")
            self.practice.complete_rounds(conn)
            self.sentence.complete_rounds(conn)
            self.verb.complete_rounds(conn)
            self.word_order.close_rounds(conn, "completed")
        return [lemma for lemma, _ in removed]

    @staticmethod
    def _retire_questions(conn, lemma: str, lookup_ids: str) -> None:
        """Retire cached teaching material while retaining answered snapshots; e.g. an excluded target cannot remain in standby stock."""

        now = time.time()
        for kind in ("practice", "word_order"):
            conn.execute(f"UPDATE {kind}_questions SET flagged_at=COALESCE(flagged_at,?) "
                         "WHERE lookup_id IN (SELECT value FROM json_each(?))", (now, lookup_ids))
        conn.execute("UPDATE sentence_questions SET flagged_at=COALESCE(flagged_at,?) WHERE id IN ("
                     "SELECT question_id FROM sentence_question_words WHERE lookup_id IN (SELECT value FROM json_each(?)))", (now, lookup_ids))
        conn.execute("UPDATE verb_questions SET flagged_at=COALESCE(flagged_at,?) WHERE target_id IN ("
                     "SELECT t.id FROM verb_targets t JOIN verb_lemmas v ON v.id=t.verb_id WHERE v.lemma=?)", (now, lemma))

    def learning_recover(self, kind: str, presentation_id: int, provider=None) -> None:
        """Enrich an existing graded attempt once; e.g. the user's earlier safer/certain example gets the new shared treatment."""

        from lexifluent import vocabulary_learning

        if self.vocab.captured(kind, presentation_id):
            return
        get = self.practice_op(kind, "get")
        row = get(presentation_id)
        if row is None or row["outcome"] not in {"correct", "wrong"}:
            raise ValueError("Only a valid graded attempt can add vocabulary")
        provider = provider or vocabulary_learning.LearningGenerator(pair=self.pair)
        corrections = provider.extract(vocabulary_learning.document(kind, row))
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = get(presentation_id)
            if current["outcome"] not in {"correct", "wrong"}:
                raise ValueError("The exercise was reported during vocabulary recovery")
            self.vocab.save_corrections(conn, kind, current, corrections, {"model": provider.model, "reasoning": provider.reasoning})
