"""Verify durable, bounded background stock and foreground generation coordination.

Example: ready questions survive app restarts and count only when actually shown or answered.
"""

import concurrent.futures
import functools
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtWidgets
from PySide6 import QtTest

from tests import listening_fixtures
from tests import practice_fixtures
from tests import sentence_fixtures
from tests import verb_fixtures
from lexifluent import library_workers
from lexifluent import exercise_options
from lexifluent import ai_http
from lexifluent import practice_round
from lexifluent import library_db
from lexifluent import library_listening
from lexifluent import library_practice
from lexifluent import library_practice_ready
from lexifluent import library_practice_sequence
from lexifluent import library_sentences
from lexifluent import listening_tts
from lexifluent import practice
from lexifluent import practice_ready
from lexifluent import practice_tracks
from lexifluent import practice_activity
from lexifluent import practice_service
from lexifluent import pronunciation
from lexifluent import pronunciation_stock
from lexifluent import sentence_practice
from lexifluent import sentence_select
from lexifluent import sentence_service
from lexifluent import verb_service
from lexifluent import verb_syllabus


class ReadyTests(unittest.TestCase):
    """Exercise actual SQLite leases and ready rounds; e.g. no API credits or personal history are touched."""

    @classmethod
    def setUpClass(cls) -> None:
        """Provide native controller ownership; e.g. shutdown cancels its timer without touching the generated stock."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _case(self, kind: str, *, speech=None):
        """Create one genuine practice domain; e.g. fake linguistic providers still use production persistence and scheduling."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        db.initialize()
        if kind == "sentence":
            sentence_fixtures.seed(db)
            provider = sentence_fixtures.FakeSentenceProvider()
            engine = sentence_service.SentenceService(db, provider)
            opts = sentence_fixtures.options().model_copy(update={"count": 2, "scene": "mixed"})
        else:
            practice_fixtures.seed(db)
            if kind == "practice":
                provider = practice_fixtures.FakeGenerator()
                engine = practice_service.PracticeService(db, provider)
                opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=2)
            else:
                catalog = verb_fixtures.catalog(db)
                patch = mock.patch.object(db.lexicon, "verbs", return_value=catalog)
                patch.start()
                self.addCleanup(patch.stop)
                provider = verb_fixtures.FakeVerbProvider()
                engine = verb_service.VerbService(db, provider)
                opts = verb_fixtures.options().model_copy(update={"source": "starter"})
        db.set_setting(practice_tracks.Track.for_options(kind, opts).settings_key, opts.model_dump_json())
        stock = pronunciation_stock.Stock(db, audio=pronunciation.Audio(db, speech=speech)) if speech else None
        ready = library_practice_ready.PracticeReady(db, modes={kind: (opts, engine)}, speech=stock)
        self.addCleanup(self._stop, ready)
        return db, provider, engine, opts, ready

    def _stop(self, ready) -> None:
        """Drain the owned preparation lane before deleting its database; e.g. even a failed native test cannot orphan a writer."""

        ready.stop()
        self.assertTrue(ready._pool.waitForDone(15000))
        if ready._speech_task:
            self.assertTrue(library_workers.Pool.SPEECH.pool().waitForDone(15000))
        if ready._verb_index:
            self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(15000))
        self.app.processEvents()

    def _stock(self, db, engine, opts):
        """Read the exact requested standby without creating a session; e.g. test preparation has no exposure side effects."""

        kind = "sentence" if isinstance(engine, sentence_service.SentenceService) else "verb" if isinstance(engine, verb_service.VerbService) else "practice"
        track = practice_tracks.Track.for_options(kind, opts)
        return db.stock.questions(track, opts, practice_ready.question_policy(engine, track.direction))

    def test_each_mode_prepares_one_round_without_exposure_and_reuses_it_after_restart(self) -> None:
        """Keep one consumable durable round; e.g. re-entering a mode never replaces an untouched paid batch."""

        for kind in ("practice", "verb", "sentence"):
            with self.subTest(kind=kind):
                db, provider, engine, opts, ready = self._case(kind)
                ready.prepare(lambda _: None)
                self.assertIsNone(db.practice_op(kind, "active")())
                stock = self._stock(db, engine, opts)
                self.assertEqual(len(stock), opts.count)
                if kind == "practice":
                    before_choices, before_correct = stock[0]["choices"], stock[0]["correct_idx"]
                self.assertEqual(practice_activity.read(db).answers, 0)
                db.initialize()
                with db._connect() as conn:
                    before = conn.execute(f"SELECT COUNT(*) FROM {kind}_questions").fetchone()[0]
                provider.available = False
                ready.prepare(lambda _: None)
                reopened = type(engine)(library_db.LibraryDb(db.path), provider)
                session = reopened.start(opts, lambda _: None)
                self.assertEqual(db.practice_op(kind, "summary")(session)["shown"], 0)
                if kind == "practice":
                    shown = db.practice.current(session)
                    self.assertEqual(shown["choices"], before_choices)
                    self.assertEqual(shown["correct_idx"], before_correct)
                with db._connect() as conn:
                    self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {kind}_questions").fetchone()[0], before)

    def test_restart_prefetches_later_quiz_refill_before_opening_it(self) -> None:
        """Use the restart wake to stage the exact reverse quiz while its old attempt stays active."""

        db, provider, engine, opts, default_worker = self._case("practice")
        default_worker.stop()
        reverse = practice_tracks.Track.WORD_TO_LEARNING
        opts = opts.model_copy(update={"direction": reverse.direction, "count": 3})
        db.set_setting(reverse.settings_key, opts.model_dump_json())
        previous = engine.start(opts, lambda _: None)
        first = db.practice.current(previous)
        db.practice.answer(first["id"], first["correct_idx"], False, 120)
        db.practice.current(previous)
        old_rows = db.practice.refill_rows(reverse.direction.value)
        unanswered = {row["id"] for row in old_rows if not row["submitted"]}
        prior_calls = len(provider.calls)
        worker = library_practice_ready.PracticeReady(db, modes={"practice": (opts, engine)})
        self.addCleanup(self._stop, worker)
        bar = library_practice_sequence.SequenceBar(db)
        self.addCleanup(bar.close)
        bar.position_changed.connect(worker.check)

        bar.restart()
        self.assertIsNotNone(worker._scan)
        deadline = time.monotonic() + 10
        while engine.refill_needed(reverse, opts):
            QtTest.QTest.qWait(15)
            self.assertLess(time.monotonic(), deadline, "The later mode never staged its refill")
        worker.stop()
        self.assertEqual(bar.current, practice_tracks.Track.WORD_TO_REFERENCE)
        self.assertEqual(db.practice.active(reverse.direction.value), previous)
        self.assertEqual(db.practice.summary(previous)["shown"], 2)
        self.assertEqual([len(rows) for rows, _ in provider.calls[prior_calls:]], [1])

        provider.available = False
        replacement = engine.refill(opts, lambda _: None)
        self.assertNotEqual(replacement, previous)
        row = db.practice.current(replacement)
        self.assertEqual(row["ordinal"], 1)
        replacement_ids = {row["id"] for row in db.practice.refill_rows(reverse.direction.value)}
        self.assertLessEqual(unanswered, replacement_ids)
        self.assertNotIn(first["question_id"], replacement_ids)
        self.assertEqual(practice_activity.read(db).answers, 1)
        self.assertEqual(len(provider.calls), prior_calls + 1)

    def test_resize_consumes_checked_stock_despite_uncached_due_targets(self) -> None:
        """Exercise explicit resize for all quiz and writing directions, with cached listening audio."""

        modes = [("practice", direction) for direction in practice.Direction]
        modes += [("sentence", direction) for direction in sentence_practice.Direction]
        modes.append(("verb", None))
        for kind, direction in modes:
            with self.subTest(kind=kind, direction=direction):
                db, provider, engine, opts, ready = self._case(kind)
                ready.stop()
                if direction:
                    opts = opts.model_copy(update={"direction": direction})
                speech = listening_fixtures.Speech()
                if kind == "sentence":
                    engine.audio = listening_tts.AudioCache(db, speech)
                elif kind == "practice" and direction.heard:
                    engine.audio = pronunciation.Audio(db, speech=speech)
                if kind == "verb":
                    catalog = [row for row in type(db.lexicon).verbs(db.lexicon) if row["lemma"] in {"werken", "maken", "gaan"}]
                    with mock.patch.object(db.lexicon, "verbs", return_value=catalog):
                        self._check_resize(db, provider, engine, kind, opts, speech)
                else:
                    self._check_resize(db, provider, engine, kind, opts, speech)

    def _check_resize(self, db, provider, engine, kind, opts, speech) -> None:
        """Put a fresh due target outside stock and verify a smaller explicit round uses no provider."""

        engine.start(opts, lambda _: None, background=True)
        stock = self._stock(db, engine, opts)
        stamp = time.time() - 60
        with db._connect() as conn:
            if kind == "verb":
                approved = {row["target_id"] for row in stock}
                rows = verb_syllabus.candidates(db.lexicon.verbs(), db.verb.targets(), opts)
                candidate = next(row for row in rows if row.get("target_id") not in approved)
                target = db.verb.target(candidate)["target_id"]
                card = practice.ReviewPolicy.new_card(target, stamp)
                conn.execute("INSERT INTO verb_states VALUES(?,?,?)", (target, card, stamp))
            else:
                direction = opts.direction.value
                key = "word_id" if kind == "sentence" else "lookup_id"
                approved = {row["anchor_word_id" if kind == "sentence" else "lookup_id"] for row in stock}
                target = next(row["word_id"] for row in db.reviews.candidates(direction) if row[key] not in approved)
                card = practice.ReviewPolicy.new_card(target, stamp)
                states = "sentence_states" if direction == "dictation" else "practice_states"
                conn.execute(f"INSERT INTO {states}(word_id,direction,card_json,due_at) VALUES(?,?,?,?)",
                             (target, direction, card, stamp))
        speech_count = len(speech.calls)
        smaller = opts.model_copy(update={"count": 1})
        dictated = kind == "practice" and opts.direction == practice.Direction.WORD_DICTATION
        writer = engine._dictation if dictated else provider
        with mock.patch.object(writer, "generate", side_effect=AssertionError("Unexpected generation")) as generate:
            session = engine.start(smaller, lambda _: None, cached_first=False)
        generate.assert_not_called()
        with db._connect() as conn:
            used = [row[0] for row in conn.execute(f"SELECT question_id FROM {kind}_presentations WHERE session_id=?", (session,))]
        self.assertEqual(len(used), 1)
        self.assertIn(used[0], {row["id"] for row in stock})
        self.assertEqual(len(speech.calls), speech_count)
        with mock.patch.object(writer, "generate", wraps=writer.generate) as generate:
            larger = opts.model_copy(update={"count": 3})
            session = engine.start(larger, lambda _: None, cached_first=False)
        generate.assert_called_once()
        self.assertEqual(len(generate.call_args.args[0]), 1)
        self.assertEqual(db.practice_op(kind, "summary")(session)["planned"], 3)

    def test_untouched_round_with_old_size_allows_background_resize(self) -> None:
        """Do not let an unanswered old round block the requested configuration from warming."""

        for kind in ("practice", "verb", "sentence"):
            with self.subTest(kind=kind):
                db, _, engine, opts, ready = self._case(kind)
                session = engine.start(opts, lambda _: None)
                track = practice_tracks.Track.for_options(kind, opts)
                resized = opts.model_copy(update={"count": 1})
                self.assertFalse(ready._needed(track, opts, engine))
                self.assertTrue(ready._needed(track, resized, engine))
                self.assertEqual(db.practice_op(kind, "active")(), session)

    def test_background_pronunciation_is_ready_for_manual_read_and_autoplay(self) -> None:
        """Warm a resumed word and the spare with autoplay off, without scoring or replay synthesis."""

        speech = listening_fixtures.Speech()
        db, provider, engine, opts, ready = self._case("practice", speech=speech)
        session = engine.start(opts, lambda _: None)
        current = db.practice.current(session)
        db.practice.answer(current['id'], current['correct_idx'], False, 0)
        ready.prepare(lambda _: None)
        spare = self._stock(db, engine, opts)
        self.assertEqual(len(spare), opts.count)
        provider.available = False

        ready.check()
        deadline = time.monotonic() + 8
        while ready._speech_task is not None and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertIsNone(ready._speech_task)
        self.assertEqual(db.setting('practice_auto_read', '0'), '0')
        self.assertEqual(db.practice.summary(session)['shown'], 1)
        self.assertEqual(practice_activity.read(db).answers, 1)

        speech.available = False
        reader = pronunciation.Audio(db, speech=speech)
        resumed = db.practice.current(session)['content']['surface']
        standby = [json.loads(row['body_json'])['surface'] for row in spare]
        self.assertEqual(speech.calls[0][0], resumed)
        self.assertEqual(len(reader.prepare([resumed, *standby], lambda _: None)), 1 + len(standby))

    def test_read_aloud_unlocks_with_its_own_background_recording(self) -> None:
        """Open a cold quiz with autoplay off, then change to a voice that fails."""

        speech = listening_fixtures.Speech()
        db, _provider, engine, _opts, ready = self._case("practice", speech=speech)
        ready.prepare(lambda _: None)
        release, render = threading.Event(), speech.render_many
        self.addCleanup(release.set)

        def until(predicate):
            """Process replies from the round, recording and cache workers."""

            deadline = time.monotonic() + 8
            while not predicate() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(predicate())

        with (mock.patch.object(library_listening, "WavePlayer", listening_fixtures.Player),
              mock.patch.object(speech, "render_many", side_effect=lambda *args: release.wait(8) and render(*args))):
            view = library_practice.PracticeView(SimpleNamespace(db=db), engine=engine, preparation=ready)
            self.addCleanup(view.close)
            view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            controls = view._pronunciation
            controls._audio = pronunciation.Audio(db, speech=speech)
            buttons = controls._listen, controls._slow
            quiz = view._quizzes[practice.Direction.TO_REFERENCE]
            view.show_page(False)
            view.show()
            until(lambda: quiz._current is not None)
            ready.check()
            until(lambda: not any(button.isEnabled() for button in buttons))
            self.assertFalse(controls._player.calls)
            release.set()
            until(lambda: all(button.isEnabled() for button in buttons))
            controls._listen.click()
            until(lambda: bool(controls._player.calls))
            until(lambda: not ready.speech_pending and ready._speech_task is None)

            release.clear()
            speech.profile, speech.available = "broken-voice", False
            ready.voice_changed()
            until(lambda: not any(button.isEnabled() for button in buttons))
            release.set()
            until(lambda: all(button.isEnabled() for button in buttons))
            self.assertFalse(ready.speech_pending)
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))

    def test_ready_verb_round_opens_while_vocabulary_is_audited(self) -> None:
        """The real scheduler indexes unfamiliar words even with a complete standby."""

        db, provider, engine, opts, ready = self._case("verb")
        opts = opts.model_copy(update={"source": "all"})
        db.set_setting(practice_tracks.Track.VERBS.settings_key, opts.model_dump_json())
        verb_fixtures.seed_vocab(db, [{"surface": "fietste", "lemma": "fietsen"}])
        ready.prepare(lambda _: None)
        self.assertEqual(len(self._stock(db, engine, opts)), opts.count)
        self.assertFalse(provider.lexical_calls)
        entered, release = threading.Event(), threading.Event()
        original = provider.lexemes

        def blocked(rows):
            """Hold the lexical provider without blocking access to standby stock."""

            entered.set()
            if not release.wait(8):
                raise TimeoutError("Test did not consume the prepared round")
            return original(rows)

        with mock.patch.object(provider, "lexemes", side_effect=blocked):
            try:
                ready.check()
                self.assertTrue(entered.wait(5))
                session = engine.start(opts, lambda _: None)
                self.assertEqual(db.verb.summary(session)["planned"], opts.count)
                self.assertEqual(db.verb.summary(session)["shown"], 0)
            finally:
                release.set()
            self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(8000))
        self.assertIn("fietsen", db.lexicon.lexemes())

    def test_pending_answer_allows_one_spare_without_replacing_the_active_round(self) -> None:
        """Prepare ahead while corrections arrive; e.g. one queued answer cannot strand next-round preparation or create an unlimited backlog."""

        db, provider, engine, opts, ready = self._case("sentence")
        ready.prepare(lambda _: None)
        session = engine.start(opts, lambda _: None)
        row = db.sentence.current(session)
        db.sentence.submit(row["id"], row["content"]["learning_text"], 1200)
        with db._connect() as conn:
            conn.execute("UPDATE practice_preparation SET next_at=0")
        ready.prepare(lambda _: None)
        self.assertEqual(db.sentence.active(), session)
        self.assertEqual(len(self._stock(db, engine, opts)), opts.count)
        calls = len(provider.calls)
        ready.prepare(lambda _: None)
        self.assertEqual(len(provider.calls), calls)
        self.assertEqual(practice_activity.read(db).answers, 1)
        self.assertEqual(db.sentence.get(row["id"])["answer_text"], row["content"]["learning_text"])

    def test_stopped_sentence_round_reuses_unseen_pairs_across_random_plans(self) -> None:
        """Do not strand paid sentences behind random context/companion cache keys; e.g. a changed mixed-scene draw needs no new model call."""

        db, provider, engine, opts, _ = self._case("sentence")
        with mock.patch.object(sentence_select.Selector, "_scene", return_value="home"):
            session = engine.start(opts, lambda _: None)
        with db._connect() as conn:
            ids = {row[0] for row in conn.execute("SELECT question_id FROM sentence_presentations WHERE session_id=?", (session,))}
        db.sentence.finish(session)
        provider.available = False
        with mock.patch.object(sentence_select.Selector, "_scene", return_value="travel"):
            following = engine.start(opts, lambda _: None, cached_first=False)
        with db._connect() as conn:
            reused = {row[0] for row in conn.execute("SELECT question_id FROM sentence_presentations WHERE session_id=?", (following,))}
        self.assertEqual(ids, reused)
        self.assertEqual(len(provider.calls), 1)

    def test_foreground_waits_for_same_background_job(self) -> None:
        """Coalesce actual concurrent callers; e.g. opening Sentences halfway through preparation spends tokens once."""

        db, provider, engine, opts, ready = self._case("sentence")
        entered, release, waiting = threading.Event(), threading.Event(), threading.Event()
        self.addCleanup(release.set)
        generate = provider.generate

        def delayed(*args):
            """Hold real production coordination at the network boundary; e.g. the foreground must observe the existing lease."""

            entered.set()
            release.wait(5)
            return generate(*args)

        provider.generate = delayed
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            background = pool.submit(ready.prepare, lambda _: None)
            self.assertTrue(entered.wait(5))

            def observe(message):
                """Wait for the actual batch count instead of a generic busy notice."""
                if "Validated questions 0/2 · 0%" in message and "sentence pairs" in message:
                    waiting.set()

            foreground = pool.submit(engine.start, opts, observe)
            self.assertTrue(waiting.wait(5))
            release.set()
            background.result(timeout=5)
            session = foreground.result(timeout=5)
        self.assertEqual((session, len(provider.calls)), (db.sentence.active(), 1))
        self.assertEqual(db.sentence.summary(session)["shown"], 0)

    def test_failure_backoff_survives_restart_but_explicit_retry_can_recover(self) -> None:
        """Bound background retries without blocking the learner; e.g. reconnecting and opening practice can retry immediately."""

        db, provider, engine, opts, ready = self._case("sentence")
        provider.available = False
        ready.prepare(lambda _: None)
        status = db.prep.status("sentence:to_learning")
        self.assertIn("unavailable", status["error"])
        self.assertGreater(status["next_at"], time.time() + 110)
        ready.prepare(lambda _: None)
        self.assertEqual(len(provider.calls), 1)
        provider.available = True
        self.assertIsNotNone(engine.start(opts, lambda _: None))
        self.assertEqual(db.prep.status("sentence:to_learning")["error"], "")

    def test_sidebar_waits_for_one_fast_retry_of_a_temporary_failure(self) -> None:
        """Join a scheduled retry after HTTP 503; e.g. a second 503 surfaces without a retry loop."""

        for recovers in (True, False):
            with self.subTest(recovers=recovers):
                db, provider, engine, opts, ready = self._case("sentence")
                track = practice_tracks.Track.for_options("sentence", opts)
                ready._timer.stop()
                waiting = threading.Event()
                original = provider.generate
                replies = [ai_http.RequestError("Test HTTP 503", status=503)]
                replies.append(mock.DEFAULT if recovers else ai_http.RequestError("Test HTTP 503", status=503))
                with (
                    mock.patch.object(provider, "generate", wraps=original, side_effect=replies) as generate,
                    concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool,
                ):
                    ready.prepare(lambda _: None)
                    status = db.prep.status(track.value)
                    self.assertTrue(practice_ready.first_retry(status["reason"], status["failures"]))
                    self.assertLessEqual(status["next_at"], time.time() + 3)
                    result = pool.submit(ready.load_round, track, opts, engine, lambda _: waiting.set(), fresh=False)
                    try:
                        self.assertTrue(waiting.wait(5), "entry should wait instead of surfacing the first failure")
                        # Make the next scheduler pass due without relying on the GUI clock.
                        db.prep.reconsider(track.value)
                        ready.prepare(lambda _: None)
                        if recovers:
                            self.assertEqual(db.sentence.summary(result.result(5))["planned"], opts.count)
                            self.assertEqual(db.prep.status(track.value)["error"], "")
                        else:
                            with self.assertRaisesRegex(RuntimeError, "Test HTTP 503"):
                                result.result(5)
                            self.assertGreater(db.prep.status(track.value)["next_at"], time.time() + 110)
                        self.assertEqual(generate.call_count, 2)
                    finally:
                        ready.stop()

    def test_waiting_learner_gets_settings_changed_meanwhile(self) -> None:
        """Follow the newest length, because background work no longer prepares the one asked for first."""

        db, _, engine, opts, ready = self._case("sentence")
        ready._timer.stop()
        track = practice_tracks.Track.for_options("sentence", opts)
        prefs = exercise_options.Store(db, track)
        waiting = threading.Event()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(ready.load_round, track, opts, engine, lambda _: waiting.set(), fresh=False)
            try:
                self.assertTrue(waiting.wait(5))
                prefs.change(opts.model_copy(update={"count": 1}))
                ready.prepare(lambda _: None)
                self.assertEqual(db.sentence.summary(result.result(10))["planned"], 1)
                self.assertIsNone(prefs.outdated)
            finally:
                ready.stop()

    def test_stale_lease_recovery_never_unlocks_the_new_owner(self) -> None:
        """Recover abandoned preparations safely; e.g. a late worker cannot release a replacement worker's lease."""

        db, *_ = self._case("sentence")
        now = time.time()
        with mock.patch("lexifluent.practice_ready.time.time", return_value=now):
            self.assertTrue(db.prep.claim("sentence", "first"))
            self.assertFalse(db.prep.claim("sentence", "second"))
        with mock.patch("lexifluent.practice_ready.time.time", return_value=now + 901):
            self.assertTrue(db.prep.claim("sentence", "second"))
            db.prep.done("sentence", "first", "late cancellation")
            self.assertFalse(db.prep.touch("sentence", "first"))
            self.assertTrue(db.prep.touch("sentence", "second"))
        self.assertEqual(db.prep.status("sentence")["owner"], "second")

    def test_crashed_process_lease_is_reclaimed_immediately(self) -> None:
        """Avoid a 15-minute startup stall after a hard exit; e.g. an abandoned owner's missing PID releases its lease immediately."""

        db, *_ = self._case("sentence")
        self.assertTrue(db.prep.claim("sentence", "987654321:0:abandoned"))
        self.assertTrue(db.prep.claim("sentence", "replacement"))
        self.assertEqual(db.prep.status("sentence")["owner"], "replacement")

    def test_unused_questions_from_stopped_rounds_are_consumed_before_new_content_in_every_mode(self) -> None:
        """Prefer already paid unused questions within adaptive eligibility; e.g. shortening a round cannot force avoidable generation."""

        for kind in ("practice", "verb", "sentence"):
            with self.subTest(kind=kind):
                db, provider, engine, opts, _ = self._case(kind)
                session = engine.start(opts, lambda _: None)
                db.practice_op(kind, "current")(session)
                with db._connect() as conn:
                    unused = conn.execute(f"SELECT question_id FROM {kind}_presentations WHERE session_id=? AND shown_at IS NULL",
                                          (session,)).fetchone()[0]
                db.practice_op(kind, "finish")(session)
                provider.available = False
                following = engine.start(opts.model_copy(update={"count": 1}), lambda _: None, cached_first=False)
                with db._connect() as conn:
                    reused = conn.execute(f"SELECT question_id FROM {kind}_presentations WHERE session_id=?", (following,)).fetchone()[0]
                self.assertEqual(reused, unused)

    def test_native_controller_fills_without_showing_or_answering(self) -> None:
        """Exercise the actual Qt worker and completion signal; e.g. the first ready round exists before any Practice dialog."""

        db, provider, engine, opts, ready = self._case("sentence")
        completed = []
        ready.changed.connect(lambda: completed.append(True))
        ready.check()
        deadline = time.monotonic() + 10
        while not completed and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(completed)
        self.assertFalse(ready._tasks)
        self.assertIsNone(db.sentence.active())
        self.assertEqual(len(self._stock(db, engine, opts)), opts.count)
        self.assertEqual(practice_activity.read(db).answers, 0)
        calls = len(provider.calls)
        panel = library_sentences.SentencePanel(db, direction=opts.direction, engine=engine)
        self.addCleanup(panel.shutdown)
        self.addCleanup(panel.close)
        track = practice_tracks.Track.for_options("sentence", opts)
        panel.load_round = mock.Mock(wraps=functools.partial(ready.load_round, track))
        panel.show()
        deadline = time.monotonic() + 10
        while panel._run.row is None and time.monotonic() < deadline:
            QtTest.QTest.qWait(20)
        self.assertIsNotNone(panel._run.row)
        panel.load_round.assert_called_once()
        self.assertEqual(len(provider.calls), calls)

    def test_unopened_track_takes_priority_over_a_spare_for_current_quiz(self) -> None:
        """Answer the first question and start the next mode before spending capacity on a spare quiz."""
        db, _, sentence_engine, sentence_opts, _ = self._case("sentence")
        quiz_engine = practice_service.PracticeService(db, practice_fixtures.FakeGenerator())
        quiz_opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=2)
        quiz = quiz_engine.start(quiz_opts, lambda _: None)
        question = db.practice.current(quiz)
        db.practice.answer(question["id"], question["correct_idx"], False, 120)
        db.set_setting("practice_last_track", practice_tracks.Track.WORD_TO_REFERENCE.value)
        db.set_setting(practice_tracks.Track.WORD_TO_REFERENCE.settings_key, quiz_opts.model_dump_json())
        ready = library_practice_ready.PracticeReady(db, modes={
            "practice": (quiz_opts, quiz_engine), "sentence": (sentence_opts, sentence_engine),
        })
        self.addCleanup(self._stop, ready)
        self.assertEqual([request[0] for request in ready._pending()],
                         [practice_tracks.Track.SENTENCE_TO_LEARNING, practice_tracks.Track.WORD_TO_REFERENCE])

    def test_provider_change_wakes_a_round_in_backoff(self) -> None:
        """Save a working text provider before the earlier authentication failure's cooldown ends."""
        db, provider, engine, opts, ready = self._case("practice")
        track = practice_tracks.Track.WORD_TO_REFERENCE
        provider.available = False
        ready.prepare(lambda _: None)
        self.assertGreater(db.prep.status(track.value)["next_at"], time.time())
        provider.available = True
        ready.provider_changed()
        deadline = time.monotonic() + 10
        while not self._stock(db, engine, opts) and time.monotonic() < deadline:
            QtTest.QTest.qWait(20)
        self.assertEqual(len(self._stock(db, engine, opts)), opts.count)

    def test_cache_only_entry_cannot_generate_an_unprepared_round(self) -> None:
        """Leave missing stock to the scheduler, e.g. if another app window consumed it first."""
        _, provider, engine, opts, _ = self._case("practice")
        with self.assertRaises(practice_ready.RoundNotReady):
            engine.start(opts, lambda _: None, cached_only=True)
        self.assertEqual(provider.calls, [])

    def test_slow_readiness_leaves_qt_responsive_and_combines_repeated_wakes(self) -> None:
        """Drive the UI during a blocked readiness check and require at most one follow-up for repeated wakes."""

        _, _, _, _, ready = self._case('practice')
        ready._timer.stop()
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        ui_thread = threading.get_ident()
        scans, events = [], []

        def blocked(*_args, **_kwargs):
            """Simulate waiting on audio files without involving a provider or touching the test clock."""

            scans.append(threading.get_ident())
            entered.set()
            release.wait(3)
            return False

        with mock.patch.object(ready, '_needed', side_effect=blocked):
            ready.check()
            self.assertTrue(entered.wait(2))
            for _ in range(6):
                ready.check()
            QtCore.QTimer.singleShot(0, lambda: events.append(True))
            self.app.processEvents()
            self.assertEqual(events, [True])
            self.assertEqual(len(scans), 1)
            self.assertNotEqual(scans[0], ui_thread)
            release.set()
            deadline = time.monotonic() + 4
            while ready._scan is not None and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(.01)
            self.assertIsNone(ready._scan)
            self.assertEqual(len(scans), 2)
            self.assertFalse(ready._tasks)

    def test_not_due_waits_for_scheduling_without_provider_failure_backoff(self) -> None:
        """Keep minute-scale learning steps available; e.g. all-caught-up is a healthy state rather than a one-hour outage."""

        db, _, engine, opts, _ = self._case("sentence")
        session = engine.start(opts, lambda _: None)
        while row := db.sentence.current(session):
            db.sentence.submit(row["id"], row["content"]["learning_text"], 1200)
            engine.check(row["id"], lambda _: None)
        with self.assertRaises(practice_round.NothingToPractice):
            engine.start(opts, lambda _: None)
        self.assertLess(db.prep.status("sentence:to_learning")["next_at"], time.time() + 65)

    def test_background_rechecks_existing_round_under_lease_even_when_settings_changed(self) -> None:
        """Protect against a foreground/background ordering race; e.g. a waiting refill cannot replace the learner's newly opened round."""

        db, provider, engine, opts, _ = self._case("sentence")
        session = engine.start(opts, lambda _: None)
        row = db.sentence.current(session)
        retained = engine.start(opts.model_copy(update={"count": 1}), lambda _: None, background=True)
        self.assertEqual(retained, "sentence:to_learning")
        self.assertEqual(db.sentence.active(), session)
        self.assertEqual(db.sentence.current(session)["id"], row["id"])
        self.assertEqual(len(self._stock(db, engine, opts.model_copy(update={"count": 1}))), 1)

    def test_schema_upgrade_preserves_answers_and_selected_direction(self) -> None:
        """Replace obsolete preparation locks without changing learning history; e.g. an existing active quiz survives the direction-index upgrade."""

        db, _, engine, opts, _ = self._case("practice")
        session = engine.start(opts, lambda _: None)
        row = db.practice.current(session)
        db.practice.answer(row["id"], row["correct_idx"], False, 1200)
        with db._connect() as conn:
            before = [dict(value) for value in conn.execute("SELECT * FROM practice_presentations ORDER BY id")]
            conn.execute("PRAGMA user_version = 0")
            conn.execute("DROP INDEX idx_practice_active")
            conn.execute("CREATE UNIQUE INDEX idx_practice_active ON practice_sessions(status) WHERE status='active'")
            conn.execute("DROP TABLE practice_preparation")
            conn.execute("CREATE TABLE practice_preparation(kind TEXT PRIMARY KEY,owner TEXT,lease_until REAL,next_at REAL,error TEXT)")
            conn.execute("DELETE FROM settings WHERE key='practice_last_track'")
        db.set_setting("practice_last_mode", "sentences")
        db.set_setting("sentence_options", sentence_fixtures.options(direction=practice.Direction.TO_REFERENCE).model_dump_json())
        db.initialize()
        self.assertEqual(db.setting("practice_last_track", ""), "sentence:to_reference")
        self.assertEqual(db.practice.active(opts.direction.value), session)
        with db._connect() as conn:
            self.assertEqual([dict(value) for value in conn.execute("SELECT * FROM practice_presentations ORDER BY id")], before)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_opposite_directions_keep_independent_active_sessions(self) -> None:
        """Protect the other top-level direction when starting a round; e.g. reading progress cannot be stopped by opening writing."""

        for kind in ("practice", "sentence"):
            with self.subTest(kind=kind):
                db, _, engine, opts, _ = self._case(kind)
                first = engine.start(opts, lambda _: None)
                row = db.practice_op(kind, "current")(first)
                other = practice.Direction.TO_LEARNING if opts.direction == practice.Direction.TO_REFERENCE else practice.Direction.TO_REFERENCE
                second = engine.start(opts.model_copy(update={"direction": other}), lambda _: None)
                self.assertNotEqual(first, second)
                self.assertEqual(db.practice_op(kind, "active")(opts.direction.value), first)
                self.assertEqual(db.practice_op(kind, "active")(other.value), second)
                self.assertEqual(db.practice_op(kind, "current")(first)["id"], row["id"])

    def test_existing_sentence_cursor_moves_to_its_own_direction(self) -> None:
        """Preserve the current question during the schema upgrade; e.g. a saved Dutch-writing draft resumes at the same rail position."""

        db, _, engine, opts, _ = self._case("sentence")
        session = engine.start(opts, lambda _: None)
        row = db.sentence.current(session)
        cursor = json.dumps({"session": session, "id": row["id"]})
        db.set_setting("sentence_cursor", cursor)
        db.written.save_draft("sentence", row["id"], "Mijn bestaande concept", 1000)
        with db._connect() as conn:
            conn.execute("PRAGMA user_version = 0")
        db.initialize()
        self.assertEqual(db.setting("sentence:to_learning_cursor", ""), cursor)
        self.assertEqual(db.written.draft("sentence", row["id"])["text"], "Mijn bestaande concept")

    def test_unanswered_current_round_does_not_generate_an_unused_spare(self) -> None:
        """Require actual practice before stocking another round; e.g. merely browsing a destination cannot keep spending on untouched questions."""

        db, provider, engine, opts, ready = self._case("sentence")
        session = engine.start(opts, lambda _: None)
        db.sentence.current(session)
        ready.prepare(lambda _: None)
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(self._stock(db, engine, opts), [])

    def test_direction_backoff_is_independent_and_cancellation_is_not_a_failure(self) -> None:
        """Recover promptly without retry storms; e.g. a cancelled application exits without imposing an outage cooldown."""

        from lexifluent import task_cancel

        db, provider, engine, opts, _ = self._case("sentence")
        with mock.patch.object(provider, "generate", side_effect=task_cancel.CancelledError()):
            with self.assertRaises(task_cancel.CancelledError):
                engine.start(opts, lambda _: None, background=True)
        status = db.prep.status("sentence:to_learning")
        self.assertEqual((status["failures"], status["error"]), (0, ""))
        self.assertLessEqual(status["next_at"], time.time())
        provider.available = False
        for _ in range(2):
            with self.assertRaises(OSError):
                engine.start(opts, lambda _: None)
        self.assertGreater(db.prep.status("sentence:to_learning")["next_at"], time.time() + 220)
        provider.available = True
        self.assertIsNotNone(engine.start(opts.model_copy(update={"direction": practice.Direction.TO_REFERENCE}), lambda _: None))
        self.assertEqual(db.prep.status("sentence:to_learning")["failures"], 2)

    def test_slow_destination_does_not_block_other_ready_rounds(self) -> None:
        """Use available preparation capacity fairly; e.g. a slow writing request can coexist with a ready word quiz."""

        db, provider, sentence_engine, opts, _ = self._case("sentence")
        word_engine = practice_service.PracticeService(db, practice_fixtures.FakeGenerator())
        word_opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=2)
        ready = library_practice_ready.PracticeReady(db, modes={"sentence": (opts, sentence_engine), "practice": (word_opts, word_engine)})
        self.addCleanup(self._stop, ready)
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        generate = provider.generate

        def blocked(*args):
            """Hold only one linguistic request; e.g. the second preparation lane must remain usable."""

            entered.set()
            release.wait(20)
            return generate(*args)

        provider.generate = blocked
        db.set_setting("practice_last_track", "sentence:to_learning")
        ready.check()
        deadline = time.monotonic() + 10
        while (not entered.is_set() or not self._stock(db, word_engine, word_opts)) and time.monotonic() < deadline:
            QtTest.QTest.qWait(10)
        self.assertTrue(entered.is_set())
        self.assertEqual(len(self._stock(db, word_engine, word_opts)), 2)
        self.assertEqual(self._stock(db, sentence_engine, opts), [])
        release.set()
