"""Reproduce the Lubuntu Word order wait without consuming any provider quota."""

import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets

from lexifluent import ai_health, ai_http, ai_profiles
from lexifluent import library_db, library_practice_ready, library_preparation, library_workers
from lexifluent import practice_ready, practice_tracks, word_order, word_order_service
from tests import sentence_fixtures, test_word_order


class StandbyTests(unittest.TestCase):
    """Cover provider order changes, a slow endpoint and joining a started exercise."""

    @classmethod
    def setUpClass(cls):
        """Use a real native status label, e.g. when entering from the sidebar."""
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        """Keep all preparation state in an isolated catalog with synthetic vocabulary."""
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.db = library_db.LibraryDb(Path(tmp) / "catalog.sqlite3")
        self.db.initialize()
        sentence_fixtures.seed(self.db)
        self.track = practice_tracks.Track.WORD_ORDER

    def test_partial_stock_survives_adding_a_provider(self):
        """Top up just one missing word, then enter the full round without a provider."""
        provider = test_word_order.Provider()
        engine = word_order_service.Service(self.db, provider)
        engine.start(word_order.Options(count=1), lambda _: None, background=True)
        provider.model = "other → " + provider.model
        opts = word_order.Options(count=2)
        self.db.set_setting(self.track.settings_key, opts.model_dump_json())
        ready = library_practice_ready.PracticeReady(self.db, modes={"word_order": (opts, engine)})
        self.addCleanup(ready.stop)
        messages = []
        with mock.patch.object(provider, "generate", wraps=provider.generate) as generate:
            ready.prepare(messages.append)
            sizes = {call.args[1].variant: len(call.args[0]) for call in generate.call_args_list}
            self.assertEqual(sizes, {word_order.Variant.WORDS: 1, word_order.Variant.PHRASES: 2})
        self.assertTrue(any("1/2" in message for message in messages))
        provider.available = False
        policy = practice_ready.question_policy(engine)
        self.assertFalse(self.db.stock.questions(self.track, opts, policy | {"model": "other"}))
        self.assertFalse(self.db.stock.questions(self.track, opts, policy | {"reasoning": "high"}))
        self.assertEqual(len(self.db.stock.questions(self.track, opts, policy)), 2)
        session = ready.load_round(self.track, opts, engine, messages.append, fresh=False)
        self.assertEqual(self.db.word_order.summary(session)["planned"], 2)

    def test_interruption_resumes_only_the_unfinished_review(self):
        """Reopen both kinds after a timeout, e.g. a solved phrase bank needs only confirmation."""
        for variant, stage in (("words", "solve"), ("phrases", "confirm")):
            opts = word_order.Options(count=1, variant=variant)
            provider = test_word_order.Provider()
            engine = word_order_service.Service(self.db, provider)
            policy = practice_ready.question_policy(engine)
            with self.subTest(stage=stage), mock.patch.object(provider, stage, side_effect=TimeoutError):
                with self.assertRaises(TimeoutError):
                    engine.start(opts, lambda _: None, background=True)
            reopened = library_db.LibraryDb(self.db.path)
            reopened.initialize()
            engine = word_order_service.Service(reopened, provider)
            saved, = reopened.word_order.pending(opts, policy).values()
            self.assertEqual(saved.solution is None, stage == "solve")
            self.assertFalse(reopened.word_order.approved(opts, policy))
            self.assertFalse(reopened.word_order.pending(opts.model_copy(update={"extras": 0}), policy))
            self.assertFalse(reopened.word_order.pending(opts, policy | {"model": "unrelated"}))
            with self.assertRaises(practice_ready.RoundNotReady):
                engine.start(opts, lambda _: None, cached_only=True)
            provider.available = False
            with mock.patch.object(provider, "solve", wraps=provider.solve) as solve:
                session = engine.start(opts, lambda _: None)
            self.assertEqual(solve.call_count, int(stage == "solve"))
            self.assertFalse(reopened.word_order.pending(opts, policy))
            row = reopened.word_order.current(session)
            self.assertEqual(json.loads(row["body_json"]), saved.draft.model_dump())

    def test_malformed_confirmation_retries_only_the_reviewer(self):
        """Missing response slots get one retry, e.g. an empty result never publishes blind solutions."""
        provider = test_word_order.Provider()
        engine = word_order_service.Service(self.db, provider)
        opts = word_order.Options(count=2)
        policy = practice_ready.question_policy(engine)
        with (mock.patch.object(provider, "confirm", return_value=[]) as confirm,
              mock.patch.object(provider, "solve", wraps=provider.solve) as solve):
            with self.assertRaisesRegex(RuntimeError, "Incomplete sentence review"):
                engine.start(opts, lambda _: None)
            self.assertEqual(confirm.call_count, 2)
            solve.assert_called_once()
        self.assertEqual(len(self.db.word_order.pending(opts, policy)), 2)
        self.assertFalse(self.db.word_order.approved(opts, policy))
        provider.available = False
        original = provider.confirm
        sizes = []

        def interrupt_second(items, variant):
            """Let the first recovered bank finish, e.g. a second long alignment times out."""
            sizes.append(len(items))
            if len(sizes) == 2:
                raise TimeoutError
            return original(items, variant)

        with mock.patch.object(provider, "confirm", side_effect=interrupt_second), self.assertRaises(TimeoutError):
            engine.start(opts, lambda _: None)
        self.assertEqual(sizes, [1, 1])
        self.assertEqual(len(self.db.word_order.approved(opts, policy)), 1)
        self.assertEqual(len(self.db.word_order.pending(opts, policy)), 1)
        engine.start(opts, lambda _: None)
        self.assertEqual(len(self.db.word_order.approved(opts, policy)), 2)

    def test_resize_preserves_eligible_work_and_ignores_changed_meanings(self):
        """Shrink to one saved draft, then change the remaining sense before resuming the larger round."""
        provider = test_word_order.Provider()
        engine = word_order_service.Service(self.db, provider)
        opts = word_order.Options(count=2)
        policy = practice_ready.question_policy(engine)
        with mock.patch.object(provider, "confirm", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            engine.start(opts, lambda _: None)
        provider.available = False
        engine.start(word_order.Options(count=1), lambda _: None, background=True)
        (lookup, item), = self.db.word_order.pending(opts, policy).items()
        item.lexeme["meaning"] = "previous sense"
        self.db.word_order.checkpoint(opts, policy, {lookup: item})
        provider.available = True
        with mock.patch.object(provider, "generate", wraps=provider.generate) as writer:
            engine.start(opts, lambda _: None)
        writer.assert_called_once()
        target, = writer.call_args.args[0]
        self.assertNotEqual(target["meaning"], "previous sense")

    def test_repair_only_rejected_bank_after_confirmation(self):
        """A translation veto should preserve its neighbour and return the same pattern to the writer."""
        provider = test_word_order.Provider()
        engine = word_order_service.Service(self.db, provider)
        opts = word_order.Options(count=2)
        original = provider.confirm
        calls = []

        def reject_once(items, variant):
            """Reject a single completed translation, e.g. a missing adjective."""
            verdicts = original(items, variant)
            if not calls:
                verdicts[0].valid = False
                verdicts[0].reason = "Missing adjective"
            calls.append([item.draft for item in items])
            return verdicts

        with (mock.patch.object(provider, "confirm", side_effect=reject_once),
              mock.patch.object(provider, "generate", wraps=provider.generate) as writer):
            engine.start(opts, lambda _: None)
        first, repaired = calls
        self.assertEqual(repaired, first[:1])
        target, = writer.call_args.args[0]
        self.assertEqual(target["quality_feedback"], "Missing adjective")
        self.assertEqual(target["previous_draft"]["tiles"], first[0].tiles)
        self.assertFalse(self.db.word_order.pending(opts, practice_ready.question_policy(engine)))

    def test_startup_prepares_unopened_word_order(self):
        """Pump desktop events without a click and open the resulting round offline."""
        provider = test_word_order.Provider()
        engine = word_order_service.Service(self.db, provider)
        opts = word_order.Options(count=2)
        policy = practice_ready.question_policy(engine)
        ready = library_practice_ready.PracticeReady(self.db, modes={"word_order": (opts, engine)})
        try:
            end = time.monotonic() + 8
            while not self.db.stock.questions(self.track, opts, policy):
                self.assertLess(time.monotonic(), end, "No automatic Word order round")
                self.app.processEvents()
                time.sleep(.01)
        finally:
            ready.stop()
            self.assertTrue(ready._pool.waitForDone(3000))
        self.assertIsNone(self.db.word_order.active(opts.variant.value))
        provider.available = False
        session = ready.load_round(self.track, opts, engine, lambda _: None, fresh=False)
        self.assertEqual(self.db.word_order.summary(session)["planned"], opts.count)

    def test_entry_keeps_the_status_of_a_background_refusal(self):
        """Tell a rate limit from a refused key after the worker has ended, e.g. to name the cause on the page."""
        for status in (429, 401):
            provider = test_word_order.Provider()
            engine = word_order_service.Service(self.db, provider)
            opts = word_order.Options(count=1)
            ready = library_practice_ready.PracticeReady(self.db, modes={"word_order": (opts, engine)})
            self.addCleanup(ready.stop)
            ready._timer.stop()
            self.db.prep.reconsider(self.track.value)
            refusal = ai_http.RequestError("Refused", status=status)
            with self.subTest(status=status), mock.patch.object(provider, "generate", side_effect=refusal):
                ready.prepare(lambda _: None)
                with self.assertRaisesRegex(ai_http.RequestError, "Refused") as failure:
                    ready.load_round(self.track, opts, engine, lambda _: None, fresh=False)
                self.assertEqual(failure.exception.status, status)

    def test_join_shows_worker_age_and_progress_immediately(self):
        """A panel opened after 75 seconds should not make a running job look newly started."""
        label = QtWidgets.QLabel()
        task = library_workers.BackgroundTask(lambda report: None)
        with practice_ready.preparing(self.db, self.track.value, lambda _: None) as report:
            report("Validated questions 8/10")
            job = practice_ready.current(self.db, self.track.value)
            with mock.patch.object(time, "monotonic", return_value=job.started + 75):
                timer = library_preparation.Preparation(task, label, self.db, self.track.value)
            self.assertIn("01:15 · Validated questions 8/10", label.text())
            self.assertIsNone(practice_ready.current(self.db, "word_order:phrases"))
            task.signals.finished.emit("done")
            self.assertFalse(timer.isActive())
        self.assertIsNone(practice_ready.current(self.db, self.track.value))

    def test_trickling_response_releases_reader(self):
        """Stop an endless sequence of keepalives even outside a Qt task."""
        closed = threading.Event()
        response = mock.MagicMock(spec=ai_http.http.client.HTTPResponse)

        def keepalive(size):
            """Send bytes often enough to defeat a socket inactivity timeout."""
            time.sleep(.01)
            return b" " if response.read1.call_count < 100 else b""

        response.read1.side_effect = keepalive
        req = ai_http.Request("https://example.invalid", "Test", "fake", b"{}")
        with mock.patch.object(ai_http.request, "urlopen") as connect:
            connect.return_value.__enter__.return_value = response
            connect.return_value.__exit__.side_effect = lambda *_: closed.set()
            with ai_http.preparing.set(True), ai_http.budget(.15), self.assertRaises(ai_http.DeadlineExceeded):
                req.send(timeout=10, retries=1)
            self.assertTrue(closed.wait(.5))
            self.assertGreater(response.read1.call_count, 0)
            connect.assert_called_once()

    def test_generation_deadline_and_free_only_switch(self):
        """Bound a real Word order prompt, trying a free backup without a paid spillover."""
        providers = ai_profiles.Provider
        chain = (providers.OPENROUTER, providers.CLOUDFLARE, providers.OPENAI)
        profiles = tuple(ai_profiles.Profile.edited(p.value, p, "a" * 32, "fake") for p in chain)
        settings = ai_profiles.Settings(profiles, tuple(p.id for p in profiles))
        calls = []

        def stall(req, timeout):
            """Record actual request settings and emulate an endless response."""
            calls.append((json.loads(req.data), round(ai_http.remaining())))
            raise ai_http.DeadlineExceeded()

        with (
            ai_profiles.snapshot(settings, draft_keys={p.credential: "fake" for p in profiles}),
            mock.patch.object(ai_health, "current", ai_health.Router()),
            mock.patch.object(ai_http, "_read", side_effect=stall),
            self.assertRaisesRegex(ai_http.DeadlineExceeded, "Exercise preparation"),
        ):
            engine = word_order_service.Service(self.db)
            engine.start(word_order.Options(count=2), lambda _: None, background=True)
        self.assertEqual([body["model"] for body, _ in calls], [p.spec.text_model for p in profiles[:2]])
        self.assertEqual(calls[0][0]["reasoning"], {"effort": "low"})
        self.assertEqual([seconds for _, seconds in calls], [25, 90])
        self.assertEqual(self.db.prep.status(self.track.value)["reason"], "transient")
        self.assertFalse(ai_http.preparing.get())
