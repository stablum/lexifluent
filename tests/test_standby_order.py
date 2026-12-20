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
        self.assertFalse(self.db.practice_stock(self.track, opts, policy | {"model": "other"}))
        self.assertFalse(self.db.practice_stock(self.track, opts, policy | {"reasoning": "high"}))
        self.assertEqual(len(self.db.practice_stock(self.track, opts, policy)), 2)
        session = ready.load_round(self.track, opts, engine, messages.append, fresh=False)
        self.assertEqual(self.db.word_order_summary(session)["planned"], 2)

    def test_startup_prepares_unopened_word_order(self):
        """Pump desktop events without a click and open the resulting round offline."""
        provider = test_word_order.Provider()
        engine = word_order_service.Service(self.db, provider)
        opts = word_order.Options(count=2)
        policy = practice_ready.question_policy(engine)
        ready = library_practice_ready.PracticeReady(self.db, modes={"word_order": (opts, engine)})
        try:
            end = time.monotonic() + 8
            while not self.db.practice_stock(self.track, opts, policy):
                self.assertLess(time.monotonic(), end, "No automatic Word order round")
                self.app.processEvents()
                time.sleep(.01)
        finally:
            ready.stop()
            self.assertTrue(ready._pool.waitForDone(3000))
        self.assertIsNone(self.db.word_order_active(opts.variant.value))
        provider.available = False
        session = ready.load_round(self.track, opts, engine, lambda _: None, fresh=False)
        self.assertEqual(self.db.word_order_summary(session)["planned"], opts.count)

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
        self.assertEqual(self.db.practice_prepare_status(self.track.value)["reason"], "transient")
        self.assertFalse(ai_http.preparing.get())
