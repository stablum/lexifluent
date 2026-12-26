"""Keep the sentences of one Word order round apart, whether they are new, stored or half finished."""

import contextlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from lexifluent import library_db, practice, practice_ready, word_order, word_order_service
from tests import sentence_fixtures, test_word_order


class VarietyTests(unittest.TestCase):
    """Reproduce the live round in which two words got one sentence."""

    def setUp(self):
        """Seed three words in an isolated catalog; e.g. every test starts without prepared questions."""

        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = library_db.LibraryDb(Path(folder) / "catalog.sqlite3")
        self.db.initialize()
        sentence_fixtures.seed(self.db)
        self.provider = test_word_order.Provider()
        self.engine = word_order_service.Service(self.db, self.provider)
        self.writer = self.enterContext(mock.patch.object(self.provider, "generate", wraps=self.provider.generate))
        # The last scene belongs to none of the three words.
        self.same = mock.patch.object(self.provider, "scene", side_effect=lambda word_id, scenes: scenes[-1])

    def start(self, count, variant="words", **kwargs):
        """Prepare a round and return its sentences, e.g. to compare them with each other."""

        session = self.engine.start(word_order.Options(count=count, variant=variant), lambda _: None, **kwargs)
        with self.db._connect() as conn:
            rows = conn.execute("SELECT q.body_json FROM word_order_presentations p JOIN word_order_questions q ON q.id=p.question_id "
                                "WHERE p.session_id=? ORDER BY p.ordinal", (session,)).fetchall()
        return [word_order.Draft.model_validate_json(row[0]) for row in rows]

    def assertVaried(self, drafts, count):
        """Compare every pair, e.g. three questions need three events."""

        self.assertEqual(len(drafts), count)
        for idx, draft in enumerate(drafts):
            self.assertFalse(any(draft.repeats(other) for other in drafts[:idx]))

    def store(self, word_id, *, solved=True):
        """Keep the shared scene for one word, e.g. as an approved question or as an unfinished draft."""

        opts = word_order.Options(count=1)
        row = next(row for row in self.db.reviews.candidates("to_learning") if row["word_id"] == word_id)
        target = dict(practice.lexeme(row), word_id=word_id, pattern=opts.variant.patterns[0])
        with self.same:
            draft, = test_word_order.Provider.generate(self.provider, [target], opts)
        item = word_order.Pending(lexeme=practice.lexeme(row), draft=draft)
        policy = practice_ready.question_policy(self.engine)
        if solved:
            verdict, = self.provider.solve([item], opts.variant)
            self.db.word_order.cache(draft, verdict, row, opts, policy)
        else:
            self.db.word_order.checkpoint(opts, policy, {row["lookup_id"]: item})

    def test_copy_is_recognized_across_small_changes(self):
        """A swapped word or another order is still a copy, but a shared reason clause is not."""

        def draft(text):
            """Fill only the compared text, e.g. without tiles."""
            return word_order.Draft.model_construct(learning_text=text)

        base = draft("Damals brachte die Schwester den Kuchen, weil ich früh aufstand.")
        for text in ("Die Schwester brachte damals den Kuchen, weil ich früh aufstand.",
                     "Gestern brachte die Schwester den Tee, weil ich früh aufstand."):
            self.assertTrue(base.repeats(draft(text)), text)
        self.assertFalse(base.repeats(draft("Mein Bruder blieb zu Hause, weil ich früh aufstand.")))

    def test_repeated_sentence_is_written_anew_for_the_same_word(self):
        """Only the copies go back to the writer, with the sentence to avoid and nothing to retain."""

        original = test_word_order.Provider.generate
        for variant in ("words", "phrases"):
            batches = []

            def generate(targets, opts):
                """Give the whole first batch one scene, like the live model did."""
                batches.append(targets)
                with self.same if len(batches) == 1 else contextlib.nullcontext():
                    return original(self.provider, targets, opts)

            with self.subTest(variant=variant):
                self.writer.side_effect = generate
                self.assertVaried(self.start(3, variant), 3)
                first, second = batches
                self.assertEqual([row["word_id"] for row in second], [row["word_id"] for row in first[1:]])
            for row in second:
                self.assertIn("different", row["quality_feedback"])
                self.assertNotIn("previous_draft", row)
                self.assertEqual(len(row["recent_examples"]), 1)

    def test_stored_copy_is_replaced_but_still_playable_offline(self):
        """Pay for one new sentence when two prepared questions match, e.g. from separate earlier rounds."""

        for word_id in (1, 2, 3):
            self.store(word_id)
        self.assertVaried(self.start(2), 2)
        self.writer.assert_called_once()
        self.assertEqual(len(self.writer.call_args.args[0]), 1)
        with mock.patch.object(self.provider, "generate", side_effect=OSError("offline")):
            self.assertEqual(len(self.start(3)), 3)

    def test_unfinished_copy_is_not_resumed(self):
        """Drop a half-checked draft whose sentence another word already has, e.g. after a restart."""

        self.store(1)
        self.store(2, solved=False)
        self.store(3, solved=False)
        self.assertVaried(self.start(3), 3)


if __name__ == "__main__":
    unittest.main()
