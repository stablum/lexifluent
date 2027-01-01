"""Follow the opening of the desktop app step by step, e.g. for its loading screen.

This loads before anything is on screen, so it imports only small modules.
Example: `startup.step(startup.Stage.VIDEOS)` does nothing once the app is open.
"""

from __future__ import annotations

import collections
import contextlib
import enum
import json
import sqlite3
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import lexifluent
from lexifluent import catalog
from lexifluent import i18n
from lexifluent import yield_files


class Stage(enum.Enum):
    """Name the parts of a launch in their fixed order, e.g. the modules come before the library."""

    MODULES = i18n.mark("Program modules")
    LIBRARY = i18n.mark("Library")
    WINDOW = i18n.mark("Main window")
    VIDEOS = i18n.mark("Videos and channels")
    TASKS = i18n.mark("Background tasks")


class Pace(NamedTuple):
    """Describe one stage of a launch, e.g. 690 steps in 2.1 seconds."""

    steps: int
    seconds: float


# Rough proportions for the very first launch. Afterwards each computer follows its own previous one.
_FIRST = {
    Stage.MODULES: Pace(700, 12),
    Stage.LIBRARY: Pace(2, 2),
    Stage.WINDOW: Pace(2, 3),
    Stage.VIDEOS: Pace(1, 2),
    Stage.TASKS: Pace(1, 1),
}

_listener: Callable[[Stage, str], None] | None = None


def listen(listener: Callable[[Stage, str], None] | None) -> None:
    """Choose who hears about each step, e.g. `listen(None)` once the main window is open."""

    global _listener
    _listener = listener


def step(stage: Stage, detail: str = "") -> None:
    """Announce what is opened next from wherever that happens, e.g. a catalog upgrade deep in the database code."""

    if _listener is not None:
        _listener(stage, detail)


class _ImportWatch:
    """See each module that starts to load, e.g. `numpy.linalg`, and leave finding it to Python."""

    def __init__(self, report: Callable[[str], None]) -> None:
        self._report = report

    def find_spec(self, name: str, _path=None, _target=None) -> None:
        """Answer "not here" like any finder without the module, so the next one on `sys.meta_path` is asked."""

        self._report(name)


@contextlib.contextmanager
def watch_imports(report: Callable[[str], None]):
    """Report module names while they load, e.g. `with watch_imports(print): import polars`."""

    watch = _ImportWatch(report)
    sys.meta_path.insert(0, watch)
    try:
        yield
    finally:
        sys.meta_path.remove(watch)


class Preferences(catalog.Repo):
    """Read app-wide preferences before the catalog exists or is upgraded, e.g. the theme of the loading screen."""

    def setting(self, key: str, default: str) -> str:
        """Fall back instead of creating a catalog, e.g. on the first launch."""

        if not self.path.is_file():
            return default
        try:
            return super().setting(key, default)
        except sqlite3.OperationalError:  # E.g. an interrupted first launch left a file without tables.
            return default


class Progress:
    """Measure a launch by its completed steps, weighed by the previous launch on the same computer.

    Example: with a slow disk the modules took most of the time, so they also fill most of the bar.
    """

    def __init__(self, record: Path) -> None:
        """Read what `save()` left in the record file, e.g. nothing on the first launch."""

        self._record = record
        self._start = time.monotonic()
        self._began: dict[Stage, float] = {}
        self._steps = collections.Counter()
        self.details: dict[Stage, str] = {}  # What each stage is opening, or has opened.
        self.same_version = False  # Python compiles all modules again after an update, which takes extra time.
        self.last_seconds: int | None = None
        self._expected = _FIRST
        try:
            saved = json.loads(record.read_text(encoding="utf-8"))
            self._expected = {stage: Pace(*map(float, saved["stages"][stage.name])) for stage in Stage}
            self.same_version = saved["version"] == lexifluent.__version__
            self.last_seconds = round(sum(pace.seconds for pace in self._expected.values()))
        except (OSError, ValueError, KeyError, TypeError):
            pass  # Nothing saved yet, or by a version with other stages.

    def step(self, stage: Stage, detail: str = "") -> None:
        """Begin the next step, e.g. one more module. It counts as completed when another one begins."""

        self._began.setdefault(stage, time.monotonic())
        self._steps[stage] += 1
        self.details[stage] = detail

    def module(self, name: str) -> None:
        """Count a module that starts to load, e.g. `312 / 690 · polars.dataframe`."""

        # Runs on the importing thread, so this only replaces values that the window reads.
        count = self._steps[Stage.MODULES]
        expected = max(count, int(self._expected[Stage.MODULES].steps))
        self.step(Stage.MODULES, f"{count} / {expected} · {name}")

    def paces(self) -> dict[Stage, Pace]:
        """Measure the stages begun so far; the last one is still running."""

        ends = [*self._began.values(), time.monotonic()][1:]
        return {stage: Pace(self._steps[stage], end - began)
                for (stage, began), end in zip(self._began.items(), ends, strict=True)}

    def seconds(self) -> int:
        """Count whole seconds since the loading screen was requested, e.g. 3."""

        return int(time.monotonic() - self._start)

    def fraction(self) -> float:
        """Return the completed share of the launch, e.g. 0.6 when most modules are loaded."""

        if not self._began:
            return 0
        *done, current = self._began
        pace = self._expected[current]
        part = min((self._steps[current] - 1) / max(pace.steps, 1), 1)
        ready = sum(self._expected[stage].seconds for stage in done) + part * pace.seconds
        return ready / sum(expected.seconds for expected in self._expected.values())

    def save(self) -> None:
        """Keep this launch for the next progress bar, e.g. after an update added modules.

        A file of its own never waits for the catalog, which background jobs are already writing to by now.
        """

        # A floor keeps the shares defined even if every stage was too quick for the clock.
        stages = {stage.name: [pace.steps, max(round(pace.seconds, 3), 0.001)] for stage, pace in self.paces().items()}
        with contextlib.suppress(OSError):  # Only the next progress bar depends on this.
            yield_files.atomic_write(self._record, json.dumps({"version": lexifluent.__version__, "stages": stages}))
