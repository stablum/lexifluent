"""Check native Windows visibility instead of relying only on Qt's state.

Example: `python -m unittest tests.test_library_window_startup` reproduces SW_HIDE.
"""

from __future__ import annotations

from contextlib import suppress
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

import psutil

from lexifluent import cfg
from lexifluent import proc
from lexifluent import windows_startup


_PROBE = textwrap.dedent('''\
    import ctypes
    import json
    import sys
    from ctypes import wintypes
    from PySide6 import QtCore, QtWidgets
    from lexifluent import library_window_support

    class Window(library_window_support.WindowRuntimeMixin, QtWidgets.QWidget):
        """Exercise production tray restoration; e.g. an initially hidden window."""

    user32 = ctypes.WinDLL("user32")
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    app = QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    window = Window()
    window.setWindowTitle("Library startup regression check")
    window.resize(400, 120)
    observed = []

    def inspect():
        """Compare both visibility states; e.g. Qt can say visible while Windows hides it."""
        observed.append({
            "qt_visible": window.isVisible(),
            "native_visible": bool(user32.IsWindowVisible(int(window.winId()))),
        })

    def restore():
        """Invoke the real tray action; e.g. recover an inherited SW_HIDE startup."""
        if "--hide-native" in sys.argv:
            # Some Qt/Windows builds show the first window despite inherited SW_HIDE.
            user32.ShowWindow(int(window.winId()), 0)  # SW_HIDE
        inspect()
        window._show_window()

    def finish():
        """Return bounded diagnostics without leaving a window; e.g. test child exit."""
        inspect()
        window.hide()
        print(json.dumps(observed), flush=True)
        app.quit()

    window.show()
    QtCore.QTimer.singleShot(150, restore)
    QtCore.QTimer.singleShot(300, finish)
    app.exec()
''')


@unittest.skipUnless(os.name == "nt", "Windows startup visibility flags")
class WindowStartupTests(unittest.TestCase):
    """Run real native children under the same process policies as the bootstrap.

    Example: both startup and tray recovery must make a native window visible.
    """

    def test_gui_launch_and_tray_restore_use_actual_native_visibility(self) -> None:
        """Recover mismatched Qt state while keeping normal GUI startup visible.

        Example: the old hidden policy reproduces the exact invisible-window bug.
        """

        gui_python = Path(sys.executable).with_name("pythonw.exe")
        if not gui_python.is_file():
            self.skipTest("pythonw.exe is unavailable")
        for policy in proc.ChildWindow:
            with self.subTest(policy=policy):
                kwargs = proc.child_process_kwargs(policy, cwd=cfg.PROJECT_DIR)
                # Use a fresh Windows backend even when the main suite is offscreen.
                kwargs["env"]["QT_QPA_PLATFORM"] = "windows"
                kwargs["stdin"] = subprocess.DEVNULL
                cmd = [str(gui_python), "-c", _PROBE]
                if policy is proc.ChildWindow.HIDDEN:
                    cmd.append("--hide-native")
                result = subprocess.run(
                    cmd,
                    **kwargs,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=10,
                    check=True,
                )
                before, after = json.loads(result.stdout)
                self.assertEqual(result.stderr, "")
                self.assertTrue(before["qt_visible"])
                self.assertEqual(before["native_visible"], policy is proc.ChildWindow.VISIBLE)
                self.assertTrue(after["qt_visible"])
                self.assertTrue(after["native_visible"])

    def test_windows_launcher_shows_qt_and_logs_an_early_exception(self) -> None:
        """Run the actual shortcut command from a spaced checkout, including a failed import."""

        with tempfile.TemporaryDirectory(prefix="Lexifluent launcher ") as tmp:
            root = Path(tmp)
            scripts = root / "tools"
            scripts.mkdir()
            shutil.copyfile(cfg.PROJECT_DIR / "tools/launch-windows.ps1", scripts / "launch-windows.ps1")
            failure = "import sys\nif '--fail-probe' in sys.argv:\n    raise RuntimeError('startup fixture failed')\n"
            (scripts / "desktop.py").write_text(failure + _PROBE, encoding="utf-8")
            kwargs = proc.child_process_kwargs(proc.ChildWindow.VISIBLE)
            kwargs["env"].update({
                "LOCALAPPDATA": str(root),
                "PYTHONPATH": str(cfg.PROJECT_DIR),
                "QT_QPA_PLATFORM": "windows",
            })
            log = root / "lexifluent/logs/startup.log"
            with mock.patch.object(windows_startup.cfg, "PROJECT_DIR", root):
                cmd = windows_startup.launch_args(Path(sys.prefix), ["--check-startup"])
                missing = windows_startup.launch_args(root / "Missing venv", ["--check-startup"])

            probe = subprocess.run(cmd, **kwargs, capture_output=True, timeout=30, check=True)
            before, _after = json.loads(probe.stdout)
            self.assertTrue(before["native_visible"])
            self.assertFalse(log.exists())

            result = subprocess.run([*cmd, "--fail-probe"], **kwargs, capture_output=True, timeout=30, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("RuntimeError: startup fixture failed", log.read_text(encoding="utf-8-sig"))

            result = subprocess.run(missing, **kwargs, capture_output=True, timeout=30, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("The managed Python interpreter is missing", log.read_text(encoding="utf-8-sig"))

    def test_batch_launcher_returns_without_creating_a_console(self) -> None:
        """Keep the command prompt usable while the app runs with spaced arguments."""

        with tempfile.TemporaryDirectory(prefix="Lexifluent launcher ") as tmp:
            root = Path(tmp)
            scripts = root / "tools"
            scripts.mkdir()
            shutil.copyfile(cfg.PROJECT_DIR / "launch.cmd", root / "launch.cmd")
            shutil.copyfile(cfg.PROJECT_DIR / "tools/launch-windows.ps1", scripts / "launch-windows.ps1")
            (scripts / "desktop.py").write_text(textwrap.dedent('''\
                import ctypes
                import json
                import sys
                import time
                from pathlib import Path
                import psutil

                probe = Path("probe.tmp")
                console_window = ctypes.windll.kernel32.GetConsoleWindow
                console_window.restype = ctypes.c_void_p
                has_console = bool(console_window())
                worker = next(p for p in psutil.Process().parents() if p.name() == "powershell.exe")
                probe.write_text(json.dumps([worker.pid, has_console, sys.argv[2:]]), encoding="utf-8")
                probe.rename("probe.json")
                for _ in range(300):
                    if Path("done").exists():
                        break
                    time.sleep(0.1)
            '''), encoding="utf-8")
            system = Path(os.environ["SystemRoot"]) / "System32"
            env = os.environ | {"LOCALAPPDATA": tmp, "UV_PROJECT_ENVIRONMENT": sys.prefix}
            args = ["--out-dir", str(root / "User's Video Library’s Folder"), "--start-hidden"]
            # Some shells set NoDefaultCurrentDirectoryInExePath, which hides bare script names.
            cmd = [str(system / "cmd.exe"), "/d", "/c", r".\launch.cmd", *args]
            probe = root / "probe.json"
            try:
                subprocess.run(cmd, cwd=root, env=env, timeout=15, check=True)
                deadline = time.monotonic() + 10
                while not probe.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(probe.exists(), "The detached launcher did not start Python")
                _, has_console, forwarded = json.loads(probe.read_text(encoding="utf-8"))
                self.assertFalse(has_console)
                self.assertEqual(forwarded, args)
            finally:
                (root / "done").touch()
                if probe.exists():
                    pid, *_ = json.loads(probe.read_text(encoding="utf-8"))
                    with suppress(psutil.NoSuchProcess):
                        psutil.Process(pid).wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
