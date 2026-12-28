"""Exercise stable version checks and opt-in checkout upgrades."""

from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from lexifluent import library_updates
from lexifluent import releases
from tools import install
from tools import upgrade_checkout


class Updates(unittest.TestCase):
    """Stub only network and process boundaries to exercise the update policy."""

    def test_latest_uses_numeric_versions_and_ignores_prereleases(self) -> None:
        """Select 0.7.100 over 0.7.19 and skip the unfinished 1.0 release."""

        refs = [{"ref": f"refs/tags/{tag}"} for tag in ("0.7.19", "0.7.100", "v0.7.10", "1.0.0-rc.1")]
        refs.append({"ref": "refs/heads/2.0.0"})
        with mock.patch.object(releases, "__version__", "0.7.9"):
            with mock.patch.object(releases.request, "urlopen", return_value=BytesIO(json.dumps(refs).encode())):
                release = releases.latest()
        self.assertEqual(release, releases.Release("0.7.100"))
        self.assertEqual(release.url, releases.REPOSITORY + "/blob/0.7.100/docs/install.md#first-launch-and-updates")

    def test_installer_reexecutes_new_code_without_repeating_update(self) -> None:
        """Run the upgraded installer and forward the user's engine options."""

        with mock.patch.object(upgrade_checkout, "advance", return_value=True):
            with mock.patch.object(install.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                self.assertEqual(install.main(["--desktop", "--update", "--piper"]), 0)
        self.assertEqual(run.call_args.args[0][1:], ["-m", "tools.install", "--desktop", "--piper"])

    def test_updater_keeps_dirty_checkout_and_rejects_mismatched_tags(self) -> None:
        """Stop before switching source when work is local or tag metadata disagrees."""

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".git").mkdir()
            with mock.patch.object(upgrade_checkout, "_git", side_effect=["main", " M app.py"]) as git:
                with self.assertRaisesRegex(RuntimeError, "Commit or stash"):
                    upgrade_checkout.advance(root)
                self.assertEqual(git.call_count, 2)

            with mock.patch.object(releases, "latest", return_value=releases.Release("0.8.1")):
                with mock.patch.object(upgrade_checkout, "_git", side_effect=["main", "", "", "abcdef", '[project]\nversion = "0.8.0"']) as git:
                    with self.assertRaisesRegex(RuntimeError, "does not match"):
                        upgrade_checkout.advance(root)
                    self.assertFalse(any(call.args[1] == "merge" for call in git.call_args_list))

    def test_desktop_update_only_requests_shutdown_after_launch(self) -> None:
        """Check cancellation, launch failure and the successful Windows handoff."""

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".git").mkdir()
            (root / "update.cmd").touch()
            out_dir = root / "My video library"
            window = mock.Mock()
            release = releases.Release("0.8.1")
            dialog = library_updates.QtWidgets.QMessageBox
            buttons = dialog.StandardButton
            with (
                mock.patch.object(library_updates.cfg, "PROJECT_DIR", root),
                mock.patch.object(library_updates.sys, "platform", "win32"),
                mock.patch.object(subprocess, "CREATE_NEW_CONSOLE", 0x10, create=True),
                mock.patch.object(dialog, "question", return_value=buttons.Cancel) as question,
                mock.patch.object(library_updates.problem_view, "box") as warn,
                mock.patch.object(subprocess, "Popen") as launch,
            ):
                self.assertFalse(library_updates.offer_install(window, release, out_dir))
                launch.assert_not_called()
                question.return_value = buttons.Yes
                launch.side_effect = OSError("console unavailable")
                self.assertFalse(library_updates.offer_install(window, release, out_dir))
                warn.assert_called_once()
                launch.side_effect = None
                self.assertTrue(library_updates.offer_install(window, release, out_dir))
                self.assertEqual(launch.call_args.kwargs["cwd"], root)
                self.assertEqual(launch.call_args.kwargs["creationflags"], 0x10)
                self.assertEqual(launch.call_args.kwargs["env"]["LEXIFLUENT_UPDATE_OUT_DIR"], str(out_dir))
                command = launch.call_args.args[0][-1]
                self.assertIn("Wait-Process", command)
                self.assertIn(r".\update.cmd --from-app", command)
                self.assertIn(r".\tools\launch-windows.ps1 -Detach", command)

    def test_linux_update_starts_a_detached_progress_window(self) -> None:
        """Pass the active library to the updater without a terminal, e.g. from WSLg."""

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".git").mkdir()
            (root / "lexifluent").mkdir()
            (root / "lexifluent/linux_updater.py").touch()
            out_dir = root / "My video library"
            dialog = library_updates.QtWidgets.QMessageBox
            with (
                mock.patch.object(library_updates.cfg, "PROJECT_DIR", root),
                mock.patch.object(library_updates.sys, "platform", "linux"),
                mock.patch.object(library_updates.i18n, "language", return_value="nl"),
                mock.patch.object(dialog, "question", return_value=dialog.StandardButton.Yes),
                mock.patch.object(subprocess, "Popen") as launch,
            ):
                self.assertTrue(library_updates.offer_install(mock.Mock(), releases.Release("0.8.1"), out_dir))
            self.assertEqual(launch.call_args.args[0], [
                sys.executable, "-m", "lexifluent.linux_updater", str(os.getpid()), str(out_dir), "nl",
            ])
            self.assertEqual(launch.call_args.kwargs["cwd"], root)
            self.assertTrue(launch.call_args.kwargs["start_new_session"])

    def test_desktop_update_opens_instructions_for_source_archive(self) -> None:
        """Keep the desktop open when the source has no Git checkout to update."""

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "update.cmd").touch()
            (root / "lexifluent").mkdir()
            (root / "lexifluent/linux_updater.py").touch()
            release = releases.Release("0.8.1")
            for platform in ("win32", "linux"):
                with (
                    self.subTest(platform=platform),
                    mock.patch.object(library_updates.cfg, "PROJECT_DIR", root),
                    mock.patch.object(library_updates.sys, "platform", platform),
                    mock.patch.object(library_updates.QtGui.QDesktopServices, "openUrl") as open_url,
                ):
                    self.assertFalse(library_updates.offer_install(mock.Mock(), release, root))
                    self.assertEqual(open_url.call_args.args[0].toString(), release.url)
