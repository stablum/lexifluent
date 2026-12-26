"""Prepare a full sentence builder round using the same vocabulary selector as Word quiz."""

from collections import Counter, defaultdict
from itertools import batched
import json
import operator
import random
import time

from lexifluent import ai_http, ai_performance
from lexifluent import ai_profiles, i18n
from lexifluent import openai_client
from lexifluent import practice
from lexifluent import practice_ready
from lexifluent import practice_round, practice_tracks
from lexifluent import task_cancel
from lexifluent import word_order
from lexifluent import word_order_generate
from lexifluent import word_select


_REVIEW_SECONDS = 45  # The learner waits for this answer, so an outage must not take minutes.


class Service:
    """Audit all proposed exercises before storing them, including those generated in the background."""

    def __init__(self, db, provider=None) -> None:
        """Accept a fixture provider so a full round can be tested without network calls."""

        self._db = db
        self._provider = provider or word_order_generate.Generator(pair=db.pair)

    @practice_ready.serialized("word_order", word_order_generate.VERSION)
    def start(self, opts: word_order.Options, report, *, cached_first=True, background=False, fresh=False) -> str:
        """Use checked stock first, then generate only the missing distinct exercises."""

        review = practice.ReviewPolicy()
        selector = word_select.Selector(review)
        rows = self._db.reviews.candidates(practice.Direction.TO_LEARNING.value)
        if not rows:
            raise practice_round.NothingToPractice("no_words", i18n.tr('Save some words with translations first.'))
        spare = background and not fresh
        if spare:
            rows = self._db.stock.spare_candidates("word_order", opts, rows)
        policy = practice_ready.question_policy(self)
        reserved = self._db.stock.reserved("word_order", opts) if spare else set()
        stock = defaultdict(list)
        for q in self._db.word_order.approved(opts, policy):
            if q["id"] not in reserved:
                stock[q["lookup_id"]].append(q)
        pending = self._db.word_order.pending(opts, policy)
        for row in rows:
            row["unused"] = any(not q["uses"] for q in stock.get(row["lookup_id"], []))
            item = pending.get(row["lookup_id"])
            if item and item.lexeme == practice.lexeme(row) and item.draft.word_id == row["word_id"]:
                row["pending"] = item

        def choose(pool, count):
            """Use eligible unseen builds first, keeping the shared vocabulary weights inside each pool."""

            now = time.time()
            warm, cold = [], []
            for row in pool:
                (warm if row["unused"] or "pending" in row else cold).append(row)
            chosen = selector.select(warm, opts.model_copy(update={"count": count}), now, cached_first=True)
            if missing := count - len(chosen):
                chosen.extend(selector.select(cold, opts.model_copy(update={"count": missing}), now))
            return chosen

        patterns = _Patterns(opts.variant, self._db.word_order.results(opts.variant), dutch=self._db.pair.learning == "nl")
        build = practice_round.Build(opts=opts, report=report, cached_first=cached_first, background=background)
        plan = practice_round.Plan(candidates=rows, initial=choose(rows, opts.count), select=choose,
                                   key=operator.itemgetter("word_id"),
                                   load=lambda selected, build: self._prepare(selected, build, stock, patterns, policy))
        questions = build.fill(plan)
        if background:
            return self._db.stock.stage("word_order", opts, questions)
        return self._db.word_order.create(opts, questions, review.document())

    @staticmethod
    def needs_review(row: dict, blocks: list[int]) -> bool:
        """Tell instant answers from new orders, e.g. a sentence with a distractor needs no request."""

        verdict = word_order.Verdict.model_validate_json(row["validation_json"])
        return verdict.leaves_open(word_order.Draft.model_validate_json(row["body_json"]), blocks)

    def check(self, row: dict, blocks: list[int], elapsed_ms: int) -> dict:
        """Ask about a new order before scoring it, e.g. preparation listed only one of two valid sentences."""

        draft = word_order.Draft.model_validate_json(row["body_json"])
        track = practice_tracks.Track.for_options("word_order", word_order.Options(variant=row["variant"]))
        try:
            with ai_performance.exercise(track.value, self._db.pair, "grade"), ai_http.budget(_REVIEW_SECONDS):
                valid = self._provider.judge(draft, blocks)
        except task_cancel.CancelledError:
            raise
        except Exception:
            valid = None  # Practice continues offline, using the prepared solutions.
        return self._db.word_order.answer(row["id"], blocks, elapsed_ms, valid=valid)

    def _prepare(self, rows, build, stock, patterns, policy) -> dict:
        """Keep checked variants on outage, and never pay to regenerate untouched stock."""

        ready, resumed, fresh = {}, [], []
        for row in rows:
            if variants := stock.get(row["lookup_id"]):
                ready[row["word_id"]] = variants[0]
                if variants[0]["uses"] == 0:
                    continue
            (resumed if "pending" in row else fresh).append(row)
        track = practice_tracks.Track.for_options("word_order", build.opts)
        size = 2 if ai_profiles.using_workers_ai() else 4

        def run(batch, stage):
            """Charge draft slots only for new writing, e.g. resuming a saved solution costs one review."""
            if stage != "review":
                batch = build.take(batch)
            if not batch:
                return
            message = (i18n.tr("Preparing checked replacement questions…") if stage == "repair"
                       else i18n.tr("Preparing sentence builds…"))
            build.batch(ready, message)
            try:
                with ai_performance.exercise(track.value, self._db.pair, stage) as job:
                    if stage != "review":
                        self._write(batch, build.opts, stock, patterns, policy)
                    approved = self._review(batch, build.opts, policy)
                    job.checked(len(approved), len(batch))
                ready.update(approved)
            except (ValueError, openai_client.StructuredOutputError) as exc:
                for row in batch:
                    row["quality_feedback"] = str(exc)
            except Exception:
                if any(row["word_id"] not in ready for row in batch):
                    raise

        # A large alignment response can time out repeatedly. Recover each bank independently.
        for stage, source, limit in (("review", resumed, 1), ("generate", fresh, size)):
            for batch in batched(source, limit):
                run(batch, stage)
                repairs = [row for row in batch if row.get("previous_draft") and row["word_id"] not in ready]
                if repairs:
                    run(repairs, "repair")
        return ready

    def _write(self, rows, opts, stock, patterns, policy) -> None:
        """Save locally sound banks before calling a solver, e.g. two drafts survive a quota outage."""
        targets = []
        for row in rows:
            data = dict(practice.lexeme(row), word_id=row["word_id"])
            if previous := row.pop("previous_draft", None):
                data["previous_draft"] = previous
                data["pattern"] = previous["pattern"]
            else:
                data["pattern"] = patterns.pick()
            data["recent_examples"] = [json.loads(q["body_json"])["reference_text"] for q in stock.get(row["lookup_id"], [])[:2]]
            data["quality_feedback"] = row.get("quality_feedback", "")
            targets.append(data)
        drafts = _by_word(self._provider.generate(targets, opts), targets)
        changes = {}
        for row, target in zip(rows, targets, strict=True):
            draft = drafts[row["word_id"]]
            try:
                draft.check(row["word_id"], opts, language=self._db.pair.learning)
                if draft.pattern != target["pattern"]:
                    raise ValueError("Keep the requested clause or verb-order pattern.")
            except ValueError as exc:
                row["quality_feedback"] = str(exc)
                if draft.pattern == target["pattern"] and "previous_draft" not in target:
                    row["previous_draft"] = draft.model_dump(exclude={"learning_text"})
                continue
            row["pending"] = changes[row["lookup_id"]] = word_order.Pending(lexeme=practice.lexeme(row), draft=draft)
        if changes:
            self._db.word_order.checkpoint(opts, policy, changes)

    def _review(self, rows, opts, policy) -> dict:
        """Advance each bank from blind reconstruction to confirmation, e.g. resume a saved solution directly."""
        ready = {}
        for blind in (True, False):
            batch = [r for r in rows if "pending" in r and (r["pending"].solution is None) == blind]
            if not batch:
                continue
            request = self._provider.solve if blind else self._provider.confirm
            items = [row["pending"] for row in batch]
            for attempt in range(2):
                try:
                    verdicts = _by_word(request(items, opts.variant), batch)
                    break
                except (ValueError, openai_client.StructuredOutputError) as exc:
                    if attempt:
                        raise RuntimeError(f"Incomplete sentence review: {exc}") from exc
            changes = {}
            for row in batch:
                item = row["pending"]
                verdict = verdicts[row["word_id"]]
                try:
                    if blind:
                        verdict.check_solution(item.draft)
                        item.solution = verdict
                        changes[row["lookup_id"]] = item
                    else:
                        approved = self._db.word_order.cache(item.draft, verdict, row, opts, policy)
                        ready[row["word_id"]] = approved
                        del row["pending"]
                except ValueError as exc:
                    changes[row["lookup_id"]] = None
                    del row["pending"]
                    row["quality_feedback"] = str(exc)
                    row["previous_draft"] = item.draft.model_dump(exclude={"learning_text"})
            if changes:
                self._db.word_order.checkpoint(opts, policy, changes)
        return ready


def _by_word(items: list, expected: list[dict]) -> dict:
    """Require a complete, unique batch response, e.g. one missing audit cannot become an approval."""

    by_id = {item.word_id: item for item in items}
    if by_id.keys() != {row["word_id"] for row in expected} or len(items) != len(by_id):
        raise ValueError("The sentence builder response did not cover every requested word once")
    return by_id


class _Patterns:
    """Favor troublesome Dutch structures while avoiding repetitive rounds."""

    def __init__(self, variant: word_order.Variant, history: list[dict], *, dutch: bool = True) -> None:
        """Use the shared smoothed error weighting for constructions, e.g. missed verb clusters recur."""

        attempts = Counter(row["pattern"] for row in history)
        failures = Counter(row["pattern"] for row in history if row["outcome"] == "wrong")
        self._labels = variant.patterns
        if not dutch and variant == word_order.Variant.WORDS:
            self._labels = ("subordinate", "relative")
        self._weights = word_select.error_weight([attempts[key] for key in self._labels], [failures[key] for key in self._labels])
        self._chosen = Counter()

    def pick(self) -> str:
        """Discount patterns already chosen for this round and leave room for new ones."""

        weights = [weight / (1 + self._chosen[key]) ** 2 for key, weight in zip(self._labels, self._weights, strict=True)]
        key = random.choices(self._labels, weights=weights, k=1)[0]
        self._chosen[key] += 1
        return key
