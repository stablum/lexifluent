"""Check visible round feedback without a speech model or provider account."""

import os
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtTest
from PySide6 import QtWidgets

from lexifluent import ai_http, language_pairs
from lexifluent import library_requests, library_updates
from lexifluent import library_practice_ready
from lexifluent import library_preparation
from lexifluent import library_pronunciation
from lexifluent import library_workers
from lexifluent import practice_ready
from lexifluent import practice_tracks


class PreparationTests(unittest.TestCase):
    """Exercise UI and worker lifetimes, e.g. a sidebar joining a running job."""

    @classmethod
    def setUpClass(cls):
        """Own native widgets for the test process, e.g. a real status label."""
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_word_order_request_reaches_footer(self):
        """Join a real background worker while its simulated HTTP response is pending."""
        bar = library_updates.UpdateStatusBar(None)
        self.addCleanup(bar.deleteLater)
        ready = library_practice_ready.PracticeReady(mock.Mock(pair=language_pairs.DEFAULT), modes={})
        self.addCleanup(ready.stop)
        ready.status.connect(bar.requests.update)
        track = practice_tracks.Track.WORD_ORDER
        bar.requests.select(track)
        release = threading.Event()
        work = ai_http.Work(model="openrouter/free")
        req = ai_http.Request("https://example.invalid", "OpenRouter", "secret", b"private", work=work)
        engine = mock.Mock()
        engine.start.side_effect = lambda *args, **kwargs: req._transmit(10, 0)
        with mock.patch.object(ai_http.request, "urlopen") as connect, mock.patch.object(ai_http, "activity") as log:
            connect.return_value.__enter__.return_value.read.side_effect = lambda: release.wait(5) and b"{}"
            ready._schedule((track, object(), engine, False))
            try:
                for _ in range(150):
                    if "Reading response" in bar.currentMessage():
                        break
                    QtTest.QTest.qWait(20)
                self.assertIn("Word order #1 · OpenRouter · openrouter/free · Reading response", bar.currentMessage())
                log.assert_called_once_with("AI → Preparing · Word order · OpenRouter · openrouter/free")
                self.assertNotIn("secret", bar.toolTip())
                self.assertNotIn("private", bar.toolTip())
            finally:
                release.set()
                self.assertTrue(ready._pool.waitForDone(2000))
            self.app.processEvents()
            self.assertEqual(bar.currentMessage(), "")

    def test_correction_trace_scope(self):
        """Keep correction labels local to the job, e.g. on a reused worker thread."""
        with mock.patch.object(ai_http, "activity") as log:
            work = ai_http.Work(model="example")
            with library_requests.Job("#12").observe(mock.Mock(), correction="Reading"):
                work.announce("Groq")
            work.announce("Groq")
            self.assertEqual(log.call_args_list, [
                mock.call("AI → Correction · Reading · Groq · example"),
                mock.call("AI → Text generation · Groq · example"),
            ])

    def test_selected_request_survives_other_heartbeats(self):
        """Keep two routes visible on hover while selecting the displayed exercise."""
        bar = library_updates.UpdateStatusBar(None)
        self.addCleanup(bar.deleteLater)
        first = library_requests.Job("Words", practice_tracks.Track.WORD_ORDER)
        other = library_requests.Job("Phrases", practice_tracks.Track.PHRASE_ORDER)
        bar.requests.update(other, "Cloudflare")
        bar.requests.select(first.track)
        bar.requests.update(first, "OpenRouter")
        bar.requests.update(other, "Cloudflare 0:05")
        self.assertEqual(bar.currentMessage(), "OpenRouter  (+1)")
        self.assertIn("Cloudflare 0:05", bar.toolTip())
        bar.requests.select(other.track)
        self.assertIn("Cloudflare", bar.currentMessage())
        bar.requests.update(other, "")
        self.assertEqual(bar.currentMessage(), "OpenRouter")
        bar.showMessage("Video download")
        bar.requests.update(first, "")
        self.assertEqual(bar.currentMessage(), "Video download")

    def test_silent_wait_and_terminal_signals(self):
        """Keep counting without reports and surrender the label on every exit."""
        for event, args in [('finished', ('id',)), ('failed', ('error', 'trace')), ('cancelled', ())]:
            label = QtWidgets.QLabel('Checking')
            task = library_workers.BackgroundTask(lambda report: None)
            timer = library_preparation.Preparation(task, label)
            self.assertEqual(label.text(), '00:00 · Checking')
            task.signals.progress.emit('Audio · 4/10 · 40%')
            with mock.patch.object(timer, '_clock') as clock:
                clock.elapsed.return_value = 65000
                QtTest.QTest.qWait(350)
                self.assertEqual(label.text(), '01:05 · Audio · 4/10 · 40%')
            getattr(task.signals, event).emit(*args)
            self.assertFalse(timer.isActive())

    def test_round_audio_forwards_only_current_worker(self):
        """Show live speech progress on resume and ignore a previous voice after switching."""
        db = mock.Mock()
        audio = library_pronunciation.RoundAudio(db, mock.Mock(), None)
        messages = []
        audio.progress.connect(messages.append)
        audio.bind(practice_tracks.Track.SOUND, 'session')
        pool = mock.Mock()
        with mock.patch.object(library_workers.Pool, 'pool', return_value=pool):
            self.assertFalse(audio.ensure())
            task = pool.start.call_args.args[0]
            task.signals.progress.emit('Recording 5/10 · 40% complete')
            audio.invalidate()
            task.signals.progress.emit('Stale')
        self.assertEqual(messages[-1], 'Recording 5/10 · 40% complete')

    def test_join_sees_matching_stage(self):
        """A panel opened mid-job sees the current stage without a second render."""
        db = mock.Mock(pair=language_pairs.DEFAULT)
        status = dict(next_at=0)
        db.prep.status.return_value = status
        db.setting.return_value = ''
        db.prep.claim.side_effect = lambda track, owner: status.update(owner=owner) or True
        ready = library_practice_ready.PracticeReady(db, modes={})
        self.addCleanup(ready.stop)
        track = practice_tracks.Track.SOUND
        opts = track.defaults
        engine = mock.Mock()
        messages = []

        def start(opts, report, *, background=False, **kwargs):
            """Simulate a late join before the next batch is rendered."""
            if background:
                with practice_ready.preparing(db, track.value, report) as progress:
                    progress('Audio · 4/10 · 40%')
                    ready.load_round(track, opts, engine, messages.append, fresh=False)
            return 'session'

        engine.start.side_effect = start
        with (
            mock.patch.object(ready, '_missing', side_effect=[True, False]),
            mock.patch('lexifluent.listening_voices.available', return_value=True),
        ):
            ready._prepare_track(track, opts, engine, False, lambda message: None)
        self.assertEqual(messages, ['Audio · 4/10 · 40%'])
        self.assertNotIn('40%', practice_ready.waiting(status))
