"""Separate fast durable capture from slower, restartable contextual translation.

Example: `VocabularyService(db).submit(selection, notify)` acknowledges the SQLite commit first.
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import uuid
from collections.abc import Callable
from typing import NamedTuple

import psutil

from lexifluent import library_db
from lexifluent import vocabulary as words
from lexifluent import ai_profiles
from lexifluent import vocabulary_translate
from lexifluent import vocabulary_accretion_worker


Notify = Callable[[dict], None]
_ACCRETION_RETRY_SECONDS = 30  # Long enough to avoid flooding the trace if a catalog error persists.
_REFRESH_PAUSE_SECONDS = 1800  # Older entries still work, so an outage must not cost a request each.


class Capture(NamedTuple):
    """Queue one intentional click and its player callback; e.g. replay-safe acknowledgement."""

    selection: words.Selection
    notify: Notify


class VocabularyService:
    """Own independent save and lookup lanes; e.g. an API outage never blocks clicks."""

    def __init__(self, db: library_db.LibraryDb, translator: vocabulary_translate.WordTranslator | None = None, *, auditor=None) -> None:
        """Bind durable queues without starting idle threads; e.g. a newly opened library."""

        self._db = db
        self._translator = translator or vocabulary_translate.WordTranslator()
        self._queue: queue.Queue[Capture | None] = queue.Queue()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._listeners: dict[int, list[Notify]] = {}
        self._threads: tuple[threading.Thread, ...] = ()
        self._refresh_at = 0.0
        self._owner = f"{os.getpid()}:{psutil.Process().create_time()}:{uuid.uuid4().hex}"
        self._auditor = vocabulary_accretion_worker.Worker(db, self._owner, auditor)

    def start(self) -> None:
        """Start lazily and recover pending lookups; e.g. opening Vocabulary after a restart."""

        with self._lock:
            if self._threads or self._stop.is_set():
                return
            self._threads = tuple(threading.Thread(target=fn, name=name, daemon=True)
                                  for fn, name in ((self._save_loop, "vocabulary-save"),
                                                   (self._lookup_loop, "vocabulary-lookup")))
            self._threads += (threading.Thread(target=self._accretion_loop, name="vocabulary-accretion", daemon=True),)
            for thread in self._threads:
                thread.start()

    def submit(self, selection: words.Selection, notify: Notify) -> None:
        """Enqueue an exact click without using the pipeline queue; e.g. while Whisper runs."""

        self.start()
        with self._lock:
            if self._stop.is_set():
                raise RuntimeError("vocabulary capture is closing")
            self._queue.put(Capture(selection, notify))

    def retry(self) -> int:
        """Wake failed translations after a user retry; e.g. repaired API credentials."""

        count = self._db.vocab.retry_lookups()
        count += self._db.vocab.retry_audits()
        self.start()
        self._wake.set()
        return count

    def marks(self, source_key: str) -> set[tuple[str, int, str, int]]:
        """Expose committed selections without exposing storage; e.g. reopen a video."""

        return self._db.vocab.marks(source_key)

    def close(self) -> None:
        """Drain accepted clicks without waiting for HTTP; e.g. quit a playing CLI."""

        with self._lock:
            if self._stop.is_set():
                return
            self._stop.set()
            self._queue.put(None)
            self._wake.set()
        if self._threads:
            self._threads[0].join()
            self._threads[1].join(timeout=0.1)
            self._threads[2].join(timeout=0.1)

    def _accretion_loop(self) -> None:
        """Batch independent lexical work without delaying clicks or local dictation; e.g. recover cached compounds on restart."""

        seeded = False
        while not self._stop.is_set():
            try:
                if not seeded:
                    self._db.vocab.seed_audits()
                    seeded = True
                with ai_profiles.snapshot():
                    pause = 0 if self._auditor.step() else 2
            except Exception as exc:
                # The worker records provider failures itself, so this is usually a busy catalog.
                print(f"Vocabulary enrichment: {exc}")
                pause = _ACCRETION_RETRY_SECONDS
            self._stop.wait(pause)

    @staticmethod
    def _notify(fn: Notify, result: dict) -> None:
        """Isolate closed-player callbacks from persistence; e.g. mpv exited during lookup."""

        try:
            fn(result)
        except (OSError, RuntimeError):
            pass

    def _save_loop(self) -> None:
        """Acknowledge only committed events; e.g. no green underline on a disk error."""

        while (capture := self._queue.get()) is not None:
            try:
                identity = self._translator.cache_identity(capture.selection.context)
                result = self._db.vocab.save(capture.selection, identity)
            except Exception as exc:
                self._notify(capture.notify, {"saved": False, "error": str(exc)})
                continue
            result["saved"] = True
            self._notify(capture.notify, result)
            if result["state"] != "ready":
                with self._lock:
                    self._listeners.setdefault(result["id"], []).append(capture.notify)
                self._wake.set()

    def _lookup_loop(self) -> None:
        """Lease durable work and deliver results; e.g. recover an interrupted request."""

        while not self._stop.is_set():
            try:
                row = self._db.vocab.claim_lookup(self._owner)
                if row:
                    with ai_profiles.snapshot():
                        self._resolve(row)
                self._publish_finished()
                busy = row is not None or self._refresh()
            except Exception as exc:
                print(f"Vocabulary background lookup: {exc}")
                busy = False
            if not busy:
                self._wake.wait(2)
                self._wake.clear()

    def _resolve(self, row: dict) -> None:
        """Persist success or a retryable failure; e.g. a missing API key preserves the event."""

        try:
            if row["prompt_version"] != vocabulary_translate.PROMPT_VERSION:
                raise RuntimeError("translation prompt changed; select this word again")
            # Pending jobs keep the originally requested model across restarts.
            translator = self._translator
            if row["model"] != translator.model or row["reasoning"] != translator.reasoning:
                translator = translator.with_policy(row["model"], row["reasoning"])
            result = translator.translate(json.loads(row["context_json"]))
        except Exception as exc:
            result = str(exc)[:2000]
        self._db.vocab.finish_lookup(row["id"], self._owner, result)

    def _refresh(self) -> bool:
        """Complete one older entry in idle time; e.g. a click on deden from last month finally teaches pijn doen."""

        if time.monotonic() < self._refresh_at:
            return False
        row = self._db.vocab.claim_outdated(self._owner, vocabulary_translate.PROMPT_VERSION)
        if row:
            document = json.loads(row["context_json"])
            try:
                with ai_profiles.snapshot():
                    identity = self._translator.cache_identity(document)
                    result = self._translator.translate(document)
                self._db.vocab.refresh_lookup(row["id"], self._owner, result, identity)
                return True
            except Exception as exc:
                print(f"Vocabulary refresh: {exc}")
                self._db.vocab.postpone_outdated(row["id"], self._owner)
        self._refresh_at = time.monotonic() + _REFRESH_PAUSE_SECONDS
        return False

    def _publish_finished(self) -> None:
        """Notify even when another process translated the word; e.g. simultaneous players."""

        with self._lock:
            ids = list(self._listeners)
        for lookup_id in ids:
            row = self._db.vocab.lookup(lookup_id)
            if row["state"] not in {"ready", "failed"}:
                continue
            with self._lock:
                listeners = self._listeners.pop(lookup_id, [])
            for notify in listeners:
                self._notify(notify, {**row, "saved": True})
