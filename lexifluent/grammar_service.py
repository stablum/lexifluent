"""Keep enough checked grammar gaps in stock for languages without a built-in set.

Example: after a German round, four new gaps are written so that the next round opens at once.
"""

from __future__ import annotations

from lexifluent import ai_performance
from lexifluent import ai_profiles
from lexifluent import grammar_generate
from lexifluent import grammar_practice as grammar
from lexifluent import i18n
from lexifluent import openai_client
from lexifluent import practice_ready
from lexifluent import practice_round
from lexifluent import practice_tracks


_TRACK = practice_tracks.Track.GRAMMAR.value
_CONTEXT = 24  # Earlier sentences shown to the writer, enough to avoid repeats at little cost.


class Service:
    """Write only what the catalog lacks, since gaps keep their own reviews and return when they are due."""

    def __init__(self, db, provider=None) -> None:
        """Accept a fixture provider, e.g. to fill a round without network calls."""

        self._db = db
        self._provider = provider or grammar_generate.Generator(pair=db.pair)

    @classmethod
    def for_db(cls, db) -> Service | None:
        """Leave languages with built-in gaps local, e.g. Dutch rounds never wait for a provider."""

        return None if db.pair.learning in grammar.BUILT_IN else cls(db)

    def needs(self, opts: grammar.Options) -> bool:
        """Tell whether a full round must wait for new gaps, e.g. only three of five are new or due."""

        return self._db.grammar.ready(opts) < opts.count

    def start(self, opts: grammar.Options, report, *, background: bool = False, cached_only: bool = False, **_policy) -> str:
        """Fill the stock and open a round from it. New and due gaps always go first, so cache policies add nothing."""

        with practice_ready.preparing(self._db, _TRACK, report) as notify:
            self._fill(opts, practice_round.Progress(notify, opts.count), cached_only=cached_only)
            return _TRACK if background else self._db.grammar.start(opts, require_full=True)

    def _fill(self, opts: grammar.Options, progress: practice_round.Progress, *, cached_only: bool) -> None:
        """Write small batches within a fixed budget. Approved gaps stay saved when a later batch fails."""

        size = 4 if ai_profiles.using_workers_ai() else 6
        ready, problems = self._db.grammar.ready(opts), []
        left = 2 * max(opts.count - ready, size)
        while ready < opts.count:
            if cached_only:
                raise practice_ready.RoundNotReady()
            if left <= 0:
                raise practice_round.IncompleteRound(ready, opts.count)
            batch = min(size, left)
            left -= batch
            progress.checked(ready, i18n.tr('Writing and checking grammar exercises…'))
            try:
                problems = self._write(opts, batch, problems)
            except (ValueError, openai_client.StructuredOutputError):
                if left <= 0:
                    raise
            ready = self._db.grammar.ready(opts)
        progress.checked(opts.count)

    def _write(self, opts: grammar.Options, count: int, problems: list[str]) -> list[str]:
        """Store one checked batch and return what was wrong with the rest, so the next batch avoids it."""

        material = self._db.grammar.material()
        pool = (opts.topic,) if opts.topic else grammar.topics(self._db.pair.learning)
        topics = grammar.spread(pool, count, made=material.made, missed=material.missed)
        context = {"recent_sentences": material.recent[:_CONTEXT], "previous_problems": problems,
                   "learner_mistakes": [item for item in material.corrections if item["topic"] in topics][:count]}
        with ai_performance.exercise(_TRACK, self._db.pair) as job:
            # Models comment on empty lists, e.g. with an invented correction.
            gaps, problems = self._provider.generate(topics, {key: items for key, items in context.items() if items})
            job.checked(len(gaps), count)
        self._db.grammar.add(gaps, model=self._provider.model, version=grammar_generate.VERSION)
        return problems
