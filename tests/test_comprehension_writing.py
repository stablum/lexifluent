"""Exercise the structured writer and its SQLite checkpoints, e.g. after a broken question batch."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from lexifluent import comprehension as comp
from lexifluent import comprehension_generate, comprehension_service, library_db, openai_client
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
            saved = self.db.comprehension_pool(opts, engine.policy)
            self.assertTrue(saved['writing'])
            # A pre-upgrade checkpoint still needs a complete audit under the new rubric rules.
            with self.db._connect() as conn:
                conn.execute("UPDATE comprehension_passages SET version=2 WHERE id=?", (saved["id"],))
            self.assertIsNone(self.db.comprehension_active('read'))
            self.assertEqual(len(json.loads(saved['body_json'])['questions']), 3)
            writer = comprehension_generate.Generator(pair=self.db.pair)
            engine = comprehension_service.ComprehensionService(self.db, writer)
            with mock.patch.object(writer, 'audit', side_effect=self.provider.audit):
                session = engine.start(opts, lambda _: None)
        self.assertEqual(sizes, [None, 0, 3, 3, 6])
        self.assertEqual(self.db.comprehension_session(session)['passage_id'], saved['id'])
        self.assertEqual(self.db.comprehension_passage(saved['id'])['version'], comprehension_generate.VERSION)
        self.assertEqual(len(self.db.comprehension_history(session)), 8)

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
            grade.confident = False
            call.reset_mock()
            call.side_effect = [{"output_text": grade.model_dump_json()}]
            with self.assertRaisesRegex(ValueError, "uncertain"):
                generator.grade(document)
            call.assert_called_once()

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
            saved = self.db.comprehension_pool(opts, service.policy)
            questions = json.loads(saved["body_json"])["questions"]
            self.assertEqual([q["key"] for q in questions], [1, 2, 3, 4, 6])
            self.assertIsNone(self.db.comprehension_active("read"))
            writer = comprehension_generate.Generator(pair=self.db.pair)
            with mock.patch.object(writer, "audit", side_effect=self.provider.audit):
                service = comprehension_service.ComprehensionService(self.db, writer)
                session = service.start(opts, lambda _: None)
        self.assertEqual(calls, [[], [1, 2, 3], [4, 5, 6], [5], [5, 7, 8]])
        self.assertEqual(self.db.comprehension_session(session)["passage_id"], saved["id"])
        reviewed, = self.provider.audited
        self.assertEqual([q.key for q in reviewed.questions], list(range(1, 9)))
        self.assertEqual(reviewed.questions[5].model_dump(), questions[-1])
