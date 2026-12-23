"""Tests for shared subprocess environment and Windows presentation policy.

Example: `python -m unittest tests.test_proc`.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import proc


class ChildProcessOptionsTests(unittest.TestCase):
    """Keep UTF-8 output and window visibility policy single-sourced.

    Example: `ChildProcessOptionsTests("test_hidden_child_process_options")`.
    """

    def test_hidden_child_process_options(self) -> None:
        """Hide Windows child consoles while preserving the UTF-8 environment.

        Example: GUI-launched yt-dlp does not flash a terminal window.
        """

        kwargs = proc.child_process_kwargs()
        env = kwargs["env"]
        self.assertEqual(env["PYTHONUTF8"], "1")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")

        if os.name == "nt":
            self.assertEqual(kwargs["creationflags"], subprocess.CREATE_NO_WINDOW)
            startup_info = kwargs["startupinfo"]
            self.assertTrue(startup_info.dwFlags & subprocess.STARTF_USESHOWWINDOW)
            self.assertEqual(startup_info.wShowWindow, subprocess.SW_HIDE)
        else:
            self.assertNotIn("creationflags", kwargs)
            self.assertNotIn("startupinfo", kwargs)

    def test_visible_application_suppresses_only_its_console(self) -> None:
        """Allow a GUI window while preventing a companion console flash.

        Example: mpv remains visible in the taskbar and Alt+Tab switcher.
        """

        kwargs = proc.child_process_kwargs(proc.ChildWindow.VISIBLE)
        if os.name == "nt":
            self.assertEqual(kwargs["creationflags"], subprocess.CREATE_NO_WINDOW)
            self.assertNotIn("startupinfo", kwargs)
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        else:
            self.assertNotIn("creationflags", kwargs)
            self.assertNotIn("startupinfo", kwargs)

    def test_isolated_process_options_support_tree_cancellation(self) -> None:
        """Place a GUI pipeline in a process group that can be stopped safely.

        Example: cancelling the parent also terminates Whisper and ffmpeg.
        """

        work_dir = Path("safe-work-dir")
        kwargs = proc.isolated_process_kwargs(cwd=work_dir)
        self.assertEqual(kwargs["cwd"], work_dir)
        if os.name == "nt":
            self.assertTrue(kwargs["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP)
        else:
            self.assertTrue(kwargs["start_new_session"])

    @unittest.skipUnless(os.name == "nt", "Windows subprocess tree")
    def test_terminate_windows_tree_closes_inherited_output(self) -> None:
        """Stop a launcher and interpreter descendants that share a stdout pipe."""

        child_args = [sys.executable, "-c", "import time; time.sleep(60)"]
        launcher = f"import subprocess; p=subprocess.Popen({child_args!r}); print('ready', flush=True); p.wait()"
        with subprocess.Popen(
            [sys.executable, "-c", launcher],
            **proc.isolated_process_kwargs(),
            stdout=subprocess.PIPE,
            text=True,
        ) as process:
            assert process.stdout is not None
            self.assertEqual(process.stdout.readline().strip(), "ready")
            proc.request_process_tree_termination(process, wait=True)
            # Windows can take seconds to tear down a starting process. A survivor holds the pipe for 60.
            process.communicate(timeout=30)
            self.assertIsNotNone(process.returncode)

    @mock.patch("lexifluent.proc._load_psutil")
    def test_process_tree_pause_and_resume_include_descendants(self, load: mock.Mock) -> None:
        """Suspend a pipeline parent and resume its child before the parent.

        Example: Whisper and its ffmpeg subprocess remain one controlled unit.
        """

        parent = mock.Mock(pid=10)
        child = mock.Mock(pid=11)
        parent.children.side_effect = ([child], [child])
        psutil = load.return_value
        psutil.Process.return_value = parent
        psutil.NoSuchProcess = ProcessLookupError
        psutil.AccessDenied = PermissionError
        psutil.ZombieProcess = ChildProcessError
        control = proc.ProcessTreeControl(10)
        resumed: list[str] = []
        parent.resume.side_effect = lambda: resumed.append("parent")
        child.resume.side_effect = lambda: resumed.append("child")

        control.suspend()
        control.resume()

        parent.suspend.assert_called_once_with()
        child.suspend.assert_called_once_with()
        self.assertEqual(resumed, ["child", "parent"])

    @mock.patch("lexifluent.proc._load_psutil")
    def test_tree_kill_includes_a_child_started_during_the_scan(self, load: mock.Mock) -> None:
        """Freeze everything before the first kill, e.g. a launcher cannot orphan its new interpreter."""

        calls = mock.Mock()
        root, child, late = (mock.Mock(pid=pid) for pid in (10, 11, 12))
        for name, process in (("root", root), ("child", child), ("late", late)):
            calls.attach_mock(process, name)
        root.children.side_effect = ([child], [child, late], [child, late])
        psutil = load.return_value
        psutil.Process.return_value = root
        psutil.NoSuchProcess, psutil.AccessDenied = ProcessLookupError, PermissionError

        proc._kill_windows_tree(mock.Mock(pid=10, **{"poll.return_value": None}))

        order = [call[0] for call in calls.mock_calls if not call[0].endswith("children")]
        self.assertEqual(order, ["root.suspend", "child.suspend", "late.suspend", "late.kill", "child.kill", "root.kill"])

    def test_output_records_split_terminal_progress(self) -> None:
        """Expose carriage-return progress as individual live trace messages.

        Example: yt-dlp's changing percentage becomes three GUI rows.
        """

        stream = io.StringIO("download 10%\rdownload 50%\rdownload 100%\nDone")
        self.assertEqual(
            list(proc.iter_output_records(stream)),
            ["download 10%", "download 50%", "download 100%", "Done"],
        )

    @mock.patch("lexifluent.proc._terminate_process")
    @mock.patch("lexifluent.proc._stream_process_output", side_effect=KeyboardInterrupt)
    @mock.patch("lexifluent.proc.subprocess.Popen")
    def test_run_terminates_child_on_keyboard_interrupt(
        self,
        popen: mock.Mock,
        _stream: mock.Mock,
        terminate: mock.Mock,
    ) -> None:
        """Terminate a detached child before returning terminal control.

        Example: Ctrl+C at the library bootstrap cannot orphan pythonw.exe.
        """

        with self.assertRaises(KeyboardInterrupt):
            proc.run(["child"])

        terminate.assert_called_once_with(popen.return_value)

    def test_streaming_timeout_terminates_silent_child(self) -> None:
        """Bound a stopped native synthesis worker and release its caller's render slot."""

        started = time.monotonic()
        with mock.patch.object(proc, "_terminate_process", wraps=proc._terminate_process) as terminate:
            with self.assertRaises(subprocess.TimeoutExpired):
                proc.run([sys.executable, "-c", "import time; time.sleep(60)"],
                         capture_stdout=True, stream_stdout=True, quiet=True, timeout=.1)
            terminate.assert_called_once()
            self.assertIsNotNone(terminate.call_args.args[0].poll())
        self.assertLess(time.monotonic() - started, 8)

if __name__ == "__main__":
    unittest.main()
