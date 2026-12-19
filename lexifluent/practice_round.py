"""Build exact-sized approved rounds with bounded, incremental replacement work.

Example: a 35-question request starts with 35 targets, then prepares only missing replacements within 70 draft attempts.
"""

from __future__ import annotations

from collections import abc

import pydantic as pd

from lexifluent import ai_profiles, i18n, openai_client


class NothingToPractice(ValueError):
    """Represent recoverable preparation states; e.g. insufficient distinct due words need a smaller round or early review."""

    def __init__(self, reason: str, message: str) -> None:
        """Keep machine routing separate from learner text; e.g. budget exhaustion never displays internal limits."""

        super().__init__(message)
        self.reason = reason


class IncompleteRound(NothingToPractice):
    """Keep a quality shortfall recoverable, for example when only eight of ten questions pass review."""

    def __init__(self, ready: int, requested: int) -> None:
        """Report a shortfall after draft work and preserve the ordinary round error title."""

        message = f"Only {ready} of {requested} exercises passed review. Your progress and approved exercises are saved."
        super().__init__("no_questions", message)


class Plan(pd.BaseModel):
    """Inject domain selection and checked-content strategies; e.g. words, verb targets and sentence anchors retain their own identities."""

    model_config = pd.ConfigDict(arbitrary_types_allowed=True)
    candidates: pd.SkipValidation[list[dict]]
    initial: pd.SkipValidation[list[dict]]
    select: abc.Callable
    load: abc.Callable
    key: abc.Callable
    seed: dict = pd.Field(default_factory=dict)


class Build(pd.BaseModel):
    """Own quota, progress and preparation policy; e.g. all three modes share the same total attempt guard."""

    model_config = pd.ConfigDict(arbitrary_types_allowed=True)
    opts: pd.BaseModel
    report: abc.Callable
    cached_first: bool
    background: bool = False
    _spent: int = pd.PrivateAttr(default=0)
    _workers_ai: bool = pd.PrivateAttr(default_factory=ai_profiles.using_workers_ai)

    @property
    def remaining(self) -> int:
        """Count draft attempts rather than HTTP audit calls; e.g. cached questions spend no generation quota."""

        return 2 * self.opts.count - self._spent

    def take(self, rows: list[dict]) -> list[dict]:
        """Reserve only the next submitted work; e.g. one missing question never generates an extra full batch."""

        chosen = rows[:self.remaining]
        self._spent += len(chosen)
        return chosen

    def fill(self, plan: Plan) -> list[dict]:
        """Keep approved questions and top up only deficits; e.g. a failed distractor set is replaced without repeating successful work."""

        ready = dict(plan.seed)
        if len(ready) + len(plan.initial) < self.opts.count:
            available = len(ready) + len(plan.initial)
            message = i18n.tr("Only {ready} of {requested} targets are available. Choose a smaller round or enable early review.",
                              ready=available, requested=self.opts.count)
            raise NothingToPractice("not_enough", message)
        seen, repeated, batch = set(ready), set(), plan.initial
        while len(ready) < self.opts.count:
            if not batch:
                missing = 1 if self._workers_ai else self.opts.count - len(ready)
                fresh = [row for row in plan.candidates if plan.key(row) not in seen]
                batch = plan.select(fresh, missing)
                if not batch:
                    failed = [row for row in plan.candidates if plan.key(row) not in ready and plan.key(row) not in repeated]
                    batch = plan.select(failed, missing)
            if not batch:
                break
            keys = {plan.key(row) for row in batch}
            if len(keys) != len(batch) or keys & ready.keys():
                raise ValueError("A round selected duplicate target identities")
            if self._workers_ai:
                repeated.update(keys & seen)
            seen.update(keys)
            try:
                checked = plan.load(batch, self)
            except openai_client.StructuredOutputError:
                if not self._workers_ai:
                    raise
                checked = {}
            if not checked.keys() <= keys:
                raise ValueError("Prepared questions did not match their selected targets")
            ready.update(checked)
            if len(ready) == self.opts.count or not self.remaining:
                break
            self.report(i18n.tr("Preparing checked replacement questions…"))
            batch = []
        if len(ready) != self.opts.count:
            raise IncompleteRound(len(ready), self.opts.count)
        return list(ready.values())
