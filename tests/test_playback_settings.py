"""Follow seek-step edits through CLI parsing, native settings, persistence, and playback.

Example: `python -m unittest tests.test_playback_settings` needs no network or player.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets  # noqa: E402

from lexifluent import cfg  # noqa: E402
from lexifluent import cli  # noqa: E402
from lexifluent import library_service  # noqa: E402
from lexifluent import library_settings  # noqa: E402
from lexifluent import library_window_actions  # noqa: E402
from lexifluent import listening_voices  # noqa: E402
from lexifluent import playback  # noqa: E402


class PlaybackSettingsTests(unittest.TestCase):
    """Keep seek configuration consistent across entry points; e.g. reopen a saved library."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share Qt's application for real settings controls; e.g. an offscreen spin box."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Isolate saved settings from the user's catalog; e.g. configure a temporary library."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self._root = Path(temp.name)
        self._service = library_service.LibraryService(self._root, {"python": Path(sys.executable)})
        self.addCleanup(self._service.vocabulary.close)

    def test_cli_step_reaches_playback_and_rejects_invalid_values(self) -> None:
        """Validate fractional steps and endpoints before launching; e.g. refuse NaN or zero."""

        for seconds in (0.05, 0.75, 2.75, 3600):
            with self.subTest(seconds=seconds):
                argv = ["lexifluent_cli.py", "--video-file", "sample.mkv", "--mpv-seek-seconds", str(seconds)]
                with mock.patch.object(sys, "argv", argv):
                    prefs = playback.PlaybackPrefs.from_args(cli.parse_args())
                self.assertEqual(prefs.seek_seconds, seconds)
        for value in ("0", "-1", "0.01", "3601", "nan", "inf", "-inf", "invalid"):
            with self.subTest(value=value):
                argv = ["lexifluent_cli.py", "--video-file", "sample.mkv", f"--mpv-seek-seconds={value}"]
                with mock.patch.object(sys, "argv", argv), mock.patch.object(sys, "stderr", io.StringIO()):
                    with self.assertRaises(SystemExit) as stopped:
                        cli.parse_args()
                self.assertEqual(stopped.exception.code, 2)

    def test_edited_step_survives_restart_and_reaches_both_library_playback_paths(self) -> None:
        """Save a real control edit and inspect later launches; e.g. normal and vocabulary playback."""

        current = library_settings.SettingsValues(4, "", True, False, 50, "")
        dialog = library_settings.SettingsPage(current)
        self.addCleanup(dialog.close)
        control = dialog.findChild(QtWidgets.QDoubleSpinBox, "mpvSeekSeconds")
        self.assertEqual(control.value(), cfg.DEFAULT_MPV_SEEK_SECONDS)
        speed = dialog.findChild(QtWidgets.QSpinBox, "mpvSpeedPercent")
        self.assertEqual(speed.value(), 100)
        speed.setValue(83)
        control.setValue(2.75)
        values = dialog.values()
        window = mock.Mock(_service=self._service)
        window._app_db, window._app_root = self._service.db, self._root
        library_window_actions.WindowActionsMixin._save_settings(window, values, current)
        reopened = library_service.LibraryService(self._root, {"python": Path(sys.executable)})
        self.addCleanup(reopened.vocabulary.close)
        self.assertEqual(reopened.playback_prefs().seek_seconds, 2.75)
        restored = library_settings.SettingsPage(values._replace(playback=reopened.playback_prefs()))
        self.addCleanup(restored.close)
        self.assertEqual(restored.findChild(QtWidgets.QDoubleSpinBox, "mpvSeekSeconds").value(), 2.75)
        self.assertEqual(restored.findChild(QtWidgets.QSpinBox, "mpvSpeedPercent").value(), 83)
        reopened.video_dir.mkdir(exist_ok=True)
        video = reopened.video_dir / "aaaaaaaaaaa.mkv"
        video.write_bytes(b"video")
        reopened.scan_local()
        with (
            mock.patch("lexifluent.mpv_process.require"),
            mock.patch("lexifluent.mpv_process.run") as run,
        ):
            reopened.play("aaaaaaaaaaa")
            self.assertIn("--speed=0.83", run.call_args.args[0])
            self.assertIn("--script-opts-append=lexifluent_seek-seconds=2.75", run.call_args.args[0])
            # A source outside the catalog takes the independent vocabulary launch path.
            reopened.play_occurrence({
                "cue_start_ms": 1000, "video_id": None, "source_key": "file:sample",
                "title": "Sample", "url": "", "path": str(video), "language": "nl",
            })
            self.assertEqual(run.call_count, 2)
            self.assertIn("--speed=0.83", run.call_args.args[0])
            self.assertIn("--script-opts-append=lexifluent_seek-seconds=2.75", run.call_args.args[0])

    def test_slowdown_is_saved_and_wakes_speech_preparation_only_when_changed(self) -> None:
        """Save the real control and record new slow clips early, e.g. before the next dictation."""

        current = library_settings.SettingsValues(4, "", True, False, 50, "")
        page = library_settings.SettingsPage(current)
        self.addCleanup(page.close)
        control = page.findChild(QtWidgets.QDoubleSpinBox, "listenSlowdown")
        self.assertEqual((control.value(), control.minimum(), control.maximum()), (1.6, 1.1, 2.5))
        window = mock.Mock(_service=self._service)
        window._app_db, window._app_root = self._service.db, self._root
        save = library_window_actions.WindowActionsMixin._save_settings
        save(window, page.values(), current)
        window.voice_changed.emit.assert_not_called()
        control.stepBy(3)
        save(window, page.values(), current)
        window.voice_changed.emit.assert_called_once_with()
        self.assertEqual(listening_voices.slowdown(self._service.db), 1.9)

    def test_missing_or_invalid_speed_keeps_normal_playback(self) -> None:
        """Protect fresh installs and preserve other settings, e.g. a custom seek step."""

        self._service.db.set_setting("mpv_seek_seconds", 3)
        self.assertEqual(self._service.playback_prefs().speed_percent, 100)
        for value in ("bad", "0", "24", "201", "nan"):
            self._service.db.set_setting("mpv_speed_percent", value)
            prefs = self._service.playback_prefs()
            self.assertEqual(prefs.speed_percent, 100)
            self.assertEqual(prefs.seek_seconds, 3)

    def test_invalid_saved_step_uses_default(self) -> None:
        """Recover from corrupt settings before constructing mpv options; e.g. a saved infinity."""

        self._service.db.set_setting("mpv_speed_percent", 75)
        for value in ("bad", "nan", "inf", "0", "-1", "0.01", "3601"):
            with self.subTest(value=value):
                self._service.db.set_setting("mpv_seek_seconds", value)
                self.assertEqual(self._service.playback_prefs().speed_percent, 75)
                self.assertEqual(self._service.playback_prefs().seek_seconds, cfg.DEFAULT_MPV_SEEK_SECONDS)
