"""Prepare adaptive, cached practice rounds without coupling network work to Qt.

Example: `PracticeService(db).start(opts, report)` returns a durable resumable round ID.
"""

from __future__ import annotations

import json
import operator
import random
import time
from collections.abc import Callable
from collections.abc import Sequence

from lexifluent import ai_performance
from lexifluent import i18n
from lexifluent import openai_client
from lexifluent import practice_round
from lexifluent import practice
from lexifluent import practice_generate
from lexifluent import practice_ready
from lexifluent import practice_tracks
from lexifluent import word_select
from lexifluent import pronunciation
from lexifluent import sound_pairs
from lexifluent import word_dictation


class PracticeService:
    """Select due vocabulary and assemble checked questions, with three choices or with a word to type."""

    def __init__(self, db, generator: practice_generate.Generator | None = None, *, audio=None) -> None:
        """Allow a deterministic provider in tests; e.g. exercise the entire round without network."""

        self._db = db
        self._provider = generator or practice_generate.QuestionGenerator(pair=db.pair)
        self._dictation = word_dictation.Writer(db.pair)
        self.audio = audio or pronunciation.Audio(db)

    @practice_ready.serialized("practice", practice_generate.PROMPT_VERSION, materialize="prepare_media")
    def start(self, opts: practice.RoundOptions, report: Callable[[str], None], *,
              cached_first: bool = False, background: bool = False, fresh: bool = False) -> str:
        """Generate bounded batches before committing a round; e.g. cancel safely while preparing choices."""

        build = practice_round.Build(opts=opts, report=report, cached_first=cached_first, background=background)
        return self._build(build, spare=background and not fresh)

    def refill(self, opts: practice.RoundOptions, report: Callable[[str], None], *, background: bool = False,
               cached_only: bool = False) -> str:
        """Reuse unanswered prompts first, e.g. carry ten forward and fill five slots with other words."""

        track = practice_tracks.Track.for_options("practice", opts)
        with practice_ready.preparing(self._db, track.value, report) as notify:
            progress = practice_round.Progress(notify, opts.count)
            previous = self._db.practice.refill_rows(opts.direction.value)
            if previous:
                stock = self._refill_stock(track, opts, previous)
                if stock:
                    progress.checked(len(stock))
                    self.prepare_media(opts, stock, progress)
                    if background:
                        return track.value
                    progress(i18n.tr('Ready · {len} distinct terms', len=len(stock)))
                    return self._db.practice.create(opts.model_dump(mode="json"), stock, practice.ReviewPolicy().document())
                if cached_only:
                    raise practice_ready.RoundNotReady()
                build = practice_round.Build(opts=opts, report=progress, cached_first=True, background=background)
                return self._build(build, previous)
        return self.start(opts, report, cached_first=True, background=background, fresh=True, cached_only=cached_only)

    def refill_needed(self, track: practice_tracks.Track, opts: practice.RoundOptions) -> bool | None:
        """Check the exact replacement; None means the regular standby can serve this round."""

        previous = self._db.practice.refill_rows(opts.direction.value)
        if not previous:
            return None
        stock = self._refill_stock(track, opts, previous)
        return not stock or (opts.direction.heard and not self.sound_ready(stock))

    def sound_ready(self, questions: list[dict]) -> bool:
        """Verify the selected voice before entry, e.g. after changing presets."""
        texts = self._sound_texts(questions)
        return bool(self.audio.cached(texts) and self.audio.cached(texts, slow=True))

    def _refill_stock(self, track: practice_tracks.Track, opts: practice.RoundOptions, previous: Sequence[dict]) -> list[dict]:
        """Read a replacement only while its source round and answers still match."""

        policy = practice_ready.question_policy(self, opts.direction)
        return self._db.stock.questions(track, opts, policy, refill_key=self._refill_key(previous))

    @staticmethod
    def _refill_key(previous: Sequence[dict]) -> str:
        """Identify the source round and its progress, e.g. answering another prompt invalidates its old plan."""

        outcomes = [(row["id"], row["outcome"]) for row in previous]
        return json.dumps([previous[0]["round_id"], outcomes], separators=(",", ":"))

    def _build(self, build: practice_round.Build, previous: Sequence[dict] = (), *, spare: bool = False) -> str:
        """Fill a round with checked choices, e.g. a replacement keeps approved unanswered prompts."""

        opts = build.opts
        policy = practice.ReviewPolicy()
        candidates = self._db.reviews.candidates(opts.direction.value)
        if opts.direction.heard:
            candidates = [row for row in candidates if sound_pairs.single_word(practice.lexeme(row)["lemma"])]
        if spare:
            candidates = self._db.stock.spare_candidates("practice", opts, candidates)
        if not candidates:
            raise practice_round.NothingToPractice("no_words", i18n.tr('Capture words from the subtitles in mpv and let their translations finish first.'))
        generation = {**practice_ready.question_policy(self, opts.direction), "direction": opts.direction.value}
        answered = {row["word_id"] for row in previous if row["submitted"]}
        candidates = [row for row in candidates if row["word_id"] not in answered]
        seed = self._carryover(previous, candidates, opts, generation) if previous else {}
        candidates = [row for row in candidates if row["lookup_id"] not in seed]
        reserved = self._db.stock.reserved("practice", opts) if spare else set()
        unused = self._db.prep.unused("practice", generation, reserved=reserved)
        local = sound_pairs.available(self._db.pair) if opts.direction == practice.Direction.SOUND else {}
        for row in candidates:
            first_local = not row["attempts"] and practice.lexeme(row)["lemma"].strip().lower() in local
            row["unused"] = row["lookup_id"] in unused or first_local
        selector = word_select.Selector(policy)

        def select(rows, count):
            """Reapply eligibility and the cache preference when filling a shortfall."""

            resized = opts.model_copy(update={"count": count})
            return selector.select(rows, resized, time.time(), cached_first=True)

        selected = select(candidates, opts.count - len(seed))
        if not (seed or selected):
            raise practice_round.NothingToPractice("not_due", i18n.tr('No terms are due yet. Try the other direction, capture more words, or enable early review.'))

        def load(rows, job):
            """Use unseen checked variants for top-ups, e.g. generate a new prompt when the cached one was already played."""

            return self._ensure_content(rows, job, reserved, unseen=bool(previous))

        plan = practice_round.Plan(candidates=candidates, initial=selected, key=operator.itemgetter("lookup_id"),
                                   select=select, load=load, seed=seed)
        refill_key = self._refill_key(previous) if build.background and previous else None
        return self._publish(build.fill(plan), build, policy, refill_key=refill_key)

    def _publish(self, checked: list[dict], build: practice_round.Build, policy: practice.ReviewPolicy, *, refill_key: str | None) -> str:
        """Shuffle choices and prepare media before publishing a complete plan."""

        opts = build.opts
        questions = []
        for question in checked:
            choices = self._choices(question)
            random.shuffle(choices)
            correct_idx = next((idx for idx, choice in enumerate(choices) if choice["kind"] == "correct"), 0)
            questions.append({"id": question["id"], "choices": choices, "correct_idx": correct_idx})
        self.prepare_media(opts, checked, build.report)
        build.report(i18n.tr('Ready · {len} distinct terms', len=len(questions)))
        if build.background:
            return self._db.stock.stage("practice", opts, questions, refill_key=refill_key)
        return self._db.practice.create(opts.model_dump(mode="json"), questions, policy.document())

    def _carryover(self, previous, candidates, opts: practice.RoundOptions, generation: dict) -> dict:
        """Keep unanswered questions that still qualify under today's vocabulary, settings and checking policy."""

        now = time.time()
        eligible = {row["lookup_id"] for row in candidates if word_select.eligible(row, now, opts.include_early)}
        seed = {}
        for row in previous:
            lookup_id = row["lookup_id"]
            if (lookup_id not in eligible or row["outcome"] is not None or row["flagged_at"] is not None
                    or not practice_ready.approved(row, generation)):
                continue
            try:
                self._choices(row)
            except ValueError:
                continue
            seed[lookup_id] = row
            if len(seed) == opts.count:
                break
        return seed

    def prepare_media(self, opts, questions: list[dict], report) -> None:
        """Publish listening rounds only after the selected voice has recorded each target."""

        if opts.direction.heard:
            self.audio.prepare(self._sound_texts(questions), report)

    @staticmethod
    def _sound_texts(questions: list[dict]) -> list[str]:
        """Use the same spoken targets for a cache check and an audio render."""

        return [json.loads(row["body_json"])["surface"] for row in questions]

    def _choices(self, question: dict) -> list[dict]:
        """Build equally formatted buttons from checked content, e.g. retain full glosses only for feedback."""

        return practice.card_choices(json.loads(question["body_json"]), self._db.pair, practice.Direction(question["direction"]))

    def _ensure_content(self, selected: list[dict], build: practice_round.Build, reserved: set[int], *, unseen: bool = False) -> dict:
        """Maintain a small approved variant pool; e.g. cached questions remain available during API outages."""

        cached, pending = {}, []
        direction = build.opts.direction
        policy = practice_ready.question_policy(self, direction)
        pools = self._db.practice.cached([row["lookup_id"] for row in selected], direction.value, policy)
        for row in selected:
            variants = []
            pool = pools[row["lookup_id"]]
            for item in pool:
                if item["id"] in reserved or (unseen and item["uses"]):
                    continue
                try:
                    self._choices(item)
                except ValueError:
                    continue
                variants.append(item)
            if variants:
                cached[row["lookup_id"]] = variants[0]
            if not variants and direction == practice.Direction.SOUND and not pool:
                if reviewed := sound_pairs.reviewed(row["lookup_id"], practice.lexeme(row)["lemma"], self._db.pair):
                    cached.update(self._cache([row], [reviewed], direction, policy))
                    continue
            # Automatic rounds otherwise keep reusing the headword forever. Give a due review
            # one chance to introduce a form while keeping the original available offline.
            due_form = (build.background and not direction.heard and len(pool) == 1
                        and row["due_at"] is not None and row["due_at"] <= time.time())
            replenish = due_form or (not build.cached_first and len(variants) < 3 and not direction.heard)
            if not variants or (replenish and variants[0]["uses"] > 0):
                row["prior_forms"] = [json.loads(item["body_json"])["surface"] for item in pool]
                pending.append(row)
        writer = self._dictation if direction == practice.Direction.WORD_DICTATION else self._provider
        for offset in range(0, len(pending), 6):
            batch = build.take(pending[offset:offset + 6])
            if not batch:
                break
            if direction.heard:
                build.sound_batch(cached, len(batch))
            else:
                build.batch(cached, i18n.tr('Preparing and checking {len} choices…', len=len(batch)))
            try:
                track = practice_tracks.Track.for_options("practice", build.opts)
                with ai_performance.exercise(track.value, self._db.pair) as job:
                    results = writer.generate(batch, direction)
                    approved = self._cache(batch, results, direction, policy)
                    job.checked(len(approved), len(batch))
                cached.update(approved)
            except (ValueError, openai_client.StructuredOutputError) as exc:
                for row in batch:
                    row["previous_rejection"] = str(exc)
            except Exception:
                if not all(row["lookup_id"] in cached for row in batch):
                    raise
                build.report(i18n.tr('Using previously checked choices while generation is unavailable.'))
                continue
        return cached

    def _cache(self, rows: list[dict], results: list[dict], direction, policy: dict) -> dict:
        """Validate batch identity before keeping approvals; e.g. missing or substituted results become bounded replacement work."""

        expected = {row["lookup_id"]: row for row in rows}
        checked, approved = {}, []
        model = practice.Draft.for_direction(direction)
        for result in results:
            draft = model.model_validate(result["draft"])
            verdict = practice.Verdict.model_validate(result["verdict"])
            if draft.lookup_id not in expected or draft.lookup_id in checked or verdict.lookup_id != draft.lookup_id:
                raise ValueError("Invalid word-quiz generation identities")
            checked[draft.lookup_id] = draft, verdict
        if checked.keys() != expected.keys():
            raise ValueError("The provider omitted word-quiz questions")
        for key, (draft, verdict) in checked.items():
            row = expected[key]
            if not verdict.valid:
                row["previous_rejection"] = verdict.reason
                continue
            try:
                body = draft.card(practice_generate.term(row, direction), direction)
                practice.card_choices(body, self._db.pair, direction)
            except ValueError as exc:
                row["previous_rejection"] = str(exc)
                continue
            item = {"lookup_id": key, "direction": direction.value, "body_json": json.dumps(body, ensure_ascii=False),
                    "validation_json": verdict.model_dump_json(), **policy}
            approved.append(item)
        return self._db.practice.cache(approved)
