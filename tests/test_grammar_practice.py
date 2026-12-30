"""Verify standalone grammar review and correction-driven expression practice."""

import tempfile
import time
import unittest
from pathlib import Path

from lexifluent import grammar_practice as grammar
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import practice_activity
from lexifluent import practice_round
from lexifluent import practice_score
from lexifluent import practice_tracks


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
        session = self.db.grammar.start(opts)
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        topics = set()
        for idx in range(opts.count):
            row = self.db.grammar.current(session)
            topics.add(row["topic"])
            answer = row["answer"].upper() if idx else "wrong answer"
            saved = self.db.grammar.submit(row["id"], f" {answer} ", 1100)
            self.assertEqual(saved, self.db.grammar.submit(row["id"], "later answer", 9000))
            self.assertEqual(saved["outcome"], "correct" if idx else "wrong")
            self.assertGreater(saved["due_at"], saved["answered_at"])
        self.assertEqual(topics, set(grammar.topics("nl")))
        self.assertIsNone(self.db.grammar.active())
        self.assertEqual(self.db.practice.day_states(0, time.time()), {"grammar": 1})
        day = practice_activity.read(self.db).days[0]
        self.assertEqual((day.answers, day.grammar, day.words), (3, 3, 0))
        self.assertEqual(practice_score.daily(self.db)[0].modes[0].track, practice_tracks.Track.GRAMMAR)
        self.assertTrue(all(topic["answers"] == 1 and topic["next_due"] for topic in self.db.grammar.progress()))
        self.db.grammar.flag(row["id"])
        self.assertEqual(practice_activity.read(self.db).answers, 3)
        self.assertEqual(practice_score.daily(self.db)[0].answers, 2)

    def test_focused_preposition_prioritizes_the_corrected_expression_and_rotates_examples(self) -> None:
        """Identify wachten op from a real correction shape and start it in different contexts."""

        grade = {"errors": [{"kind": "preposition", "evidence": "voor", "correction": "op"}],
                 "corrected": "Ik wacht op mijn broer.", "words": []}
        target, = grammar.targets(grade, "nl")
        self.assertEqual(target, grammar.Target("preposition", "wachten op"))
        opts = grammar.Options(topic=target.topic, count=1)
        first = self.db.grammar.current(self.db.grammar.start(opts, focus=target))
        self.assertEqual(first["pattern"], target.pattern)
        self.db.grammar.submit(first["id"], "op", 900)
        next_gap = self.db.grammar.current(self.db.grammar.start(opts, focus=target))
        self.assertEqual(next_gap["pattern"], target.pattern)
        self.assertNotEqual(next_gap["prompt"], first["prompt"])
        self.db.grammar.save_draft(next_gap["id"], "o")
        self.db.initialize()
        resumed = self.db.grammar.current(self.db.grammar.active(target.topic))
        self.assertEqual((resumed["id"], resumed["draft_text"]), (next_gap["id"], "o"))

    def test_full_size_grammar_round_preserves_partial_attempt_until_full_replacement(self) -> None:
        """A missing eligible gap leaves the original session intact until enough practice is available."""

        with self.db._connect() as conn:
            conn.execute("UPDATE grammar_questions SET flagged_at=? WHERE id NOT IN "
                         "(SELECT id FROM grammar_questions ORDER BY id LIMIT 2)", (time.time(),))
        opts = grammar.Options(count=2)
        previous = self.db.grammar.start(opts)
        row = self.db.grammar.current(previous)
        self.db.grammar.submit(row["id"], row["answer"], 900)
        with self.assertRaisesRegex(practice_round.NothingToPractice, 'Only 1 grammar'):
            self.db.grammar.start(opts, require_full=True)
        self.assertEqual(self.db.grammar.active(), previous)
        fresh = self.db.grammar.start(opts.model_copy(update={"include_early": True}), require_full=True)
        self.assertNotEqual(fresh, previous)
        self.assertEqual(self.db.grammar.summary(fresh)["planned"], 2)
        self.assertEqual(self.db.grammar.summary(fresh)["submitted"], 0)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_built_in_gaps_have_a_meaning_in_every_interface_language(self) -> None:
        """Leave no shipped gap without its translation, but keep a course with another reference language usable."""

        for learning, topics in grammar.BUILT_IN.items():
            for gap in (gap for gaps in topics.values() for gap in gaps):
                with self.subTest(gap=gap["text"]):
                    self.assertEqual(set(gap["translation"]), set(i18n.LANGUAGES) - {learning})
                    self.assertTrue(all(text.strip() and "_" not in text for text in gap["translation"].values()))
        italian, polish = (grammar.built_in(language_pairs.LanguagePair("nl", code)) for code in ("it", "pl"))
        self.assertIn("Ho chiuso le finestre.", {gap.translation for _, gap in italian})
        self.assertEqual({gap.translation for _, gap in polish}, {""})
        self.assertEqual(len(italian), len(polish))

    def test_earlier_catalog_receives_translations_without_losing_an_open_round(self) -> None:
        """Fill in the meaning of gaps stored by an older version, e.g. in the middle of a round."""

        row = self.db.grammar.current(self.db.grammar.start(grammar.Options(count=1)))
        self.db.grammar.save_draft(row["id"], "d")
        with self.db._connect() as conn:
            conn.execute("UPDATE grammar_questions SET translation=''")
        self.db.initialize()
        resumed = self.db.grammar.current(self.db.grammar.active())
        self.assertTrue(row["translation"])
        self.assertEqual((resumed["id"], resumed["translation"], resumed["draft_text"]), (row["id"], row["translation"], "d"))

    def test_every_practice_mode_resolves_its_operations(self) -> None:
        """Find shared operations by mode, e.g. moving a mode to its own repository keeps guided practice working."""

        for track in practice_tracks.Track:
            for name in ("active", "summary"):
                with self.subTest(track=track, name=name):
                    self.assertTrue(callable(self.db.practice_op(track.kind, name)))
        self.assertEqual(self.db.practice_op("grammar", "summary"), self.db.grammar.summary)
