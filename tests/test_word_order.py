"""Exercise checked stock, local scoring and the native Sentence builder board."""

import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from tests import sentence_fixtures
from lexifluent import library_db
from lexifluent import library_order_blocks
from lexifluent import library_order_replay
from lexifluent import library_word_order
from lexifluent import practice
from lexifluent import practice_activity
from lexifluent import practice_ready
from lexifluent import practice_round
from lexifluent import practice_score
from lexifluent import practice_tracks
from lexifluent import word_order
from lexifluent import word_order_generate
from lexifluent import word_order_service


# One scene per seeded word, because a round refuses the same sentence for two words.
_WORDS = (("ik blijf thuis", "mijn buurman", "als het regent"), ("wij wachten buiten", "onze leraar", "na het werk"),
          ("zij belt morgen", "een vriendin", "op maandag"), ("jullie eten laat", "de oude kok", "voor het feest"))
_PHRASES = (("na het lange overleg", "bleven mijn nieuwe buren", "in de warme keuken"),
            ("op een koude ochtend", "wachtten twee oude vrienden", "bij het kleine station"),
            ("tijdens deze drukke week", "werkten alle jonge artsen", "op hun eigen afdeling"),
            ("voor het grote feest", "zongen onze kleine kinderen", "achter een rode bus"))


class Provider:
    """Supply deterministic clauses and two independently accepted orders."""

    model, reasoning = "fixture-sentence-builder", "low"
    available = True

    def scene(self, word_id, scenes):
        """Pick the event for a word, e.g. a test can give every word the same one."""
        return scenes[(word_id - 1) % len(scenes)]

    def generate(self, targets, opts):
        """Use the selected word in a subordinate clause."""

        if not self.available:
            raise AssertionError("A prepared round must not call the model")
        drafts = []
        for target in targets:
            opening, subject, ending = self.scene(target["word_id"], _WORDS)
            tiles = [opening, "omdat", subject, f"graag wil {target['lemma']}", ending]
            distractors = ["toch", "voordat", "nooit"]
            if opts.variant == word_order.Variant.PHRASES:
                tiles = [*self.scene(target["word_id"], _PHRASES), f"omdat ze graag wilden {target['lemma']}"]
                distractors = ["vlak voor de deur", "terwijl de buurt sliep", "zonder hun warme jassen"]
            tiles[0] = tiles[0].capitalize()
            distractors[0] = distractors[0].capitalize()
            drafts.append(word_order.Draft(word_id=target["word_id"], reference_text="I stay home because my neighbour likes to walk when it rains.",
                                           learning_text=" ".join(tiles).capitalize() + ".", tiles=tiles,
                                           extras=[word_order.Extra(text=x, why="This changes the meaning.") for x in distractors[:opts.extras]],
                                           pattern=target["pattern"], explanation="After omdat, the finite verb follows the subject.",
                                           target_form=target["lemma"]))
        return drafts

    def solve(self, proposals, variant):
        """Approve a same-membership alternative, even if the canonical order differs."""

        orders = [[0, 1, 2, 3]] if variant == word_order.Variant.PHRASES else [[0, 1, 2, 3, 4], [0, 1, 4, 2, 3]]
        return [word_order.Verdict(word_id=item.draft.word_id, valid=True, reason="Grounded", orders=orders)
                for item in proposals]

    def confirm(self, proposals, variant):
        """Accept each solved fixture, e.g. a two-clause bank."""
        return [item.solution for item in proposals]

    def judge(self, draft, order):
        """Accept a fronted reason clause and nothing else, or fail like an offline provider."""
        if not self.available:
            raise OSError("Provider unavailable")
        return order == [1, 2, 3, 4, 0]


class OrderTests(unittest.TestCase):
    """Exercise the new round through the shared selector, stock and activity boundaries."""

    def setUp(self):
        """Use one isolated catalog with the existing synthetic vocabulary."""

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = library_db.LibraryDb(Path(folder.name) / "catalog.sqlite3")
        self.db.initialize()
        sentence_fixtures.seed(self.db)
        self.provider = Provider()
        self.engine = word_order_service.Service(self.db, self.provider)

    def test_stock_consumption_alternate_and_independent_activity(self):
        """A valid alternative is fully correct and updates only the new practice history."""

        opts = word_order.Options(count=1, extras=1)
        self.engine.start(opts, lambda _: None, background=True)
        self.assertIsNone(self.db.word_order.active())
        self.provider.available = False
        session = self.engine.start(opts, lambda _: None)
        row = self.db.word_order.current(session)
        trial = [0, 1, 4, 2, 3]
        self.db.word_order.save_draft(row["id"], trial)
        self.assertEqual(json.loads(self.db.word_order.current(session)["draft_json"]), trial)
        answer = self.db.word_order.answer(row["id"], trial, 1200)
        self.assertEqual(answer["outcome"], "correct")
        self.assertEqual(self.db.word_order.answer(row["id"], [3, 0], 900), answer)
        self.assertEqual(self.db.word_order.resume(), session)
        self.db.word_order.viewed(row["id"])
        self.assertIsNone(self.db.word_order.resume())
        self.assertEqual(practice_activity.read(self.db).week[-1].word_order, 1)
        self.assertTrue(all(row["attempts"] == 0 for row in self.db.reviews.candidates("to_learning")))

    def test_omitted_and_extra_blocks_get_partial_credit(self):
        """An otherwise plausible order can receive partial credit and specific exclusions."""

        session = self.engine.start(word_order.Options(count=1, extras=2), lambda _: None)
        row = self.db.word_order.current(session)
        answer = self.db.word_order.answer(row["id"], [0, 1, 3, 2, 5], 1100)
        grade = word_order.Grade.model_validate_json(answer["grade_json"])
        self.assertFalse(grade.correct)
        self.assertEqual(grade.excluded, [5])
        self.assertEqual(grade.omitted, [4])
        self.assertAlmostEqual(grade.partial, 0.6)
        day, = practice_score.daily(self.db)
        self.assertEqual((day.score, day.answers, day.modes[0].track), (0.6, 1, practice_tracks.Track.WORD_ORDER))
        verdict = word_order.Verdict.model_validate_json(row["validation_json"])
        verdict.orders.append([0, 1, 2, 3, 5])
        with self.assertRaises(ValueError):
            verdict.check(word_order.Draft.model_validate_json(row["body_json"]))

    def test_unlisted_order_is_judged_without_changing_the_solutions(self):
        """Replay the HP's refused 'Die Schwester brachte damals den Kuchen', a real mistake and an outage."""

        natural, broken = [1, 2, 3, 4, 0], [4, 0, 1, 2, 3]
        for order, online, outcome in ((natural, True, "correct"), (broken, True, "wrong"), (natural, False, "wrong")):
            with self.subTest(order=order, online=online):
                self.provider.available = True
                row = self.db.word_order.current(self.engine.start(word_order.Options(count=1), lambda _: None))
                for instant in (list(range(5)), order[:-1], [*order[:-1], 5], [*order, 5]):
                    self.assertFalse(self.engine.needs_review(row, instant))
                self.assertTrue(self.engine.needs_review(row, order))
                self.provider.available = online
                result = self.engine.check(row, order, 900)
                grade = word_order.Grade.model_validate_json(result["grade_json"])
                self.assertEqual((result["outcome"], grade.unjudged), (outcome, not online))
                self.assertEqual(grade.solution == order, outcome == "correct")
                self.assertEqual(result["validation_json"], row["validation_json"])

    def test_judge_compares_whole_sentences_and_decides_last(self):
        """Send words rather than block numbers, with the comma where the learner put it."""

        draft, = self.provider.generate([dict(word_id=1, lemma="lopen", pattern="subordinate")], word_order.Options())
        draft.tiles.insert(1, word_order.COMMA)
        learner = "omdat mijn buurman graag wil lopen als het regent, Ik blijf thuis"
        for valid in (True, False):
            reply = dict(corrected=draft.learning_text, reason="Both verbs are in place.", valid=valid)
            with mock.patch("lexifluent.openai_client.responses_api_request", return_value={"output_text": json.dumps(reply)}) as call:
                judge = word_order_generate.Generator(pair=self.db.pair).judge
                self.assertEqual(judge(draft, [2, 3, 4, 5, 1, 0]), valid)
        payload = call.call_args.args[1]
        model = "Ik blijf thuis, omdat mijn buurman graag wil lopen als het regent"
        self.assertEqual(json.loads(payload["input"]), dict(reference_text=draft.reference_text, model_sentence=model, learner_sentence=learner))
        self.assertEqual(list(payload["text"]["format"]["schema"]["properties"]), ["corrected", "reason", "valid"])
        self.assertIn("Dutch main clause exactly one phrase", payload["instructions"])

    def test_blind_solver_cannot_replace_the_writer(self):
        """A different permutation alone cannot override the sentence used for the grammar explanation."""

        original = self.provider.solve

        def disagree(proposals, variant):
            """Confirm just the alternate ordering from the fixture solver."""
            return [item.model_copy(update={"orders": [item.orders[1]]}) for item in original(proposals, variant)]

        opts = word_order.Options(count=1)
        with mock.patch.object(self.provider, "solve", side_effect=disagree), self.assertRaises(practice_round.IncompleteRound):
            self.engine.start(opts, lambda _: None)
        self.assertFalse(self.db.word_order.approved(opts, practice_ready.question_policy(self.engine)))

    def test_copied_translation_and_missing_clause_boundary(self):
        """Reject the HP's copied German prompt even if a blind solver accepts the order."""
        tiles = ["In diesem Fall", "wird der Arzt kommen,", "weil der Patient", "krank ist"]
        opts = word_order.Options(variant=word_order.Variant.PHRASES, extras=0)
        proposal = word_order.Proposal(word_id=1, tiles=tiles, pattern="embedded", target_form="Fall",
                                       extras=[], reference_text=" ".join(tiles).lower(), explanation="Controlla il verbo.")
        with self.assertRaisesRegex(ValueError, "copies"):
            proposal.as_draft("de").check(1, opts, language="de")
        proposal.reference_text = "In questo caso il medico verrà perché il paziente è malato."
        proposal.as_draft("de").check(1, opts, language="de")
        proposal.tiles[1] = proposal.tiles[1].rstrip(",")
        proposal.tiles[0] = "Im ersten Fall, im zweiten Fall"
        with self.assertRaisesRegex(ValueError, "comma"):
            proposal.as_draft("de").check(1, opts, language="de")

    def test_german_phrase_cannot_leave_its_article_behind(self):
        """Reject the HP's split noun phrase without confusing a separable verb with an article."""
        opts = word_order.Options(variant=word_order.Variant.PHRASES, extras=0)
        tiles = ["Heute weht ein", "starker Wind,", "obwohl die Sonne", "hell am Himmel steht"]
        draft = word_order.Proposal(word_id=1, tiles=tiles, pattern="fronting", target_form="Wind", extras=[],
                                    reference_text="Oggi soffia un vento forte, sebbene il sole splenda luminoso nel cielo.",
                                    explanation="Il verbo va alla fine della subordinata.")
        with self.assertRaisesRegex(ValueError, "article"):
            draft.as_draft("de").check(1, opts, language="de")
        draft.tiles = ["Der Mann kauft ein", "und geht danach", "bei starkem Wind", "nach Hause"]
        draft.as_draft("de").check(1, opts, language="de")

    def test_literal_solutions_in_both_modes(self):
        """Only complete matching blocks count, e.g. no numeric IDs or rewritten phrases."""
        for variant in word_order.Variant:
            opts = word_order.Options(count=1, variant=variant)
            target = dict(word_id=1, lemma="lopen", pattern=variant.patterns[0])
            draft, = self.provider.generate([target], opts)
            tiles = draft.prompt_blocks[:len(draft.tiles)]
            alt = tiles[1:] + tiles[:1]
            result = dict(rejection="", orders=[alt, tiles])
            solution = word_order_generate.Solution(**result)
            verdict = solution.verdict(draft)
            verdict.check(draft)
            self.assertEqual(verdict.orders[0], list(range(1, len(tiles))) + [0])
            with self.assertRaises(ValueError):
                word_order_generate.Solution(**dict(result, orders=[list(range(len(tiles)))]))
            for block in ("unknown", tiles[1], draft.extras[0].text):
                bad = dict(result, orders=[tiles, [block, *tiles[1:]]])
                solution = word_order_generate.Solution(**bad)
                with self.assertRaises(ValueError):
                    solution.verdict(draft).check(draft)

    def test_blind_schema_hides_solution_and_audit_checks_translation(self):
        """Bind every block to its own bank and reject missing details even after blind agreement."""
        generator = word_order_generate.Generator(pair=self.db.pair)
        opts = word_order.Options(count=1)
        target = dict(word_id=1, lemma="lopen", meaning="walk", pattern="subordinate")
        draft, = self.provider.generate([target], opts)

        def audit_bank():
            """Use both real stages with one saved bank, e.g. a disputed alternative."""
            item = word_order.Pending(lexeme=target, draft=draft)
            item.solution, = generator.solve([item], opts.variant)
            return generator.confirm([item], opts.variant)

        tiles = draft.prompt_blocks[:len(draft.tiles)]
        alt = tiles[1:] + tiles[:1]
        result = {"q_1": dict(rejection="", orders=[tiles, alt])}
        incomplete = dict(valid=True, reason="", situation_issue="", target_issue="", reference_issue="",
                          links=[dict(learning_text=["ik"], reference_text=["I"])])
        with (
            mock.patch("lexifluent.word_order_generate.random.shuffle", lambda bank: bank.reverse()),
            mock.patch("lexifluent.openai_client.responses_api_request") as call,
        ):
            rejected = dict(valid=False, reason="Invalid order")
            audit = {"q_1": incomplete, "alt_1_0": rejected}
            call.side_effect = [{"output_text": json.dumps(obj)} for obj in (result, audit)]
            verdict, = audit_bank()
            self.assertFalse(verdict.valid)
            self.assertIn("without a matched counterpart", verdict.reason)
            solve, review = [entry.args[1] for entry in call.call_args_list]
            blind = json.loads(solve["input"])["questions"]["q_1"]
            self.assertEqual(blind["blocks"], draft.prompt_blocks[::-1])
            self.assertNotIn("learning_text", blind)
            order = solve["text"]["format"]["schema"]["$defs"]["q_1"]["properties"]["orders"]["items"]
            self.assertEqual(order["items"]["enum"], blind["blocks"])
            self.assertEqual(order["minItems"], len(tiles))
            self.assertIn("read the English sentence on its own, as if there were no Dutch sentence", review["instructions"])
            confirmed = json.loads(review["input"])["questions"]["q_1"]
            self.assertEqual(confirmed["learning_text"], draft.learning_text)
            self.assertEqual((confirmed["lemma"], confirmed["meaning"], confirmed["target_form"]),
                             (target["lemma"], target["meaning"], draft.target_form))
            self.assertEqual(confirmed["alternatives"], {"alt_1_0": " ".join(draft.tiles[1:] + draft.tiles[:1])})
            incomplete["links"] = [dict(learning_text=[draft.learning_text], reference_text=[draft.reference_text])]
            call.side_effect = [{"output_text": json.dumps(obj)} for obj in (result, audit)]
            verdict, = audit_bank()
            verdict.check(draft)
            self.assertEqual(verdict.orders, [list(range(len(tiles)))])
            for field in ("situation_issue", "target_issue", "reference_issue"):
                with self.subTest(field=field):
                    audit["q_1"] = dict(incomplete, **{field: "Unsupported detail"})
                    call.side_effect = [{"output_text": json.dumps(obj)} for obj in (result, audit)]
                    verdict, = audit_bank()
                    self.assertFalse(verdict.valid)
                    self.assertEqual(verdict.reason, "Unsupported detail")
            # The writer gets one revision, so it has to hear about every problem at once.
            audit["q_1"] = dict(incomplete, situation_issue="Odd event.", reference_issue="Stiff wording.")
            call.side_effect = [{"output_text": json.dumps(obj)} for obj in (result, audit)]
            verdict, = audit_bank()
            self.assertEqual(verdict.reason, "Odd event. Stiff wording.")

    def test_stages_share_the_block_rule_of_their_mode(self):
        """Keep the AI steps agreed, e.g. on 'dat de supermarkt' and 'weer open is', or that 'slaapt nog' is no block."""

        generator = word_order_generate.Generator(pair=self.db.pair)
        for variant in word_order.Variant:
            opts = word_order.Options(count=1, variant=variant)
            target = dict(word_id=1, lemma="lopen", meaning="walk", pattern=variant.patterns[0])
            draft, = self.provider.generate([target], opts)
            solution = word_order.Verdict(word_id=1, valid=True, reason="", orders=[list(range(len(draft.tiles)))])
            item = word_order.Pending(lexeme=target, draft=draft, solution=solution)
            stages = ((generator.generate, [target], opts), (generator.solve, [item], variant), (generator.confirm, [item], variant))
            with mock.patch("lexifluent.openai_client.responses_api_request", side_effect=OSError("offline")) as call:
                for stage, *args in stages:
                    self.assertRaises(OSError, stage, *args)
            prompts = [sent.args[1]["instructions"] for sent in call.call_args_list]
            phrases = variant == word_order.Variant.PHRASES
            self.assertEqual(["cut directly after its subject" in prompt for prompt in prompts], [phrases] * len(stages))
            # The blind solver only orders the blocks of Word order. It does not judge how they were cut.
            self.assertEqual(["'slaapt nog'" in prompt for prompt in prompts], [not phrases, False, not phrases])

    def test_structural_repair_keeps_word_and_pattern_within_budget(self):
        """A duplicated tile gets one targeted retry, e.g. no third draft for a one-question round."""
        original = self.provider.generate
        requests = []

        def duplicate(targets, opts):
            """Repeat the same broken extra to verify the replacement budget."""
            requests.extend(targets)
            draft, = original(targets, opts)
            draft.extras[0].text = draft.tiles[0]
            return [draft]

        with mock.patch.object(self.provider, "generate", side_effect=duplicate), self.assertRaises(practice_round.IncompleteRound):
            self.engine.start(word_order.Options(count=1), lambda _: None)
        first, repair = requests
        self.assertEqual(repair["word_id"], first["word_id"])
        self.assertEqual(repair["pattern"], first["pattern"])
        self.assertEqual(repair["previous_draft"]["tiles"][0], repair["previous_draft"]["extras"][0]["text"])
        self.assertIn("distinct", repair["quality_feedback"])

    def test_legacy_numeric_stock_is_skipped(self):
        """A previously staged question cannot enter a fresh round after the audit changes."""
        opts = word_order.Options(count=1)
        self.engine.start(opts, lambda _: None, background=True)
        with self.db._connect() as conn:
            conn.execute("UPDATE word_order_questions SET prompt_version=3")
        with self.assertRaises(practice_ready.RoundNotReady):
            self.engine.start(opts, lambda _: None, cached_only=True)
        self.assertFalse(self.db.word_order.approved(opts, practice_ready.question_policy(self.engine)))

    def test_variants_consume_independent_stock_and_keep_both_rounds(self):
        """Practice clauses without stopping a word round or mixing the two progress histories."""

        opts = word_order.Options(count=1, extras=1)
        phrases = opts.model_copy(update={"variant": word_order.Variant.PHRASES})
        for request in (opts, phrases):
            messages = []
            self.engine.start(request, messages.append, background=True)
            self.assertIn("Validated questions 0/1 · 0%", messages[0])
            self.assertIn("Validated questions 1/1 · 100%", messages[-1])
        self.provider.available = False
        words = self.engine.start(opts, lambda _: None)
        grouped = self.engine.start(phrases, lambda _: None)
        self.assertEqual(self.db.word_order.resume(), words)
        self.assertEqual(self.db.word_order.resume(phrases.variant), grouped)
        row = self.db.word_order.current(grouped)
        draft = word_order.Draft.model_validate_json(row["body_json"])
        self.assertGreaterEqual(min(len(tile.split()) for tile in draft.bank), 2)
        self.db.word_order.answer(row["id"], [0, 1, 2, 3], 1000)
        day = practice_activity.read(self.db).week[-1]
        self.assertEqual((day.word_order, day.phrase_order), (0, 1))
        self.assertEqual(len(self.db.word_order.results(phrases.variant)), 1)
        self.assertFalse(self.db.word_order.results(opts.variant))

    def test_upgrade_preserves_original_drafts_and_checked_stock(self):
        """Move a 0.6.31 word round and its untouched spare into the renamed mode."""

        opts = word_order.Options(count=1)
        session = self.engine.start(opts, lambda _: None)
        row = self.db.word_order.current(session)
        self.db.word_order.save_draft(row["id"], [3, 1])
        self.engine.start(opts, lambda _: None, background=True)
        with self.db._connect() as conn:
            conn.execute("PRAGMA user_version = 0")
            conn.execute("DROP INDEX idx_word_order_active")
            for table in ("word_order_sessions", "word_order_questions"):
                conn.execute(f"ALTER TABLE {table} DROP COLUMN variant")
            conn.execute("CREATE UNIQUE INDEX idx_word_order_active ON word_order_sessions(status) WHERE status='active'")
            for table in ("word_order_sessions", "word_order_stock"):
                conn.execute(f"UPDATE {table} SET options_json=json_remove(options_json,'$.variant')")
        self.db.initialize()
        self.assertEqual(self.db.word_order.resume(), session)
        self.assertEqual(json.loads(self.db.word_order.current(session)["draft_json"]), [3, 1])
        policy = practice_ready.question_policy(self.engine)
        self.assertEqual(len(self.db.stock.questions(practice_tracks.Track.WORD_ORDER, opts, policy)), 1)

    def test_resize_uses_checked_questions_before_uncached_due_words(self):
        """Reuse unseen approvals from a differently sized round and pay only for a shortfall."""

        opts = word_order.Options(count=2, variant=word_order.Variant.PHRASES)
        self.engine.start(opts, lambda _: None, background=True)
        policy = practice_ready.question_policy(self.engine)
        stock = self.db.stock.questions(practice_tracks.Track.PHRASE_ORDER, opts, policy)
        approved = {row["lookup_id"] for row in stock}
        due = next(row for row in self.db.reviews.candidates("to_learning") if row["lookup_id"] not in approved)
        stamp = time.time() - 60
        with self.db._connect() as conn:
            conn.execute("INSERT INTO practice_states(word_id,direction,card_json,due_at) VALUES(?,?,?,?)",
                         (due["word_id"], "to_learning", practice.ReviewPolicy.new_card(due["word_id"], stamp), stamp))

        with mock.patch.object(self.provider, "generate", wraps=self.provider.generate) as generate:
            smaller = self.engine.start(opts.model_copy(update={"count": 1}), lambda _: None)
            generate.assert_not_called()
            self.assertEqual(self.db.word_order.summary(smaller)["planned"], 1)
            larger = self.engine.start(opts.model_copy(update={"count": 3}), lambda _: None)
            self.assertEqual(self.db.word_order.summary(larger)["planned"], 3)
            generate.assert_called_once()
            self.assertEqual([target["word_id"] for target in generate.call_args.args[0]], [due["word_id"]])

    def test_failed_replacement_clears_old_counter_until_resumed(self):
        """Keep a prior draft available and show its count only when it is actually open."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        opts = word_order.Options(count=2, variant=word_order.Variant.PHRASES)
        previous = self.engine.start(opts, lambda _: None)
        panel = library_word_order.Panel(self.db, variant=opts.variant, engine=self.engine)
        self.addCleanup(panel.close)
        panel.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        panel.show()
        panel.activate()
        app.processEvents()
        self.assertEqual(panel._counter.text(), "0 / 2 answered")
        panel._options.fields["count"].setValue(3)
        with mock.patch.object(self.engine, "start", side_effect=ValueError("Round unavailable")):
            panel._new()
            self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(5000))
            app.processEvents()
        self.assertEqual(panel._counter.text(), "")
        self.assertEqual(panel._prompt.text(), "Could not prepare this round")
        self.assertTrue(panel._problem.isVisible())
        self.assertEqual(self.db.word_order.active(opts.variant), previous)
        panel._next.click()
        self.assertFalse(panel._problem.isVisible())
        self.assertEqual(panel._counter.text(), "0 / 2 answered")

    def test_changed_settings_keep_an_unopened_round_at_hand(self):
        """Offer the saved round after a restart when a new one with the changed settings is unavailable."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        previous = self.engine.start(word_order.Options(count=2), lambda _: None)
        panel = library_word_order.Panel(self.db, engine=self.engine)
        self.addCleanup(panel.close)
        panel.load_round = mock.Mock(side_effect=ValueError("Round unavailable"))
        panel.renew()
        self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(5000))
        app.processEvents()
        self.assertEqual(panel._next.text(), "Resume previous round")
        self.assertFalse(panel._next.isHidden())
        self.assertEqual(panel.round_id, previous)

    def _drag(self, source, row, target, end, *, drop=True):
        """Pull a block's center to a point in a list with real mouse events, e.g. the second one to the first."""

        left, start = QtCore.Qt.MouseButton.LeftButton, source.visualItemRect(source.item(row)).center()
        end = source.viewport().mapFrom(target.viewport().window(), target.viewport().mapTo(target.window(), end))
        QtTest.QTest.mousePress(source.viewport(), left, pos=start)
        for step in range(1, 11):
            point = QtCore.QPointF(start + (end - start) * step / 10)
            event = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, point, source.viewport().mapToGlobal(point),
                                      QtCore.Qt.MouseButton.NoButton, left, QtCore.Qt.KeyboardModifier.NoModifier)
            QtWidgets.QApplication.sendEvent(source.viewport(), event)
        if drop:
            QtTest.QTest.mouseRelease(source.viewport(), left, pos=end)

    def _open_board(self, selected, *, width=800):
        """Show a board of six words without a round, e.g. with *de kat zit* already in the sentence."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        board = library_order_blocks.Board(library_order_replay.Correction())
        self.addCleanup(board.close)
        board.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        board.resize(width, 330)
        board.show()
        board.open(["de", "kat", "zit", "vandaag", "op", "de oude stoel"], [2, 0, 5, 4, 1, 3], selected)
        app.processEvents()
        saved = []
        board.changed.connect(saved.append)
        return board, saved

    def test_drag_opens_a_gap_and_saves_only_the_drop(self):
        """Move blocks within the sentence and between the lists, with one saved draft per drop."""

        board, saved = self._open_board([0, 1, 2, 3])
        bank, answer = board._bank, board._answer
        first = answer.visualItemRect(answer.item(0)).center()
        self._drag(answer, 3, answer, first, drop=False)
        gaps = [answer.item(row).data(library_order_blocks._ROLE + 2) for row in range(answer.count())]
        self.assertEqual((gaps, answer.item(0).text()), ([True, False, False, False], "vandaag"))
        self.assertEqual((board._carrier.isVisible(), board.selected, saved), (True, [0, 1, 2, 3], []))
        QtTest.QTest.mouseRelease(answer.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=first)
        self.assertEqual((board._carrier.isVisible(), board.selected, saved), (False, [3, 0, 1, 2], [[3, 0, 1, 2]]))
        self.assertFalse(any(answer.item(row).data(library_order_blocks._ROLE + 2) for row in range(answer.count())))

        self._drag(answer, 0, answer, QtCore.QPoint(answer.viewport().width() - 5, first.y()))
        self.assertEqual(board.selected, [0, 1, 2, 3])
        self._drag(bank, 1, answer, answer.visualItemRect(answer.item(2)).center())  # *op* takes the place of *zit*.
        self.assertEqual(board.selected, [0, 1, 4, 2, 3])
        self._drag(answer, 0, bank, QtCore.QPoint(300, 20))
        self.assertEqual(board.selected, [1, 4, 2, 3])
        self.assertEqual([bank.item(row).text() for row in range(bank.count())], ["de", "de oude stoel"])
        self.assertEqual(len(saved), 4)

    def test_drag_lands_on_the_nearest_wrapped_line(self):
        """Keep every gap reachable when the sentence wraps, and never move a block that was only lifted."""

        board, _ = self._open_board([0, 1, 2, 3, 4, 5], width=330)
        answer = board._answer
        rects = [answer.visualItemRect(answer.item(row)) for row in range(answer.count())]
        self.assertGreater(rects[-1].top(), rects[0].bottom())
        for row, rect in enumerate(rects):
            with self.subTest(row=row):
                nudge = QtCore.QPoint(QtWidgets.QApplication.startDragDistance() + 2, 0)
                self._drag(answer, row, answer, rect.center() + nudge)
                self.assertEqual(board.selected, [0, 1, 2, 3, 4, 5])
        self._drag(answer, 0, answer, QtCore.QPoint(answer.viewport().width() - 5, rects[-1].center().y()))
        self.assertEqual(board.selected, [1, 2, 3, 4, 5, 0])
        self._drag(answer, 4, answer, rects[0].topLeft())
        self.assertEqual(board.selected, [5, 1, 2, 3, 4, 0])

    def test_interrupted_or_locked_drag_changes_nothing(self):
        """Put the block back on Esc, a lost window or a closed page, and keep a checked answer still."""

        board, saved = self._open_board([0, 1, 2, 3])
        answer, left = board._answer, QtCore.Qt.MouseButton.LeftButton
        end = answer.visualItemRect(answer.item(0)).center()
        stops = (lambda: QtTest.QTest.keyClick(answer, QtCore.Qt.Key.Key_Escape),
                 lambda: QtWidgets.QApplication.sendEvent(answer.viewport(), QtCore.QEvent(QtCore.QEvent.Type.WindowDeactivate)),
                 lambda: (board.hide(), board.show()))
        for stop in stops:
            self._drag(answer, 3, answer, end, drop=False)
            self.assertTrue(board._carrier.isVisible())
            stop()
            QtTest.QTest.mouseRelease(answer.viewport(), left, pos=end)
            self.assertEqual((board._carrier.isVisible(), board.selected, saved), (False, [0, 1, 2, 3], []))
            self.assertEqual([answer.item(row).text() for row in range(4)], ["de", "kat", "zit", "vandaag"])
        board.reveal(None)  # A correct answer stays visible but can no longer be changed.
        self._drag(answer, 3, answer, end)
        self.assertEqual((board.selected, saved), ([0, 1, 2, 3], []))

    def test_click_drop_and_animated_feedback(self):
        """Click blocks, drag one to the front, then verify native correction and saved draft."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        opts = word_order.Options(count=1, extras=2)
        self.engine.start(opts, lambda _: None)
        panel = library_word_order.Panel(self.db, engine=self.engine)
        self.addCleanup(panel.close)
        panel.resize(850, 680)
        panel.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        panel.show()
        panel.activate()
        app.processEvents()
        bank, answer = panel._board._bank, panel._board._answer
        for idx in (0, 1, 5):
            item = next(bank.item(row) for row in range(bank.count()) if bank.item(row).data(library_order_blocks._ROLE) == idx)
            QtTest.QTest.mouseClick(bank.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=bank.visualItemRect(item).center())
            app.processEvents()
        self.assertEqual(panel._board.selected, [0, 1, 5])
        self._drag(answer, 1, answer, answer.visualItemRect(answer.item(0)).center())
        self.assertEqual(panel._board.selected, [1, 0, 5])
        self.assertEqual(json.loads(self.db.word_order.current(panel.round_id)["draft_json"]), [1, 0, 5])
        panel._check.click()
        app.processEvents()
        self.assertTrue(panel._moves.isVisible())
        self.assertTrue(panel._board.isVisible())
        self.assertTrue(panel._moves._canvas.isVisible())
        panel._moves._clock.stop()
        panel._moves._time.setValue(0)
        start = panel._moves._canvas.grab().toImage()
        panel._moves._time.setValue(1000)
        self.assertNotEqual(start, panel._moves._canvas.grab().toImage())
        panel._moves._view.setCurrentIndex(1)
        self.assertTrue(panel._moves._arrows.isVisible())
        self.assertFalse(panel._moves._canvas.isVisible())
        self.assertIn("Leave out", panel._note.text())
        self.assertFalse(panel._moves.grab().isNull())
        panel._next.click()
        self.assertTrue(panel._finished)

    def test_blocks_stay_locked_while_a_new_order_is_reviewed(self):
        """Keep the window responsive and the submitted order fixed, then show either verdict or an outage note."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        for online, note in ((False, "could not check"), (True, "also works")):
            with self.subTest(online=online):
                self.provider.available = True
                self.engine.start(word_order.Options(count=1), lambda _: None)
                panel = library_word_order.Panel(self.db, engine=self.engine)
                self.addCleanup(panel.close)
                panel.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
                panel.show()
                panel.activate()
                app.processEvents()
                for idx in (1, 2, 3, 4, 0):
                    panel._board._move(idx, True, -1)
                self.provider.available = online
                proceed, judge = threading.Event(), self.provider.judge

                def wait(draft, order):
                    """Hold the reply until the locked board was inspected."""
                    proceed.wait(5)
                    return judge(draft, order)

                with mock.patch.object(self.provider, "judge", side_effect=wait) as asked:
                    panel._check.click()
                    app.processEvents()
                    self.assertFalse(panel._board.isEnabled() or panel._check.isEnabled() or panel._result.isVisible())
                    panel._submit()
                    proceed.set()
                    self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(5000))
                    app.processEvents()
                    asked.assert_called_once()
                self.assertTrue(panel._board.isEnabled() and panel._report.isEnabled())
                self.assertIn(note, panel._note.text())
                self.assertEqual(panel._replay.isVisible(), not online)

    def test_saved_blocks_hide_capitals_until_feedback_in_both_modes(self):
        """Show neutral labels in the tray, tooltips and draft, e.g. 'Na het lange overleg' gives no start clue."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        for variant in word_order.Variant:
            with self.subTest(variant=variant):
                opts = word_order.Options(count=1, variant=variant)
                session = self.engine.start(opts, lambda _: None)
                row = self.db.word_order.current(session)
                draft = word_order.Draft.model_validate_json(row["body_json"])
                self.assertTrue(draft.tiles[0][0].isupper())
                panel = library_word_order.Panel(self.db, variant=variant, engine=self.engine)
                self.addCleanup(panel.close)
                panel.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
                panel.show()
                panel.activate()
                app.processEvents()

                board = panel._board
                for idx in range(board._bank.count()):
                    item = board._bank.item(idx)
                    label = draft.bank[item.data(library_order_blocks._ROLE)].lower()
                    self.assertEqual((item.text(), item.toolTip()), (label, label))
                board._move(0, True, -1)
                self.assertEqual(board._answer.item(0).text(), draft.tiles[0].lower())

                panel._check.click()
                self.assertEqual(panel._answer.text(), draft.learning_text)
                self.assertEqual(panel._moves._canvas._bank[0], draft.tiles[0])

    def test_phrase_replay_reflows_without_covering_controls(self):
        """Wrap full clauses after resizing, while leaving the scrubber clear below the canvas."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        view = library_order_replay.Correction()
        self.addCleanup(view.close)
        view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        view.show()
        bank = ["na het lange overleg", "bleven de nieuwe buren", "in de keuken",
                "omdat ze samen naar huis wilden lopen", "vlak voor de deur"]
        colors = {idx: "#90c7f3" for idx in range(len(bank))}
        view.set_order(bank, colors, [3, 4, 0, 2], [0, 1, 2, 3])
        view._clock.stop()
        for width in (950, 545):
            view.resize(width, view.layout().totalHeightForWidth(width))
            app.processEvents()
            canvas = view._canvas
            self.assertGreaterEqual(canvas.height(), canvas.heightForWidth(canvas.width()))
            self.assertLess(canvas.geometry().bottom(), view._time.geometry().top())

    def test_correction_captions_fit_at_double_scale(self):
        """Keep both correction views' captions below the top edge and above their chips, e.g. at 24 pt."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        app.setQuitOnLastWindowClosed(False)
        view = library_order_replay.Correction()
        self.addCleanup(view.close)
        for widget in (view._canvas, view._arrows):
            widget.setStyleSheet("font-size:24pt;")
            widget.ensurePolished()
            widget.resize(1100, 700)
        view.set_order(["na het overleg", "bleven ze"], {0: "#90c7f3", 1: "#c6b0f5"}, [1, 0], [0, 1])
        view._clock.stop()
        view._time.setValue(0)
        caption = view._canvas.fontMetrics().height()
        slots, _ = view._arrows._slots([0, 1], 5, 400)
        for tops in (view._canvas._start, slots):
            self.assertGreater(min(rect.top() for rect in tops.values()), caption)
        image = view._canvas.grab().toImage()
        # The third pixel row lies inside the border, where clipped letters used to appear.
        row = {image.pixel(x, 3) for x in range(20, image.width() - 20)}
        self.assertEqual(len(row), 1)
