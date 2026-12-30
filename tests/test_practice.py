"""Verify adaptive scheduling, durable rounds, semantic gates, and trustworthy analytics.

Example: `python -m unittest tests.test_practice` uses real SQLite and FSRS with no API calls.
"""

from __future__ import annotations

import json
import argparse
import importlib.util
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import practice_fixtures
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_schema
from lexifluent import practice
from lexifluent import word_select
from lexifluent import practice_generate
from lexifluent import practice_round
from lexifluent import practice_service
from lexifluent import practice_stats


class PracticeTests(unittest.TestCase):
    """Exercise real relational state transitions rather than mirroring internal helpers."""

    def setUp(self) -> None:
        """Create an isolated translated vocabulary; e.g. never read or modify the learner's progress."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        practice_fixtures.seed(self.db)
        self.generator = practice_fixtures.FakeGenerator()
        self.service = practice_service.PracticeService(self.db, self.generator)

    def _round(self, direction=practice.Direction.TO_REFERENCE, count=4) -> str:
        """Prepare distinct terms through the actual service; e.g. include early words for repeat-round tests."""

        opts = practice.RoundOptions(direction=direction, count=count, include_early=True)
        return self.service.start(opts, lambda _: None)

    def test_existing_word_answers_and_guided_position_survive_sound_upgrade(self) -> None:
        """Upgrade a populated two-direction catalog while a full practice run is paused on verbs."""

        old = library_db.LibraryDb(self.db.path.with_name("old.sqlite3"))
        schema = library_schema._SCHEMA.replace("'to_reference','to_learning','sound_alike','word_dictation'", "'to_reference','to_learning'")
        with mock.patch.object(library_schema, "_SCHEMA", schema):
            old.initialize()
        with old._connect() as conn:
            conn.execute("PRAGMA user_version = 0")
        practice_fixtures.seed(old)
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=1)
        session = practice_service.PracticeService(old, self.generator).start(opts, lambda _: None)
        row = old.practice.current(session)
        old.practice.answer(row["id"], row["correct_idx"], False, 1200)
        old.set_setting("practice_sequence", json.dumps({"completed": 2, "round_id": "paused-verbs"}))
        old.initialize()
        old.initialize()
        self.assertEqual(old.practice.summary(session)["correct"], 1)
        cursor = json.loads(old.setting("practice_sequence", ""))
        self.assertEqual(cursor["order"][cursor["completed"]], "verb")
        with old._connect() as conn:
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM practice_states").fetchone()[0], 1)

    @unittest.skipUnless(importlib.util.find_spec("piper"), "Piper is required for the local phoneme check")
    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_sound_choices_check_real_dutch_pronunciations(self, request) -> None:
        """A model approval cannot admit raad/raat or an unrelated sound while kaart/kaars/kaas survives."""

        examples = [("kaart", "kaars", "kaas"), ("raad", "raat", "raam"), ("kaart", "kaars", "winkel")]
        rows, drafts, verdicts = [], [], []
        for key, (target, first, second) in enumerate(examples, 1):
            rows.append(dict(lookup_id=key, surface=target, meaning="fixture", context_json="{}", note=""))
            drafts.append(dict(lookup_id=key, explanation="Listen for the final consonant.",
                               distractors=[dict(text=w, kind="other", explanation="Compare the sounds.") for w in (first, second)]))
            verdicts.append(dict(lookup_id=key, valid=True, reason="Approved by fixture"))
        request.side_effect = [{"output_text": json.dumps({"questions": drafts})},
                               {"output_text": json.dumps({"verdicts": verdicts[:1]})}]
        result = practice_generate.QuestionGenerator(pair=language_pairs.DEFAULT).generate(rows, practice.Direction.SOUND)
        self.assertEqual([r["verdict"]["valid"] for r in result], [True, False, False])
        self.assertEqual(request.call_count, 2)

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_bad_distractor_keeps_other_questions_for_independent_review(self, request) -> None:
        """Reject the duplicate answer without regenerating the other valid question."""
        rows = [dict(lookup_id=i, surface=word, meaning=meaning, context_json="{}", note="")
                for i, (word, meaning) in enumerate((("huis", "house"), ("fiets", "bicycle")), 1)]
        drafts = [dict(lookup_id=i, cue="", inflection=None, explanation="Meaning contrast", distractors=[
            dict(text=text, kind="other", explanation="Different meaning") for text in choices
        ]) for i, choices in ((1, ("house", "office")), (2, ("car", "tram")))]
        request.side_effect = [
            {"output_text": json.dumps({"questions": drafts})},
            {"output_text": json.dumps({"verdicts": [{"lookup_id": 2, "valid": True, "reason": "Checked"}]})},
        ]
        results = practice_generate.QuestionGenerator(pair=language_pairs.DEFAULT).generate(rows, practice.Direction.TO_REFERENCE)
        self.assertEqual([item["verdict"]["valid"] for item in results], [False, True])
        audited = json.loads(request.call_args.args[1]["input"])
        self.assertEqual([question["lookup_id"] for question in audited["questions"]], [2])

    def test_only_displayed_questions_count_and_resume_is_idempotent(self) -> None:
        """Planning is not exposure; e.g. a crash before opening a question cannot increase its shown count."""

        session = self._round()
        self.assertEqual(self.db.practice.summary(session)["shown"], 0)
        first = self.db.practice.current(session)
        again = self.db.practice.current(session)
        self.assertEqual((first["id"], first["shown_at"]), (again["id"], again["shown_at"]))
        self.assertEqual(self.db.practice.active(), session)
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 1)
        result = self.db.practice.finish(session)
        self.assertEqual((result["shown"], result["wrong"]), (1, 0))

    def test_answers_update_counts_and_schedule_once(self) -> None:
        """Commit an answer and scheduler state atomically; e.g. a double activation never adds a second success."""

        session = self._round()
        first = self.db.practice.current(session)
        result = self.db.practice.answer(first["id"], first["correct_idx"], False, 1250)
        replay = self.db.practice.answer(first["id"], (first["correct_idx"] + 1) % 3, True, 9999)
        self.assertEqual(result, replay)
        self.assertEqual(result["rating"], 3)
        self.assertEqual(json.loads(result["log_json"])["card_id"], first["word_id"] * 2)
        self.assertGreater(result["due_at"], result["answered_at"])
        second = self.db.practice.current(session)
        self.db.practice.answer(second["id"], (second["correct_idx"] + 1) % 3, False, 2750)
        data = practice_stats.snapshot(self.db)
        self.assertEqual((data["totals"]["correct"], data["totals"]["wrong"]), (1, 1))
        self.assertEqual(data["totals"]["accuracy"], 0.5)
        self.assertEqual(data["totals"]["median_ms"], 2000)
        self.assertEqual(sum(row["attempts"] for row in data["daily"]), 2)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_typed_recall_uses_ready_stock_and_records_only_submitted_text(self) -> None:
        """Resume a typed draft without credit, then grade it exactly once through the shared review."""

        opts = practice.RoundOptions(direction=practice.Direction.TO_LEARNING, count=2, typed=True)
        self.service.start(opts, lambda _: None, background=True)
        self.generator.available = False
        session = self.service.start(opts, lambda _: None)
        first = self.db.practice.current(session)
        self.assertTrue(first["typed"])
        self.assertTrue(self.db.prep.session_matches("practice", session, opts))
        with self.assertRaises(ValueError):
            self.db.practice.answer(first["id"], first["correct_idx"], False, 1200)
        self.db.practice.save_draft(first["id"], "draft")
        self.assertEqual(self.db.practice.current(session)["draft_text"], "draft")
        self.assertIsNone(self.db.practice.last_answer(time.time()))
        expected = first["content"]["answer"].upper()
        result = self.db.practice.answer(first["id"], f"  {expected}  ", False, 1200)
        self.assertEqual((result["answer_text"], result["selected_idx"], result["outcome"]), (expected, None, "correct"))
        self.assertEqual(result, self.db.practice.answer(first["id"], "later answer", True, 9000))
        second = self.db.practice.current(session)
        wrong = self.db.practice.answer(second["id"], "onjuiste vorm", False, 1500)
        self.assertEqual(wrong["outcome"], "wrong")
        self.assertEqual(self.db.practice.day_states(0, time.time()), {"practice:to_learning": 1})
        self.assertEqual(len(self.db.practice.activity_rows(0, time.time())), 2)
        self.assertEqual(len(self.db.practice.score_rows(time.time())), 2)
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["attempts"], 2)
        self.db.practice.flag(first["id"])
        words = {row["word_id"]: row for row in self.db.reviews.candidates(opts.direction)}
        self.assertEqual((words[first["word_id"]]["attempts"], words[second["word_id"]]["failures"]), (0, 1))

    def test_quiz_shows_one_gloss_per_option_and_keeps_the_full_feedback(self) -> None:
        """Reuse approved gloss lists without revealing their punctuation or losing the displayed evidence."""

        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET lemma_meaning='possibly; if necessary' WHERE meaning='possibly'")
            conn.execute("UPDATE vocab_lookups SET ambiguous=1 WHERE lemma_meaning<>'possibly; if necessary'")
        session = self._round(count=1)
        with self.db._connect() as conn:
            row = conn.execute('SELECT * FROM practice_presentations WHERE session_id=?', (session,)).fetchone()
            choices = json.loads(row['choices_json'])
            correct = row['correct_idx']
            self.assertEqual(choices[correct]['text'], 'possibly')
            # Exercise a saved round created before choice formatting was applied.
            choices[correct]['text'] = 'possibly; if necessary'
            wrong = (correct + 1) % 3
            short_wrong = choices[wrong]['text']
            choices[wrong]['text'] += '; another wording'
            conn.execute('UPDATE practice_presentations SET choices_json=? WHERE id=?', (json.dumps(choices), row['id']))
        shown = self.db.practice.current(session)
        self.assertEqual(shown['correct_idx'], correct)
        self.assertEqual(shown['choices'][correct]['text'], 'possibly')
        self.assertEqual(shown['content']['answer'], 'possibly; if necessary')
        self.assertTrue(all(';' not in choice['text'] for choice in shown['choices']))
        result = self.db.practice.answer(shown['id'], wrong, False, 1250)
        self.assertEqual(result['choices'][wrong]['text'], short_wrong)
        self.assertEqual(result['outcome'], 'wrong')

    def test_opening_a_saved_collision_skips_it_without_a_review(self) -> None:
        """Exclude a duplicated visible answer without counting it as shown or guessed."""

        session = self._round(count=2)
        with self.db._connect() as conn:
            first = conn.execute('SELECT * FROM practice_presentations WHERE session_id=? AND ordinal=1', (session,)).fetchone()
            choices = json.loads(first['choices_json'])
            correct = first['correct_idx']
            choices[(correct + 1) % 3]['text'] = choices[correct]['text'] + '; another wording'
            conn.execute('UPDATE practice_presentations SET choices_json=? WHERE id=?', (json.dumps(choices), first['id']))
        self.assertEqual(self.db.practice.current(session)['ordinal'], 2)
        summary = self.db.practice.summary(session)
        self.assertEqual((summary['shown'], summary['invalid'], summary['wrong']), (1, 1, 0))
        self.assertIsNone(self.db.practice.last_answer(time.time()))

    def test_directions_have_independent_histories_and_reverse_uses_only_the_meaning(self) -> None:
        """A Dutch recognition success does not imply Dutch recall; e.g. reverse practice starts untrained."""

        session = self._round(count=1)
        first = self.db.practice.current(session)
        self.db.practice.answer(first["id"], first["correct_idx"], True, 900)
        self.assertEqual(sum(bool(row["card_json"]) for row in self.db.reviews.candidates("to_reference")), 1)
        self.assertTrue(all(row["card_json"] is None for row in self.db.reviews.candidates("to_learning")))
        reverse = self._round(practice.Direction.TO_LEARNING)
        row = self.db.practice.current(reverse)
        self.assertEqual(row["content"]["prompt"], row["content"]["meaning"])
        self.assertEqual(row["choices"][row["correct_idx"]]["text"], row["content"]["surface"])
        self.assertNotIn("context", row["content"])
        self.assertNotIn("source_sentence", row["content"])
        self.assertNotIn("lookup_context", row)

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_review_varies_the_dictionary_form_without_sending_the_capture(self, request) -> None:
        """Go from a captured liep to lopen and then liepen, e.g. typed recall needs a plural cue."""

        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET ambiguous=1 WHERE lemma<>'liep'")
            conn.execute("UPDATE vocab_lookups SET lemma='lopen',lemma_meaning='to walk',"
                         "part_of_speech='verb',note='Video-specific detail' WHERE lemma='liep'")

        def respond(_args, payload):
            """Review exactly the prompt seen by the learner, e.g. walked can also be singular."""

            doc = json.loads(payload["input"])
            target, = doc["terms"]
            self.assertNotIn("Ik liep", payload["input"])
            self.assertNotIn("Video-specific", payload["input"])
            self.assertNotIn("context", target)
            self.assertEqual((target["learning_text"], target["reference_text"]), ("lopen", "to walk"))
            key = target["lookup_id"]
            review = bool(target["prior_forms"])
            if "questions" in doc:
                question, = doc["questions"]
                actual = question["prompt"], question["cue"], question["answer"]
                expected = ("walked", "past plural", "liepen") if review else ("to walk", "infinitive", "lopen")
                self.assertEqual(actual, expected)
                result = dict(verdicts=[dict(lookup_id=key, valid=True, reason="Checked")])
            else:
                options = ("renden", "stonden") if review else ("rennen", "staan")
                distractors = [dict(kind="other", text=word, explanation="Different action") for word in options]
                variant = dict(form="liepen", gloss="walked") if review else None
                draft = dict(lookup_id=key, distractors=distractors, inflection=variant,
                             cue="past plural" if review else "infinitive", explanation="A form of lopen.")
                result = dict(questions=[draft])
            return {"output_text": json.dumps(result)}

        request.side_effect = respond
        service = practice_service.PracticeService(self.db)
        opts = practice.RoundOptions(direction=practice.Direction.TO_LEARNING, typed=True, count=1)
        first = self.db.practice.current(service.start(opts, lambda _: None))
        self.assertEqual(first["content"]["answer"], "lopen")
        result = self.db.practice.answer(first["id"], "lopen", False, 500)
        with mock.patch("time.time", return_value=result["due_at"] + 1):
            service.start(opts, lambda _: None, cached_first=True, background=True)
            row = self.db.practice.current(service.start(opts, lambda _: None, cached_only=True))
            self.assertEqual(row["content"]["answer"], "liepen")
            self.assertEqual(row["content"]["lemma"], "lopen")
            self.assertEqual(row["content"]["cue"], "past plural")
            result = self.db.practice.answer(row["id"], "liepen", False, 500)
            self.assertEqual(result["outcome"], "correct")
            self.assertEqual(practice_stats.snapshot(self.db)["terms"][0]["attempts"], 2)
        with mock.patch("time.time", return_value=result["due_at"] + 1):
            service.start(opts, lambda _: None, cached_first=True, background=True)
        self.assertEqual(request.call_count, 4)

    def test_reject_leaking_cues_and_unsupported_form_changes(self) -> None:
        """Reject a giveaway or an unlabelled inflection even with a permissive provider."""

        row = dict(lookup_id=1, surface="huis", meaning="house")
        direction = practice.Direction.TO_LEARNING
        draft = self.generator.generate([row], direction)[0]["draft"]
        for prior, cue, form in (([], "noun", "huizen"), (["huis"], "", "huizen"),
                                 (["huis"], "plural: HUIZEN", "huizen"), (["huis"], "noun", "Huis")):
            with self.subTest(prior=prior, cue=cue, form=form), self.assertRaises(ValueError):
                draft.update(cue=cue, inflection=dict(form=form, gloss="houses"))
                term = practice_generate.term(dict(row, prior_forms=prior), direction)
                practice.WordDraft.model_validate(draft).card(term, direction)

    def test_due_review_keeps_the_approved_word_when_a_new_form_is_unavailable(self) -> None:
        """Simulate a provider outage during background preparation, e.g. a due word still works offline."""

        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET ambiguous=1 WHERE lemma<>'liep'")
            conn.execute("UPDATE vocab_lookups SET lemma='lopen',lemma_meaning='' WHERE lemma='liep'")
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=1)
        first = self.db.practice.current(self.service.start(opts, lambda _: None))
        self.assertEqual((first["content"]["prompt"], first["content"]["answer"]), ("liep", "walked"))
        result = self.db.practice.answer(first["id"], first["correct_idx"], False, 500)
        self.generator.available = False
        with mock.patch("time.time", return_value=result["due_at"] + 1):
            self.service.start(opts, lambda _: None, cached_first=True, background=True)
            self.assertEqual(len(self.generator.calls), 2)
            session = self.service.start(opts, lambda _: None, cached_only=True)
            self.assertEqual(self.db.practice.current(session)["question_id"], first["question_id"])

    def test_old_subtitle_stock_cannot_supply_a_new_quiz(self) -> None:
        """Replace an unopened legacy standby while retaining its saved evidence."""

        opts = practice.RoundOptions(direction=practice.Direction.TO_LEARNING, count=4)
        self.service.start(opts, lambda _: None, background=True)
        with self.db._connect() as conn:
            conn.execute("UPDATE practice_questions SET prompt_version=1")
        session = self.service.start(opts, lambda _: None)
        self.assertEqual(len(self.generator.calls), 2)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM practice_questions WHERE prompt_version=1").fetchone()[0], 4)
        self.assertEqual(self.db.practice.summary(session)["shown"], 0)

    def test_flagging_removes_grading_and_rebuilds_subsequent_schedule(self) -> None:
        """A faulty question cannot poison future spacing; e.g. report an old answer after a later valid review."""

        session = self._round(count=1)
        first = self.db.practice.current(session)
        self.db.practice.answer(first["id"], first["correct_idx"], False, 100)
        self.db.practice.finish(session)
        second_session = self._round(count=4)
        later = None
        while row := self.db.practice.current(second_session):
            result = self.db.practice.answer(row["id"], row["correct_idx"], False, 500)
            if row["word_id"] == first["word_id"]:
                later = result
        self.assertIsNotNone(later)
        self.db.practice.flag(first["id"])
        data = practice_stats.snapshot(self.db)
        self.assertEqual(data["totals"]["attempts"], 4)
        self.assertEqual(data["totals"]["invalid"], 1)
        state = next(row for row in self.db.reviews.candidates("to_reference") if row["word_id"] == first["word_id"])
        expected = practice.ReviewPolicy(later["scheduler_json"]).answer(
            None, correct=True, unsure=False, now=later["answered_at"], elapsed_ms=500)
        actual_card, expected_card = json.loads(state["card_json"]), json.loads(expected["after_json"])
        self.assertAlmostEqual(actual_card["stability"], expected_card["stability"])
        self.assertEqual(state["due_at"], expected["due_at"])
        policy = {"model": self.generator.model, "reasoning": self.generator.reasoning,
                  "prompt_version": practice_generate.PROMPT_VERSION}
        key = first["lookup_id"]
        self.assertNotIn(first["question_id"], [q["id"] for q in self.db.practice.cached([key], "to_reference", policy)[key]])

    def test_due_selection_excludes_boring_early_words_and_reserves_new_slots(self) -> None:
        """Spacing controls exposure rather than lifetime failure counts; e.g. well-learned terms wait until due."""

        policy = practice.ReviewPolicy()
        now = time.time()
        rows = []
        for idx in range(8):
            result = policy.answer(None, correct=False, unsure=False, now=now - 1000, elapsed_ms=0)
            rows.append({"word_id": idx, "card_json": result["after_json"], "due_at": result["due_at"]})
        rows += [{"word_id": 100, "card_json": None, "due_at": None}]
        early = policy.answer(None, correct=True, unsure=False, now=now, elapsed_ms=0)
        rows += [{"word_id": 200, "card_json": early["after_json"], "due_at": early["due_at"]}]
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=5)
        selected = word_select.Selector(policy).select(rows, opts, now)
        self.assertEqual(len({row["word_id"] for row in selected}), 5)
        self.assertIn(100, [row["word_id"] for row in selected])
        self.assertNotIn(200, [row["word_id"] for row in selected])

    def test_lapses_shorten_intervals_and_uncertain_success_is_conservative(self) -> None:
        """Use actual FSRS state changes; e.g. a mistake on an established word returns sooner."""

        policy = practice.ReviewPolicy()
        now, card = time.time(), None
        for _ in range(8):
            review = policy.answer(card, correct=True, unsure=False, now=now, elapsed_ms=4000)
            card, now = review["after_json"], review["due_at"]
        wrong = policy.answer(card, correct=False, unsure=False, now=now, elapsed_ms=4000)
        right = policy.answer(card, correct=True, unsure=False, now=now, elapsed_ms=4000)
        unsure = policy.answer(card, correct=True, unsure=True, now=now, elapsed_ms=4000)
        self.assertLess(wrong["due_at"], right["due_at"])
        self.assertLessEqual(unsure["due_at"], right["due_at"])
        self.assertEqual(unsure["rating"], 2)

    def test_cached_variants_work_offline_and_rejected_questions_never_enter_round(self) -> None:
        """Preserve playable approved content during outages; e.g. no fallback to unchecked or random answers."""

        candidates = self.db.reviews.candidates("to_reference")
        self.generator.rejected.add(candidates[0]["lookup_id"])
        with self.assertRaises(practice_round.NothingToPractice):
            self._round()
        self.assertIsNone(self.db.practice.active())
        self.generator.available = False
        # Remove the rejected, never-cached word from this test's eligibility.
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET ambiguous=1 WHERE id=?", (candidates[0]["lookup_id"],))
        again = self._round(count=3)
        self.assertEqual(self.db.practice.summary(again)["planned"], 3)

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_generator_uses_two_strict_passes_and_rejects_duplicate_choices(self, request) -> None:
        """Verify the real provider contract, including independent semantics review and literal saved answers."""

        rows = self.db.reviews.candidates("to_reference")[:1]
        label = rows[0]['meaning']
        rows[0]['lemma_meaning'] += '; alternate gloss'
        draft = self.generator.generate(rows, practice.Direction.TO_REFERENCE)[0]
        request.side_effect = [{"output_text": json.dumps({"questions": [draft["draft"]]})},
                               {"output_text": json.dumps({"verdicts": [draft["verdict"]]})}]
        args = argparse.Namespace(openai_translation_model="subtitle-model", openai_reasoning_effort="high")
        actual = practice_generate.QuestionGenerator(args, pair=language_pairs.DEFAULT).generate(rows, practice.Direction.TO_REFERENCE)
        self.assertTrue(actual[0]["verdict"]["valid"])
        self.assertEqual(request.call_count, 2)
        for call in request.call_args_list:
            self.assertEqual(call.args[1]["model"], "gpt-6-luna")
            self.assertEqual(call.args[1]["reasoning"], {"effort": "medium"})
            self.assertTrue(call.args[1]["text"]["format"]["strict"])
            self.assertFalse(call.args[1]["store"])
            self.assertNotIn("video.mkv", call.args[1]["input"])
        audit = json.loads(request.call_args_list[1].args[1]['input'])
        self.assertEqual(audit['questions'][0]['answer'], label)
        self.assertEqual(audit['terms'][0]['reference_text'], rows[0]['lemma_meaning'])
        draft["draft"]["distractors"][0]["text"] = label.upper() + '; alternate wording'
        request.reset_mock()
        request.side_effect = [{"output_text": json.dumps({"questions": [draft["draft"]]})}]
        rejected = practice_generate.QuestionGenerator(pair=language_pairs.DEFAULT).generate(rows, practice.Direction.TO_REFERENCE)
        self.assertFalse(rejected[0]["verdict"]["valid"])
        self.assertIn("distinct", rejected[0]["verdict"]["reason"])
        request.assert_called_once()

    def test_unseen_questions_cannot_be_answered_and_stopped_round_is_not_graded(self) -> None:
        """Reject invalid lifecycle transitions; e.g. an ended round cannot accept a delayed button event."""

        session = self._round()
        with self.db._connect() as conn:
            row_id = conn.execute("SELECT id FROM practice_presentations WHERE session_id=?", (session,)).fetchone()[0]
        with self.assertRaises(ValueError):
            self.db.practice.answer(row_id, 0, False, 10)
        shown = self.db.practice.current(session)
        self.db.practice.finish(session)
        with self.assertRaises(ValueError):
            self.db.practice.answer(shown["id"], 0, False, 10)

    def test_resumed_answer_is_attributed_to_answer_day_and_coverage_carries_forward(self) -> None:
        """Midnight or a restart must not misdate learning; e.g. yesterday's displayed card is answered today."""

        session = self._round(count=1)
        row = self.db.practice.current(session)
        with self.db._connect() as conn:
            conn.execute("UPDATE practice_presentations SET shown_at=shown_at-172800 WHERE id=?", (row["id"],))
        self.db.practice.answer(row["id"], row["correct_idx"], False, 120)
        data = practice_stats.snapshot(self.db)
        self.assertEqual(len(data["coverage"]), 3)
        self.assertTrue(all(point["words"] == 1 for point in data["coverage"]))
        self.assertTrue(all(point["saved_words"] == 1 for point in data["coverage"]))
        self.assertEqual(data["saved_total"], 4)
        graded_day = next(point for point in data["daily"] if point["attempts"])
        self.assertEqual(graded_day["day"], data["coverage"][-1]["day"])
        self.db.remove_vocabulary([dict(language="nl", lemma=row["content"]["surface"],
                                        reason="Verify removed words are excluded from coverage", evidence=["fixture"])])
        data = practice_stats.snapshot(self.db)
        self.assertEqual(data["saved_total"], 3)
        self.assertTrue(all(point["words"] == 1 and point["saved_words"] == 0 for point in data["coverage"]))

    def test_uncached_generation_error_leaves_no_partial_round(self) -> None:
        """A failed provider cannot create phantom study activity; e.g. fix credentials and retry later."""

        self.generator.available = False
        with self.assertRaises(ConnectionError):
            self._round()
        self.assertIsNone(self.db.practice.active())
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 0)

    def test_model_and_reasoning_changes_get_fresh_content_without_losing_history(self) -> None:
        """Cached choices must reflect the requested policy; e.g. upgrading from Mini to Luna never reuses unseen Mini drafts."""

        self.generator.model, self.generator.reasoning = "gpt-5-mini", "low"
        session = self._round()
        shown = self.db.practice.current(session)
        self.db.practice.answer(shown["id"], shown["correct_idx"], False, 700)
        for model, effort in (("gpt-6-luna", "medium"), ("gpt-6-luna", "high")):
            self.generator.model, self.generator.reasoning = model, effort
            fresh = self._round()
            with self.db._connect() as conn:
                policies = conn.execute("SELECT DISTINCT q.model,q.reasoning FROM practice_presentations p "
                                        "JOIN practice_questions q ON q.id=p.question_id WHERE p.session_id=?", (fresh,)).fetchall()
            self.assertEqual([tuple(row) for row in policies], [(model, effort)])
        data = practice_stats.snapshot(self.db)
        self.assertEqual((data["totals"]["shown"], data["totals"]["correct"]), (1, 1))
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM practice_questions").fetchone()[0], 12)

    def test_new_model_cannot_fall_back_to_old_model_cache_when_offline(self) -> None:
        """An unavailable requested model must fail visibly; e.g. preserve an old active round instead of silently downgrading."""

        self.generator.model, self.generator.reasoning = "gpt-5-mini", "low"
        original = self._round()
        shown = self.db.practice.current(original)
        self.generator.model, self.generator.reasoning = "gpt-6-luna", "medium"
        self.generator.available = False
        with self.assertRaises(ConnectionError):
            self._round()
        self.assertEqual(self.db.practice.active(), original)
        self.assertEqual(self.db.practice.current(original)["choices"], shown["choices"])
