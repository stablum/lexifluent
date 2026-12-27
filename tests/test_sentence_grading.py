"""Verify bounded correction repair without weakening learning evidence.

Example: a sentence-level word-order error must not fail a correctly recalled vocabulary target.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import sentence_fixtures as fixtures
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import practice_activity
from lexifluent import sentence_generate
from lexifluent import sentence_practice
from lexifluent import sentence_service


class SentenceGradingTests(unittest.TestCase):
    """Use the real provider and grade transaction with mocked transport; e.g. one submitted answer gets at most one repair request."""

    def setUp(self):
        """Create a syntax-only mistake with correctly recalled targets; e.g. rejecting bad metadata cannot alter its first attempt."""

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = library_db.LibraryDb(Path(folder.name) / "catalog.sqlite3")
        self.db.initialize()
        fixtures.seed(self.db)
        provider = fixtures.FakeSentenceProvider()
        engine = sentence_service.SentenceService(self.db, provider)
        self.session = engine.start(fixtures.options(), lambda _: None)
        self.row = self.db.sentence.current(self.session)
        self.answer = fixtures.DUTCH.replace("zou eventueel", "eventueel zou")
        self.db.sentence.submit(self.row["id"], self.answer, 2500)
        document = {"exercise": self.row["content"], "direction": "to_learning", "learner_answer": self.answer}
        self.grade = provider.grade(document)
        self.bad = self.grade.model_copy(deep=True)
        self.bad.errors[0].word_ids = [self.bad.words[0].word_id]
        self.engine = sentence_service.SentenceService(self.db, sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT))
        patch = mock.patch("lexifluent.openai_client.responses_api_request")
        self.request = patch.start()
        self.addCleanup(patch.stop)

    def test_conflicting_error_link_is_repaired_without_false_word_failures(self):
        """Reconcile classification rather than discard an error; e.g. correct vocabulary keeps credit despite a real sentence syntax failure."""

        self.request.side_effect = [fixtures.response(self.bad), fixtures.response(self.grade)]
        result = self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(result["outcome"], "wrong")
        self.assertEqual(result["answer_text"], self.answer)
        self.assertEqual(result["grade"]["errors"], [error.model_dump() for error in self.grade.errors])
        self.assertTrue(all(word["meaning_correct"] and word["form_correct"] for word in result["grade"]["words"]))
        first, repair = [json.loads(call.args[1]["input"]) for call in self.request.call_args_list]
        self.assertEqual(repair["learner_answer"], first["learner_answer"])
        self.assertEqual(repair["exercise"], first["exercise"])
        self.assertIn(str(self.bad.words[0].word_id), repair["previous_rejection"])
        self.assertEqual(repair["previous_proposal"], fixtures.assessment(self.bad))
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(self.request.call_count, 2)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_assessments").fetchone()[0], 3)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_errors").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_error_words").fetchone()[0], 0)

    def test_repeated_inconsistency_is_bounded_and_leaves_history_pending(self):
        """Stop after one repair without inventing scores; e.g. a permanently contradictory provider cannot keep spending or corrupt mastery."""

        self.request.return_value = fixtures.response(self.bad)
        with self.assertRaisesRegex(ValueError, "inconsistent after repair"):
            self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(self.request.call_count, 2)
        row = self.db.sentence.get(self.row["id"])
        self.assertEqual(row["answer_text"], self.answer)
        self.assertIsNone(row["outcome"])
        self.assertIsNone(row["grade"])
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_assessments").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sentence_question_states").fetchone()[0], 0)

    def test_incomplete_response_gets_one_schema_repair(self):
        """Recover malformed output at the same boundary; e.g. a missing field is not a learner mistake or a new exercise."""

        self.request.side_effect = [{"output_text": "{}"}, fixtures.response(self.grade)]
        self.assertEqual(self.engine.check(self.row["id"], lambda _: None)["outcome"], "wrong")
        self.assertEqual(self.request.call_count, 2)
        repair = json.loads(self.request.call_args.args[1]["input"])
        self.assertIn("previous_rejection", repair)
        self.assertNotIn("previous_proposal", repair)

    def test_invalid_source_alignment_can_be_repaired_in_both_directions(self):
        """Apply consistency checks before returning a provider grade; e.g. English and Dutch source spans have the same protection."""

        for direction in ("to_learning", "to_reference"):
            with self.subTest(direction=direction):
                answer = self.answer if direction == "to_learning" else fixtures.ENGLISH.replace("would possibly", "possibly would")
                document = {"exercise": self.row["content"], "direction": direction, "learner_answer": answer}
                grade = fixtures.FakeSentenceProvider().grade(document)
                invalid = grade.model_copy(deep=True)
                invalid.errors[0].source_forms = ["fabricated source span"]
                self.request.reset_mock(side_effect=True)
                self.request.side_effect = [fixtures.response(invalid), fixtures.response(grade)]
                result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).grade(document)
                result.check(answer, self.row["content"], direction)
                self.assertEqual(self.request.call_count, 2)

    def test_uncertainty_is_not_retried_into_false_confidence(self):
        """Leave ambiguous grading for review; e.g. the repair loop fixes contracts, not the model's lack of confidence."""

        grade = self.grade.model_copy(update={"confident": False, "errors": []})
        self.request.return_value = fixtures.response(grade)
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(self.request.call_count, 1)
        self.assertIsNone(self.db.sentence.get(self.row["id"])["outcome"])

    def test_network_failure_is_not_an_automatic_paid_retry(self):
        """Keep transport failures under explicit user control; e.g. an outage never triggers semantic repair."""

        self.request.side_effect = OSError("Provider unavailable")
        with self.assertRaisesRegex(OSError, "Provider unavailable"):
            self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(self.request.call_count, 1)
        self.assertIsNone(self.db.sentence.get(self.row["id"])["outcome"])

    def test_known_pair_reversal_restores_answer_language(self):
        """Recover an exact swap of both audited fields, including the full-sentence omission feedback."""
        for direction in ("to_learning", "to_reference"):
            learning = direction == "to_learning"
            source, target = (fixtures.ENGLISH, fixtures.DUTCH) if learning else (fixtures.DUTCH, fixtures.ENGLISH)
            answer = self.answer if learning else fixtures.ENGLISH.replace("would possibly", "possibly would")
            document = dict(direction=direction, exercise=self.row["content"], learner_answer=answer)
            grade = fixtures.FakeSentenceProvider().grade(document)
            grade.corrected, grade.corrected_meaning = source, target
            grade.errors[0].correction = source
            self.request.return_value = fixtures.response(grade)
            result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).grade(document)
            self.assertEqual((result.corrected, result.corrected_meaning), (target, source))
            self.assertEqual(result.errors[0].correction, target)
            grade.corrected_meaning = source
            with self.assertRaisesRegex(ValueError, "copies the source"):
                grade.check(answer, document["exercise"], direction)

    def test_wrong_language_proposal_is_not_handed_to_the_retry(self):
        """Replay the HP grader that demanded German for a requested Italian answer, twice in a row."""
        answer = fixtures.ENGLISH.replace("would possibly", "possibly would")
        doc = dict(direction="to_reference", exercise=self.row["content"], learner_answer=answer)
        grade = fixtures.FakeSentenceProvider().grade(doc)
        confused = grade.model_copy(update=dict(corrected=fixtures.DUTCH))
        self.request.side_effect = [fixtures.response(confused), fixtures.response(grade)]
        result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).grade(doc)
        self.assertEqual(result.corrected, fixtures.ENGLISH)
        payloads = [call.args[1] for call in self.request.call_args_list]
        retry = json.loads(payloads[1]["input"])
        self.assertIn("copies the source", retry["previous_rejection"])
        self.assertNotIn("previous_proposal", retry)
        self.assertIn("English is the REQUIRED answer language", payloads[0]["instructions"])

    def test_unrelated_answer_translated_into_both_feedback_fields(self):
        """Recover the HP failure only when the full prompt is cited for a complete miss."""
        grade = self.grade.model_copy(deep=True)
        grade.corrected = grade.corrected_meaning = "Io dormo sempre."
        for word in grade.words:
            word.meaning_correct = False
        grade.errors[0].word_ids = [w.word_id for w in grade.words]
        grade.errors[0].correction = fixtures.ENGLISH
        self.request.return_value = fixtures.response(grade)
        result = self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(result["grade"]["corrected"], fixtures.DUTCH)
        self.assertEqual(result["grade"]["corrected_meaning"], fixtures.ENGLISH)
        self.assertEqual(result["grade"]["errors"][0]["correction"], fixtures.DUTCH)
        grade.errors[0].correction = "ongeveer"
        grade.orient(fixtures.ENGLISH, fixtures.DUTCH)
        with self.assertRaisesRegex(ValueError, "answer language"):
            grade.check(self.answer, self.row["content"], "to_learning")

    def test_whole_answer_error_needs_evidence_for_every_omitted_word(self):
        """Link an unrelated answer only when the grader cited all failed targets in the original."""
        doc = dict(direction="to_learning", exercise=self.row["content"], learner_answer="Ik slaap altijd.")
        grade = self.grade.model_copy(deep=True)
        for word in grade.words:
            word.meaning_correct = word.target_used = False
            word.form_correct = None
            for form in word.forms:
                form.correct = False
        error, = grade.errors
        error.evidence, error.correction = doc["learner_answer"], grade.corrected
        forms = [part for w in doc["exercise"]["words"] for part in w["reference_forms"]]
        error.source_forms = forms[:-1]
        grade.reconcile_omissions(doc)
        self.assertTrue(all(form.correct is None for word in grade.words for form in word.forms))
        self.assertEqual(error.word_ids, [])
        for citations in (forms, [doc["exercise"]["reference_text"]]):
            with self.subTest(citations=citations):
                error.source_forms = citations
                self.request.reset_mock()
                self.request.return_value = fixtures.response(grade)
                result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).grade(doc)
                self.assertFalse(result.correct)
                self.assertEqual(result.errors[0].word_ids, [word.word_id for word in grade.words])
                self.request.assert_called_once()

    def test_novel_correction_requires_alignment_with_original_prompt(self):
        """A correct failure verdict cannot endorse unrelated feedback, e.g. a translation of the mistake."""
        unrelated = self.grade.model_copy(update={"corrected": "Ik slaap altijd."})
        disputed = {"valid": False, "reason": "Different subject and verb.", "links": []}
        self.request.side_effect = [fixtures.response(unrelated), {"output_text": json.dumps(disputed)}, fixtures.response(self.grade)]
        result = self.engine.check(self.row["id"], lambda _: None)
        self.assertEqual(result["grade"]["corrected"], fixtures.DUTCH)
        first, compare, retry = [json.loads(call.args[1]["input"]) for call in self.request.call_args_list]
        self.assertEqual(compare, {"learning_text": unrelated.corrected, "reference_text": fixtures.ENGLISH})
        # Graders corrected right answers towards the stored translation whenever they could see it.
        self.assertNotIn(fixtures.DUTCH, json.dumps(first))
        self.assertEqual(first["original_source_for_source_forms"], fixtures.ENGLISH)
        self.assertEqual(retry["approved_translation"], fixtures.DUTCH)

    def test_cached_alternative_cannot_excuse_missing_details(self):
        """Dispute a fluent but incomplete answer even if an old draft listed it as an alternative."""
        exercise = dict(self.row["content"], alternatives=[self.answer])
        doc = dict(direction="to_learning", exercise=exercise, learner_answer=self.answer)
        wrong_pass = self.grade.model_copy(update=dict(correct=True, corrected=self.answer, errors=[]))
        disputed = {"valid": False, "reason": "Omitted part of the sentence.", "links": []}
        self.request.side_effect = [fixtures.response(wrong_pass), {"output_text": json.dumps(disputed)}, fixtures.response(self.grade)]
        result = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT).grade(doc)
        self.assertFalse(result.correct)
        first, blind, retry = [json.loads(call.args[1]["input"]) for call in self.request.call_args_list]
        self.assertNotIn("alternatives", first["exercise"])
        self.assertEqual(blind, {"learning_text": self.answer, "reference_text": fixtures.ENGLISH})
        self.assertIn(disputed["reason"], retry["previous_rejection"])
        self.assertNotIn("previous_proposal", retry)
        self.assertEqual(exercise["alternatives"], [self.answer])

    def test_independent_paraphrase_requires_both_sides(self):
        """Approve a complete equivalent but leave repeated disagreement ungraded, e.g. a missing destination."""
        answer = fixtures.ENGLISH.replace("cleverest", "smartest")
        doc = dict(direction="to_reference", exercise=self.row["content"], learner_answer=answer)
        grade = fixtures.FakeSentenceProvider().grade(doc)
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT)
        links = json.loads(json.dumps(fixtures.MEANING_LINKS).replace("cleverest", "smartest"))
        review = dict(valid=True, links=links, reason="")
        self.request.side_effect = [fixtures.response(grade), {"output_text": json.dumps(review)}]
        self.assertTrue(generator.grade(doc).correct)
        review.update(valid=False, links=[], reason="Missing destination")
        self.request.side_effect = [fixtures.response(grade), {"output_text": json.dumps(review)}, fixtures.response(grade)]
        with self.assertRaisesRegex(ValueError, "Missing destination"):
            generator.grade(doc)

    def _judged(self, answer, corrected, *findings, known=True):
        """Grade one German-Italian answer from the HP trial, e.g. findings of ("in", "con", "also_right")."""
        source = "Damals reisten die wohlhabenden Leute oft mit prächtigen Kutschen durch die Stadt."
        example = "All'epoca, le persone facoltose viaggiavano spesso con splendide carrozze attraverso la città."
        word = dict(word_id=1, learning_forms=["Kutschen"], reference_forms=["carrozze"], features=["plural"], explanation="Plural")
        doc = dict(direction="to_reference", learner_answer=answer,
                   exercise=dict(learning_text=source, reference_text=example, words=[word]))
        errors = [dict(kind="preposition", word_ids=[], evidence=own, correction=other, explanation="Compared with the source.",
                       source_forms=[], learner_wording=verdict) for own, other, verdict in findings]
        form = dict(feature="plural", correct=known, explanation="Plural")
        words = [dict(word_id=1, meaning_correct=known, target_used=True, form_correct=known, explanation="Known", forms=[form])]
        reply = dict(errors=errors, words=words, corrected=corrected, corrected_meaning=source, explanation="Checked.",
                     vocabulary=[], confident=True)

        def respond(_args, payload):
            """Approve whichever sentence the independent review receives."""
            pair = {key: [text] for key, text in json.loads(payload["input"]).items()}
            grading = payload["text"]["format"]["name"] == "assessment"
            return {"output_text": json.dumps(reply if grading else dict(valid=True, reason="", links=[pair]))}

        self.request.side_effect = respond
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.LanguagePair.parse("de-it"))
        return generator._checked_grade(doc)

    def test_free_translation_is_not_pulled_towards_the_example(self):
        """Replay the HP trial, where 'in' and 'per' were corrected to the example's 'con' and 'attraverso'."""
        answer = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        literal = "Allora i ricchi viaggiavano spesso con splendide carrozze attraverso la città."
        free = [("in", "con", "also_right"), ("per", "attraverso", "also_right")]
        grade = self._judged(answer, literal, *free)
        self.assertEqual((grade.correct, grade.corrected, grade.errors), (True, answer, []))

        wrong = self._judged(answer.replace("viaggiavano", "viaggiava"), literal, *free, ("viaggiava", "viaggiavano", "wrong"))
        self.assertEqual((wrong.correct, wrong.corrected), (False, answer))
        self.assertEqual([error.correction for error in wrong.errors], ["viaggiavano"])

    def test_unlisted_change_is_not_silently_accepted(self):
        """Ask again when the correction adds a word that no finding mentions, e.g. a forgotten 'spesso'."""
        answer = "Allora i ricchi viaggiavano in splendide carrozze per la città."
        with self.assertRaisesRegex(ValueError, "lists no wrong wording"):
            self._judged(answer, answer.replace("viaggiavano", "viaggiavano spesso"))
        retry = json.loads(self.request.call_args.args[1]["input"])
        self.assertIn("viaggiavano spesso", retry["previous_rejection"])

    def test_right_diagnosis_survives_a_slip_in_its_bookkeeping(self):
        """Replay HP graders that found the mistake but failed 'carrozze' without citing it, or cited too much."""
        right = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        typo = right.replace("viaggiavano", "viaggiava")
        grade = self._judged(typo, right, ("viaggiava", "viaggiavano", "wrong"), known=False)
        self.assertEqual((grade.correct, grade.words[0].correct, grade.words[0].form_correct), (False, True, None))
        self.assertEqual(grade.errors[0].word_ids, [])

        other = self._judged(right.replace("carrozze", "biciclette"), right, ("biciclette", "carrozze", "wrong"), known=False)
        self.assertEqual((other.errors[0].word_ids, other.words[0].correct), ([1], False))

        short = right.replace("spesso ", "")
        omission = self._judged(short, right, ("", right, "wrong"), ("carrozze", "carrozze", "wrong"))
        self.assertEqual([(error.evidence, error.correction) for error in omission.errors], [("", "spesso")])

    def test_silent_change_cannot_be_withdrawn_without_a_judgment(self):
        """Replay the HP grader that changed 'auf die' to 'auf der' and then simply restored the mistake."""
        doc = dict(direction="to_learning", exercise=self.row["content"], learner_answer=self.answer)
        silent = self.grade.model_copy(update=dict(errors=[]))
        withdrawn = silent.model_copy(update=dict(corrected=self.answer))
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT)
        self.request.side_effect = [fixtures.response(silent), fixtures.response(withdrawn)]
        with self.assertRaisesRegex(ValueError, "withdrawn without judging"):
            generator.grade(doc)
        self.request.side_effect = [fixtures.response(silent), fixtures.response(self.grade)]
        self.assertEqual(generator.grade(doc).errors, self.grade.errors)

    def test_rewritten_sentence_is_no_evidence_of_a_mistake(self):
        """Replay the HP grader that only offered its own version, e.g. of 'Un uomo mascherato attraversò di corsa…'."""
        answer = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        rewrite = "Allora le persone facoltose viaggiavano spesso con splendide carrozze attraverso la città."
        self.assertTrue(self._judged(answer, rewrite, ("", rewrite, "also_right")).correct)
        for evidence in ("", answer):
            with self.subTest(evidence=evidence), self.assertRaisesRegex(ValueError, "without naming a mistake"):
                self._judged(answer, rewrite, (evidence, rewrite, "wrong"))
        typo = answer.replace("viaggiavano", "viaggiava")
        grade = self._judged(typo, answer, (typo, answer, "wrong"), ("viaggiava", "viaggiavano", "wrong"))
        self.assertEqual([error.evidence for error in grade.errors], ["viaggiava"])
        unrelated = self._judged("Io dormo sempre.", rewrite, ("Io dormo sempre.", rewrite, "wrong"))
        self.assertFalse(unrelated.correct)

    def test_grader_is_pointed_at_the_few_words_that_differ(self):
        """Single out a wrong case, as in the HP trial, but never reveal the wording that the example has instead."""
        approved = "Er musste auf der Straße betteln, um genug Geld zu haben."
        changes = sentence_practice.small_differences("er musste auf die Straße betteln um genug Geld zu haben", approved)
        self.assertEqual(changes, [dict(learner="die", approved="der")])
        self.assertEqual(sentence_practice.small_differences("Er bettelte auf der Straße, damit er Geld hatte.", approved), [])
        self.request.return_value = fixtures.response(self.grade)
        self.engine.check(self.row["id"], lambda _: None)
        payload = self.request.call_args.args[1]
        self.assertIn("closer_look lists the learner's words", payload["instructions"])
        self.assertTrue(json.loads(payload["input"])["closer_look"])

        right = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        example = "All'epoca, le persone facoltose viaggiavano spesso con splendide carrozze attraverso la città."
        self.assertTrue(self._judged(right, right).correct)
        self.assertNotIn("closer_look", json.loads(self.request.call_args_list[-2].args[1]["input"]))
        for near, hints in (
            (example.replace("con splendide", "in splendide"), dict(closer_look=[dict(word="in")])),
            (example.replace("viaggiavano", "viaggiava"), dict(closer_look=[dict(word="viaggiava", approved_form="viaggiavano")])),
            (example.replace("spesso ", ""), dict(maybe_missing=["spesso"])),
            (example.replace("splendide carrozze", "carrozze magnifiche"), dict(closer_look=[dict(word="magnifiche")])),
        ):
            with self.subTest(near=near):
                self.assertEqual(sentence_practice.near_copy_hints(near, example), hints)

    def test_grader_gives_findings_before_any_verdict(self):
        """Leave the verdict to the app; a grader that starts with it invents reasons for a synonym."""
        self.request.return_value = fixtures.response(self.grade)
        self.engine.check(self.row["id"], lambda _: None)
        fields = list(self.request.call_args.args[1]["text"]["format"]["schema"]["properties"])
        self.assertEqual(fields[0], "errors")
        self.assertNotIn("correct", fields)

    def test_malformed_alignment_retries_only_the_review(self):
        """A missing link in a paraphrase review cannot turn an acceptable synonym into a failure."""
        answer = fixtures.ENGLISH.replace("cleverest", "smartest")
        doc = dict(direction="to_reference", exercise=self.row["content"], learner_answer=answer)
        grade = fixtures.FakeSentenceProvider().grade(doc)
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT)
        bad = {"output_text": json.dumps(dict(valid=True, links=[], reason=""))}
        self.request.side_effect = [fixtures.response(grade), bad, bad]
        with self.assertRaisesRegex(ValueError, "review was incomplete"):
            generator.grade(doc)
        names = [call.args[1]["text"]["format"]["name"] for call in self.request.call_args_list]
        self.assertEqual(names, ["assessment", "review", "review"])

    def test_rejection_with_invented_alignment_retries_only_review(self):
        """A fabricated Italian fragment must not overrule a valid German reordering."""
        learning = "Heute Abend trinken wir einen sehr guten Wein."
        reference = "Stasera berremo un vino molto buono."
        doc = dict(direction="to_learning", exercise=dict(learning_text=learning, reference_text=reference))
        bad = dict(valid=False, reason="Invalid verb",
                   links=[dict(learning_text=[learning], reference_text=["trinken wir"])])
        good = dict(valid=True, reason="", links=[dict(learning_text=[learning], reference_text=[reference])])
        self.request.side_effect = [{"output_text": json.dumps(reply)} for reply in (bad, good)]
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.LanguagePair.parse("de-it"))
        self.assertIsNone(generator._check_translation(doc, learning))
        self.assertIn("absent", json.loads(self.request.call_args.args[1]["input"])["response_error"])

    def _reviewed(self, answer, *replies):
        """Review an Italian answer from the HP trial with prepared replies, e.g. links first and open words second."""
        source = "Damals reisten die wohlhabenden Leute oft mit prächtigen Kutschen durch die Stadt."
        doc = dict(direction="to_reference", exercise=dict(learning_text=source, reference_text="unused"))
        self.request.reset_mock()
        self.request.side_effect = [{"output_text": json.dumps(reply)} for reply in replies]
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.LanguagePair.parse("de-it"))
        return generator._check_translation(doc, answer)

    def _links(self, *extra):
        """Match all but 'oft' and what expresses it, e.g. extra=[(["oft"], [])] admits a gap."""
        rows = [(["Damals"], ["Allora"]), (["die wohlhabenden Leute"], ["i ricchi"]), (["reisten"], ["viaggiavano"]),
                (["mit prächtigen Kutschen"], ["in splendide carrozze"]), (["durch die Stadt"], ["per la città"]), *extra]
        return dict(valid=True, reason="Complete.", links=[dict(learning_text=a, reference_text=b) for a, b in rows])

    def test_admitted_gap_is_a_finding_and_no_malformed_reply(self):
        """Replay the HP reviewer whose 'oft' without a match was refused twice, which lost a real omission."""
        answer = "Allora i ricchi viaggiavano in splendide carrozze per la città."
        gap = dict(word_1=dict(reason="How often is missing.", counterpart="", fits=False))
        self.assertIn("How often is missing", self._reviewed(answer, self._links((["oft"], [])), gap))
        names, asked = zip(*[(call.args[1]["text"]["format"]["name"], json.loads(call.args[1]["input"]))
                             for call in self.request.call_args_list])
        self.assertEqual(names, ("review", "openwords"))
        self.assertEqual(asked[1]["open_words"], dict(word_1=dict(sentence="source", word="oft")))

    def test_misquoted_word_is_settled_without_another_review(self):
        """Replay the HP reviewer who approved the sentence but mistyped a word; e.g. its slip is no fault of the learner."""
        answer = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        slip = self._links((["oft"], ["spessso"]))
        fits = [dict(reason="Expressed.", counterpart=other, fits=True) for other in ("spesso", "oft")]
        settled = dict(zip(("word_1", "word_2"), fits))
        self.assertIsNone(self._reviewed(answer, slip, settled))
        self.assertEqual(self.request.call_count, 2)

        invented = dict(settled, word_1=dict(fits[0], counterpart="frequentemente"))
        with self.assertRaisesRegex(ValueError, "review was incomplete"):
            self._reviewed(answer, slip, invented, slip, invented)
        wrong = dict(settled, word_2=dict(reason="Misspelled.", counterpart="", fits=False))
        self.assertIn("'spesso' in translation: Misspelled.", self._reviewed(answer, slip, wrong))

    def test_misquoted_evidence_is_read_from_the_answer(self):
        """Replay the HP grader that corrected 'viaggiava' rightly but quoted another ending as the learner's."""
        right = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        typo = right.replace("viaggiavano", "viaggiava")
        grade = self._judged(typo, right, ("viaggiavi spesso", "viaggiavano spesso", "wrong"))
        self.assertEqual([(error.evidence, error.correction) for error in grade.errors], [("viaggiava spesso", "viaggiavano spesso")])
        self.assertEqual(sentence_practice.counterpart(right.replace("spesso ", ""), right, "spesso"), "")
        self.assertIsNone(sentence_practice.counterpart(typo, right, "sempre"))
        # An answer that already has the correction contains no such mistake.
        with self.assertRaisesRegex(ValueError, "without naming a mistake"):
            self._judged(right, right, ("viaggiavi", "viaggiavano", "wrong"))

    def test_corrected_ending_counts_even_without_a_usable_note(self):
        """Replay HP graders that wrote 'seines Lebens' into the sentence but noted nothing, or the same words twice."""
        right = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        typo = right.replace("viaggiavano", "viaggiava")
        for notes in ((), (("viaggiavamo", "viaggiavamo", "wrong"),), (("viaggiava", "hanno viaggiato", "wrong"),)):
            with self.subTest(notes=notes):
                grade = self._judged(typo, right, *notes)
                self.assertEqual([(error.evidence, error.correction) for error in grade.errors], [("viaggiava", "viaggiavano")])
                self.assertFalse(grade.correct)
        plural = right.replace("carrozze", "carrozza")
        self.assertTrue(self._judged(plural, right, ("carrozza", "carrozze", "also_right")).correct)

    def test_note_that_deviates_from_the_corrected_sentence_is_aligned_with_it(self):
        """Replay the HP grader that corrected the sentence rightly but explained it with another wrong ending."""
        right = "Allora i ricchi viaggiavano spesso in splendide carrozze per la città."
        typo = right.replace("splendide", "splendido")
        notes = ("in splendido carrozze", "in splendidi carrozze", "wrong"), ("ricchi", "ricche", "wrong")
        grade = self._judged(typo, right, *notes)
        self.assertEqual([(error.evidence, error.correction) for error in grade.errors], [("in splendido carrozze", "in splendide carrozze")])

    def test_omission_hidden_in_a_phrase_is_asked_about_directly(self):
        """Replay the HP reviewer that matched 'einen warmen Mantel' with 'un cappotto' and so approved the lost detail."""
        source, example = "Sie trägt einen warmen Mantel.", "Indossa un cappotto caldo."
        doc = dict(direction="to_reference", exercise=dict(learning_text=source, reference_text=example))
        links = [dict(learning_text=["Sie trägt"], reference_text=["Indossa"]),
                 dict(learning_text=["einen warmen Mantel"], reference_text=["un cappotto"])]
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.LanguagePair.parse("de-it"))
        lost = dict(word_1=dict(reason="The warmth is lost.", counterpart="", fits=False))
        self.request.side_effect = [{"output_text": json.dumps(reply)} for reply in (dict(valid=True, reason="", links=links), lost)]
        self.assertIn("The warmth is lost.", generator._check_translation(doc, "Indossa un cappotto."))
        asked = json.loads(self.request.call_args.args[1]["input"])
        self.assertEqual((asked["example"], asked["open_words"]), (example, dict(word_1=dict(sentence="example", word="caldo"))))
        # Naming the source word proves nothing about the translation.
        claimed = dict(word_1=dict(reason="Expressed.", counterpart="warmen", fits=True))
        self.request.side_effect = [{"output_text": json.dumps(reply)} for reply in (dict(valid=True, reason="", links=links), claimed)]
        self.assertIn("express 'caldo'", generator._check_translation(doc, "Indossa un cappotto."))

    def test_source_highlight_is_restored_or_dropped_but_never_costs_the_verdict(self):
        """Accept the correction when only its highlight is wrong twice, e.g. an Italian 'stile' quoted as German."""
        doc = dict(direction="to_learning", exercise=self.row["content"], learner_answer=self.answer)
        generator = sentence_generate.SentenceGenerator(pair=language_pairs.DEFAULT)
        for quoted, calls, expected in ((["possibli"], 1, ["possibly"]), (["zou eventueel"], 2, [])):
            with self.subTest(quoted=quoted):
                self.request.reset_mock()
                bad = self.grade.model_copy(deep=True)
                bad.errors[0].source_forms = quoted
                self.request.return_value = fixtures.response(bad)
                self.assertEqual(generator.grade(doc).errors[0].source_forms, expected)
                self.assertEqual(self.request.call_count, calls)

    def test_separated_evidence_still_needs_coverage(self):
        """Interpret ellipses as two fragments, e.g. 'bere ... acqua' cannot cover missing 'solo'."""
        link = dict(learning_text=["Wasser trinken"], reference_text=["bere ... acqua"])
        review = sentence_practice.AuditDecision(valid=True, reason="", links=[link])
        review.check_pair(learning_text="Wasser trinken", reference_text="bere acqua")
        with self.assertRaisesRegex(ValueError, "solo"):
            review.check_pair(learning_text="Wasser trinken", reference_text="bere solo acqua")
        review.links[0].reference_text = ["bere acqua"]
        with self.assertRaisesRegex(ValueError, "solo"):
            review.check_pair(learning_text="Wasser trinken", reference_text="bere solo acqua")
        with self.assertRaisesRegex(ValueError, "absent"):
            review.check_pair(learning_text="Wasser trinken", reference_text="bere vino")

    def test_tokenized_article_and_punctuation_need_real_words(self):
        """Accept L' before uomo, while a comma alone cannot cover any piece of the translation."""
        link = dict(learning_text=["Der", "Mann", ","], reference_text=["L'", "uomo", ","])
        review = sentence_practice.AuditDecision(valid=True, reason="", links=[link])
        review.check_pair(learning_text="Der Mann,", reference_text="L'uomo,")
        review.links[0].reference_text = [","]
        with self.assertRaisesRegex(ValueError, "no words"):
            review.check_pair(learning_text="Der Mann,", reference_text="L'uomo,")

    def test_valid_feedback_needs_only_one_request(self):
        """Keep normal corrections fast and economical; e.g. the repair budget is unused when diagnostics already agree."""

        self.request.return_value = fixtures.response(self.grade)
        self.assertEqual(self.engine.check(self.row["id"], lambda _: None)["outcome"], "wrong")
        self.assertEqual(self.request.call_count, 1)
