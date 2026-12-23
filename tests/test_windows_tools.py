"""Verify Windows tool setup without modifying installed programs."""

import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

from lexifluent import app
from lexifluent import cfg
from lexifluent import mpv_process
from lexifluent import windows_mpv
from lexifluent import windows_tools


class ToolTests(unittest.TestCase):
    """Keep package selection independent of the test host, e.g. Linux CI."""

    def setUp(self) -> None:
        """Isolate discovery and execution, e.g. CI never updates the host's WinGet packages."""

        self._commands = {}
        self._run = self.enterContext(mock.patch.object(windows_tools.proc, "run"))
        self._run.return_value.returncode = 0
        self.enterContext(mock.patch.object(shutil, "which", side_effect=self._which))
        self._outside = self.enterContext(mock.patch.object(windows_tools, "_outside_path", return_value=None))
        self._refresh = self.enterContext(mock.patch.object(windows_tools, "refresh_path"))
        self._persist = self.enterContext(mock.patch.object(windows_tools, "_persist"))
        self._probe_mpv = self.enterContext(mock.patch.object(windows_tools.mpv_process, "run"))
        self._arch = self.enterContext(mock.patch.object(windows_mpv, "architecture", return_value=None))
        self.enterContext(mock.patch.object(mpv_process, "managed_exe", return_value=None))

    def _which(self, name: str) -> str | None:
        """Expose a mock PATH entry, e.g. mpv.exe when the setup runs on Windows."""

        return self._commands.get(name.removesuffix(".exe"))

    def test_scoop_preferred_and_adds_extras(self) -> None:
        """A missing mpv needs extras while unrelated manual installs stay untouched."""

        self._commands.update(scoop="scoop", winget="winget", uv="uv", ffmpeg="ffmpeg", deno="deno")

        def execute(cmd, **kwargs):
            """Expose mpv only after installation, e.g. through a new shim."""

            if cmd[1] == "install":
                self._commands.update(mpv="mpv", ffprobe="ffprobe")
            return subprocess.CompletedProcess(cmd, 0, stdout="main\n")

        self._run.side_effect = execute
        windows_tools.install()
        self.assertEqual([call.args[0] for call in self._run.call_args_list], [
            ["scoop", "bucket", "list"], ["scoop", "bucket", "add", "extras"],
            ["scoop", "install", "mpv"],
        ])

    def test_mixed_installers(self) -> None:
        """Upgrade each proven owner, e.g. an external mpv beside Scoop FFmpeg and WinGet uv."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scoop = root / "scoop"
            shims = scoop / "shims"
            shims.mkdir(parents=True)
            package = scoop / "apps/ffmpeg/current"
            package.mkdir(parents=True)
            (package / "install.json").write_text('{"bucket":"main"}')
            (shims / "ffmpeg.shim").write_text(f'path = "{package / "bin/ffmpeg.exe"}"')
            uv = root / "WinGet/Packages/astral-sh.uv_Microsoft.Winget.Source_123/uv.exe"
            self._commands.update(scoop=str(shims / "scoop.cmd"), winget="winget", mpv="manual/mpv.exe",
                                  ffmpeg=str(shims / "ffmpeg.exe"), ffprobe="ffprobe", uv=str(uv))
            plan = windows_tools._plan()
            self.assertEqual(plan, [
                ("update", ("winget", "astral-sh.uv", False)),
                ("update", ("scoop", "ffmpeg", False)),
                ("install", ("scoop", "deno", False)),
            ])

    def test_winget_current_package_does_not_skip_deno(self) -> None:
        """Use upgrade for existing WinGet packages and install only missing Deno."""

        self._commands.update(winget="winget", uv="manual/uv.exe", ffmpeg="manual/ffmpeg.exe",
                              mpv="WinGet/Packages/shinchiro.mpv_Microsoft.Winget.Source_123/mpv.exe", ffprobe="ffprobe")
        current = 0x8A15002B - 2**32  # WinGet reports no applicable update.
        self._run.side_effect = [subprocess.CompletedProcess([], code) for code in (current, 0)]
        self._refresh.side_effect = lambda: self._commands.update(deno="deno") if self._run.called else None
        windows_tools.install()
        self.assertEqual([call.args[0] for call in self._run.call_args_list], [
            ["winget", "upgrade", "--source", "winget", "--exact", "--id", "shinchiro.mpv"],
            ["winget", "install", "--source", "winget", "--exact", "--id", "DenoLand.Deno"],
        ])

    def test_winget_failure_names_the_package(self) -> None:
        """Report a real package error, e.g. an offline source."""

        self._commands.update(winget="winget.exe", uv=str(Path.home() / ".local/bin/uv.exe"))
        self._run.return_value.returncode = 1
        with self.assertRaisesRegex(RuntimeError, "Gyan.FFmpeg"):
            windows_tools.install()

    def test_existing_manager_unavailable(self) -> None:
        """A missing WinGet client never pushes an existing mpv installation onto Scoop."""

        self._commands.update(scoop="scoop", uv="uv", ffmpeg="ffmpeg", ffprobe="ffprobe", deno="deno",
                              mpv="WinGet/Packages/shinchiro.mpv_Microsoft.Winget.Source_123/mpv.exe")
        windows_tools.install()
        self._run.assert_not_called()

    def test_chocolatey_and_held_scoop(self) -> None:
        """Respect a Scoop hold and a separate Chocolatey package receipt."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mpv = root / "apps/mpv/current"
            mpv.mkdir(parents=True)
            (mpv / "install.json").write_text('{"hold":true}')
            deno = root / "lib/deno"
            deno.mkdir(parents=True)
            (deno / "deno.nuspec").touch()
            self._commands.update(scoop="scoop", winget="winget", choco="choco", uv="uv", ffmpeg="ffmpeg",
                                  ffprobe="ffprobe", mpv=str(mpv / "mpv.exe"), deno=str(root / "bin/deno.exe"))
            with mock.patch.object(os, "environ", dict(os.environ, SCOOP=tmp, ChocolateyInstall=tmp)):
                windows_tools.install()
            self._run.assert_called_once_with(["choco", "upgrade", "deno", "--fail-on-not-installed", "-y"],
                                              silence_seconds=None)

    def test_no_manager(self) -> None:
        """Suggest a concrete remedy, e.g. App Installer on a minimal Windows PC."""

        with self.assertRaisesRegex(RuntimeError, "WinGet"):
            windows_tools.install()

    def test_manual_tools_need_no_manager(self) -> None:
        """Keep all standalone binaries, e.g. a user-provided portable Deno."""

        self._commands.update(uv="uv", ffmpeg="ffmpeg", ffprobe="ffprobe", mpv="mpv", deno="deno")
        windows_tools.install()
        self._run.assert_not_called()
        self._probe_mpv.assert_called_once_with(["--no-config", "--version"], probe=True)

    def test_no_avx2_provisions_standard_mpv_before_package_updates(self) -> None:
        """Repair an old CPU even if an existing optimized player appears on PATH."""

        self._arch.return_value = "x86_64"
        self._commands.update(mpv="mpv")
        stages = mock.Mock()
        stages.update.side_effect = RuntimeError("Deno setup failed")
        with (
            mock.patch.object(windows_mpv, "needs_baseline", return_value=True),
            mock.patch.object(windows_mpv, "install", stages.mpv),
            mock.patch.object(windows_tools, "_install_packages", stages.update),
        ):
            with self.assertRaisesRegex(RuntimeError, "Deno setup failed"):
                windows_tools.install(("mpv", "deno"))
        self.assertEqual(stages.mock_calls, [mock.call.mpv("x86_64"), mock.call.update(("deno",))])
        self._probe_mpv.assert_not_called()
        self._run.assert_not_called()

    def test_arm64_without_mpv_needs_no_package_manager(self) -> None:
        """Fetch the native build when neither WinGet nor Scoop is installed."""

        self._arch.return_value = "aarch64"
        with mock.patch.object(windows_mpv, "install") as install:
            windows_tools.install(("mpv",))
        install.assert_called_once_with("aarch64")
        self._run.assert_not_called()

    def test_failed_external_probe_provisions_standard_mpv(self) -> None:
        """Recover from an unusable external player, e.g. a missing runtime DLL."""

        self._arch.return_value = "x86_64"
        self._commands["mpv"] = "manual/mpv.exe"
        with (
            mock.patch.object(windows_mpv, "needs_baseline", return_value=False),
            mock.patch.object(windows_mpv, "install") as install,
        ):
            windows_tools.install(("mpv",))
            install.assert_not_called()
            self._probe_mpv.side_effect = RuntimeError("mpv stopped with 0xC000001D")
            windows_tools.install(("mpv",))
        install.assert_called_once_with("x86_64")
        self._run.assert_not_called()

    def test_only_selected_tools_are_required_and_installed(self) -> None:
        """Installing Deno alone should work even if all other tools are absent."""

        self._commands["winget"] = "winget"

        def finish(cmd, **kwargs):
            """Expose Deno after its own installer completes."""

            self._commands["deno"] = "deno"
            return subprocess.CompletedProcess(cmd, 0)

        self._run.side_effect = finish
        windows_tools.install(("deno",))
        self._run.assert_called_once_with(
            ["winget", "install", "--source", "winget", "--exact", "--id", "DenoLand.Deno"],
            check=False, silence_seconds=None,
        )
        self._probe_mpv.assert_not_called()

    def test_partial_or_stale_install_is_protected(self) -> None:
        """Stop before installing over ffprobe or adding an invalid registry hint."""

        self._commands.update(scoop="scoop", uv="uv", ffprobe="ffprobe")
        with self.assertRaisesRegex(RuntimeError, "ffprobe"):
            windows_tools.install()
        self._commands.update(ffmpeg="ffmpeg")
        self._outside.return_value = "portable/mpv.exe"
        with self.assertRaisesRegex(RuntimeError, "mpv.exe"):
            windows_tools.install()
        self._run.assert_not_called()
        self._persist.assert_not_called()

    def test_repair_existing_mpv(self) -> None:
        """A real mpv outside PATH should become available without any package install."""

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "My Player"
            folder.mkdir()
            mpv = folder / "mpv.exe"
            mpv.touch()
            self._commands.update(scoop="scoop", uv="uv", ffmpeg="ffmpeg", ffprobe="ffprobe", deno="deno")
            self._outside.return_value = mpv

            def which(name):
                """Look up mpv in the current process only, e.g. before reopening a terminal."""

                if name in {"mpv", "mpv.exe"} and str(folder) in os.get_exec_path():
                    return str(mpv)
                return self._which(name)

            env = dict(os.environ, PATH="original")
            with mock.patch.object(os, "environ", env), mock.patch.object(shutil, "which", side_effect=which):
                windows_tools.install()
                windows_tools.install()
                self.assertEqual(os.get_exec_path(), ["original", str(folder)])
            self._persist.assert_called_once_with(mpv)
            self._run.assert_not_called()

    def test_registry_hints_must_resolve_to_the_requested_file(self) -> None:
        """Read a quoted icon, App Paths command or installation directory without running it."""

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Media Player"
            folder.mkdir()
            exe = folder / "mpv.exe"
            exe.touch()
            for entry in ({"InstallLocation": tmp, "DisplayIcon": f'"{exe}",0'},
                          {"AppPath": f'"{exe}" "%1"'}, {"UninstallString": f'"{folder / "remove.exe"}" /S'}):
                self.assertEqual(windows_tools._registered_exe("mpv", entry), exe)
            self.assertIsNone(windows_tools._registered_exe("deno", {"DisplayIcon": str(exe)}))

    def test_new_ffmpeg_folder_also_exposes_ffprobe(self) -> None:
        """Repair a missing PATH after WinGet extracts both binaries to the same folder."""

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("ffmpeg.exe", "ffprobe.exe"):
                (folder / name).touch()
            self._commands.update(winget="winget", uv="uv", mpv="mpv", deno="deno")
            self._outside.side_effect = lambda name: folder / f"{name}.exe" if self._run.called else None

            def which(name):
                """Model the Windows lookup after the new folder becomes visible."""

                if name in ("ffmpeg", "ffprobe") and str(folder) in os.get_exec_path():
                    return str(folder / f"{name}.exe")
                return self._which(name)

            with mock.patch.object(os, "environ", dict(os.environ, PATH="original")), mock.patch.object(
                shutil, "which", side_effect=which,
            ):
                windows_tools.install()
            self._persist.assert_called_once_with(folder / "ffmpeg.exe")
            self.assertEqual(self._run.call_count, 1)

    def test_standalone(self) -> None:
        """Allow installation without a URL, e.g. from install-tools.cmd."""

        with (
            mock.patch.object(sys, "argv", ["lexifluent_cli.py", "--install-tools"]),
            mock.patch.object(windows_tools, "install") as install,
            mock.patch.object(app.pipeline, "resolve_output_dir") as output,
        ):
            self.assertEqual(app.main(), 0)
        install.assert_called_once()
        output.assert_not_called()


class ManagedMpvTests(unittest.TestCase):
    """Keep downloads staged until the installer has a working player."""

    def test_update_reuses_verified_player_and_preserves_it_on_failure(self) -> None:
        """Reject a corrupt download or failed playback probe before switching builds."""

        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("mpv.exe", b"fixture")
        data = archive.getvalue()
        sha256 = hashlib.sha256(data).hexdigest()

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(mpv_process, "run") as run,
            mock.patch.object(windows_mpv.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(data)) as get,
            mock.patch.dict(windows_mpv._SHA256, {"x86_64": sha256}),
        ):
            root = Path(tmp) / "mpv"
            with mock.patch.object(mpv_process, "managed_root", return_value=root):
                windows_mpv.install("x86_64")
                exe = mpv_process.managed_exe()
                self.assertEqual(exe.read_bytes(), b"fixture")
                self.assertIn("--frames=1", run.call_args.args[0])

                windows_mpv.install("x86_64")
                self.assertEqual(run.call_args.kwargs["exe"], exe)
                self.assertEqual(get.call_count, 1)

                with mock.patch.object(windows_mpv, "_RELEASE", "9.0.0"):
                    with mock.patch.dict(windows_mpv._SHA256, {"x86_64": "0" * 64}):
                        with self.assertRaisesRegex(RuntimeError, "SHA-256"):
                            windows_mpv.install("x86_64")
                    run.side_effect = RuntimeError("probe failed")
                    with self.assertRaisesRegex(RuntimeError, "probe failed"):
                        windows_mpv.install("x86_64")
                self.assertEqual(mpv_process.managed_exe(), exe)
                self.assertEqual(list(root.glob("setup-*")), [])


class UpdateTests(unittest.TestCase):
    """Run the actual update script, e.g. when origin contains a newer installer."""

    @unittest.skipUnless(os.name == "nt" and shutil.which("git"), "Windows Git checkout")
    def test_update_pulls_before_installing(self) -> None:
        """Use a local origin and a harmless installer to check update and dirty-tree refusal."""

        with tempfile.TemporaryDirectory() as tmp:
            origin = Path(tmp) / "origin"
            checkout = Path(tmp) / "local checkout"
            origin.mkdir()

            def git(*args: str) -> None:
                """Keep test commits local, e.g. no GitHub credentials or user identity needed."""

                config = ["-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false"]
                result = subprocess.run(["git", *config, *args], cwd=origin, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)

            git("init", "-b", "main")
            for version in ("first", "second"):
                shutil.copyfile(cfg.PROJECT_DIR / "update.cmd", origin / "update.cmd")
                (origin / "install.cmd").write_text(
                    f"@if defined LEXIFLUENT_TEST_INSTALL_FAIL exit /b 27\n@echo {version} %*>result.txt\nexit /b 0\n"
                )
                git("add", ".")
                git("commit", "-m", version)
                if version == "first":
                    git("clone", "--no-hardlinks", str(origin), str(checkout))
            # Some shells set NoDefaultCurrentDirectoryInExePath, which hides bare script names.
            cmd = ["cmd.exe", "/d", "/c", r".\update.cmd"]
            result = subprocess.run(cmd, cwd=checkout, input=b"x", capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((checkout / "result.txt").read_text().strip(), "second --refresh-tools")
            self.assertIn(b"Open launch.cmd", result.stdout)

            app_cmd = [*cmd, "--from-app"]
            result = subprocess.run(app_cmd, cwd=checkout, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn(b"Open launch.cmd", result.stdout)
            self.assertNotIn(b"Press any key", result.stdout)

            fail_env = os.environ | {"LEXIFLUENT_TEST_INSTALL_FAIL": "1"}
            result = subprocess.run(app_cmd, cwd=checkout, env=fail_env, capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

            (checkout / "install.cmd").write_text("@echo unexpected>result.txt\n")
            result = subprocess.run(app_cmd, cwd=checkout, input=b"x", capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((checkout / "result.txt").read_text().strip(), "second --refresh-tools")
