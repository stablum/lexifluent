"""Exercise stable version checks and opt-in checkout upgrades."""

from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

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
        self.assertEqual(release.url, releases.REPOSITORY + "/tree/0.7.100#first-launch-and-updates")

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
