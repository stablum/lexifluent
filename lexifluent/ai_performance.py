"""Attribute model outcomes to the work actually done, e.g. writing or reviewing word tiles."""

import contextlib
import contextvars
from datetime import date

from lexifluent import ai_profiles
from lexifluent import resource_usage as usage


class Exercise:
    """Follow one batch across provider switches, e.g. Groq writes and Gemma reviews."""

    def __init__(self, track: str, pair, stage: str):
        """Use stable exercise and language identifiers, e.g. word_order/de-it."""
        self._key = f"{track}/{pair.key}"
        self._stage = stage
        self._author: usage.Result | None = None
        self._writing = False

    @contextlib.contextmanager
    def writing(self):
        """Keep all parts of one draft in generation, e.g. a passage and its question batches."""
        self._writing = True
        try:
            yield
        finally:
            self._writing = False
            self._stage = "review"

    @property
    def task(self) -> str:
        """Separate routing evidence for distinct operations, e.g. grading and generation."""
        return f"{self._key}/{self._stage}"

    def received(self, result: usage.Result) -> None:
        """After the initial draft, subsequent calls in this batch independently review it."""
        if self._stage in {"generate", "repair"}:
            self._author = self._author or result
            if not self._writing:
                self._stage = "review"

    def checked(self, approved: int, total: int) -> None:
        """Count only completed evaluations against the writer, e.g. omit interrupted audits."""
        if self._author:
            counts = usage.Performance(checked=total, approved=approved)
            usage.save(self._author._replace(stats=counts))


_current = contextvars.ContextVar[Exercise | None]("exercise", default=None)


@contextlib.contextmanager
def exercise(track: str, pair, stage: str = "generate"):
    """Isolate concurrent exercise batches, e.g. standby word and sentence jobs."""
    job = Exercise(track, pair, stage)
    with _current.set(job):
        yield job


def task(purpose: ai_profiles.Purpose | usage.Kind) -> str:
    """Retain the broad task outside exercise work, e.g. subtitle translation or transcription."""
    return job.task if (job := _current.get()) else purpose.value


def record(profile: ai_profiles.Profile, task: str, elapsed: float, status: int, *, invalid: bool) -> None:
    """Measure a provider turn including internal retries, e.g. a failed free route before fallback."""
    counts = usage.Performance(attempts=1, usable=int(status == 200), invalid=int(invalid),
                               limited=int(status in {402, 429}), elapsed_ms=round(elapsed * 1000))
    result = usage.Result(date.today(), task, profile.spec.label, profile.text_label, counts)
    usage.save(result)
    if status == 200 and (job := _current.get()):
        job.received(result)
