"""Coordinate audited passage stock, adaptive words and durable corrections.

Example: changing a narrator reuses the same approved article while an unfinished audit survives restart.
"""

import json
import time

import pydantic as pd

from lexifluent import ai_performance
from lexifluent import i18n
from lexifluent import comprehension as comp
from lexifluent import comprehension_audio
from lexifluent import comprehension_generate
from lexifluent import openai_client
from lexifluent import practice
from lexifluent import practice_ready
from lexifluent import practice_round, practice_tracks
from lexifluent import word_select
from lexifluent import verb_practice


MAX_DRAFTS = 3
MAX_REPAIRS = 3  # Per draft, for the local checks and again for the reviewer, who often flag different questions in turn.
MAX_WORD_CANDIDATES = 50


class ComprehensionService:
    """Share one linguistic strategy across reading and listening; e.g. only the presentation modality changes."""

    def __init__(self, db, provider=None, *, speech=None) -> None:
        """Inject deterministic linguistic/audio providers in tests; e.g. native integration runs offline."""

        self._db = db
        self._provider = provider or comprehension_generate.Generator(pair=db.pair)
        self.audio = comprehension_audio.Audio(db, speech)

    @property
    def policy(self) -> dict:
        """Identify reusable generation independently from UI state; e.g. an upgraded prompt cannot silently reuse an older audit."""

        return dict(model=self._provider.model, reasoning=self._provider.reasoning, version=comprehension_generate.VERSION)

    def needs(self, opts: comp.Options, *, fresh: bool = False) -> bool:
        """Maintain one unopened spare after practice begins; e.g. unused paid passages are consumed before new ones are generated."""

        if not fresh and self._missing_resume_audio(opts):
            return True
        if ready := self._db.comprehension.ready(opts, self.policy):
            return opts.direction == comp.Direction.LISTEN and not self.audio.ready(ready['passage_id'])
        active = self._db.comprehension.active(opts.direction.value)
        if not fresh:
            return not self._untouched_match(active, opts)
        if active:
            session = self._db.comprehension.session(active)
            if self._unopened_match(session, opts):
                return opts.direction == comp.Direction.LISTEN and not self.audio.ready(session['passage_id'])
        return True

    def _untouched_match(self, session_id: str | None, opts: comp.Options) -> bool:
        """A fresh round covers matching settings only, e.g. eight old questions cannot fill a new four-question request."""

        if not session_id:
            return False
        saved = comp.Options.model_validate_json(self._db.comprehension.session(session_id)['options_json'])
        return saved.content_key() == opts.content_key() and not self._db.comprehension.summary(session_id)['submitted']

    def _missing_resume_audio(self, opts: comp.Options) -> dict | None:
        """Check the shared voice on resumed work, e.g. a warm spare cannot hide a missing active recording."""

        if opts.direction != comp.Direction.LISTEN:
            return None
        if session_id := self._db.comprehension.resume(opts.direction.value):
            session = self._db.comprehension.session(session_id)
            if not self.audio.ready(session['passage_id']):
                return session
        return None

    def start(self, opts: comp.Options, report, *, cached_first=True, background=False, fresh=False, cached_only=False) -> str:
        """Prepare exactly the requested two question counts under shared ownership; e.g. a failed narrator never purchases a replacement passage."""

        track = 'comprehension:' + opts.direction.value
        with practice_ready.preparing(self._db, track, report) as progress:
            if background and not fresh and (session := self._missing_resume_audio(opts)):
                self.prepare_media(session['passage_id'], comp.Options.model_validate_json(session['options_json']), progress)
                return session['id']
            active = self._db.comprehension.active(opts.direction.value)
            if active and (fresh or (cached_first and not background)):
                session = self._db.comprehension.session(active)
                if not fresh or self._unopened_match(session, opts):
                    saved = comp.Options.model_validate_json(session['options_json'])
                    self.prepare_media(session['passage_id'], saved, progress)
                    return active
            if ready := self._db.comprehension.ready(opts, self.policy):
                self.prepare_media(ready['passage_id'], opts, progress)
                return ready['id'] if background else self._db.comprehension.use_ready(ready['id'], opts)
            if background and not fresh and self._untouched_match(active, opts):
                return active
            if cached_only:
                raise practice_ready.RoundNotReady()
            session = self._reserve(opts, practice_round.Progress(progress, opts.count))
            passage_id = self._db.comprehension.session(session)['passage_id']
            self.prepare_media(passage_id, opts, progress)
            return session if background else self._db.comprehension.use_ready(session, opts)

    def _unopened_match(self, session: dict, opts: comp.Options) -> bool:
        """Reuse matching untouched stock on guided entry, e.g. after pausing during preparation."""

        if session['shown_at'] is not None or not self._untouched_match(session['id'], opts):
            return False
        passage = self._db.comprehension.passage(session['passage_id'])
        return passage['flagged_at'] is None and practice_ready.approved(passage, self.policy)

    def _reserve(self, opts, report) -> str:
        """Reserve audited text before releasing shared pool ownership; e.g. concurrent reading/listening fills cannot claim the same unfinished draft."""

        # Audio runs after this shared text lease so slow speech does not block reading.
        with practice_ready.preparing(self._db, 'comprehension:content', report) as progress:
            row = self._db.comprehension.pool(opts, self.policy)
            if row is None or row['validation_json'] is None:
                row = self._prepare_text(opts, row, progress)
            return self._db.comprehension.create(row['id'], opts, practice.ReviewPolicy().document(), background=True)

    def _prepare_text(self, opts: comp.Options, row: dict | None, report) -> dict:
        """Try a bounded number of fresh drafts; e.g. an unsuitable A1 draft is retried without vocabulary pressure."""

        words = self._word_candidates(opts) if row is None else json.loads(row['targets_json'])
        reason = ''
        for attempt in range(1, MAX_DRAFTS + 1):
            try:
                track = practice_tracks.Track.for_options("comprehension", opts)
                stage = "review" if row and not row["writing"] else "generate"
                with ai_performance.exercise(track.value, self._db.pair, stage) as job:
                    if stage == "generate":
                        with job.writing():
                            row = self._generate(opts, words, report, reason=reason, pending=row)
                    result = self._review_draft(row, opts, report)
                    job.checked(int(result["id"] == row["id"]), 1)
                    return result
            except comp.DraftRejected as exc:
                job.checked(0, 1)
                reason = str(exc)
                if attempt == MAX_DRAFTS:
                    raise
                if opts.level.beginner or attempt == MAX_DRAFTS - 1:
                    words = []
                row = None

    def _review_draft(self, row: dict, opts: comp.Options, report) -> dict:
        """Repair just what was flagged and recheck the full set, e.g. an odd-length choice, then a typo in the text."""

        words = json.loads(row['targets_json'])
        track = practice_tracks.Track.for_options("comprehension", opts)
        repair = None  # Scored by the review that follows it.
        left = dict(check=MAX_REPAIRS, review=MAX_REPAIRS)
        while True:
            passage = comp.Passage.model_validate_json(row['body_json'])
            step = 'check'
            try:
                passage.check(opts, {target['word_id'] for target in words})
                step = 'review'
                self._audit_draft(row['id'], passage, opts, report)
            except comp.DraftRejected as exc:
                if repair:
                    repair.checked(0, 1)
                if not left[step] or not (exc.questions or exc.passage_issue):
                    self._db.comprehension.reject(row['id'], str(exc))
                    raise
                left[step] -= 1
                if exc.questions:
                    report(i18n.tr('Revising questions flagged by the independent review…'))
                try:
                    with ai_performance.exercise(track.value, self._db.pair, "repair") as repair, repair.writing():
                        fixed = self._repair(passage, exc, opts.level)
                except comp.DraftRejected as err:
                    reason = f'{exc}\n{err}'
                    self._db.comprehension.reject(row['id'], reason)
                    raise comp.DraftRejected(reason) from err
                pid = self._db.comprehension.cache(fixed, opts, words, self.policy, replaces=(row['id'], str(exc)))
                row = self._db.comprehension.passage(pid)
            else:
                if repair:
                    repair.checked(1, 1)
                return row

    def _repair(self, passage: comp.Passage, rejected: comp.DraftRejected, level: comp.Level) -> comp.Passage:
        """Fix the text before its questions in one round, e.g. a typo in paragraph three and an unclear question four."""

        flagged = {item.key: item for item in rejected.questions}
        if rejected.passage_issue:
            passage, misfiled = self._provider.repair_text(passage, rejected.passage_issue, level)
            flagged = {item.key: item for item in misfiled} | flagged
        return self._provider.repair_questions(passage, tuple(flagged.values()), level) if flagged else passage

    def _audit_draft(self, passage_id: int, passage: comp.Passage, opts, report) -> None:
        """Distinguish content defects from reviewer failures so a broken audit leaves its draft reusable."""

        report(i18n.tr('The text and all questions are independently checked.'))
        for attempt in range(2):
            try:
                verdict = self._provider.audit(passage, opts.level)
                self._db.comprehension.approve(passage_id, verdict, version=comprehension_generate.VERSION)
            except (comp.AuditIncomplete, pd.ValidationError, openai_client.StructuredOutputError) as exc:
                if attempt:
                    raise comp.AuditIncomplete('The independent passage review was incomplete.') from exc
            else:
                return

    def _word_candidates(self, opts: comp.Options) -> list[dict]:
        """Offer alternatives beyond the inclusion limit, e.g. five targets get up to 25 candidates."""

        if not opts.words:
            return []
        rows = self._db.reviews.candidates(practice.Direction.TO_REFERENCE.value)
        count = min(opts.words * word_select.CANDIDATES_PER_SLOT, MAX_WORD_CANDIDATES)
        selection = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=count, include_early=opts.include_early)
        chosen = word_select.Selector(practice.ReviewPolicy()).select(rows, selection, time.time())
        return [dict(practice.lexeme(row), word_id=row["word_id"], lookup_id=row["lookup_id"]) for row in chosen]

    def _generate(self, opts: comp.Options, words: list[dict], report, *, reason: str, pending: dict | None) -> dict:
        """Checkpoint a fresh exercise, e.g. review errors guide it without copying the rejected text."""

        skills = self._db.comprehension.skills(opts.direction.value)
        document = dict(options=json.loads(opts.content_key()), words=words, weak_skills=skills,
                        recent_titles=self._db.comprehension.recent(), previous_rejection=reason)
        message = i18n.tr('Preparing a passage with exactly the requested questions…')
        report(message)
        pid = pending['id'] if pending else None

        def save(draft):
            """Keep the original candidate snapshot and passage ID through interrupted writing."""
            nonlocal pid
            report(message)  # Renews the lease, because a request may wait minutes for a rate limit.
            if pid is None:
                pid = self._db.comprehension.cache(draft, opts, words, self.policy)
            else:
                self._db.comprehension.update_passage(pid, draft)

        try:
            resume = comp.Writing.model_validate_json(pending['body_json']) if pending else None
            passage = self._provider.generate(document, resume=resume, save=save)
        except comp.DraftRejected as exc:
            if pid:
                self._db.comprehension.reject(pid, str(exc))
            raise
        except openai_client.StructuredOutputError as exc:
            # A malformed question response says nothing about an already saved passage.
            if pid is not None:
                raise
            raise comp.DraftRejected('The generated passage has an invalid structure.') from exc
        except pd.ValidationError as exc:
            if pid is not None:
                self._db.comprehension.reject(pid, str(exc))
            raise comp.DraftRejected('The generated round has an invalid structure.') from exc
        save(passage)
        return self._db.comprehension.passage(pid)

    def prepare_media(self, passage_id: int, opts, report) -> None:
        """Materialize speech only for listening; e.g. reading stock never loads a voice or waits for audio."""

        checked = practice_round.Progress(report, opts.count)
        checked.checked(opts.count)
        if opts.direction == comp.Direction.LISTEN:
            checked(i18n.tr('Preparing and checking speech clips…'))
            self.audio.prepare(passage_id, checked)

    def check(self, presentation_id: int, report) -> dict:
        """Grade one immutable open answer and retain partial credit; e.g. an outage cannot turn a pending answer into a zero."""

        row = self._db.comprehension.get(presentation_id)
        if row['answer_text'] is None:
            raise ValueError('Submit your answer before checking it.')
        if row['outcome'] is not None:
            return row
        question = comp.Question.model_validate(row['content'])
        if question.kind != 'open':
            raise ValueError('Multiple-choice questions are graded when submitted.')
        report(i18n.tr('Checking your answer and the meanings of words used…'))
        exact = verb_practice.normalized(row['answer_text']) == verb_practice.normalized(question.answer)
        grade = self._db.comprehension.proposal(presentation_id)
        policy = {key: row[key] for key in ('model', 'reasoning', 'version')} if grade is not None else None
        if grade is not None:
            exact = False
        elif exact:
            grade = comp.Grade(confident=True, criteria=[comp.CriterionResult(key=c.key, met=True, explanation='') for c in question.rubric],
                               language_correct=True, corrected=row['answer_text'], reference_translation='', explanation='',
                               words=[comp.WordResult(word_id=wid, correct=True, explanation='') for wid in question.word_ids], errors=[], vocabulary=[])
        else:
            passage = self._db.comprehension.passage(row['passage_id'])['content']
            targets = [target for target in passage['targets'] if target['word_id'] in question.word_ids]
            document = dict(paragraphs=passage['paragraphs'], question=question.model_dump(),
                            targets=targets, learner_answer=row['answer_text'])
            with ai_performance.exercise("comprehension:" + row["direction"], self._db.pair, "grade"):
                grade = self._provider.grade(document)
        grade.check(row['answer_text'], question)
        policy = policy or dict(model=comp.EXACT_MATCH if exact else self._provider.model,
                                reasoning='none' if exact else self._provider.reasoning, version=comprehension_generate.GRADE_VERSION)
        self._db.comprehension.save_proposal(presentation_id, grade, policy)
        if grade.vocabulary:
            report(i18n.tr('Independently checking new word meanings…'))
            accepted = self._provider.verify(grade.learning_document(row['answer_text']), grade.vocabulary)
            grade = grade.model_copy(update={'vocabulary': [fix for idx, fix in enumerate(grade.vocabulary) if idx in accepted]})
        return self._db.comprehension.grade(presentation_id, grade, policy)
