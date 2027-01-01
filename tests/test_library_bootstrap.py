"""Tests for managed GUI relaunch and terminal interruption behavior.

Example: `python -m unittest tests.test_library_bootstrap`.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from lexifluent import library_app
from lexifluent import library_bootstrap
from lexifluent import library_language_pairs
from lexifluent import output_lock
from lexifluent import proc


class LibraryBootstrapTests(unittest.TestCase):
    """Keep the outer terminal launcher attached but promptly interruptible.

    Example: `LibraryBootstrapTests("test_ctrl_c_returns_standard_exit_code")`.
    """

    @unittest.skipUnless(sys.platform == "linux", "Linux foreground process group")
    def test_interrupt_during_practice_request(self) -> None:
        """Send terminal SIGINT with a stalled provider and verify prompt feedback and exit."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = os.environ | dict(HOME=tmp, PYTHONPATH=tmp, XDG_STATE_HOME=tmp, OPENAI_API_KEY="dummy",
                                    QT_QPA_PLATFORM="offscreen", UV_PROJECT_ENVIRONMENT=sys.prefix)
            (root / "sitecustomize.py").write_text("""
import time, urllib.request
from pathlib import Path
def stalled(req, **kwargs):
    '''Simulate a slow provider without sending any traffic.'''
    if "openai" in req.full_url:
        (Path.home() / "waiting").touch()
        time.sleep(60)
    raise OSError("offline")
urllib.request.urlopen = stalled
""")
            cmd = ["bash", "launch.sh", "--out-dir", str(root / "library-test")]
            with subprocess.Popen(cmd, env=env, stderr=subprocess.PIPE, text=True, start_new_session=True) as child:
                try:
                    deadline = time.monotonic() + 25
                    while not (root / "waiting").exists():
                        self.assertIsNone(child.poll())
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(.05)
                    os.killpg(child.pid, signal.SIGINT)
                    _, output = child.communicate(timeout=5)
                    self.assertEqual(child.returncode, 130, output)
                    self.assertIn("Ctrl+C received", output)
                    self.assertIn("Lexifluent stopped", output)
                    self.assertFalse(list((root / "lexifluent/logs").glob("startup*.log")))
                finally:
                    if child.poll() is None:
                        os.killpg(child.pid, signal.SIGKILL)

    def test_restart_releases_lock_and_opens_visibly(self) -> None:
        """Simulate a hidden login followed by Restart, then ordinary Quit."""

        with (
            tempfile.TemporaryDirectory(prefix="library root ") as tmp,
            mock.patch.object(library_app, "_prepare_keyring_prompts"),
            mock.patch.object(library_app, "QtWidgets") as widgets,
            mock.patch.object(library_app, "QtGui"),
            mock.patch.object(library_language_pairs, "Sessions"),
            mock.patch.object(library_app, "library_theme"),
            mock.patch.object(library_app.library_locale, "install"),
            mock.patch.object(subprocess, "Popen") as launch,
        ):
            root = Path(tmp).resolve()
            app = widgets.QApplication.instance.return_value
            app.exec.return_value = 0
            app.property.side_effect = [True, False]

            def check_lock(cmd, **options):
                """Prove the new instance can own the library when launched."""

                with output_lock.OutputLock(root, "library"):
                    self.assertEqual(cmd[-2:], ["--out-dir", str(root)])
                    self.assertNotIn("--start-hidden", cmd)
                    self.assertEqual(options["stdout"], subprocess.DEVNULL)

            launch.side_effect = check_lock
            for _ in range(2):
                self.assertEqual(library_app.main(["--out-dir", tmp, "--start-hidden"]), 0)
            launch.assert_called_once()

    @mock.patch("lexifluent.library_bootstrap.proc.configure_stdio")
    @mock.patch("lexifluent.library_bootstrap.proc.run")
    def test_relaunch_uses_interruptible_process_runner(
        self,
        run: mock.Mock,
        _stdio: mock.Mock,
    ) -> None:
        """Wait through the polling runner instead of Windows' blocking wait.

        Example: an ordinary child exit is returned unchanged to WezTerm.
        """

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = self._paths(root)
            run.return_value = subprocess.CompletedProcess([], 7)
            with self._launcher_context(root, paths):
                result = library_bootstrap.main()

        self.assertEqual(result, 7)
        cmd = run.call_args.args[0]
        self.assertEqual(Path(cmd[0]), paths["python_gui"])
        self.assertEqual(cmd[1:3], ["-m", "lexifluent.library_app"])
        self.assertEqual(run.call_args.kwargs, {
            "check": False, "silence_seconds": None, "window": proc.ChildWindow.VISIBLE,
        })

    @mock.patch("lexifluent.library_bootstrap.proc.configure_stdio")
    @mock.patch("lexifluent.library_bootstrap.proc.run", side_effect=KeyboardInterrupt)
    def test_ctrl_c_returns_standard_exit_code(
        self,
        _run: mock.Mock,
        _stdio: mock.Mock,
    ) -> None:
        """Convert an already-cleaned interrupt into conventional exit code 130.

        Example: Ctrl+C kills pythonw.exe and restores the shell prompt.
        """

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = self._paths(root)
            with self._launcher_context(root, paths):
                result = library_bootstrap.main()

        self.assertEqual(result, 130)

    def test_library_parser_accepts_private_tray_start(self) -> None:
        """Carry the login-only hidden flag without changing manual launches.

        Example: Windows Run supplies `--start-hidden`; normal launch does not.
        """

        self.assertTrue(library_app.parse_args(["--start-hidden"]).start_hidden)
        self.assertFalse(library_app.parse_args([]).start_hidden)

    def test_managed_launch_opens_the_gui_without_an_installer(self) -> None:
        """Use the active venv, e.g. a direct pythonw launch runs without invoking uv."""

        with tempfile.TemporaryDirectory() as tmp:
            paths = self._paths(Path(tmp))
            with (
                mock.patch.object(sys, "prefix", str(paths["venv_dir"])),
                mock.patch.object(proc, "venv_paths", return_value=paths),
                mock.patch.object(proc, "configure_stdio"),
                mock.patch.object(library_app, "main", return_value=0) as gui,
                mock.patch.object(proc, "run", side_effect=AssertionError("unneeded relaunch")),
            ):
                self.assertEqual(library_bootstrap.main(), 0)
            gui.assert_called_once()

    @staticmethod
    def _paths(root: Path) -> dict[str, Path]:
        """Build isolated managed executable paths for bootstrap tests.

        Example: `_paths(tmp)["python_gui"]` names a fake pythonw.exe.
        """

        managed = root / "managed"
        managed.mkdir()
        paths = {
            "venv_dir": managed,
            "python": managed / "python.exe",
            "python_gui": managed / "pythonw.exe",
        }
        paths["python"].touch()
        paths["python_gui"].touch()
        return paths

    @staticmethod
    @contextmanager
    def _launcher_context(root: Path, paths: dict[str, Path]) -> Iterator[None]:
        """Patch one non-managed invocation without touching the real runtime.

        Example: `with _launcher_context(tmp, paths): bootstrap.main()`.
        """

        with mock.patch(
            "lexifluent.library_bootstrap.proc.venv_paths",
            return_value=paths,
        ), mock.patch.object(sys, "prefix", str(root / "outside")):
            yield
