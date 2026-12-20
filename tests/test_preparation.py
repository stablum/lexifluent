"""Check visible round feedback without a speech model or provider account."""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtTest
from PySide6 import QtWidgets

from lexifluent import language_pairs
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
        with mock.patch.object(QtCore.QThreadPool, 'globalInstance', return_value=pool):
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
        db.practice_prepare_status.return_value = status
        db.practice_prepare_claim.side_effect = lambda track, owner: status.update(owner=owner) or True
        ready = library_practice_ready.PracticeReady(db, modes={})
        self.addCleanup(ready.stop)
        track = practice_tracks.Track.SOUND
        engine = mock.Mock()
        messages = []

        def start(opts, report, *, background=False, **kwargs):
            """Simulate a late join before the next batch is rendered."""
            if background:
                with practice_ready.preparing(db, track.value, report) as progress:
                    progress('Audio · 4/10 · 40%')
                    ready.load_round(track, opts, engine, messages.append, fresh=False)

        engine.start.side_effect = start
        with (
            mock.patch.object(ready, '_missing', side_effect=[True, False]),
            mock.patch('lexifluent.listening_voices.available', return_value=True),
        ):
            ready._prepare_track(track, object(), engine, False, lambda message: None)
        self.assertEqual(messages, ['Audio · 4/10 · 40%'])
        self.assertNotIn('40%', practice_ready.waiting(status))
