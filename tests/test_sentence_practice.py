"""Verify sentence translation, adaptive word/form learning and transactional evidence.

Example: `python -m unittest tests.test_sentence_practice` uses actual SQLite and FSRS without API calls.
"""

import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np

from tests import sentence_fixtures as fixtures
from tests import verb_fixtures
from lexifluent import language_pairs
from lexifluent import practice_round
from lexifluent import library_db
from lexifluent import practice
from lexifluent import practice_activity
from lexifluent import practice_ready
from lexifluent import practice_tracks
from lexifluent import sentence_generate
from lexifluent import sentence_practice as sentences
from lexifluent import sentence_select
from lexifluent import sentence_service
from lexifluent import sentence_stats


class SentenceTests(unittest.TestCase):
    """Check real learning behavior and failure boundaries; e.g. one grammar mistake cannot erase known vocabulary."""

    def setUp(self) -> None:
        """Keep histories isolated and populate genuine source clicks; e.g. no personal vocabulary is read."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        fixtures.seed(self.db)
        self.provider = fixtures.FakeSentenceProvider()
        self.engine = sentence_service.SentenceService(self.db, self.provider)

    def _round(self, **changes) -> str:
        """Prepare a fully audited fixture round; e.g. direction changes use the same underlying saved concepts."""

        return self.engine.start(fixtures.options(**changes), lambda _: None)

    def _answer(self, row: dict, answer: str | None = None) -> dict:
        """Submit and check the original attempt; e.g. exact approved answers follow the local fast path."""

        key = "learning_text" if row["direction"] == "to_learning" else "reference_text"
        self.db.sentence.submit(row["id"], answer or row["content"][key], 2200)
        return self.engine.check(row["id"], lambda _: None)

    def test_writer_repeated_features_count_once(self):
        """Normalize a repeated label before audit, e.g. two plural tags on one noun."""
        word = sentences.WordUse(word_id=2, learning_forms=["fietsen"], reference_forms=["bicycles"],
                                 features=["plural", "plural"], explanation="Plural noun")
        self.assertEqual(word.features, ["plural"])

    def test_base_form_cannot_smuggle_an_imperative_into_grading(self):
        """Reject conflicting draft tags, e.g. a German infinitive falsely labelled imperative."""
        row = self.db.sentence.current(self._round())
        draft = sentences.Draft.model_validate(row["content"])
        draft.words[0].features = ["base", "imperative"]
        plan = dict(words=row["content"]["words"], anchor_word_id=draft.anchor_word_id, max_words=3, allow_context_change=True)
        with self.assertRaisesRegex(ValueError, "base alone"):
            draft.check(plan)

    def test_two_directions_have_distinct_word_and_sentence_schedules(self) -> None:
        """Keep reading and writing histories separate; e.g. successful English comprehension cannot imply Dutch production mastery."""

        for direction in (practice.Direction.TO_LEARNING, practice.Direction.TO_REFERENCE):
            messages = []
            session = self.engine.start(fixtures.options(direction=direction), messages.append)
            self.assertIn("Validated questions 1/1 · 100%", messages[-1])
            row = self.db.sentence.current(session)
            result = self._answer(row)
            self.assertEqual(result["outcome"], "correct")
        with self.db._connect() as conn:
            states = conn.execute("SELECT direction,COUNT(*) FROM sentence_states GROUP BY direction").fetchall()
            self.assertEqual({row[0]: row[1] for row in states}, {"to_learning": 3, "to_reference": 3})
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(self.provider.graded, [])

    def test_original_forms_are_adapted_and_supporting_words_are_allowed(self) -> None:
        """Use saved words as targets rather than a restrictive word list; e.g. slim becomes slimste and neighbour can be newly supplied."""

        row = self.db.sentence.current(self._round())
        self.assertIn("slimste", row["content"]["learning_text"])
        self.assertIn("fietsen", row["content"]["learning_text"])
        self.assertIn("zou", row["content"]["learning_text"])
        self.assertIn("buurman", row["content"]["learning_text"])
        requested = self.provider.calls[0][0][0]["words"]
        self.assertEqual({word["lemma"] for word in requested}, {"slim", "fiets", "lopen"})
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM vocab_words").fetchone()[0], 3)

    def test_submission_is_durable_idempotent_and_activity_counts_sentences_once(self) -> None:
        """Count one typed answer with several target words as one practice event; e.g. pending correction already quiets reminders."""

        session = self._round()
        self.assertEqual(self.db.sentence.summary(session)["shown"], 0)
        row = self.db.sentence.current(session)
        self.assertEqual(row, self.db.sentence.current(session))
        original = self.db.sentence.submit(row["id"], fixtures.DUTCH, 1234)
        again = self.db.sentence.submit(row["id"], "Another attempt", 9999)
        self.assertEqual(original, again)
        data = practice_activity.read(self.db)
        self.assertEqual((data.answers, data.distinct_words, data.week[-1].sentences, data.week[-1].sentence_to_learning), (1, 3, 1, 1))
        self.assertEqual(self.db.practice.last_answer(time.time() + 1), original["answered_at"])
        resumed = library_db.LibraryDb(self.db.path).sentence.current(session)
        self.assertEqual(resumed["answer_text"], fixtures.DUTCH)

    def test_degree_error_keeps_meaning_credit_and_other_word_successes(self) -> None:
        """Diagnose the requested grammatical distinction; e.g. comparative instead of superlative fails form, not the adjective's lexical meaning."""

        row = self.db.sentence.current(self._round())
        result = self._answer(row, fixtures.DUTCH.replace("slimste", "slimmere"))
        self.assertEqual(result["outcome"], "wrong")
        stats = sentence_stats.snapshot(self.db)
        words = {word["word"]: word for word in stats["terms"]}
        self.assertEqual((words["slim"]["meaning_correct"], words["slim"]["form_failures"], words["slim"]["correct"]), (1, 1, 0))
        self.assertEqual(words["fiets"]["correct"], 1)
        features = {word["feature"]: word for word in stats["forms"]}
        self.assertEqual(features["superlative"]["failures"], 1)
        self.assertEqual(features["adjective_ending"]["failures"], 0)
        word = next(word for word in self.db.reviews.candidates("to_learning") if word["lemma"] == "slim")
        self.assertEqual((word["attempts"], word["failures"]), (1, 0))
        with self.db._connect() as conn:
            rating = conn.execute("SELECT rating FROM word_transfers WHERE sentence_id=? AND word_id=?",
                                  (row["id"], word["word_id"])).fetchone()[0]
            conn.execute("UPDATE word_transfers SET correct=0,rating=1 WHERE sentence_id=? AND word_id=?",
                         (row["id"], word["word_id"]))
            self.db.reviews.replay(conn, word["word_id"], "to_learning")
            conn.execute("PRAGMA user_version = 0")
            conn.execute("DELETE FROM settings WHERE key='practice_skill_reviews_rebuilt'")
        self.assertEqual(rating, 3)
        self.db.initialize()
        rebuilt = next(item for item in self.db.reviews.candidates("to_learning") if item["word_id"] == word["word_id"])
        self.assertEqual((rebuilt["failures"], rebuilt["card_json"]), (0, word["card_json"]))

    def test_valid_dutch_synonym_earns_sentence_credit_without_advancing_saved_target(self) -> None:
        """Preserve vocabulary-learning purpose alongside natural phrasing; e.g. intelligentste does not certify recall of slimste."""

        row = self.db.sentence.current(self._round())
        result = self._answer(row, fixtures.DUTCH.replace("slimste", "intelligentste"))
        self.assertEqual(result["outcome"], "correct")
        words = {item["surface"]: item for item in self.db.reviews.candidates("to_learning")}
        self.assertIsNone(words["slim"]["card_json"])
        self.assertEqual(words["slim"]["attempts"], 0)
        self.assertIsNotNone(words["fiets"]["card_json"])
        stats = {item["word"]: item for item in sentence_stats.snapshot(self.db)["terms"]}
        self.assertEqual((stats["slim"]["meaning_correct"], stats["slim"]["target_used"]), (1, 0))

    def test_valid_english_synonym_demonstrates_comprehension(self) -> None:
        """Accept meaningful English equivalents; e.g. smartest need not equal the model's cleverest example literally."""

        row = self.db.sentence.current(self._round(direction=practice.Direction.TO_REFERENCE))
        result = self._answer(row, fixtures.ENGLISH.replace("cleverest", "smartest"))
        self.assertEqual(result["outcome"], "correct")
        self.assertTrue(all(word["card_json"] for word in self.db.reviews.candidates("to_reference")))
        forms = {item["feature"]: item for item in sentence_stats.snapshot(self.db)["forms"]}
        self.assertEqual(forms["adjective_ending"]["attempts"], 0)

    def test_global_syntax_failure_returns_sentence_without_reinflating_known_words(self) -> None:
        """Keep sentence writing adaptive independently of lexical recall; e.g. retrying word order does not repeatedly upgrade future-due words."""

        now = datetime(2026, 11, 14, 12).timestamp()
        wrong = fixtures.DUTCH.replace("zou eventueel", "eventueel zou")
        with mock.patch("lexifluent.sentence_db.time.time", return_value=now):
            first = self.db.sentence.current(self._round())
            self._answer(first, wrong)
        with self.db._connect() as conn:
            before = [tuple(row) for row in conn.execute("SELECT * FROM sentence_states ORDER BY word_id")]
        with mock.patch("lexifluent.sentence_db.time.time", return_value=now + 61):
            second = self.db.sentence.current(self._round())
            self.assertEqual(first["question_id"], second["question_id"])
            self._answer(second, wrong)
        with self.db._connect() as conn:
            after = [tuple(row) for row in conn.execute("SELECT * FROM sentence_states ORDER BY word_id")]
            scheduled = conn.execute("SELECT SUM(scheduled) FROM sentence_assessments WHERE presentation_id=?", (second["id"],)).fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(scheduled, 0)
        self.assertEqual(sentence_stats.snapshot(self.db)["wrong"], 2)

    def test_failed_or_uncertain_grading_keeps_one_pending_attempt(self) -> None:
        """Never convert provider failure into a learning failure; e.g. retry after an outage grades the same saved first sentence."""

        row = self.db.sentence.current(self._round())
        self.db.sentence.submit(row["id"], fixtures.DUTCH.replace("slimste", "slimmere"), 2000)
        self.provider.available = False
        with self.assertRaises(OSError):
            self.engine.check(row["id"], lambda _: None)
        self.provider.available = True
        result = self.provider.grade({"exercise": row["content"], "direction": row["direction"],
                                       "learner_answer": self.db.sentence.get(row["id"])["answer_text"]})
        self.provider.grade_result = result.model_copy(update={"confident": False})
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.engine.check(row["id"], lambda _: None)
        stats = sentence_stats.snapshot(self.db)
        self.assertEqual((stats["submitted"], stats["pending"], stats["wrong"]), (1, 1, 0))
        self.provider.grade_result = None
        self.engine.check(row["id"], lambda _: None)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_source_highlight_evidence_must_belong_to_the_original_sentence(self) -> None:
        """Reject invented source alignment before recording learning; e.g. a correction cannot highlight words absent from the prompt."""

        row = self.db.sentence.current(self._round())
        answer = fixtures.DUTCH.replace("slimste", "slimmere")
        grade = self.provider.grade({"exercise": row["content"], "direction": row["direction"], "learner_answer": answer})
        grade.errors[0].source_forms = ["invented source wording"]
        self.provider.grade_result = grade
        self.db.sentence.submit(row["id"], answer, 1000)
        with self.assertRaisesRegex(ValueError, "original source sentence"):
            self.engine.check(row["id"], lambda _: None)
        self.assertIsNone(self.db.sentence.get(row["id"])["outcome"])
        self.assertIsNone(self.db.sentence.get(row["id"])["viewed_at"])

    def test_report_retains_effort_and_removes_all_grading_influence(self) -> None:
        """Quarantine defective bilingual content; e.g. original typed evidence survives while word/form estimates and schedules rebuild."""

        row = self.db.sentence.current(self._round())
        self._answer(row, fixtures.DUTCH.replace("slimste", "slimmere"))
        self.db.sentence.flag(row["id"])
        self.assertEqual(sentence_stats.snapshot(self.db)["graded"], 0)
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.assertEqual(self.db.sentence.get(row["id"])["outcome"], "invalid")
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_states").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_question_states").fetchone()[0], 0)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_unanswered_report_and_hidden_planning_add_no_activity(self) -> None:
        """Count actual effort only; e.g. reporting an unclear source before typing cannot suppress a reminder."""

        session = self._round()
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        row = self.db.sentence.current(session)
        self.db.sentence.flag(row["id"])
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        self.assertIsNone(self.db.practice.last_answer(time.time() + 1))

    def test_rejected_generation_and_provider_failure_preserve_previous_round(self) -> None:
        """Replace only after complete checked preparation; e.g. new-model generation errors cannot discard a live round."""

        session = self._round()
        self.provider.model = "new-policy"
        self.provider.approved = False
        with self.assertRaises(practice_round.NothingToPractice):
            self._round()
        self.assertEqual(len(self.provider.calls), 3)
        self.assertEqual(self.db.sentence.active(), session)
        self.provider.available = False
        with self.assertRaises(OSError):
            self._round()
        self.assertEqual(self.db.sentence.active(), session)

    def test_conflicting_or_fabricated_corrections_are_not_committed(self) -> None:
        """Ground feedback in actual learner text; e.g. a grader cannot quote an absent error and update mastery."""

        row = self.db.sentence.current(self._round())
        wrong = fixtures.DUTCH.replace("slimste", "slimmere")
        self.db.sentence.submit(row["id"], wrong, 2000)
        grade = self.provider.grade({"exercise": row["content"], "direction": row["direction"], "learner_answer": wrong})
        grade.errors[0].evidence = "Not in the sentence"
        with self.assertRaisesRegex(ValueError, "absent"):
            self.db.sentence.grade(row["id"], grade, {"model": "test", "reasoning": "low", "grade_version": 1})
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_assessments").fetchone()[0], 0)

    def test_approved_synonym_alternative_still_assesses_actual_target_use(self) -> None:
        """Do not infer saved-word recall from an alternative sentence; e.g. a preapproved intelligentste still leaves slim due."""

        generate = self.provider.generate

        def alternatives(*args):
            """Supply a genuine equivalent using another lexeme; e.g. audit approval alone cannot prove which word was recalled."""

            items = generate(*args)
            for item in items:
                item["draft"]["alternatives"] = [fixtures.DUTCH.replace("slimste", "intelligentste")]
            return items

        self.provider.generate = alternatives
        row = self.db.sentence.current(self._round())
        self._answer(row, row["content"]["alternatives"][0])
        self.assertEqual(len(self.provider.graded), 1)
        words = {word["surface"]: word for word in self.db.reviews.candidates("to_learning")}
        self.assertIsNone(words["slim"]["card_json"])

    def test_mastered_targets_wait_until_due_unless_early_is_requested(self) -> None:
        """Avoid boring repetitions after success; e.g. an optional early round is explicit rather than silently ignoring due dates."""

        self._answer(self.db.sentence.current(self._round()))
        with self.assertRaises(practice_round.NothingToPractice) as error:
            self._round()
        self.assertEqual(error.exception.reason, "not_due")
        self.assertIsNotNone(self.db.sentence.current(self._round(include_early=True)))

    def test_selection_uses_shared_vocabulary_difficulty_and_varied_contexts(self) -> None:
        """Use common word evidence and varied scenes; e.g. failures increase probability in the shared selector."""

        rows = self.db.reviews.candidates("to_learning")
        selector = sentence_select.Selector(practice.ReviewPolicy(), np.random.default_rng(4))
        baseline = selector.weights(rows, time.time())
        rows[0].update(attempts=10, failures=10)
        self.assertGreater(selector.weights(rows, time.time())[0], baseline[0])
        opts = sentences.Options(count=3, words=2)
        plans = selector.plans(rows, rows, opts, {}, time.time())
        self.assertGreater(len({row["scene"] for row in plans}), 1)
        self.assertTrue(all(row["max_words"] == 2 for row in plans))
        self.assertTrue(all(len({word["word_id"] for word in row["words"]}) == 3 for row in plans))

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_generation_audit_and_grading_share_luna_strict_contracts(self, request) -> None:
        """Exercise the real structured provider boundary; e.g. generation and independent audit are separate requests with storage disabled."""

        rows = self.db.reviews.candidates("to_learning")
        opts = fixtures.options()
        selector = sentence_select.Selector(practice.ReviewPolicy())
        plan = selector.plans(rows[:1], rows, opts, {}, time.time())[0]
        document = self.engine._document(plan)
        item = self.provider.generate([document], opts.direction, [])[0]
        wrong = fixtures.DUTCH.replace("slimste", "slimmere")
        grade_doc = {"direction": "to_learning", "exercise": item["draft"], "learner_answer": wrong}
        grade = self.provider.grade(grade_doc)
        decision = {"valid": True, "reason": item["verdict"]["reason"], "links": fixtures.MEANING_LINKS}
        request.side_effect = [{"output_text": json.dumps({"questions": [item["draft"]]})},
                               {"output_text": json.dumps({f"q_{item['draft']['anchor_word_id']}": decision})},
                               {"output_text": grade.model_dump_json()}]
        provider = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT)
        self.assertEqual(provider.generate([document], opts.direction, []), [item])
        result = provider.grade(grade_doc)
        result.check(wrong, item["draft"], "to_learning")
        self.assertEqual(request.call_count, 3)
        for call in request.call_args_list:
            args, payload = call.args
            self.assertEqual((payload["model"], payload["reasoning"]["effort"]), ("gpt-6-luna", "medium"))
            self.assertFalse(payload["store"])
            self.assertTrue(payload["text"]["format"]["strict"])
            self.assertEqual(args.openai_max_retries, 0)

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_overlapping_targets_have_required_audit_slots_and_locally_bound_ids(self, request) -> None:
        """Require one actual decision per question; e.g. shared vocabulary and reversed response order cannot corrupt audit identity."""

        rows = self.db.reviews.candidates("to_learning")
        opts = fixtures.options().model_copy(update={"count": 3})
        plans = sentence_select.Selector(practice.ReviewPolicy()).plans(rows, rows, opts, {}, time.time())
        documents = [self.engine._document(plan) for plan in plans]
        items = self.provider.generate(documents, opts.direction, [])
        decisions = {f"q_{item['draft']['anchor_word_id']}": {"valid": idx != 1, "reason": f"Independent check {idx}"}
                     for idx, item in enumerate(reversed(items))}
        audited = {key: {**decision, "links": fixtures.MEANING_LINKS if decision["valid"] else []}
                   for key, decision in decisions.items()}
        request.side_effect = [{"output_text": json.dumps({"questions": [item["draft"] for item in items]})},
                               {"output_text": json.dumps(audited)}]
        result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).generate(documents, opts.direction, [])
        for item in result:
            anchor = item["draft"]["anchor_word_id"]
            self.assertEqual(item["verdict"], {"anchor_word_id": anchor, **audited[f"q_{anchor}"]})
        draft_schema = request.call_args_list[0].args[1]["text"]["format"]["schema"]
        questions = draft_schema["properties"]["questions"]
        self.assertEqual(draft_schema["$defs"]["Draft"]["properties"]["words"]["maxItems"], opts.words)
        self.assertEqual((questions["minItems"], questions["maxItems"]), (len(items), len(items)))
        anchors = draft_schema["$defs"]["Draft"]["properties"]["anchor_word_id"]["enum"]
        self.assertEqual(set(anchors), {item["draft"]["anchor_word_id"] for item in items})
        audit = request.call_args_list[-1].args[1]
        schema = audit["text"]["format"]["schema"]
        self.assertEqual(set(schema["required"]), set(decisions))
        self.assertEqual(set(json.loads(audit["input"])["questions"]), set(decisions))
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn("anchor_word_id", schema["$defs"]["AuditDecision"]["properties"])

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_sentence_audit_requires_evidence_for_the_menu_detail(self, request) -> None:
        """Reject missing or invented support despite an approval; e.g. removing a dish must retain 'from the menu'."""

        plan = {"anchor_word_id": 1, "scene": "food", "allow_context_change": False, "max_words": 1, "words": [{"word_id": 1}]}
        reference_text = "I would keep the recipe and oppose removing this dish from the menu."
        learning_text = "Ik zou het recept bewaren en me verzetten tegen het schrappen van dit gerecht"
        draft = {"anchor_word_id": 1, "scene": "food", "reference_text": reference_text, "alternatives": [],
                 "explanation": "Gerecht refers to a dish.", "words": [{
                     "word_id": 1, "learning_forms": ["gerecht"], "reference_forms": ["dish"],
                     "features": ["singular"], "explanation": "Both sentences refer to one dish.",
                 }]}
        links = [
            {"reference_text": ["I would keep the recipe"], "learning_text": ["Ik zou het recept bewaren"]},
            {"reference_text": ["and oppose"], "learning_text": ["en me verzetten tegen"]},
            {"reference_text": ["removing this dish"], "learning_text": ["het schrappen van dit gerecht"]},
        ]
        menu = {"reference_text": ["from the menu"], "learning_text": ["van de kaart"]}
        for text, alignment, reason in (
            (learning_text + ".", links, "from the menu"),
            (learning_text + ".", [*links, menu], "absent from its sentence"),
            (learning_text + " van de kaart.", [*links, menu], "Checked independently"),
            (learning_text + " van de kaart vandaag.", [*links, menu], "vandaag"),
        ):
            with self.subTest(text=text, reason=reason):
                request.side_effect = [
                    {"output_text": json.dumps({"questions": [{**draft, "learning_text": text}]})},
                    {"output_text": json.dumps({"q_1": {"valid": True, "reason": "Checked independently", "links": alignment}})},
                ]
                verdict = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).generate([plan], practice.Direction.TO_LEARNING, [])[0]["verdict"]
                self.assertEqual(verdict["valid"], reason == "Checked independently")
                self.assertIn(reason, verdict["reason"])

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_incomplete_audit_retries_only_review_without_regenerating_paid_drafts(self, request) -> None:
        """Recover the reported failure once without inventing approvals; e.g. a missing slot triggers a corrected audit of the same content."""

        rows = self.db.reviews.candidates("to_learning")
        plan = sentence_select.Selector(practice.ReviewPolicy()).plans(rows[:1], rows, fixtures.options(), {}, time.time())[0]
        document = self.engine._document(plan)
        item = self.provider.generate([document], practice.Direction.TO_LEARNING, [])[0]
        decision = {f"q_{item['draft']['anchor_word_id']}": {
            "valid": True, "reason": "Checked independently", "links": fixtures.MEANING_LINKS,
        }}
        request.side_effect = [{"output_text": json.dumps({"questions": [item["draft"]]})},
                               {"output_text": "{}"}, {"output_text": json.dumps(decision)}]
        result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).generate([document], practice.Direction.TO_LEARNING, [])
        self.assertTrue(result[0]["verdict"]["valid"])
        names = [call.args[1]["text"]["format"]["name"] for call in request.call_args_list]
        self.assertEqual(names, ["drafts", "sentenceaudit", "sentenceaudit"])
        self.assertIn("response_error", json.loads(request.call_args_list[-1].args[1]["input"]))

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_repeated_incomplete_audit_is_bounded_and_never_creates_playable_content(self, request) -> None:
        """Bound draft and audit repairs separately; e.g. failed reviews preserve the previous ready round without exceeding two drafts."""

        session = self._round()

        def incomplete(_args, payload):
            """Return structurally incomplete reviews for the current real request; e.g. no matching-ID response is fabricated."""

            if payload["text"]["format"]["name"] != "drafts":
                return {"output_text": "{}"}
            data = json.loads(payload["input"])
            items = self.provider.generate(data["plans"], practice.Direction.TO_LEARNING, [])
            return {"output_text": json.dumps({"questions": [item["draft"] for item in items]})}

        request.side_effect = incomplete
        engine = sentence_service.SentenceService(self.db, sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT))
        with self.assertRaises(practice_round.NothingToPractice):
            engine.start(fixtures.options(), lambda _: None)
        self.assertEqual(request.call_count, 6)
        self.assertEqual(self.db.sentence.active(), session)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_questions").fetchone()[0], 1)

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_invalid_form_evidence_is_repaired_without_discarding_other_questions(self, request) -> None:
        """Treat local metadata defects as content rejections; e.g. absent English evidence repairs one draft and preserves the other paid approvals."""

        events = []
        bad_anchor = None

        def respond(_args, payload):
            """Simulate one bad form annotation followed by a valid repair; e.g. all auditing still uses the real strict schema."""

            nonlocal bad_anchor
            data = json.loads(payload["input"])
            name = payload["text"]["format"]["name"]
            events.append((name, data))
            if name == "drafts":
                items = self.provider.generate(data["plans"], practice.Direction.TO_LEARNING, [])
                if bad_anchor is None:
                    bad_anchor = items[0]["draft"]["anchor_word_id"]
                    items[0]["draft"]["words"][0]["reference_forms"] = ["absent invented annotation"]
                return {"output_text": json.dumps({"questions": [item["draft"] for item in items]})}
            decisions = {key: {"valid": True, "reason": "Independently checked", "links": fixtures.MEANING_LINKS}
                         for key in data["questions"]}
            return {"output_text": json.dumps(decisions)}

        request.side_effect = respond
        engine = sentence_service.SentenceService(self.db, sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT))
        opts = fixtures.options().model_copy(update={"count": 3})
        session = engine.start(opts, lambda _: None)
        generations = [doc for name, doc in events if name == "drafts"]
        self.assertEqual([len(doc["plans"]) for doc in generations], [3, 1])
        self.assertEqual(generations[1]["plans"][0]["anchor_word_id"], bad_anchor)
        self.assertIn("absent", generations[1]["plans"][0]["previous_rejection"])
        self.assertEqual(self.db.sentence.summary(session)["planned"], 3)
        self.assertEqual(self.db.sentence.summary(session)["shown"], 0)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_questions").fetchone()[0], 3)


class SentenceLanguageTests(unittest.TestCase):
    """Exercise non-default language pairs at the provider and cache boundaries."""

    pair = language_pairs.LanguagePair.parse("en-it")

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_only_audited_normalizations_can_become_exercises(self, request):
        """Replay the HP's form errors, e.g. reversed German and Italian labels with an extra base tag."""
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.LanguagePair.parse("de-it"))
        plan = dict(anchor_word_id=7, scene="home", allow_context_change=False, max_words=1,
                    words=[dict(word_id=7, surface="Tisch", meaning="tavolo")])
        word = dict(word_id=7, learning_forms=["tavolo"], reference_forms=["Tisch"],
                    features=["singular", "base"], explanation="Tisch è singolare.")
        draft = dict(anchor_word_id=7, scene="home", learning_text="Der Tisch ist neu.", reference_text="Il tavolo è nuovo.",
                     words=[word], alternatives=[], explanation="Si parla del tavolo.")
        audit = {"q_7": dict(valid=False, reason="Independent rejection", links=[])}
        request.side_effect = [{"output_text": json.dumps(obj)} for obj in ({"questions": [draft]}, audit)]
        result, = generator.generate([plan], sentences.Direction.DICTATION, [])
        reviewed = json.loads(request.call_args.args[1]["input"])["questions"]["q_7"]["draft"]
        self.assertEqual(reviewed["words"], [dict(word, learning_forms=["Tisch"], reference_forms=["tavolo"],
                                                  features=["singular"])])
        self.assertFalse(result["verdict"]["valid"])
        self.assertEqual(result["verdict"]["reason"], "Independent rejection")
        for defect in (dict(learning_forms=["Tisch"], reference_forms=["Tisch"]), dict(features=["singular", "plural"])):
            with self.subTest(defect=defect):
                bad = dict(draft, words=[dict(word, **defect)])
                request.side_effect = [{"output_text": json.dumps({"questions": [bad]})}]
                result, = generator.generate([plan], sentences.Direction.TO_LEARNING, [])
                self.assertFalse(result["verdict"]["valid"])

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_generation_and_audit_use_explicit_language_roles(self, request) -> None:
        """Generate and audit both directions and dictation without Dutch or English in the course."""

        pair = language_pairs.LanguagePair.parse('es-fr')
        es, fr = 'Tengo una bicicleta roja.', "J’ai un vélo rouge."
        previous_es = 'La bandera de los Países Bajos tiene una franja roja.'
        previous_fr = 'Le drapeau des Pays-Bas comporte une bande rouge.'
        plan = dict(anchor_word_id=1, scene="shopping", allow_context_change=False, max_words=1,
                    words=[dict(word_id=1, surface='bicicleta', meaning='vélo')],
                    recent_sentences=[dict(learning_text=previous_es, reference_text=previous_fr)])
        word = dict(word_id=1, learning_forms=['bicicleta'], reference_forms=['vélo'],
                    features=['singular'], explanation='Bicicleta signifie vélo.')
        for direction, role in [(sentences.Direction.TO_LEARNING, "to_learning"),
                                (sentences.Direction.TO_REFERENCE, "to_reference"),
                                (sentences.Direction.DICTATION, "to_learning")]:
            with self.subTest(direction=direction):
                draft = dict(anchor_word_id=1, scene="shopping", learning_text=es, reference_text=fr, words=[word],
                             alternatives=[fr if direction == sentences.Direction.TO_REFERENCE else es], explanation='Une phrase au présent.')
                audit = {'q_1': dict(valid=True, reason='Langues correctes.', links=[dict(learning_text=[es], reference_text=[fr])])}
                request.reset_mock()
                request.side_effect = [{"output_text": json.dumps(doc)} for doc in ({"questions": [draft]}, audit)]
                result, = sentence_generate.SentenceGenerator(pair=pair).generate([plan], direction, [])
                self.assertEqual((result['draft']['learning_text'], result['draft']['reference_text']), (es, fr))
                self.assertTrue(result["verdict"]["valid"])
                generate, review = [call.args[1] for call in request.call_args_list]
                for payload in (generate, review):
                    self.assertIn('Use Spanish in learning_text', payload['instructions'])
                    self.assertIn('French in reference_text', payload['instructions'])
                    schema = payload["text"]["format"]["schema"]
                    self.assertIn('"learning_text"', json.dumps(schema))
                    self.assertNotIn('"dutch"', json.dumps(schema))
                    self.assertNotIn('"english"', json.dumps(schema))
                    self.assertEqual(json.loads(payload["input"])["direction"], role)
                self.assertIn("languages are swapped", review["instructions"])
                previous = json.loads(generate["input"])["plans"][0]["recent_sentences"][0]
                self.assertEqual(previous['learning_text'], previous_es)

    def test_exact_answer_grades_adjective_endings_in_the_learning_language(self) -> None:
        """Score Spanish agreement in written Spanish and preserve comprehension credit in French."""

        pair = language_pairs.LanguagePair.parse('es-fr')
        content = {'learning_text': 'Prefiero las bicicletas rojas.', 'reference_text': 'Je préfère les vélos rouges.',
                   'words': [{'word_id': 1, 'features': ['adjective_ending', 'plural'],
                              'explanation': 'Le pluriel de roja est rojas.'}], 'explanation': 'Traduction exacte.'}
        db = mock.Mock(pair=pair)
        provider = mock.Mock()
        engine = sentence_service.SentenceService(db, provider)
        for direction, answer_key, ending in (('to_reference', 'reference_text', None), ('to_learning', 'learning_text', True)):
            with self.subTest(direction=direction):
                db.sentence.get.return_value = {'direction': direction, 'content': content,
                                                'answer_text': content[answer_key], 'outcome': None}
                engine.check(1, lambda _: None)
                grade = db.sentence.grade.call_args.args[1]
                self.assertTrue(grade.correct and grade.words[0].meaning_correct)
                self.assertEqual({form.feature: form.correct for form in grade.words[0].forms},
                                 {'adjective_ending': ending, 'plural': True})
        provider.grade.assert_not_called()

    def test_old_sentence_stock_and_unfinished_round_are_retired(self) -> None:
        """Keep old answer history while skipping unchecked-language prompts on reopening the pair."""

        with tempfile.TemporaryDirectory() as tmp:
            db = library_db.LibraryDb(self.pair.root(Path(tmp)) / "library" / "catalog.sqlite3")
            db.initialize()
            verb_fixtures.seed_vocab(db, [
                dict(language="en", surface="red", lemma="red", meaning="rosso", sentence="My bicycle is red.", pos="adjective"),
                dict(language="en", surface="bicycle", lemma="bicycle", meaning="bicicletta", sentence="I have a bicycle.", pos="noun"),
            ])
            engine = sentence_service.SentenceService(db, fixtures.SimpleSentenceProvider())
            opts = fixtures.options().model_copy(update={"count": 2})
            session = engine.start(opts, lambda _: None)
            row = db.sentence.current(session)
            db.sentence.submit(row["id"], row["content"]["learning_text"], 1000)
            engine.check(row["id"], lambda _: None)
            track = practice_tracks.Track.SENTENCE_TO_LEARNING
            policy = practice_ready.question_policy(engine)
            with db._connect() as conn:
                rows = [dict(item) for item in conn.execute("SELECT id FROM sentence_questions ORDER BY id")]
                conn.execute("UPDATE sentence_questions SET prompt_version=?", (policy["prompt_version"] - 1,))
            db.stock.stage("sentence", opts, rows)

            db.initialize()

            self.assertIsNone(db.sentence.active(opts.direction.value))
            self.assertEqual(db.stock.questions(track, opts, policy), [])
            self.assertEqual(db.sentence.get(row["id"])["answer_text"], row["content"]["learning_text"])
            self.assertEqual(db.sentence.summary(session)["correct"], 1)


if __name__ == "__main__":
    unittest.main()
