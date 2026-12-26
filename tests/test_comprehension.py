"""Verify audited passage stock, partial grades and vocabulary communication with real SQLite.

Example: a typed lexical confusion becomes ordinary vocabulary without counting as another submitted answer.
"""

import json
import os
import concurrent.futures
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import psutil

from tests import comprehension_fixtures as fixtures
from tests import listening_fixtures as speech
from tests import sentence_fixtures
from lexifluent import comprehension as comp
from lexifluent import comprehension_audio
from lexifluent import comprehension_service
from lexifluent import comprehension_stats
from lexifluent import correction_queue
from lexifluent import library_db
from lexifluent import practice_activity
from lexifluent import practice_score
from lexifluent import practice_tracks
from lexifluent import vocabulary_learning as learning


class ComprehensionTests(unittest.TestCase):
    """Test real persistence and scheduling boundaries offline; e.g. a provider failure never becomes a score of zero."""

    def setUp(self):
        """Seed only synthetic source vocabulary; e.g. no user catalog, private answers or network credentials are used."""

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = library_db.LibraryDb(Path(folder.name) / 'catalog.sqlite3')
        self.db.initialize()
        sentence_fixtures.seed(self.db)
        self.provider, self.speech = fixtures.Provider(), speech.Speech()
        self.engine = comprehension_service.ComprehensionService(self.db, self.provider, speech=self.speech)
        self.opts = fixtures.options()

    def _start(self, opts=None):
        """Create a complete fixture round; e.g. exact counts and audit rules still pass through production code."""

        return self.engine.start(opts or self.opts, lambda _: None)

    def _open(self, session, *, kind='mc'):
        """Expose one requested fixture question; e.g. cache preparation itself contributes no shown questions."""

        row = next(row for row in self.db.comprehension.history(session) if row['kind'] == kind)
        return self.db.comprehension.open(row['id'])

    def test_exact_open_answer_uses_the_passage_rubric_without_fixed_feedback(self):
        """Give full local credit using the approved criteria and no fixed-language explanation."""

        row = self._open(self._start(), kind='open')
        self.db.comprehension.submit(row['id'], row['content']['answer'], 1000)
        with mock.patch.object(self.provider, 'grade', side_effect=AssertionError('Unexpected provider request')):
            result = self.engine.check(row['id'], lambda _: None)
        self.assertEqual(result['model'], comp.EXACT_MATCH)
        self.assertEqual(result['score'], 1)
        self.assertEqual(result['grade']['explanation'], '')
        self.assertEqual([item['key'] for item in result['grade']['criteria']], [item['key'] for item in row['content']['rubric']])

    def test_standby_is_consumed_once_without_api_calls_or_practice_exposure(self):
        """Reuse checked text after restart; e.g. opening a ready round still works with both providers unavailable."""

        ready = self.engine.start(self.opts, lambda _: None, background=True)
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        self.assertTrue(all(row['shown_at'] is None for row in self.db.comprehension.history(ready)))
        self.provider.available = self.provider.audit_available = False
        reopened = comprehension_service.ComprehensionService(self.db, self.provider, speech=self.speech)
        self.assertEqual(reopened.start(self.opts, lambda _: None), ready)
        self.assertEqual(len(self.provider.generated), 1)
        self.assertEqual(len(self.provider.audited), 1)
        self.assertFalse(reopened.needs(self.opts))

    def test_reduced_question_mix_reuses_unopened_passage_and_audio(self):
        """Both modes reuse exactly the requested subset and keep the original approved text and questions."""

        for direction in comp.Direction:
            with self.subTest(direction=direction):
                opts = self.opts.model_copy(update={'direction': direction, 'mc': 3, 'open': 2})
                original = self.engine.start(opts, lambda _: None, background=True)
                source = self.db.comprehension.session(original)['passage_id']
                checked = len(self.provider.audited)
                rendered = len(self.speech.calls)
                resized = opts.model_copy(update={'mc': 1, 'open': 2})
                with mock.patch.object(self.provider, "generate", side_effect=AssertionError("Unexpected regeneration")):
                    ready = self.engine.start(resized, lambda _: None, background=True)
                    session = self.engine.start(resized, lambda _: None, cached_first=False)
                self.assertEqual(session, ready)
                self.assertEqual(self.db.comprehension.session(session)['passage_id'], source)
                self.assertEqual(self.db.comprehension.session(original)['status'], 'stopped')
                rows = self.db.comprehension.history(session)
                self.assertEqual([row['kind'] for row in rows], ['mc', 'open', 'open'])
                self.assertEqual([row['ordinal'] for row in rows], [1, 2, 3])
                self.assertEqual(len(self.db.comprehension.history(original)), 5)
                self.assertEqual(len(self.provider.audited), checked)
                self.assertEqual(len(self.speech.calls), rendered)

    def test_exact_question_counts_and_bounded_quality_repair(self):
        """Repair a leaked answer without regenerating the source or changing either question count."""

        self.provider.reject_first = True
        opts = fixtures.options(mc=4, open=2)
        messages = []
        session = self.engine.start(opts, messages.append)
        self.assertIn("Validated questions 6/6 · 100%", messages[-1])
        self.assertTrue(any("0/6 · 0%" in msg and "Revising" in msg for msg in messages))
        self.assertFalse(any("100%" in msg for msg in messages[:-1]))
        rows = self.db.comprehension.history(session)
        self.assertEqual([sum(r['kind'] == kind for r in rows) for kind in ('mc', 'open')], [4, 2])
        self.assertEqual(len(self.provider.generated), 1)
        self.assertEqual([[item.key for item in batch] for batch in self.provider.repaired], [[1]])
        before, after = self.provider.audited
        self.assertEqual((before.paragraphs, before.targets, before.questions[1:]),
                         (after.paragraphs, after.targets, after.questions[1:]))
        self.assertNotEqual(before.questions[0].prompt, after.questions[0].prompt)
        self.assertIn('verraadt', self.db.comprehension.passage(1)['error'])

    def test_fresh_comprehension_reuses_only_an_unopened_round_at_requested_size(self):
        """Start a clean passage with the chosen mix while keeping a partial answer and using prepared stock."""

        previous = self._start()
        row = self._open(previous)
        self.db.comprehension.submit(row['id'], row['content']['correct_idx'], 12)
        opts = self.opts.model_copy(update={'mc': 1, 'open': 1})
        prepared = self.engine.start(opts, lambda _: None, background=True)
        with mock.patch.object(self.provider, 'generate', side_effect=AssertionError('Unexpected regeneration')):
            fresh = self.engine.start(opts, lambda _: None, fresh=True)
            self.assertEqual(self.engine.start(opts, lambda _: None, fresh=True), fresh)
        self.assertEqual(fresh, prepared)
        rows = self.db.comprehension.history(fresh)
        self.assertEqual([r['kind'] for r in rows], ['mc', 'open'])
        self.assertTrue(all(r['answer_text'] is None for r in rows))
        self.assertEqual(self.db.comprehension.session(previous)['status'], 'stopped')
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_fresh_preparation_stages_a_passage_while_an_old_draft_is_open(self):
        """Make a later passage ready even when the previous round contains only an unsubmitted draft."""

        previous = self._start()
        row = self._open(previous, kind='open')
        self.db.comprehension.save_draft(row['id'], 'Eerste concept', 100)
        self.assertFalse(self.engine.needs(self.opts))
        self.assertTrue(self.engine.needs(self.opts, fresh=True))
        ready = self.engine.start(self.opts, lambda _: None, background=True, fresh=True)
        self.assertNotEqual(ready, previous)
        self.assertEqual(self.db.comprehension.session(ready)['status'], 'ready')
        self.assertEqual(self.db.comprehension.active(self.opts.direction.value), previous)
        self.assertFalse(self.engine.needs(self.opts, fresh=True))
        with mock.patch.object(self.provider, 'generate', side_effect=AssertionError('Unexpected regeneration')):
            self.assertEqual(self.engine.start(self.opts, lambda _: None, fresh=True), ready)
        self.assertEqual(self.db.comprehension.draft(row['id'])['text'], 'Eerste concept')
        self.assertEqual(practice_activity.read(self.db).answers, 0)

    def test_incomplete_audit_retains_generated_text_for_retry(self):
        """A missing reviewer result cannot trigger a paid rewrite or silently approve a question."""

        audit = self.provider.audit
        with mock.patch.object(self.provider, 'audit', side_effect=lambda passage, level: audit(passage, level).model_copy(update={'questions': []})):
            with self.assertRaisesRegex(comp.AuditIncomplete, 'was incomplete'):
                self._start()
        self.assertEqual(len(self.provider.audited), 2)
        self.assertEqual(self.db.comprehension.passage(1)['error'], '')
        self.assertIsNone(self.db.comprehension.active('read'))
        self._start()
        self.assertEqual(len(self.provider.generated), 1)

    def test_persistent_question_rejection_never_publishes_a_round(self):
        """Bound whole drafts and focused repairs even if every audit flags a question."""

        audit = self.provider.audit

        def reject(passage, level):
            """Flag an answer leak on every independently checked draft."""

            verdict = audit(passage, level)
            verdict.questions[0].valid = False
            return verdict

        with mock.patch.object(self.provider, 'audit', side_effect=reject), self.assertRaises(comp.DraftRejected):
            self._start()
        self.assertEqual(len(self.provider.generated), 3)
        self.assertEqual(len(self.provider.repaired), 9)
        self.assertEqual(len(self.provider.audited), 12)
        self.assertEqual(self.provider.generated[-1]['words'], [])
        self.assertIsNone(self.db.comprehension.active('read'))
        with self.db._connect() as conn:
            errors = [row[0] for row in conn.execute('SELECT error FROM comprehension_passages')]
        self.assertEqual(len(errors), 12)
        self.assertTrue(all(errors))

    def test_one_draft_survives_objections_to_different_questions(self):
        """Keep the passage when a local check uses the first repair and the reviewer then objects twice."""

        generate, audit = self.provider.generate, self.provider.audit

        def bad_quote(document, **_kwargs):
            """Fail a local check before the reviewer sees the draft."""

            passage = generate(document)
            passage.questions[0].evidence[0].quote = 'Het besluit is voorlopig.'
            return passage

        def fix_quote(passage, issues, level):
            """Ground the first question while leaving later objections to the fixture."""

            fixed = self.repair(passage, issues, level).model_copy(deep=True)
            fixed.questions[0].evidence[0].quote = 'Het besluit is nog niet definitief.'
            return fixed

        def object_in_turn(passage, level):
            """Flag question two, then three, and approve the third complete review."""

            verdict = audit(passage, level)
            if (reviews := len(self.provider.audited)) < 3:
                verdict.questions[reviews].valid = False
            return verdict

        self.repair = self.provider.repair_questions
        with (
            mock.patch.object(self.provider, 'generate', side_effect=bad_quote),
            mock.patch.object(self.provider, 'repair_questions', side_effect=fix_quote),
            mock.patch.object(self.provider, 'audit', side_effect=object_in_turn),
        ):
            session = self._start()

        self.assertEqual(len(self.provider.generated), 1)
        self.assertEqual([[item.key for item in batch] for batch in self.provider.repaired], [[1], [2], [3]])
        self.assertEqual(len(self.provider.audited), 3)
        self.assertEqual(len(self.db.comprehension.history(session)), self.opts.count)

    def test_local_defects_leave_the_reviewers_repairs_intact(self):
        """Replay a live draft that was lost over one question, e.g. after two long options and a repeated fact."""

        generate, audit, repair = self.provider.generate, self.provider.audit, self.provider.repair_questions

        def misquote(passage):
            """Fail the local check until the third repair."""

            passage = passage.model_copy(deep=True)
            if len(self.provider.repaired) < 3:
                passage.questions[0].evidence[0].quote = 'Het besluit is voorlopig.'
            else:
                passage.questions[0].evidence[0].quote = 'Het besluit is nog niet definitief.'
            return passage

        def object_three_times(passage, level):
            """Flag another question in each of the first three reviews."""

            verdict = audit(passage, level)
            if (reviews := len(self.provider.audited)) <= 3:
                verdict.questions[reviews - 1].valid = False
            return verdict

        with (
            mock.patch.object(self.provider, 'generate', side_effect=lambda document, **_kwargs: misquote(generate(document))),
            mock.patch.object(self.provider, 'repair_questions', side_effect=lambda *args: misquote(repair(*args))),
            mock.patch.object(self.provider, 'audit', side_effect=object_three_times),
        ):
            self._start()
        self.assertEqual((len(self.provider.generated), len(self.provider.repaired), len(self.provider.audited)), (1, 6, 4))

    def test_typo_in_the_passage_is_corrected_without_another_draft(self):
        """Keep the story, questions and exact quotes when the reviewer objects to one misspelled word."""

        generate, audit, typo = self.provider.generate, self.provider.audit, 'definietief'

        def misspell(document, **_kwargs):
            """Put the same typo in the passage and the evidence copied from it."""

            passage = generate(document)
            passage.paragraphs[0] = passage.paragraphs[0].replace('definitief', typo)
            for question in passage.questions:
                question.evidence[0].quote = question.evidence[0].quote.replace('definitief', typo)
            return passage

        def proofread(passage, level):
            """Object to the text itself until the typo is gone."""

            verdict = audit(passage, level)
            verdict.passage_issue = f'Tikfout: {typo}.' if typo in passage.paragraphs[0] else ''
            return verdict

        # The second edit is ambiguous because its word occurs many times.
        edits = [comp.TextEdit(wrong=typo, right='definitief'), comp.TextEdit(wrong='de', right='het')]
        self.provider.text_repair = comp.TextRepair(edits=edits, questions=[], rewrite=False)
        with (
            mock.patch.object(self.provider, 'generate', side_effect=misspell),
            mock.patch.object(self.provider, 'audit', side_effect=proofread),
        ):
            session = self._start()

        self.assertEqual((len(self.provider.generated), len(self.provider.audited)), (1, 2))
        self.assertFalse(self.provider.repaired)
        pid = self.db.comprehension.session(session)['passage_id']
        self.assertEqual(self.db.comprehension.passage(pid)['content']['paragraphs'], fixtures.PARAGRAPHS)
        for row in self.db.comprehension.history(session):
            self.assertEqual(row['content']['evidence'][0]['quote'], 'Het besluit is nog niet definitief.')

    def test_mixed_remark_is_repaired_in_one_round(self):
        """Replay the HP's lost drafts, e.g. a typo plus 'In Frage 2 …' reported as a fault of the passage."""

        audit, repair_questions = self.provider.audit, self.provider.repair_questions
        texts = []

        def review(passage, level):
            """Flag question one properly, but hide question two in a remark on the passage."""

            verdict = audit(passage, level)
            if len(self.provider.audited) == 1:
                verdict.passage_issue = 'In alinea 1 staat "zou eventueel". Vraag 2 en vraag 9 zijn onbegrijpelijk.'
                verdict.questions[0].valid = False
            return verdict

        def keep_text(passage, issues, level):
            """Record the text that the new questions are written for."""

            texts.append(passage.paragraphs[0])
            return repair_questions(passage, issues, level)

        self.provider.text_repair = comp.TextRepair(
            edits=[comp.TextEdit(wrong='zou eventueel', right='zou misschien')], rewrite=True,
            questions=[comp.QuestionIssue(key=key, explanation='Onbegrijpelijk.') for key in (2, 9)])
        with (
            mock.patch.object(self.provider, 'audit', side_effect=review),
            mock.patch.object(self.provider, 'repair_questions', side_effect=keep_text),
        ):
            session = self._start()

        self.assertEqual((len(self.provider.generated), len(self.provider.audited)), (1, 2))
        self.assertEqual([{item.key for item in batch} for batch in self.provider.repaired], [{1, 2}])
        self.assertIn('zou misschien', texts[0])
        self.assertEqual(self.db.comprehension.history(session)[2]['content']['prompt'], self.provider.audited[0].questions[2].prompt)
        error = self.db.comprehension.passage(1)['error']
        self.assertIn('zou eventueel', error)
        self.assertIn('Question 1:', error)

    def test_stray_rubric_key_does_not_hide_a_text_fault(self):
        """Repair a reported typo even if the same review cites a scoring point that does not exist, e.g. p9."""

        passage = self.provider.generate(dict(options=self.opts.model_dump(mode='json'), words=[]))
        verdict = self.provider.audit(passage, self.opts.level)
        verdict.questions[0].valid = False
        verdict.questions[2].unasked_criteria = ['p9']
        with self.assertRaisesRegex(comp.AuditIncomplete, 'unknown rubric'):
            verdict.check(passage)
        verdict.passage_issue = 'Tikfout in alinea 1.'
        with self.assertRaises(comp.DraftRejected) as rejected:
            verdict.check(passage)
        self.assertEqual(rejected.exception.passage_issue, 'Tikfout in alinea 1.')
        self.assertEqual([item.key for item in rejected.exception.questions], [1])

    def test_false_alarm_about_the_text_gets_a_second_review(self):
        """Keep a sound passage, but never publish it without a clean review, e.g. of 'im neunzehnten Jahrhundert'."""

        audit = self.provider.audit
        self.provider.text_repair = comp.TextRepair(edits=[], questions=[], rewrite=False)
        for objections, generated, audited in ((1, 1, 2), (4, 2, 5)):
            with self.subTest(objections=objections):
                self.provider.generated.clear()
                self.provider.audited.clear()

                def review(passage, level):
                    """Object to correct wording a fixed number of times."""

                    verdict = audit(passage, level)
                    verdict.passage_issue = 'Verkeerd woord.' if len(self.provider.audited) <= objections else ''
                    return verdict

                with mock.patch.object(self.provider, 'audit', side_effect=review):
                    self.engine.start(self.opts, lambda _: None, fresh=True)
                self.assertEqual((len(self.provider.generated), len(self.provider.audited)), (generated, audited))
                self.assertFalse(self.provider.repaired)
                session = self.db.comprehension.active('read')
                question = self.db.comprehension.history(session)[0]
                self.db.comprehension.submit(self.db.comprehension.open(question['id'])['id'], 0, 10)

    def test_a1_audit_replaces_off_level_passage_and_accepts_short_paragraphs(self):
        """Keep shorter paragraphs after the audit rejects a passage for exceeding A1 difficulty."""

        opts = fixtures.options(level='A1', direction=comp.Direction.LISTEN)
        paragraphs = [
            'De buurman ziet de fietsen. De kinderen lopen naar school. Het besluit is nog niet definitief.',
            'Noor gaat naar de winkel. Er staan veel fietsen voor de deur.',
            'Noor loopt naar huis. Haar buurman zit buiten. Hij drinkt koffie met Noor.',
        ]
        generate, audit = self.provider.generate, self.provider.audit

        def generate_short_retry(document, **_kwargs):
            """Use short paragraphs after the first audit explains the level problem."""

            passage = generate(document)
            return passage.model_copy(update={'paragraphs': paragraphs}) if document['previous_rejection'] else passage

        def check_level(passage, level):
            """Reject the original fixture wording when A1 was requested."""

            self.assertEqual(level, comp.Level.A1)
            verdict = audit(passage, level)
            verdict.passage_issue = '' if passage.paragraphs == paragraphs else 'De zinnen zijn te moeilijk voor A1.'
            return verdict

        with (
            mock.patch.object(self.provider, 'generate', side_effect=generate_short_retry),
            mock.patch.object(self.provider, 'audit', side_effect=check_level),
        ):
            session = self._start(opts)

        self.assertIn('De zinnen zijn te moeilijk voor A1.', self.provider.generated[1]['previous_rejection'])
        self.assertEqual(len(self.provider.generated[0]['words']), opts.words)
        self.assertEqual(self.provider.generated[1]['words'], [])
        self.assertEqual(self.provider.generated[0]['options'], self.provider.generated[1]['options'])
        pid = self.db.comprehension.session(session)['passage_id']
        self.assertEqual(self.db.comprehension.passage(pid)['content']['paragraphs'], paragraphs)
        self.assertTrue(self.engine.audio.ready(pid))

    def test_omitted_questions_never_publish_and_are_bounded(self):
        """Keep paid rejected drafts for diagnosis without accepting missing content; e.g. a smaller output cannot silently become the requested round."""

        self.provider.omit_question = True
        with self.assertRaises(ValueError):
            self._start()
        self.assertEqual(len(self.provider.generated), 3)
        self.assertIsNone(self.db.comprehension.active('read'))
        with self.db._connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM comprehension_passages').fetchone()[0], 3)

    def test_only_used_words_are_saved_and_unsupported_tags_do_not_reject_questions(self):
        """Keep valid content when the writer skips candidates or mislabels a question as lexical."""

        generate, audit = self.provider.generate, self.provider.audit

        def use_one(document, **_kwargs):
            """Pick a single suitable candidate from the ranked list."""

            return generate(dict(document, words=document['words'][:1]))

        def review(passage, level):
            """Remove one unsupported tag while clearing the rest of the exercise."""

            verdict = audit(passage, level)
            verdict.questions[0].unsupported_word_ids = passage.questions[0].word_ids
            return verdict

        with (
            mock.patch.object(self.provider, 'generate', side_effect=use_one),
            mock.patch.object(self.provider, 'audit', side_effect=review),
        ):
            session = self._start()

        pid = self.db.comprehension.session(session)['passage_id']
        first, second, *_ = self.db.comprehension.history(session)
        self.assertEqual(first['content']['word_ids'], [])
        with self.db._connect() as conn:
            used = [row[0] for row in conn.execute('SELECT word_id FROM comprehension_targets WHERE passage_id=?', (pid,))]
        self.assertEqual(used, second['content']['word_ids'])
        self.assertEqual(len(used), 1)
        self.assertEqual(len(self.provider.audited), 1)
        self.assertFalse(self.provider.repaired)

    def test_reworded_question_with_same_answer_and_evidence_needs_repair(self):
        """Repair only the duplicate kitchen-table question while allowing a different fact in the same sentence."""
        opts = fixtures.options(mc=0, open=3)
        passage = self.provider.generate(dict(options=opts.model_dump(), words=[]))
        first, other, duplicate = passage.questions
        first.prompt = 'Was befand sich auf dem Tisch in der Küche?'
        first.answer = 'Ein Stück Brot und ein Glas Wein.'
        duplicate.prompt = 'Was lag auf dem Tisch in der Küche?'
        duplicate.answer = first.answer.upper().rstrip('.')
        with self.assertRaisesRegex(comp.DraftRejected, 'repeats') as failure:
            passage.check(opts, set())
        self.assertEqual([q.key for q in failure.exception.questions], [duplicate.key])
        duplicate.answer = 'Etwas anderes.'
        passage.check(opts, set())
        duplicate.prompt = other.prompt
        with self.assertRaisesRegex(comp.DraftRejected, 'repeats'):
            passage.check(opts, set())

    def test_quote_among_short_choices_needs_repair(self):
        """Catch a whole sentence as the odd answer to a pronoun question, even with exact evidence."""
        passage = self.provider.generate({"options": self.opts.model_dump(mode="json"), "words": []})
        question = passage.questions[0]
        for choice, text in zip(question.choices, ("De boot", passage.paragraphs[0], "De muis", "De bal"), strict=True):
            choice.text = text
        with self.assertRaisesRegex(comp.DraftRejected, "stands out by length") as rejected:
            passage.check(self.opts, set())
        self.assertEqual([q.key for q in rejected.exception.questions], [question.key])

    def test_bad_evidence_is_repaired_before_independent_review(self):
        """Replace a bad quote on a fixed passage before asking the auditor to solve it."""

        generate, repair = self.provider.generate, self.provider.repair_questions
        quote = 'Het besluit is nog niet definitief.'

        def bad_quote(document, **_kwargs):
            """Simulate a quote that paraphrases the source."""

            passage = generate(document)
            passage.questions[0].evidence[0].quote = 'Het besluit is voorlopig.'
            return passage

        def fix_quote(passage, issues, level):
            """Repair the verbatim quote with the original passage still frozen."""

            fixed = repair(passage, issues, level).model_copy(deep=True)
            fixed.questions[0].evidence[0].quote = quote
            return fixed

        with (
            mock.patch.object(self.provider, 'generate', side_effect=bad_quote),
            mock.patch.object(self.provider, 'repair_questions', side_effect=fix_quote),
        ):
            session = self._start()

        self.assertEqual(len(self.provider.generated), 1)
        self.assertEqual(len(self.provider.audited), 1)
        self.assertIn('evidence quote', self.provider.repaired[0][0].explanation)
        self.assertEqual(self._open(session)['content']['evidence'][0]['quote'], quote)

    def test_passage_works_without_eligible_vocabulary(self):
        """Allow a comprehension-only exercise, e.g. a new learner has no saved Dutch words."""

        with mock.patch.object(self.db.reviews, 'candidates', return_value=[]):
            session = self._start()
        self.assertEqual(self.provider.generated[0]['words'], [])
        self.assertEqual(len(self.db.comprehension.history(session)), self.opts.count)

    def test_passage_writer_gets_more_candidates_than_it_can_use(self):
        """A five-word limit offers 25 choices while local validation still rejects six targets."""

        opts = fixtures.options(words=5)
        template = self.db.reviews.candidates('to_reference')[0]
        rows = [dict(template, word_id=i, lookup_id=i, lemma=f'woord{i}') for i in range(100, 130)]
        with mock.patch.object(self.db.reviews, 'candidates', return_value=rows):
            session = self._start(opts)
        request = self.provider.generated[0]
        ids = [word['word_id'] for word in request['words']]
        self.assertEqual(len(set(ids)), 25)
        self.assertEqual(request['options']['words'], 5)
        pid = self.db.comprehension.session(session)['passage_id']
        passage = comp.Passage.model_validate(self.db.comprehension.passage(pid)['content'])
        passage.targets = [comp.Target(word_id=wid, forms=['gemeente']) for wid in ids[:6]]
        with self.assertRaisesRegex(comp.DraftRejected, 'more than 5'):
            passage.check(opts, set(ids))

    def test_audit_outage_reuses_its_saved_draft(self):
        """Checkpoint between generation and review; e.g. retrying an unavailable auditor does not generate another article."""

        self.provider.audit_available = False
        with self.assertRaises(OSError):
            self._start()
        self.provider.audit_available, self.provider.available = True, False
        self._start()
        self.assertEqual(len(self.provider.generated), 1)

    def test_audio_failure_reuses_approved_text_and_repairs_only_missing_speed(self):
        """Materialize paragraph speech independently from paid text; e.g. a broken slow WAV never purchases another passage."""

        opts = fixtures.options(direction=comp.Direction.LISTEN)
        self.speech.available = False
        with self.assertRaises(OSError):
            self._start(opts)
        self.speech.available, self.provider.available = True, False
        session = self._start(opts)
        state = self.db.comprehension.session(session)
        rows = self.engine.audio.rows(state['passage_id'])
        self.assertGreater(len(rows), 3)
        rows[0]['paths']['slow'].unlink()
        self.assertFalse(self.engine.audio.ready(state['passage_id']))
        before = len(self.speech.calls)
        self.engine.prepare_media(state['passage_id'], opts, lambda _: None)
        self.assertEqual(len(self.speech.calls), before + 1)
        self.assertEqual(set(self.speech.calls[-1][1]), {'slow'})
        self.assertEqual(len(self.provider.generated), 1)

    def test_reading_and_listening_do_not_repeat_a_previously_exposed_passage(self):
        """Preserve cross-modality novelty while sharing word priorities; e.g. listening cannot be solved by remembering the article just read."""

        read = self._start()
        self._open(read)
        listen = self._start(fixtures.options(direction=comp.Direction.LISTEN))
        self.assertNotEqual(self.db.comprehension.session(read)['passage_id'], self.db.comprehension.session(listen)['passage_id'])

    def test_missing_current_narration_gets_prepared_even_with_a_warm_spare(self):
        """Repair the passage that will actually open; e.g. ready spare audio cannot mask a missing clip in an ongoing round."""

        opts = fixtures.options(direction=comp.Direction.LISTEN)
        active = self._start(opts)
        row = self._open(active)
        self.db.comprehension.submit(row['id'], row['content']['correct_idx'], 1000)
        distinct = [p.replace('zou eventueel', 'zou misschien') for p in fixtures.PARAGRAPHS]
        with mock.patch.object(fixtures, 'PARAGRAPHS', distinct):
            standby = self.engine.start(opts, lambda _: None, background=True)
        self.assertNotEqual(active, standby)
        self.assertFalse(self.engine.needs(opts))
        passage = self.db.comprehension.session(active)['passage_id']
        self.engine.audio.rows(passage)[0]['paths']['slow'].unlink()
        next_passage = self.db.comprehension.session(standby)['passage_id']
        self.assertTrue(self.engine.audio.ready(next_passage))
        self.assertTrue(self.engine.needs(opts))
        before = len(self.speech.calls)
        self.provider.available = False

        self.assertEqual(self.engine.start(opts, lambda _: None, background=True), active)
        self.assertTrue(self.engine.audio.ready(passage))
        self.assertEqual(len(self.speech.calls), before + 1)
        self.assertFalse(self.engine.needs(opts))
        self.assertEqual(self.db.comprehension.active('listen'), active)
        self.assertEqual(len(self.provider.generated), 2)

    def test_choices_are_local_immutable_and_do_not_rate_tagged_words(self):
        """A passage choice measures comprehension, e.g. a wrong inference leaves the tagged word unassessed."""

        row = self._open(self._start())
        wrong = (row['content']['correct_idx'] + 1) % 4
        first = self.db.comprehension.submit(row['id'], wrong, 1500)
        again = self.db.comprehension.submit(row['id'], row['content']['correct_idx'], 9000)
        self.assertEqual(first['answer_text'], again['answer_text'])
        self.assertEqual(again['outcome'], 'wrong')
        word = next(w for w in self.db.reviews.candidates('to_reference') if w['word_id'] == row['content']['word_ids'][0])
        self.assertEqual((word['attempts'], word['failures'], word['card_json']), (0, 0, None))
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.assertEqual(self.provider.graded, [])
        with self.db._connect() as conn:
            conn.execute("PRAGMA user_version = 0")
            conn.execute("DELETE FROM settings WHERE key='practice_skill_reviews_rebuilt'")
            self.db.comprehension._observe(conn, row, word["lookup_id"], False, "target", "to_reference")
            self.db.comprehension._replay(conn, row["id"])
        self.assertTrue(any(w["card_json"] for w in self.db.reviews.candidates("to_reference")))
        self.db.initialize()
        self.assertTrue(all(w["card_json"] is None for w in self.db.reviews.candidates("to_reference")))
        self.assertEqual(self.db.comprehension.get(row["id"])["outcome"], "wrong")

    def test_open_partial_credit_and_queue_failure_do_not_invent_zeroes(self):
        """Persist before correction and compute content points locally; e.g. a pending answer has no accuracy score."""

        row = self._open(self._start(), kind='open')
        self.db.comprehension.submit(row['id'], 'De gemeente wil minder verkeer.', 2000)
        pending = comprehension_stats.snapshot(self.db, 'read')
        self.assertIsNone(pending['score'])
        self.assertEqual(pending['pending'], 1)
        self.assertEqual(practice_score.daily(self.db), [])
        queue = correction_queue.Queue(self.db, 'comprehension')
        owner = f'{os.getpid()}:{psutil.Process().create_time()}:fixture'
        self.assertEqual(queue.claim(owner)['id'], row['id'])
        queue.done(row['id'], owner, error='network')
        self.assertIsNone(queue.claim(owner))
        queue.retry(row['id'])
        self.assertEqual(queue.claim(owner)['id'], row['id'])
        graded = self.engine.check(row['id'], lambda _: None)
        queue.done(row['id'], owner)
        # A numeric ID alone previously left the reviewer guessing which word to score.
        targets = self.db.comprehension.passage(row['passage_id'])['content']['targets']
        expected = [t for t in targets if t['word_id'] in row['content']['word_ids']]
        self.assertTrue(expected)
        self.assertEqual(self.provider.graded[-1]['targets'], expected)
        self.assertEqual(graded['score'], .5)
        daily, = practice_score.daily(self.db)
        self.assertEqual((daily.score, daily.answers, daily.modes[0].track),
                         (.5, 1, practice_tracks.Track.READ_COMPREHENSION))
        self.assertTrue(graded['language_correct'])
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.assertEqual(practice_activity.read(self.db).week[-1].comprehension_read, 1)

    def test_factual_replacement_is_not_a_word_order_failure(self):
        """A false provider label must not lower writing accuracy, e.g. Koffer instead of Buch."""
        row = self._open(self._start(), kind='open')
        answer = 'Er ließ einen Koffer zurück.'
        self.db.comprehension.submit(row['id'], answer, 2300)
        grade = self.provider.grade(dict(question=row['content'], learner_answer=answer))
        grade.language_correct = False
        error = comp.Error(kind='word_order', evidence=answer, correction='Er hinterließ ein altes Buch.',
                           explanation='Grammatikalisch korrekt, aber inhaltlich falsch.')
        grade.errors = [error]
        self.provider.grade_result = grade
        result = self.engine.check(row['id'], lambda _: None)
        self.assertEqual(result['score'], .5)
        self.assertIsNone(result['language_correct'])
        self.assertIsNone(result['grade']['language_correct'])
        error.evidence = 'Er einen Koffer ließ zurück.'
        error.correction = answer
        self.assertTrue(error.shows_language_error())
        error.kind = 'spelling'
        error.evidence, error.correction = 'Kofer', 'Koffer'
        self.assertTrue(error.shows_language_error())

    def test_typed_real_word_confusion_adds_both_lemmas_and_shared_failures(self):
        """Connect open comprehension to ordinary word practice; e.g. zekerder for veiliger teaches both safely sourced dictionary identities."""

        row = self._open(self._start(), kind='open')
        answer = 'De straten worden zekerder.'
        self.db.comprehension.submit(row['id'], answer, 2300)
        grade = self.provider.grade(dict(question=row['content'], learner_answer=answer))
        fix = learning.Correction(typed='zekerder', learning_text=['veiliger'], reference_text=['safer'],
                                 intended=learning.Lexeme(lemma='veilig', meaning='safe', part_of_speech='adjective'),
                                 confused=learning.Lexeme(lemma='zeker', meaning='certain', part_of_speech='adjective'),
                                 note='Veilig gaat over veiligheid; zeker gaat over zekerheid.')
        self.provider.grade_result = grade.model_copy(update=dict(corrected='De straten worden veiliger.', reference_translation='The streets become safer.',
                                                                  language_correct=False, vocabulary=[fix]))
        self.provider.verify_available = False
        with self.assertRaises(OSError):
            self.engine.check(row['id'], lambda _: None)
        calls = len(self.provider.graded)
        self.assertIsNotNone(self.db.comprehension.proposal(row['id']))
        self.assertIsNone(self.db.comprehension.get(row['id'])['score'])
        original_model = self.provider.model
        self.provider.model = 'changed-after-proposal'
        self.provider.available, self.provider.verify_available = False, True
        self.engine.check(row['id'], lambda _: None)
        self.assertEqual(len(self.provider.graded), calls)
        self.assertEqual(self.db.comprehension.get(row['id'])['model'], original_model)
        words = {w['lemma']: w for w in self.db.reviews.candidates('to_learning')}
        self.assertEqual([words[w]['failures'] for w in ('veilig', 'zeker')], [1, 1])
        self.assertEqual([words[w]['clicks'] for w in ('veilig', 'zeker')], [0, 0])
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.db.comprehension.flag(row['passage_id'], 'Onduidelijke bron')
        self.assertFalse({'veilig', 'zeker'} & {w['lemma'] for w in self.db.reviews.candidates('to_learning')})
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.assertIsNone(comprehension_stats.snapshot(self.db, 'read')['score'])

    def test_only_one_spare_is_built_after_answering_and_hidden_until_consumed(self):
        """Bound paid stock without affecting current work; e.g. repeated scheduler ticks reuse the same unopened passage."""

        session = self._start()
        row = self._open(session)
        self.assertFalse(self.engine.needs(self.opts))
        self.db.comprehension.submit(row['id'], row['content']['correct_idx'], 1000)
        self.assertTrue(self.engine.needs(self.opts))
        spare = self.engine.start(self.opts, lambda _: None, background=True)
        self.assertEqual(self.db.comprehension.active('read'), session)
        self.assertFalse(self.engine.needs(self.opts))
        self.assertEqual(self.engine.start(self.opts, lambda _: None, background=True), spare)
        self.assertTrue(all(r['shown_at'] is None for r in self.db.comprehension.history(spare)))
        self.assertEqual(len(self.provider.generated), 2)
        self.assertEqual(self.engine.start(self.opts, lambda _: None, cached_first=False), spare)

    def test_changed_counts_prepare_stock_beside_an_untouched_active_round(self):
        """Changing counts should warm a matching round while the previous exercise stays resumable."""

        active = self._start()
        opts = self.opts.model_copy(update={'mc': 1})
        self.assertTrue(self.engine.needs(opts))
        ready = self.engine.start(opts, lambda _: None, background=True)
        self.assertNotEqual(ready, active)
        self.assertEqual(self.db.comprehension.active('read'), active)
        self.assertFalse(self.engine.needs(opts))
        self.assertEqual(len(self.db.comprehension.history(ready)), opts.count)

    def test_reporting_while_a_grade_is_pending_cannot_publish_late_feedback(self):
        """Make reporting win over late results; e.g. a bad passage adds activity but no review successes or failures."""

        row = self._open(self._start(), kind='open')
        self.db.comprehension.submit(row['id'], 'De gemeente wil minder verkeer.', 2000)
        self.db.comprehension.flag(row['passage_id'], 'Verkeerde bron')
        graded = self.engine.check(row['id'], lambda _: None)
        self.assertEqual(graded['outcome'], 'invalid')
        self.assertIsNone(graded['score'])
        self.assertFalse(self.provider.graded)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_corrupt_source_evidence_never_passes_local_approval(self):
        """Require evidence to exist in the cited paragraph; e.g. plausible invented quotes cannot justify a nuanced answer."""

        session = self._start()
        source = self.db.comprehension.passage(self.db.comprehension.session(session)['passage_id'])
        passage = comp.Passage.model_validate(source['content'])
        passage.questions[0].evidence[0].quote = 'Deze zin staat nergens in de tekst.'
        with self.assertRaisesRegex(ValueError, 'evidence quote'):
            passage.check(self.opts, {t.word_id for t in passage.targets})

    def test_concurrent_modalities_reserve_different_passages_from_shared_drafts(self):
        """Serialize only text reservation, not local narration; e.g. both startup workers cannot consume the same interrupted audit."""

        self.provider.audit_available = False
        with self.assertRaises(OSError):
            self._start()
        self.provider.audit_available = True
        audit = self.provider.audit

        def delayed(passage, level):
            """Leave an observable race window at the independent audit; e.g. another modality may inspect the shared pool concurrently."""

            time.sleep(.03)
            return audit(passage, level)

        self.provider.audit = delayed
        opts = [self.opts, self.opts.model_copy(update=dict(direction=comp.Direction.LISTEN))]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(self.engine.start, opt, lambda _: None, background=True) for opt in opts]
            sessions = [job.result(timeout=10) for job in jobs]
        passages = {self.db.comprehension.session(session)['passage_id'] for session in sessions}
        self.assertEqual(len(passages), 2)
        self.assertEqual(len(self.provider.generated), 2)

    def test_segmenting_preserves_every_word_and_bounds_native_generation(self):
        """Avoid lost article content and oversized Zonos jobs; e.g. a long sentence is split only at whitespace."""

        paragraphs = [' '.join(['langwoord'] * 100), 'Dit is een korte zin. En hier staat nog een zin!']
        chunks = comprehension_audio.segments(paragraphs)
        self.assertEqual(' '.join(c['text'] for c in chunks), ' '.join(paragraphs))
        self.assertTrue(all(len(c['text']) <= 150 for c in chunks))


if __name__ == '__main__':
    unittest.main()
