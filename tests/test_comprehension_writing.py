"""Exercise the structured writer and its SQLite checkpoints, e.g. after a broken question batch."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from lexifluent import comprehension as comp
from lexifluent import comprehension_generate, comprehension_service, library_db, openai_client
from lexifluent import vocabulary_learning as learning
from tests import comprehension_fixtures as fixtures


class WritingTests(unittest.TestCase):
    """Use real writer schemas with controlled responses, e.g. an invalid citation in a later batch."""

    def setUp(self):
        """Share an isolated catalog across attempts, e.g. a restart during writing."""
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = library_db.LibraryDb(Path(folder) / 'catalog.sqlite3')
        self.db.initialize()
        self.provider = fixtures.Provider()
        self.opts = fixtures.options()

    def test_writer_cannot_swap_question_types_or_publish_ungrounded_words(self):
        """Replay the HP mix and both single-kind cases, including a fabricated vocabulary tag."""
        writer = comprehension_generate.Generator(pair=self.db.pair)

        def respond(_args, payload):
            """Use each named slot once, e.g. assemble the same question mix with local numbering."""
            props = payload['text']['format']['schema']['properties']
            if 'title' not in props:
                context = json.loads(payload['input'])
                self.assertEqual(context['sentences']['3'], 'Het besluit is nog niet definitief.')
                self.assertEqual([w['word_id'] for w in context['targets']], [2])
                self.assertLessEqual(len(props), 3)
            return {'output_text': json.dumps(fixtures.writer_response(passage, props))}

        words = [dict(word_id=1, lemma='fiets'), dict(word_id=2, lemma='slim')]
        for mc, opened in ((5, 3), (2, 0), (0, 3)):
            opts = fixtures.options(mc=mc, open=opened)
            passage = fixtures.Provider().generate(dict(options=opts.model_dump(), words=words))
            passage.targets[0].forms = ['absent']
            with self.subTest(mc=mc, opened=opened), mock.patch('lexifluent.openai_client.responses_api_request', respond):
                result = writer.generate(dict(options=json.loads(opts.content_key()), words=words))
                result.check(opts, {1, 2})
                self.assertEqual([t.word_id for t in result.targets], [2])
                for q in result.questions:
                    self.assertFalse(q.word_ids)
                    if q.kind == 'mc':
                        self.assertTrue(q.choices[q.correct_idx].text.startswith('Om eerst'))
                        self.assertEqual(q.answer, q.choices[q.correct_idx].text)
                    else:
                        self.assertTrue(q.prompt.endswith('Is het besluit al definitief?'))
                        self.assertEqual([point.key for point in q.rubric], ['p1', 'p2'])
                        self.assertEqual(q.answer, ' '.join(point.text for point in q.rubric))
                        self.assertNotIn(q.rubric[1].text, q.prompt)

    def test_interrupted_question_batches_resume_after_restart(self):
        """A rate limit on batch two must not spend quota on the same passage or first three questions again."""
        opts = fixtures.options(mc=5, open=3, words=0)
        passage = self.provider.generate(dict(options=opts.model_dump(), words=[]))
        sizes = []

        def respond(_args, payload):
            """Interrupt one provider call and then honor the saved, shuffled question slots."""
            data = json.loads(payload['input'])
            props = payload['text']['format']['schema']['properties']
            sizes.append(len(data['previous_questions']) if 'previous_questions' in data else None)
            if len(sizes) == 3:
                raise TimeoutError('question batch interrupted')
            return {'output_text': json.dumps(fixtures.writer_response(passage, props))}

        with mock.patch('lexifluent.openai_client.responses_api_request', respond):
            engine = comprehension_service.ComprehensionService(self.db)
            with self.assertRaises(TimeoutError):
                engine.start(opts, lambda _: None)
            saved = self.db.comprehension.pool(opts, engine.policy)
            self.assertTrue(saved['writing'])
            # A pre-upgrade checkpoint still needs a complete audit under the new rubric rules.
            with self.db._connect() as conn:
                conn.execute("UPDATE comprehension_passages SET version=2 WHERE id=?", (saved["id"],))
            self.assertIsNone(self.db.comprehension.active('read'))
            self.assertEqual(len(json.loads(saved['body_json'])['questions']), 3)
            writer = comprehension_generate.Generator(pair=self.db.pair)
            engine = comprehension_service.ComprehensionService(self.db, writer)
            with mock.patch.object(writer, 'audit', side_effect=self.provider.audit):
                session = engine.start(opts, lambda _: None)
        self.assertEqual(sizes, [None, 0, 3, 3, 6])
        self.assertEqual(self.db.comprehension.session(session)['passage_id'], saved['id'])
        self.assertEqual(self.db.comprehension.passage(saved['id'])['version'], comprehension_generate.VERSION)
        self.assertEqual(len(self.db.comprehension.history(session)), 8)

    def test_repair_uses_numbered_evidence_and_keeps_original_kind(self):
        """Bind even a single repair to its old type and the exact passage, e.g. a flagged choice."""
        generator = comprehension_generate.Generator(pair=self.db.pair)
        passage = self.provider.generate({"options": self.opts.model_dump(mode="json"), "words": []})
        rejected = (comp.QuestionIssue(key=2, explanation='Ambiguous choices'),)
        data = fixtures.writer_response(passage, ['mc_2'])
        with mock.patch('lexifluent.openai_client.responses_api_request') as send:
            data['mc_2']['citations'] = [4, 4]
            send.return_value = {'output_text': json.dumps(data)}
            fixed = generator.repair_questions(passage, rejected, self.opts.level)
            fixed.check(self.opts, set())
            self.assertEqual(fixed.questions[0], passage.questions[0])
            self.assertEqual(fixed.questions[2], passage.questions[2])
            item, = fixed.questions[1].evidence
            self.assertEqual(item.paragraph, 2)
            self.assertIn(item.quote, passage.paragraphs[1])
            data['mc_2']['citations'] = [999]
            send.return_value = {'output_text': json.dumps(data)}
            with self.assertRaisesRegex(openai_client.StructuredOutputError, 'outside the passage'):
                generator.repair_questions(passage, rejected, self.opts.level)

    def test_text_repair_drops_a_tag_its_edit_removed_and_rejects_a_hopeless_story(self):
        """Send the objection with the passage, e.g. so a wrong word form can be replaced in place."""
        generator = comprehension_generate.Generator(pair=self.db.pair)
        words = [dict(word_id=2, lemma='slim')]
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=words))
        edit = dict(wrong='De slimste buurman', right='De oudste buurman')
        with mock.patch('lexifluent.openai_client.responses_api_request') as send:
            send.return_value = {'output_text': json.dumps(dict(edits=[edit], questions=[], rewrite=False))}
            fixed, misfiled = generator.repair_text(passage, 'Falsche Form', self.opts.level)
            self.assertEqual(json.loads(send.call_args.args[1]['input'])['review'], 'Falsche Form')
            self.assertEqual(misfiled, ())
            send.assert_called_once()
            self.assertTrue(fixed.paragraphs[0].startswith('De oudste buurman'))
            self.assertEqual((fixed.targets, fixed.questions[0].word_ids), ([], []))
            fixed.check(self.opts, {2})
            send.return_value = {'output_text': '{"edits": [], "questions": [], "rewrite": true}'}
            with self.assertRaisesRegex(comp.DraftRejected, 'more than small'):
                generator.repair_text(passage, 'Zu schwer', self.opts.level)

    def test_text_repair_retries_a_misquoted_fragment_and_keeps_the_draft_on_garbage(self):
        """Ask once more before giving up, e.g. when the model paraphrases the faulty words or returns no JSON."""
        generator = comprehension_generate.Generator(pair=self.db.pair)
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        remark = dict(key=3, explanation='Vraag 3 is onduidelijk.')
        replies = [dict(edits=[dict(wrong=wrong, right='De oudste buurman')], questions=[remark], rewrite=False)
                   for wrong in ('Die slimste buurman', 'De slimste buurman')]
        with mock.patch('lexifluent.openai_client.responses_api_request') as send:
            send.side_effect = [{'output_text': json.dumps(reply)} for reply in replies]
            fixed, misfiled = generator.repair_text(passage, 'Falsche Form', self.opts.level)
            self.assertIn('Die slimste buurman', json.loads(send.call_args.args[1]['input'])['response_error'])
            self.assertTrue(fixed.paragraphs[0].startswith('De oudste buurman'))
            self.assertEqual([item.key for item in misfiled], [3])
            send.side_effect = None
            send.return_value = {'output_text': 'no JSON'}
            with (
                mock.patch.object(generator, 'generate', side_effect=lambda *_args, **_kwargs: passage),
                mock.patch.object(generator, 'audit', side_effect=self._object_to_text),
                self.assertRaisesRegex(openai_client.StructuredOutputError, 'malformed'),
            ):
                comprehension_service.ComprehensionService(self.db, generator).start(self.opts, lambda _: None)
        policy = comprehension_service.ComprehensionService(self.db, generator).policy
        self.assertEqual(self.db.comprehension.pool(self.opts, policy)['error'], '')

    def _object_to_text(self, passage, level):
        """Approve every question but not the passage, e.g. because of one word."""
        return self.provider.audit(passage, level).model_copy(update={'passage_issue': 'Falsche Form'})

    def test_open_response_schema_and_bounded_repair(self):
        """Missing rubric entries can be retried once, e.g. books mentioned but photos omitted."""
        generator = comprehension_generate.Generator(pair=self.db.pair)
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        question = passage.questions[-1]
        document = dict(paragraphs=passage.paragraphs, question=question.model_dump(), learner_answer="Minder verkeer.")
        grade = self.provider.grade(document)
        incomplete = grade.model_copy(update={"criteria": grade.criteria[:1]})
        with mock.patch("lexifluent.openai_client.responses_api_request") as call:
            call.side_effect = [{"output_text": item.model_dump_json()} for item in (incomplete, grade)]
            self.assertEqual(generator.grade(document).score, 0.5)
            first, retry = [item.args[1] for item in call.call_args_list]
            fields = first["text"]["format"]["schema"]["properties"]
            self.assertEqual(fields["words"]["maxItems"], 0)
            self.assertEqual(fields["criteria"]["minItems"], 2)
            self.assertIn("response_error", json.loads(retry["input"]))
            sent = json.loads(first["input"])
            self.assertEqual(sent["criteria"], [dict(key=item.key, question=question.prompt, sample_answer=item.text)
                                                for item in question.rubric])
            self.assertFalse({"rubric", "answer"} & sent["question"].keys())
            grade.confident = False
            call.reset_mock()
            call.side_effect = [{"output_text": grade.model_dump_json()}]
            with self.assertRaisesRegex(ValueError, "uncertain"):
                generator.grade(document)
            call.assert_called_once()

    def test_each_criterion_carries_its_own_question(self):
        """Replay the HP's sample answer that missed its question, e.g. 'Wen brauchte der Vermummte?'."""
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        question = passage.questions[-1]
        question.prompt = "Wen brauchte der Vermummte? Warum kam er nicht hinein?"
        document = dict(paragraphs=passage.paragraphs, question=question.model_dump(), learner_answer="Den Mann mit dem Schlüssel.")
        reply = {"output_text": self.provider.grade(document).model_dump_json()}
        with mock.patch("lexifluent.openai_client.responses_api_request", return_value=reply) as call:
            comprehension_generate.Generator(pair=self.db.pair).grade(document)
        criteria = json.loads(call.call_args.args[1]["input"])["criteria"]
        self.assertEqual([item["question"] for item in criteria], ["Wen brauchte der Vermummte?", "Warum kam er nicht hinein?"])

    def test_bad_optional_word_spans_never_repeat_a_content_grade(self):
        """Replay the HP correction of Koffer to Buch, including the German span in the Italian field."""
        generator = comprehension_generate.Generator(pair=self.db.pair)
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        question = passage.questions[-1]
        answer = "Er ließ einen Koffer zurück."
        question.word_ids = [11]
        document = dict(question=question.model_dump(), learner_answer=answer, targets=[dict(word_id=11, forms=["Buch"])])
        grade = self.provider.grade(document)
        grade.words[0].correct = False
        grade.corrected = "Er hinterließ ein altes Buch."
        grade.reference_translation = "Lasciò un vecchio libro."
        for criterion in grade.criteria:
            criterion.met = False
        fix = learning.Correction(typed="Koffer", learning_text=["Buch"], reference_text=["libro"],
                                  intended=learning.Lexeme(lemma="Buch", meaning="libro", part_of_speech="noun"),
                                  confused=None, note="Im Text steht Buch.")
        bad = fix.model_copy(update={"reference_text": ["Buch"]})
        wrong = fix.model_copy(update={"learning_text": ["Koffer"]})
        for proposals, kept in (([bad, wrong], []), ([bad, fix, fix], [fix])):
            grade.vocabulary = proposals
            with self.assertRaisesRegex(ValueError, "reference_text"):
                grade.check(answer, question)
            with mock.patch("lexifluent.openai_client.responses_api_request") as call:
                call.return_value = {"output_text": grade.model_dump_json()}
                result = generator.grade(document)
                call.assert_called_once()
            self.assertEqual((result.score, result.corrected, result.vocabulary), (0, grade.corrected, kept))
            self.assertIsNone(result.words[0].correct)
        document["targets"][0]["forms"] = ["Koffer"]
        grade.ground_feedback(document)
        self.assertIs(grade.words[0].correct, False)

    def test_explicit_spelling_change_keeps_full_content_credit(self):
        """Replay a provider's contradictory language flag and empty trailing annotation, e.g. Buuch."""
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        document = dict(question=passage.questions[-1].model_dump(), learner_answer="Er hinterließ ein altes Buuch.")
        grade = self.provider.grade(document)
        for criterion in grade.criteria:
            criterion.met = True
        grade.corrected = "Er hinterließ ein altes Buch."
        typo = comp.Error(kind="spelling", evidence="Buuch", correction="Buch", explanation="Nur ein u.")
        grade.errors = [typo, comp.Error(kind="grammar", evidence="", correction="", explanation="")]
        paraphrase = grade.model_copy(update={"corrected": "Ein altes Buch blieb zurück."})
        for result in (grade, paraphrase):
            result.ground_feedback(document)
            self.assertEqual(result.errors, [typo])
            self.assertEqual(result.score, 1)
            self.assertFalse(result.language_correct)

    def test_language_label_agrees_with_the_errors_below_it(self):
        """Replay the HP's 'language correct' above two grammar corrections of a partly right answer."""
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        answer = "Er bittet um Hilfe, weil er kann das Tor nicht öffnen."
        document = dict(question=passage.questions[-1].model_dump(), learner_answer=answer)
        clause, fixed = "weil er kann das Tor nicht öffnen", "weil er das Tor nicht öffnen konnte"
        cases = (("grammar", "bittet", "bat", False), ("grammar", clause, fixed, False), ("word_order", clause, fixed, False),
                 ("word_order", "Hilfe", "Geld", True), ("meaning", "Hilfe", "Geld", True), ("grammar", "Hilfe", "Hilfe", True))
        for kind, evidence, correction, correct in cases:
            with self.subTest(kind=kind, evidence=evidence):
                grade = self.provider.grade(document)
                self.assertEqual((grade.score, grade.language_correct), (.5, True))
                grade.errors = [comp.Error(kind=kind, evidence=evidence, correction=correction, explanation="Im Text steht es anders.")]
                grade.ground_feedback(document)
                self.assertEqual(grade.language_correct, correct)

    def test_reviewer_answers_before_judging_each_sample(self):
        """Replay the HP's approved sample about the locked door for 'Wen brauchte der Vermummte?'."""
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        question = passage.questions[-1]
        question.prompt = "Wen brauchte der Vermummte? Welches Problem hatte er?"
        question.rubric[0].text = question.rubric[1].text = "Er konnte das Tor nicht öffnen."
        samples = {"q_3_1": "misses", "q_3_2": "fits"}

        def reply(_url, payload, **_kwargs):
            """Fill the slots in schema order, e.g. both answers come before the verdict on question three."""
            slots = list(payload["text"]["format"]["schema"]["properties"])
            self.assertEqual(slots, ["passage_issue", "q_1", "q_2", "q_3_1", "q_3_2", "q_3"])
            sent = json.loads(payload["input"])["questions"][-1]["criteria"]
            self.assertEqual([(item["slot"], item["question"]) for item in sent],
                             [("q_3_1", "Wen brauchte der Vermummte?"), ("q_3_2", "Welches Problem hatte er?")])
            verdict = dict(explanation="Belegt.", valid=True, unsupported_word_ids=[], unasked_criteria=[])
            result = {f"q_{q.key}": dict(verdict, answer_idx=q.correct_idx) for q in passage.questions}
            result |= {slot: dict(own_answer="Einen Mann mit Schlüssel.", sample=word) for slot, word in samples.items()}
            return {"output_text": json.dumps(dict(result, passage_issue=""))}

        with mock.patch("lexifluent.openai_client.responses_api_request", side_effect=reply):
            generator = comprehension_generate.Generator(pair=self.db.pair)
            with self.assertRaisesRegex(comp.DraftRejected, "Wen brauchte der Vermummte.*Einen Mann mit Schlüssel") as issue:
                generator.audit(passage, self.opts.level).check(passage)
            self.assertEqual([item.key for item in issue.exception.questions], [question.key])
            self.assertNotIn("Welches Problem", str(issue.exception))
            samples["q_3_1"] = "fits"
            self.assertEqual(generator.audit(passage, self.opts.level).check(passage), {1: set(), 2: set(), 3: set()})

    def test_contradictory_reviewer_cannot_refuse_a_fitting_sample(self):
        """Replay live replies on one passage, e.g. a reviewer that refused the sentence it had just written itself."""
        locked = "Er konnte das Tor zum alten Rathaus nicht öffnen."
        cases = (("Er dankte mit einem kurzen Nicken und verschwand.", "Er dankte mit einem kurzen Nicken und verschwand, während das Gewitter tobte.", True, False),
                 ("Sie klingen wie ein altes Lied.", "Die Kirchenglocken klingen wie ein altes Lied, wie der Text sagt.", True, False),
                 ("Er streckte die Hand aus und bat um Hilfe.", "Der Vermummte tauchte aus den Schatten auf und bat um Hilfe.", True, False),
                 (locked, "Der Vermummte brauchte jemanden, der ihm helfen konnte, das Tor zu öffnen.", True, True),
                 (locked, "Den jungen Mann.", True, True),
                 (locked, "Der Text sagt nur, dass er das Tor zum alten Rathaus nicht öffnen konnte.", False, True))
        for sample, own, valid, missed in cases:
            with self.subTest(own=own):
                check = comp.SampleCheck(own_answer=own, sample="misses")
                self.assertEqual(bool(check.fault(dict(question="Wen?", sample_answer=sample), valid=valid)), missed)
                check.sample = "fits"
                self.assertFalse(check.fault(dict(question="Wen?", sample_answer=sample), valid=valid))

    def test_one_sample_cannot_answer_two_points(self):
        """Catch the same case without AI, because the sentence was also the answer to the question before it."""
        opts = fixtures.options(mc=0, open=2)
        passage = self.provider.generate(dict(options=opts.model_dump(), words=[]))
        first, second = passage.questions
        passage.check(opts, set())
        second.rubric[0].text = first.rubric[1].text
        with self.assertRaisesRegex(comp.DraftRejected, "repeats") as issue:
            passage.check(opts, set())
        self.assertEqual([item.key for item in issue.exception.questions], [second.key])
        second.rubric[0].text = second.rubric[1].text
        with self.assertRaisesRegex(comp.DraftRejected, "criteria are duplicated"):
            passage.check(opts, set())

    def test_audit_cannot_approve_an_unasked_rubric_requirement(self):
        """Repair only a question with a hidden demand, e.g. repeating context already in the prompt."""
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        audit = self.provider.audit(passage, self.opts.level)
        audit.questions[-1].unasked_criteria = ["voorbehoud"]
        with self.assertRaisesRegex(comp.DraftRejected, "voorbehoud") as err:
            audit.check(passage)
        self.assertEqual([q.key for q in err.exception.questions], [3])
        audit.questions[-1].unasked_criteria = ["unknown"]
        with self.assertRaises(comp.AuditIncomplete):
            audit.check(passage)

    def test_private_sentence_numbers_need_focused_repair(self):
        """A listening question cannot expect the learner to find sentence five in the writer's map."""
        passage = self.provider.generate(dict(options=self.opts.model_dump(), words=[]))
        question = passage.questions[1]
        for label in ("Satz 5", "zin 12", "sentence #3", "frase 8"):
            question.prompt = f"Was wird in {label} beschrieben?"
            with self.subTest(label=label), self.assertRaisesRegex(comp.DraftRejected, "private sentence") as issue:
                passage.check(self.opts, set())
            self.assertEqual([item.key for item in issue.exception.questions], [question.key])
        question.prompt = "Welche Rolle spielt die Zahl 5 im Text?"
        passage.check(self.opts, set())

    def test_same_evidence_and_reordered_reason_repeat_one_fact(self):
        """Catch the HP's duplicate advantage and why questions even when German moves the verb."""
        opts = fixtures.options(mc=0, open=2)
        passage = self.provider.generate(dict(options=opts.model_dump(), words=[]))
        first, second = passage.questions
        first.prompt = "Welchen Vorteil bietet die Digitalisierung für arbeitende Menschen?"
        second.prompt = "Warum ist die Digitalisierung besonders für Berufstätige vorteilhaft?"
        first.answer = "Behördengänge können durch Online-Dienste schneller erledigt werden."
        second.answer = "Weil Behördengänge durch Online-Dienste schneller erledigt werden können."
        with self.assertRaisesRegex(comp.DraftRejected, "repeats") as issue:
            passage.check(opts, set())
        self.assertEqual([item.key for item in issue.exception.questions], [second.key])
        second.answer = "Weil die Online-Dienste auch unterwegs verfügbar sind."
        passage.check(opts, set())

    def test_bad_citation_then_broken_retry_preserves_neighbouring_questions(self):
        """Resume a sparse HP-sized draft, e.g. retry five without losing six or publishing seven."""
        opts = fixtures.options(mc=5, open=3, words=0)
        passage = self.provider.generate(dict(options=opts.model_dump(), words=[]))
        calls = []

        def respond(_args, payload):
            """Cite an absent sentence, then return an incomplete JSON object on the focused retry."""
            props = payload["text"]["format"]["schema"]["properties"]
            calls.append([int(key.split("_")[1]) for key in props if "_" in key])
            data = fixtures.writer_response(passage, props)
            if len(calls) == 3:
                data[list(props)[1]]["citations"] = [999]
            elif len(calls) == 4:
                context = json.loads(payload["input"])
                self.assertIn("citations", context["response_error"])
                self.assertEqual(len(context["previous_questions"]), 5)
                return {"output_text": "{}"}
            return {"output_text": json.dumps(data)}

        with mock.patch("lexifluent.openai_client.responses_api_request", respond):
            service = comprehension_service.ComprehensionService(self.db)
            with self.assertRaises(openai_client.StructuredOutputError):
                service.start(opts, lambda _: None)
            saved = self.db.comprehension.pool(opts, service.policy)
            questions = json.loads(saved["body_json"])["questions"]
            self.assertEqual([q["key"] for q in questions], [1, 2, 3, 4, 6])
            self.assertIsNone(self.db.comprehension.active("read"))
            writer = comprehension_generate.Generator(pair=self.db.pair)
            with mock.patch.object(writer, "audit", side_effect=self.provider.audit):
                service = comprehension_service.ComprehensionService(self.db, writer)
                session = service.start(opts, lambda _: None)
        self.assertEqual(calls, [[], [1, 2, 3], [4, 5, 6], [5], [5, 7, 8]])
        self.assertEqual(self.db.comprehension.session(session)["passage_id"], saved["id"])
        reviewed, = self.provider.audited
        self.assertEqual([q.key for q in reviewed.questions], list(range(1, 9)))
        self.assertEqual(reviewed.questions[5].model_dump(), questions[-1])
