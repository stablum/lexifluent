"""Verify standalone grammar review and correction-driven expression practice."""

import tempfile
import time
import unittest
from pathlib import Path

from yt_whisper_subs import grammar_practice as grammar
from yt_whisper_subs import library_db
from yt_whisper_subs import practice_activity
from yt_whisper_subs import practice_round
from yt_whisper_subs import practice_score
from yt_whisper_subs import practice_tracks


class GrammarPracticeTests(unittest.TestCase):
    """Use a clean catalog to exercise real rounds and schedules without network calls."""

    def setUp(self) -> None:
        """Create a Dutch catalog before any vocabulary or translation has been saved."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()

    def test_round_without_vocabulary_records_due_cards_and_counts_only_submissions(self) -> None:
        """Practice all three topics, then verify review state, activity, scoring and reporting."""

        opts = grammar.Options(count=3)
        session = self.db.grammar_start(opts)
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        topics = set()
        for idx in range(opts.count):
            row = self.db.grammar_current(session)
            topics.add(row["topic"])
            answer = row["answer"].upper() if idx else "wrong answer"
            saved = self.db.grammar_submit(row["id"], f" {answer} ", 1100)
            self.assertEqual(saved, self.db.grammar_submit(row["id"], "later answer", 9000))
            self.assertEqual(saved["outcome"], "correct" if idx else "wrong")
            self.assertGreater(saved["due_at"], saved["answered_at"])
        self.assertEqual(topics, set(grammar.LABELS))
        self.assertIsNone(self.db.grammar_active())
        self.assertEqual(self.db.practice_day_states(0, time.time()), {"grammar": 1})
        day = practice_activity.read(self.db).days[0]
        self.assertEqual((day.answers, day.grammar, day.words), (3, 3, 0))
        self.assertEqual(practice_score.daily(self.db)[0].modes[0].track, practice_tracks.Track.GRAMMAR)
        self.assertTrue(all(topic["answers"] == 1 and topic["next_due"] for topic in self.db.grammar_progress()))
        self.db.grammar_flag(row["id"])
        self.assertEqual(practice_activity.read(self.db).answers, 3)
        self.assertEqual(practice_score.daily(self.db)[0].answers, 2)

    def test_focused_preposition_prioritizes_the_corrected_expression_and_rotates_examples(self) -> None:
        """Identify wachten op from a real correction shape and start it in different contexts."""

        grade = {"errors": [{"kind": "preposition", "evidence": "voor", "correction": "op"}],
                 "corrected": "Ik wacht op mijn broer.", "words": []}
        target, = grammar.targets(grade)
        self.assertEqual(target, grammar.Target("preposition", "wachten op"))
        opts = grammar.Options(topic=target.topic, count=1)
        first = self.db.grammar_current(self.db.grammar_start(opts, focus=target))
        self.assertEqual(first["pattern"], target.pattern)
        self.db.grammar_submit(first["id"], "op", 900)
        next_gap = self.db.grammar_current(self.db.grammar_start(opts, focus=target))
        self.assertEqual(next_gap["pattern"], target.pattern)
        self.assertNotEqual(next_gap["prompt"], first["prompt"])
        self.db.grammar_save_draft(next_gap["id"], "o")
        self.db.initialize()
        resumed = self.db.grammar_current(self.db.grammar_active(target.topic))
        self.assertEqual((resumed["id"], resumed["draft_text"]), (next_gap["id"], "o"))

    def test_full_size_grammar_round_preserves_partial_attempt_until_full_replacement(self) -> None:
        """A missing eligible gap leaves the original session intact until enough practice is available."""

        with self.db._connect() as conn:
            conn.execute("UPDATE grammar_questions SET flagged_at=? WHERE id NOT IN "
                         "(SELECT id FROM grammar_questions ORDER BY id LIMIT 2)", (time.time(),))
        opts = grammar.Options(count=2)
        previous = self.db.grammar_start(opts)
        row = self.db.grammar_current(previous)
        self.db.grammar_submit(row["id"], row["answer"], 900)
        with self.assertRaisesRegex(practice_round.NothingToPractice, 'Only 1 grammar'):
            self.db.grammar_start(opts, require_full=True)
        self.assertEqual(self.db.grammar_active(), previous)
        fresh = self.db.grammar_start(opts.model_copy(update={"include_early": True}), require_full=True)
        self.assertNotEqual(fresh, previous)
        self.assertEqual(self.db.grammar_summary(fresh)["planned"], 2)
        self.assertEqual(self.db.grammar_summary(fresh)["submitted"], 0)
        self.assertEqual(practice_activity.read(self.db).answers, 1)
