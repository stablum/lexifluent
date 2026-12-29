"""Treat a comma as a block of its own while writing, solving, answering and upgrading sentence builds."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PySide6 import QtWidgets

from lexifluent import library_db, library_order_blocks, library_order_replay
from lexifluent import word_order, word_order_generate, word_order_service
from tests import sentence_fixtures, test_word_order


def _proposal(tiles, *, extras=("morgen,", "zodat")):
    """Reply like a writer, which attaches commas to the word before them."""

    return word_order.Proposal(word_id=1, tiles=list(tiles), pattern="subordinate", target_form="regent",
                               reference_text="I am staying at home today because it is raining.",
                               extras=[word_order.Extra(text=text, why="This changes the meaning.") for text in extras],
                               explanation="After omdat, the finite verb goes to the end.")


_HOME = ("ik", "blijf", "vandaag", "thuis,", "omdat", "het", "regent")  # Block 4 becomes the comma.
_PAN = ("de pan,", "die", "vaak", "lekt,", "staat", "waar het regent")  # Blocks 1 and 5 become commas.


class CommaTests(unittest.TestCase):
    """Follow one sentence from the writer's reply to a learner's answer."""

    def setUp(self):
        """Use an isolated catalog whose writer supplies sentences with commas."""

        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = library_db.LibraryDb(Path(folder) / "catalog.sqlite3")
        self.db.initialize()
        sentence_fixtures.seed(self.db)
        self.provider = test_word_order.Provider()
        self.engine = word_order_service.Service(self.db, self.provider)

    def open(self, tiles, orders=None):
        """Start a round with one given sentence, e.g. to answer it with a misplaced comma."""

        def generate(targets, _opts):
            """Keep the requested word and pattern."""
            draft = _proposal(tiles).as_draft("nl")
            return [draft.model_copy(update=dict(word_id=row["word_id"], pattern=row["pattern"])) for row in targets]

        def solve(items, _variant):
            """Accept the written sentence and any extra orders."""
            accepted = orders or [list(range(len(items[0].draft.tiles)))]
            return [word_order.Verdict(word_id=item.draft.word_id, valid=True, reason="", orders=accepted) for item in items]

        with mock.patch.object(self.provider, "generate", generate), mock.patch.object(self.provider, "solve", solve):
            return self.db.word_order.current(self.engine.start(word_order.Options(count=1), lambda _: None))

    def test_writer_reply_is_cut_at_its_commas(self):
        """Hide the clause boundary in tiles and extras, but keep the sentence and a decimal comma."""

        draft = _proposal(_HOME).as_draft("nl")
        draft.check(1, word_order.Options())
        self.assertEqual(draft.bank, ["ik", "blijf", "vandaag", "thuis", ",", "omdat", "het", "regent", "morgen", "zodat"])
        self.assertEqual(draft.learning_text, "Ik blijf vandaag thuis, omdat het regent.")
        self.assertEqual((draft.attached, draft.rewrite()["tiles"]), (list(_HOME), list(_HOME)))
        self.assertEqual(word_order.cut_commas(["3,5 euro,", "rood, wit", ","]), [["3,5 euro", ","], ["rood", ",", "wit"], [","]])
        with self.assertRaisesRegex(ValueError, "commas only between"):
            _proposal([*_HOME[:-1], "regent,"]).as_draft("nl").check(1, word_order.Options())

    def test_commas_do_not_count_as_tiles(self):
        """Ten words with two commas are still allowed, while eleven words are not."""

        words = ["de", "oude", "pan,", "die", "erg", "vaak", "lekt,", "staat", "waar", "regent"]
        _proposal(words).as_draft("nl").check(1, word_order.Options())
        words[0] = "de, zware"  # The writer sent ten tiles, but the comma inside this one makes them eleven.
        with self.assertRaisesRegex(ValueError, "tile counts"):
            _proposal(words).as_draft("nl").check(1, word_order.Options())

    def test_blind_solver_sees_no_commas(self):
        """Send words only, then put the comma back where its place is certain."""

        draft = _proposal(_HOME).as_draft("nl")
        inside, across = ["vandaag", "blijf", "ik", "thuis", "omdat", "het", "regent"], ["omdat", "het", "regent", "blijf", "ik", "vandaag", "thuis"]
        orders = [["ik", "blijf", "vandaag", "thuis", "omdat", "het", "regent"], inside, across]
        item = word_order.Pending(lexeme=dict(meaning="rain"), draft=draft)
        generator = word_order_generate.Generator(pair=self.db.pair)
        reply = {"output_text": json.dumps({"q_1": dict(rejection="", orders=orders)})}
        with mock.patch("lexifluent.openai_client.responses_api_request", return_value=reply) as call:
            verdict, = generator.solve([item], word_order.Variant.WORDS)
        question = json.loads(call.call_args.args[1]["input"])["questions"]["q_1"]
        self.assertCountEqual(question["blocks"], [*orders[0], "morgen", "zodat"])
        self.assertEqual((question["use"], question["leave_out"]), (7, 2))
        verdict.check(draft)
        self.assertEqual(verdict.orders, [list(range(8)), [2, 1, 0, 3, 4, 5, 6, 7]])
        # A wrong block must survive, so that the exercise is still rejected as ambiguous.
        self.assertEqual(draft.punctuate([[0, 1, 8, 3, 5, 6, 7]]), [[0, 1, 8, 3, 5, 6, 7]])

    def test_misplaced_and_missing_commas(self):
        """Let the judge decide about a comma in a new place and about one that was left out."""

        row = self.open(_HOME)
        exact, early = list(range(8)), [0, 1, 2, 4, 3, 5, 6, 7]
        self.assertFalse(self.engine.needs_review(row, exact))
        self.assertTrue(self.engine.needs_review(row, early))
        with mock.patch.object(self.provider, "judge", return_value=False) as judge:
            result = self.engine.check(row, early, 900)
        self.assertEqual(judge.call_args.args[1], early)
        grade = word_order.Grade.model_validate_json(result["grade_json"])
        self.assertEqual((result["outcome"], grade.partial, grade.solution), ("wrong", 7 / 8, exact))

        without = [0, 1, 2, 3, 5, 6, 7]
        for optional, outcome in ((True, "correct"), (False, "wrong"), (None, "wrong")):
            with self.subTest(optional=optional):
                row = self.open(_HOME)
                self.assertTrue(self.engine.needs_review(row, without))
                reply = dict(side_effect=OSError("offline")) if optional is None else dict(return_value=optional)
                with mock.patch.object(self.provider, "judge", **reply):
                    result = self.engine.check(row, without, 900)
                grade = word_order.Grade.model_validate_json(result["grade_json"])
                self.assertEqual((result["outcome"], grade.unjudged), (outcome, optional is None))
                self.assertEqual((grade.partial, grade.omitted, grade.excluded), (1.0, [], []) if optional else (7 / 8, [4], []))
                self.assertEqual(result["validation_json"], row["validation_json"])
        # A missing word or an extra block is graded at once, whatever happened to the comma.
        for blocks in (without[:-1], [*without, 8], [4]):
            self.assertFalse(self.engine.needs_review(row, blocks))

    def test_judge_reads_the_commas_that_the_learner_placed(self):
        """Attach each comma to the word before it, and show a sentence without one as it is."""

        draft = _proposal(_HOME).as_draft("nl")
        reply = {"output_text": json.dumps(dict(corrected="", reason="", valid=True))}
        with mock.patch("lexifluent.openai_client.responses_api_request", return_value=reply) as call:
            for order in ([5, 6, 7, 4, 1, 0, 2, 3], [0, 1, 2, 3, 5, 6, 7]):
                word_order_generate.Generator(pair=self.db.pair).judge(draft, order)
        documents = [json.loads(sent.args[1]["input"]) for sent in call.call_args_list]
        self.assertEqual({document["model_sentence"] for document in documents}, {"ik blijf vandaag thuis, omdat het regent"})
        self.assertEqual([document["learner_sentence"] for document in documents],
                         ["omdat het regent, blijf ik vandaag thuis", "ik blijf vandaag thuis omdat het regent"])
        self.assertIn("omdat, want or maar, is optional", call.call_args.args[1]["instructions"])

    def test_equal_commas_can_trade_places(self):
        """Accept either comma around a relative clause, without a review or a replay."""

        row = self.open(_PAN)
        draft = word_order.Draft.model_validate_json(row["body_json"])
        swapped = [0, 5, 2, 3, 4, 1, 6, 7]
        self.assertEqual([draft.bank[idx] for idx in swapped], draft.tiles)
        self.assertFalse(self.engine.needs_review(row, swapped))
        result = self.db.word_order.answer(row["id"], swapped, 900)
        grade = word_order.Grade.model_validate_json(result["grade_json"])
        self.assertEqual((result["outcome"], grade.partial, grade.solution), ("correct", 1.0, swapped))

    def test_opening_tray_never_shows_the_solved_words(self):
        """Move the comma alone and the shuffle must still mix the words."""

        def comma_first(tray):
            """Leave every word in its solved place."""
            tray.insert(0, tray.pop(4))

        with mock.patch("lexifluent.word_order_db.random.shuffle", comma_first):
            tray = json.loads(self.open(_HOME)["tray_json"])
        self.assertEqual((tray[0], sorted(tray)), (4, list(range(10))))
        self.assertNotEqual([block for block in tray if block < 8 and block != 4], [0, 1, 2, 3, 5, 6, 7])

    def test_board_has_colors_for_the_longest_sentence(self):
        """Open ten words, four extras and two commas, which outnumber the palette."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        board = library_order_blocks.Board(library_order_replay.Correction())
        self.addCleanup(board.close)
        blocks = [*(f"word {idx}" for idx in range(14)), ",", ","]
        board.open(blocks, list(range(16)), [3, 14])
        self.assertEqual(board.colors[14], board.colors[15])
        self.assertEqual(len({board.colors[idx] for idx in range(15)}), 15)


class UpgradeTests(unittest.TestCase):
    """Convert exercises saved before 0.9.32, when 'thuis,' was one block."""

    def setUp(self):
        """Save an old question with an answered, a half-built and an unfinished-review copy."""

        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = library_db.LibraryDb(Path(folder) / "catalog.sqlite3")
        self.db.initialize()
        sentence_fixtures.seed(self.db)
        body = _proposal(_HOME).model_dump() | dict(learning_text="Ik blijf vandaag thuis, omdat het regent.")
        # The second order moved a word within its clause and the third one dragged the comma to the end.
        orders = [list(range(7)), [2, 1, 0, 3, 4, 5, 6], [4, 5, 6, 1, 0, 2, 3]]
        verdict = dict(word_id=1, valid=True, reason="", orders=orders)
        grade = dict(correct=False, partial=.5, solution=list(range(7)), omitted=[3], excluded=[7], unjudged=False)
        with self.db._connect() as conn:
            lookup = conn.execute("SELECT id FROM vocab_lookups WHERE word_id=1").fetchone()[0]
            for key in (1, 2):
                conn.execute("INSERT INTO word_order_questions VALUES(?,?,2,'subordinate',?,?,'fixture','low',5,1,NULL,'words')",
                             (key, lookup, json.dumps(body), json.dumps(verdict)))
            conn.execute("INSERT INTO word_order_sessions VALUES('round','{\"count\":2}',1,NULL,'active','words')")
            insert = ("INSERT INTO word_order_presentations(id,session_id,question_id,ordinal,tray_json,draft_json,shown_at,"
                      "answered_at,answer_json,outcome,grade_json,viewed_at) VALUES(?,'round',?,?,'[8,3,0,6,1,7,5,2,4]',?,1,?,?,?,?,?)")
            conn.execute(insert, (1, 1, 1, "[0,7]", 2, "[0,7]", "wrong", json.dumps(grade), 2))
            conn.execute(insert, (2, 2, 2, "[3,0]", None, None, None, None, None))
            pending = dict(lexeme={}, draft={key: value for key, value in body.items()}, solution=verdict)
            conn.execute("INSERT INTO word_order_pending VALUES(?,'words',2,'fixture','low',5,?)", (lookup, json.dumps(pending)))
            conn.execute("PRAGMA user_version=9")

    def test_open_round_history_and_drafts_survive(self):
        """Keep what was built and scored, and leave a comma's place open if its word crossed it."""

        for _ in range(2):  # A second pass, e.g. on a restored catalog, must change nothing.
            self.db.initialize()
            with self.db._connect() as conn:
                conn.execute("PRAGMA user_version=9")
        self.db.initialize()
        row = self.db.word_order.current("round")
        draft = word_order.Draft.model_validate_json(row["body_json"])
        verdict = word_order.Verdict.model_validate_json(row["validation_json"])
        self.assertEqual(draft, _proposal(_HOME).as_draft("nl"))
        self.assertEqual(verdict.orders, [list(range(8)), [2, 1, 0, 3, 4, 5, 6, 7]])
        self.assertEqual((row["id"], json.loads(row["draft_json"])), (2, [3, 4, 0]))
        tray = json.loads(row["tray_json"])
        self.assertEqual([block for block in tray if block != 4], [9, 3, 0, 7, 1, 8, 6, 2, 5])
        self.assertIn(4, tray)
        self.assertEqual(self.db.word_order.answer(2, list(range(8)), 900)["outcome"], "correct")
        with self.db._connect() as conn:
            old = conn.execute("SELECT * FROM word_order_presentations WHERE id=1").fetchone()
            pending = word_order.Pending.model_validate_json(conn.execute("SELECT body_json FROM word_order_pending").fetchone()[0])
        grade = word_order.Grade.model_validate_json(old["grade_json"])
        self.assertEqual((old["outcome"], json.loads(old["answer_json"]), grade.partial), ("wrong", [0, 8], .5))
        self.assertEqual((grade.solution, grade.omitted, grade.excluded), (list(range(8)), [3, 4], [8]))
        pending.solution.check_solution(pending.draft)


if __name__ == "__main__":
    unittest.main()
