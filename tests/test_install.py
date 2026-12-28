"""Verify that installed engines are opt-in and cloud exercises run in the base environment."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtGui

from tools import desktop
from tools import install
from tools import linux_setup
from lexifluent import language_pairs
from lexifluent import ai_profiles
from lexifluent import cfg
from lexifluent import listening_tts
from lexifluent import pipeline
from lexifluent import practice
from lexifluent import practice_generate
from lexifluent import sound_pairs


class InstallationTests(unittest.TestCase):
    """Exercise upgrades and cloud fallback without downloading optional engines."""

    def test_shortcut_icons(self) -> None:
        """Check both launcher formats, e.g. prevent a pythonw icon after upgrades."""
        paths = {"venv_dir": cfg.PROJECT_DIR / ".venv"}
        self.assertTrue(cfg.APP_LOGO.is_file())
        icon = cfg.APP_LOGO.with_suffix(".ico")
        self.assertTrue(icon.is_file())
        with mock.patch.object(desktop, "os") as system, mock.patch.object(subprocess, "run") as run:
            system.name, system.environ = "nt", {}
            desktop.register(paths)
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["LEXIFLUENT_SHORTCUT_ICON"], f"{icon},0")
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, XDG_DATA_HOME=tmp),
            mock.patch.object(desktop, "os") as system,
            mock.patch.object(desktop, "_desktop_dir", return_value=None),
        ):
            system.name, system.environ = "posix", {}
            desktop.register(paths)
            entry = Path(tmp, "applications/lexifluent.desktop").read_text(encoding="utf-8")
            png = Path(tmp, "icons/hicolor/256x256/apps/lexifluent.png")
            # A theme name stays blank until the next login if this folder is new.
            icon_value = str(png).replace("\\", "\\\\")
            self.assertIn(f"Icon={icon_value}", entry.splitlines())
            self.assertLessEqual(png.stat().st_size, 1_048_576)  # ChromeOS Garcon limit.
            image = QtGui.QImage.fromData(png.read_bytes(), "PNG")
            self.assertEqual((image.width(), image.height()), (256, 256))

    def test_desktop_trust(self) -> None:
        """Approve our launcher for each desktop, e.g. after a power cut damaged the stored flags."""
        ok, damaged, unsupported = (
            subprocess.CompletedProcess([], int(bool(error)), "", error)
            for error in ("", "gio: Unable to set metadata key\n", "gio: Setting attribute metadata::trust not supported\n")
        )
        cases = dict(saved=([ok] * 3, 0, True), repaired=([damaged] * 3 + [ok] * 3, 1, True),
                     unsupported=([unsupported] * 3, 0, False), broken=([damaged] * 6, 1, False))
        for name, (results, waits, refreshed) in cases.items():
            with (
                self.subTest(name),
                tempfile.TemporaryDirectory() as tmp,
                mock.patch.object(desktop.shutil, "which", return_value="/usr/bin/gio"),
                mock.patch.object(desktop.subprocess, "run", side_effect=results) as run,
                mock.patch.object(desktop.time, "sleep") as sleep,
            ):
                launcher = Path(tmp, "lexifluent.desktop")
                launcher.write_bytes(b"[Desktop Entry]\n")
                os.utime(launcher, (0, 0))
                desktop._trust(launcher)
                self.assertEqual(run.call_count, len(results))
                self.assertEqual(sleep.call_count, waits)
                self.assertEqual(launcher.stat().st_mtime > 0, refreshed)  # Prompts the desktop to redraw.
                flags = dict(call.args[0][-2:] for call in run.call_args_list)
                self.assertEqual(flags, {
                    "metadata::trust": "true", "metadata::trusted": "true",
                    "metadata::xfce-exe-checksum": hashlib.sha256(launcher.read_bytes()).hexdigest(),
                })

    @unittest.skipUnless(sys.platform == "linux", "Linux desktop permissions")
    def test_linux_shortcut_refresh(self) -> None:
        """Upgrade a menu-only install, e.g. on a localized Lubuntu desktop."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(HOME=tmp, PATH=tmp, XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=tmp, UV_PROJECT_ENVIRONMENT=tmp + "/venv")
            menu = home / "applications/lexifluent.desktop"
            icon = home / "icons/hicolor/256x256/apps/lexifluent.png"
            launcher = home / "Mijn bureaublad" / menu.name
            config = home / "user-dirs.dirs"
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(install.upgrade_checkout, "advance", return_value=False),
                mock.patch.object(install, "_sync", return_value=0),
                mock.patch.object(desktop, "check_runtime"),
            ):
                args = ["--linux-setup", "--update", "--no-piper", "--whisper", "none"]
                config.write_text('XDG_DESKTOP_DIR="$HOME/"\n')
                self.assertEqual(install.main(args), 0)
                self.assertTrue(menu.exists())
                self.assertEqual(icon.read_bytes(), cfg.LAUNCHER_ICON.read_bytes())
                self.assertFalse((home / menu.name).exists())
                icon.write_bytes(b"obsolete")
                config.write_text('XDG_DESKTOP_DIR="$HOME/Mijn bureaublad"\n')
                gio, trusted = home / "gio", home / "trusted"
                gio.write_text('#!/bin/sh\necho "$4 $5" >> "$HOME/trusted"\n')
                gio.chmod(0o700)
                self.assertEqual(install.main(args), 0)
                self.assertIn(f"{launcher} metadata::trust", trusted.read_text().splitlines())
                trusted.unlink()
                self.assertEqual(icon.read_bytes(), cfg.LAUNCHER_ICON.read_bytes())
                self.assertEqual(launcher.read_bytes(), menu.read_bytes())
                self.assertIn(f"Icon={icon}", launcher.read_text().splitlines())
                self.assertTrue(os.access(launcher, os.X_OK))
                launcher.write_text("obsolete")
                launcher.chmod(0o600)
                icon.unlink()
                self.assertEqual(install.main([*args, "--no-desktop"]), 0)
                self.assertFalse(icon.exists())
                self.assertEqual(launcher.read_text(), "obsolete")
                self.assertFalse(trusted.exists())  # Never approve a file we did not write.
                helper = home / "xdg-user-dir"
                helper.write_text('#!/bin/sh\necho "$HOME/Mijn bureaublad"\n')
                helper.chmod(0o700)
                config.unlink()
                self.assertEqual(install.main([*args, "--desktop"]), 0)
                self.assertEqual(icon.read_bytes(), cfg.LAUNCHER_ICON.read_bytes())
                self.assertEqual(launcher.read_bytes(), menu.read_bytes())
                self.assertTrue(os.access(launcher, os.X_OK))

    def test_linux_menu_commits_only_confirmed_choices(self) -> None:
        """Cancel without syncing, then install and reuse an explicit selection on a clean environment."""
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {"UV_PROJECT_ENVIRONMENT": str(Path(tmp) / "venv")}),
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(linux_setup, "distro", return_value=linux_setup._DISTROS["debian"]),
            mock.patch.object(linux_setup, "supported_js", return_value="deno"),
            mock.patch.object(linux_setup, "_prepare") as prepare,
            mock.patch.object(install.Options, "sync", return_value=0) as sync,
            mock.patch.object(install.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run,
            mock.patch("builtins.input", side_effect=["1", "q", "1", "2", "2", "5", "7", "8", ""]),
        ):
            args = ["--linux-setup", "--component-menu"]
            self.assertEqual(install.main(args), 0)
            prepare.assert_not_called()
            sync.assert_not_called()
            run.assert_not_called()
            self.assertFalse(linux_setup.receipt().exists())
            self.assertEqual(install.main(args), 0)
            choice = json.loads(linux_setup.receipt().read_text(encoding="utf-8"))
            self.assertEqual(choice, dict(desktop_libs=True, ffmpeg=True, mpv=False, deno=True, shortcut=False))
            self.assertEqual(json.loads(cfg.install_receipt().read_text(encoding="utf-8")),
                             dict(piper=False, whisper="cpu"))
            self.assertEqual(prepare.call_args.args[0], choice)
            self.assertEqual(run.call_args.args[0][1:], ["-m", "lexifluent.zonos_install"])
            with mock.patch.object(desktop, "register") as register:
                self.assertEqual(install.main(["--linux-setup"]), 0)
                register.assert_not_called()
            self.assertEqual(prepare.call_count, 1)
            self.assertEqual(run.call_count, 1)

    def test_linux_packages_reuse_tools_and_dont_switch_package_managers(self) -> None:
        """Leave existing media tools in place and use the owning distro for missing ones."""
        choice = dict(desktop_libs=False, ffmpeg=True, mpv=True, deno=True, shortcut=True)
        with (
            mock.patch.object(linux_setup.platform, "freedesktop_os_release",
                              return_value={"ID": "ubuntu", "ID_LIKE": "debian"}),
            mock.patch.object(linux_setup.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}"),
            mock.patch.object(linux_setup, "supported_js", return_value="node"),
            mock.patch.object(linux_setup, "_install_system") as install_system,
            mock.patch.object(linux_setup, "_install_deno") as install_deno,
        ):
            family = linux_setup.distro()
            self.assertEqual(family.manager, "apt-get")
            linux_setup._prepare(choice, family, yes=True)
            install_system.assert_not_called()
            install_deno.assert_not_called()
        with (
            mock.patch.object(linux_setup.shutil, "which", side_effect=[None, "/usr/bin/mpv", "/usr/bin/ffmpeg", "/usr/bin/ffprobe", "/usr/bin/mpv"]),
            mock.patch.object(linux_setup.Packages, "missing", return_value=["ffmpeg"]) as missing,
            mock.patch.object(linux_setup, "_install_system") as install_system,
        ):
            linux_setup._prepare(choice | {"deno": False}, family, yes=True)
            missing.assert_called_once_with(["ffmpeg"])
            install_system.assert_called_once_with("apt-get", ["ffmpeg"], yes=True)

    @unittest.skipUnless(sys.platform == "linux" and os.getuid() != 0, "Linux user installer")
    def test_linux_setup_preflight(self) -> None:
        """Check Chromebook container boundaries before uv can download anything, e.g. ARM64 Bookworm."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            commands = {
                "uname": 'echo "$CPU"',
                "getconf": 'case "$1" in LONG_BIT) echo "$BITS" ;; GNU_LIBC_VERSION) echo "glibc $LIBC" ;; esac',
                "uv": 'echo "called uv"',
            }
            for name, body in commands.items():
                stub = root / name
                stub.write_text(f"#!/bin/sh\n{body}\n")
                stub.chmod(0o700)
            cases = (
                ("x86_64", "64", "2.33", ".venv", "glibc 2.34"),
                ("x86_64", "64", "2.36", ".venv", ""),
                ("aarch64", "64", "2.36", ".venv", "Debian 13"),
                ("aarch64", "64", "2.39", ".venv", ""),
                ("aarch64", "32", "2.41", ".venv", "64-bit Linux"),
                ("armv7l", "32", "2.41", ".venv", "64-bit Linux"),
                ("x86_64", "64", "2.41", "/mnt/chromeos/MyFiles/Lexi/.venv", "Linux files"),
            )
            for arch, bits, libc, venv, error in cases:
                with self.subTest(arch=arch, bits=bits, libc=libc, venv=venv):
                    env = dict(HOME=tmp, PATH=f"{tmp}:/usr/bin:/bin", UV_PROJECT_ENVIRONMENT=venv,
                               CPU=arch, BITS=bits, LIBC=libc)
                    result = subprocess.run(["sh", "install.sh"], cwd=cfg.PROJECT_DIR, env=env,
                                            capture_output=True, text=True, timeout=10)
                    output = result.stdout + result.stderr
                    self.assertEqual(result.returncode, int(bool(error)), output)
                    self.assertEqual("called uv" in output, not error, output)
                    if error:
                        self.assertIn(error, output)

    @unittest.skipUnless(sys.platform == "linux", "Linux desktop launcher")
    def test_linux_launcher_reports_missing_environment(self) -> None:
        """Leave actionable startup logs, e.g. after the checkout environment is removed."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = os.environ | {"XDG_STATE_HOME": tmp, "UV_PROJECT_ENVIRONMENT": str(root / "no environment")}
            result = subprocess.run(["sh", cfg.PROJECT_DIR / "launch.sh", "--check-startup"], cwd=root,
                                    env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("Run ./install.sh", (root / "lexifluent/logs/startup.log").read_text(encoding="utf-8"))

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
    def test_windows_setup_confirms_choices_before_persisting_them(self) -> None:
        """Drive the console menu without installers, e.g. cancel after toggling Piper."""

        script = r"""
        $ErrorActionPreference = 'Stop'
        . .\tools\windows-setup.ps1
        function Clear-Host {}
        function Read-LexifluentSetupKey { $keys.Dequeue() }
        $paths = Get-LexifluentSetupPaths
        $keys = [Collections.Generic.Queue[string]]::new([string[]]@('Spacebar', 'Escape'))
        if (Show-LexifluentSetup $paths) { throw 'Cancel returned a selection' }
        if (Test-Path -LiteralPath $paths.Windows) { throw 'Cancel wrote preferences' }
        $keys = [Collections.Generic.Queue[string]]::new([string[]]@(
            'Spacebar', 'DownArrow', 'RightArrow', 'RightArrow', 'DownArrow', 'Spacebar',
            'DownArrow', 'DownArrow', 'Spacebar', 'DownArrow', 'Spacebar', 'DownArrow',
            'Spacebar', 'DownArrow', 'Enter'
        ))
        $selection = Show-LexifluentSetup $paths
        if ($selection.piper -or $selection.whisper -ne 'cpu' -or -not $selection.zonos) {
            throw 'Unexpected selection of local engines'
        }
        if ($selection.windows.shortcut -or ($selection.windows.tools -join ',') -ne 'uv,mpv') {
            throw 'Unexpected selection of Windows components'
        }
        if (Test-Path -LiteralPath $paths.Windows) { throw 'The menu wrote preferences itself' }
        Save-LexifluentWindowsSelection $paths $selection.windows
        Save-LexifluentWindowsSelection $paths $selection.windows
        $saved = Get-LexifluentWindowsSelection $paths
        if ($saved.shortcut -or ($saved.tools -join ',') -ne 'uv,mpv') {
            throw 'The updater did not recover the confirmed selection'
        }
        """
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ | {"UV_PROJECT_ENVIRONMENT": str(Path(tmp) / ".new env")}
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                cwd=cfg.PROJECT_DIR, env=env, capture_output=True, timeout=30,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(b"Install selected", result.stdout)

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
    def test_windows_uv_path(self) -> None:
        """Exercise the installer's PATH merge without editing the test user's registry."""

        script = r"""
        $ErrorActionPreference = 'Stop'
        . .\tools\windows-path.ps1
        $bin = Join-Path $env:USERPROFILE '.local\bin'
        $other = '%USERPROFILE%\Other tools;C:\Program Files\Tools'
        foreach ($raw in @('', $other, "$other;")) {
            $expected = if ($raw) { "$other;$bin" } else { $bin }
            $merged = Add-LexifluentDirectory $raw $bin
            if ($merged -cne $expected) { throw "Incorrect PATH: $merged" }
            if ((Add-LexifluentDirectory $merged $bin) -cne $merged) { throw 'Duplicate entry' }
        }
        foreach ($raw in @('%USERPROFILE%\.LOCAL\bin\', ('"' + $bin + '"'), "$other;$bin;C:\more")) {
            if ((Add-LexifluentDirectory $raw $bin) -cne $raw) { throw "Rewrote $raw" }
        }
        """
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       cwd=cfg.PROJECT_DIR, check=True)

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("uv"), "Windows installer with uv")
    def test_windows_installer_takes_the_first_of_two_uv_copies(self) -> None:
        """Run the real uv check, e.g. with both the WinGet package folder and its Links on PATH."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            first, second = root / "Packages", root / "Links"
            first.mkdir()
            second.mkdir()
            shutil.copyfile(shutil.which("uv"), first / "uv.exe")
            (second / "uv.exe").touch()  # Running this empty copy would fail.
            path = os.pathsep.join([str(first), str(second), os.environ["PATH"]])
            env = os.environ | {"PATH": path, "LOCALAPPDATA": tmp}
            cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   str(cfg.PROJECT_DIR / "install.ps1"), "--uv-only"]
            result = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            log = (root / "lexifluent/logs/install.log").read_text(encoding="utf-8-sig")
            self.assertIn(f"({first / 'uv.exe'})", log)

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop launcher")
    def test_launch_without_uv_on_path(self) -> None:
        """Check the real desktop runtime from another directory, e.g. after a fresh install."""

        with tempfile.TemporaryDirectory() as tmp:
            system = Path(os.environ["SystemRoot"]) / "System32"
            env = os.environ | {"PATH": str(system), "LOCALAPPDATA": tmp, "UV_PROJECT_ENVIRONMENT": sys.prefix}
            cmd = [str(system / "cmd.exe"), "/d", "/c", str(cfg.PROJECT_DIR / "launch.cmd"), "--check-startup"]
            result = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Desktop runtime OK", result.stdout)

    def test_windows_uses_local_app_data_when_videos_rejects_a_new_library(self) -> None:
        """Reuse the writable root after Windows reports blocked creation as a missing path."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            preferred = root / "Videos" / "lexifluent"
            fallback = root / "Local" / "lexifluent" / "data"
            explicit = root / "Selected Library"
            mkdir = type(preferred).mkdir

            def restricted_mkdir(path: Path, *args, **kwargs) -> None:
                """Simulate Controlled Folder Access blocking the configured Videos root."""

                if path == preferred:
                    raise FileNotFoundError("Windows blocked this folder")
                mkdir(path, *args, **kwargs)

            with (
                mock.patch.object(sys, "platform", "win32"),
                mock.patch.dict(os.environ, {"LOCALAPPDATA": str(root / "Local")}),
                mock.patch.multiple(cfg, DEFAULT_OUTPUT_DIR=preferred, LEGACY_OUTPUT_DIR=root / "Videos" / "old"),
            ):
                with mock.patch.object(type(preferred), "mkdir", autospec=True, side_effect=restricted_mkdir):
                    self.assertEqual(pipeline.resolve_output_dir(str(explicit)), explicit)
                    self.assertEqual(pipeline.resolve_output_dir(None), fallback)
                    self.assertTrue(fallback.is_dir())
                preferred.mkdir(parents=True)
                self.assertEqual(pipeline.resolve_output_dir(None), fallback)

    def test_new_library_uses_the_app_name_and_an_older_folder_stays_in_use(self) -> None:
        """Check the default root on both systems, e.g. after updating from before the rename."""

        videos = Path.home() / "Videos"
        self.assertEqual(cfg.DEFAULT_OUTPUT_DIR, videos / "lexifluent")
        self.assertEqual(cfg.LEGACY_OUTPUT_DIR, videos / "yt-whisper-subs")
        for platform in ("win32", "linux"):
            with self.subTest(platform=platform), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                new, old = root / "Videos" / "lexifluent", root / "Videos" / "yt-whisper-subs"
                with (
                    mock.patch.object(sys, "platform", platform),
                    mock.patch.dict(os.environ, {"LOCALAPPDATA": str(root / "Local")}),
                    mock.patch.multiple(cfg, DEFAULT_OUTPUT_DIR=new, LEGACY_OUTPUT_DIR=old),
                ):
                    self.assertEqual(pipeline.resolve_output_dir(None), new)
                    self.assertFalse(old.exists())
                    old.mkdir(parents=True)
                    self.assertEqual(pipeline.resolve_output_dir(None), old)

    def test_auto_whisper_saves_only_the_verified_choice(self):
        """Cover no GPU, working CUDA, and a driver that fails the PyTorch check."""

        for results, devices in [([False], ["cpu"]), ([True, True], ["cuda"]), ([True, False], ["cuda", "cpu"])]:
            with (
                self.subTest(results=results),
                tempfile.TemporaryDirectory() as tmp,
                mock.patch.dict(os.environ, {"UV_PROJECT_ENVIRONMENT": str(Path(tmp) / "venv")}),
                mock.patch.object(install.whisper_device, "probe", side_effect=results) as probe,
                mock.patch.object(install.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run,
            ):
                self.assertEqual(install.main(["--whisper", "--piper"]), 0)
                if results[0]:
                    probe.assert_called_with(install.proc.venv_paths()["python"], verify=True)
                self.assertEqual(install.main([]), 0)
                self.assertEqual(probe.call_count, len(results))
                expected = [["--extra", "piper", "--extra", f"whisper-{d}"] for d in [*devices, devices[-1]]]
                self.assertEqual([call.args[0][-4:] for call in run.call_args_list], expected)
                self.assertEqual(cfg.whisper_device(), devices[-1])
                store = mock.Mock()
                store.setting.return_value = '{"local_device":"cuda"}'
                self.assertEqual(ai_profiles.load(store).local_device, devices[-1])

    @mock.patch.object(install.whisper_device, "probe", side_effect=AssertionError("unexpected auto-detection"))
    def test_upgrades_keep_selected_extras_and_failed_sync_keeps_settings(self, probe) -> None:
        """Piper and CPU Whisper survive a repeat install, e.g. after pulling an updated lockfile."""

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(install.proc.os.environ, {
            "UV_PROJECT_ENVIRONMENT": str(Path(tmp) / "venv"),
        }), mock.patch.object(install.subprocess, "run") as run:
            path = Path(tmp) / "venv.install-options.json"
            run.return_value = subprocess.CompletedProcess([], 0)
            self.assertEqual(install.main(["--piper", "--whisper", "cpu"]), 0)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"piper": True, "whisper": "cpu"})
            self.assertEqual(install.main([]), 0)
            self.assertEqual(run.call_args.args[0][-4:], ["--extra", "piper", "--extra", "whisper-cpu"])
            run.return_value = subprocess.CompletedProcess([], 1)
            self.assertEqual(install.main(["--no-piper", "--whisper", "cuda"]), 1)
            self.assertEqual(run.call_args.args[0][-2:], ["--extra", "whisper-cuda"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"piper": True, "whisper": "cpu"})

    @mock.patch.object(install.windows_tools, "repair_path")
    def test_installer_registers_desktop_only_after_sync(self, repair) -> None:
        """Publish a shortcut after the interpreter exists, e.g. a failed sync leaves the menu alone."""

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(install.proc.os.environ, {
            "UV_PROJECT_ENVIRONMENT": str(Path(tmp) / "venv"),
        }), mock.patch.object(install.subprocess, "run") as run, \
                mock.patch.object(desktop, "check_runtime") as check_runtime, \
                mock.patch.object(desktop, "register") as register:
            run.return_value = subprocess.CompletedProcess([], 1)
            self.assertEqual(install.main(["--desktop"]), 1)
            check_runtime.assert_not_called()
            register.assert_not_called()
            run.return_value = subprocess.CompletedProcess([], 0)
            self.assertEqual(install.main(["--desktop", "--no-desktop"]), 0)
            check_runtime.assert_not_called()
            register.assert_not_called()
            check_runtime.side_effect = RuntimeError("Qt failed")
            self.assertEqual(install.main(["--desktop"]), 1)
            register.assert_not_called()
            check_runtime.side_effect = None
            self.assertEqual(install.main(["--desktop"]), 0)
            if sys.platform == "win32":
                repair.assert_called_once()
            self.assertEqual(register.call_args.args[0]["venv_dir"], Path(tmp) / "venv")

    def test_missing_piper_runtime_does_not_download_voice_weights(self) -> None:
        """Show the install hint before network use, e.g. a default Piper preset in a hosted-only install."""

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(listening_tts.importlib.util, "find_spec", return_value=None), \
                mock.patch.object(listening_tts.urllib.request, "urlopen") as download:
            engine = listening_tts.PiperSpeech(Path(tmp), language="nl")
            with self.assertRaisesRegex(RuntimeError, "Piper is an optional engine"):
                engine.render("Hallo.", {"normal": Path(tmp) / "normal.wav"}, lambda _: None)
            download.assert_not_called()

    def test_sound_alike_uses_independent_audit_without_piper(self) -> None:
        """Generate and independently audit an auditory question in the cloud-only install."""

        row = dict(lookup_id=1, surface="kaart", meaning="card", context_json="{}", note="")
        distractors = [dict(text=word, kind="other", explanation="Compare the last sound.") for word in ("kaars", "kaas")]
        draft = dict(lookup_id=1, explanation="Listen to the last sound.", distractors=distractors)
        verdict = dict(lookup_id=1, valid=True, reason="All three words sound different.")
        responses = [{"output_text": json.dumps({"questions": [draft]})},
                     {"output_text": json.dumps({"verdicts": [verdict]})}]
        with mock.patch.object(sound_pairs.importlib.util, "find_spec", return_value=None), \
                mock.patch.object(sound_pairs.proc, "run") as native, \
                mock.patch("lexifluent.openai_client.responses_api_request", side_effect=responses) as request:
            questions = practice_generate.QuestionGenerator(pair=language_pairs.DEFAULT).generate([row], practice.Direction.SOUND)
        self.assertTrue(questions[0]["verdict"]["valid"])
        self.assertEqual(request.call_count, 2)
        native.assert_not_called()


class StandaloneInstallTests(unittest.TestCase):
    """Run an installer without its checkout, e.g. a single file from the browser or one piped from curl."""

    def setUp(self) -> None:
        """Serve the GitHub address from a local origin whose installers only report how they were called."""

        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self._root = Path(tmp.name).resolve()
        self._origin = self._root / "origin"
        self._origin.mkdir()
        self._git("init", "-b", "main")
        self._publish("first")
        downloads = self._root / "Downloads"
        downloads.mkdir()
        self._script = downloads / ("install.ps1" if os.name == "nt" else "install.sh")
        shutil.copyfile(cfg.PROJECT_DIR / self._script.name, self._script)
        self._env = os.environ | {
            "LEXIFLUENT_DIR": str(self._root / "my clone"),
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": f"url.{self._origin.as_uri()}.insteadOf",
            "GIT_CONFIG_VALUE_0": "https://github.com/stablum/lexifluent.git",
        }

    def _git(self, *args: str) -> None:
        """Commit without the developer's identity or signing key, e.g. on a build server."""

        config = ["-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", *config, *args], cwd=self._origin, check=True, capture_output=True)

    def _publish(self, version: str) -> None:
        """Commit stub installers, which exit with code 3 so that callers can check it."""

        (self._origin / "install.ps1").write_text(f'Write-Host "{version}:$args"\nexit 3\n')
        stub = f'[ -t 0 ] && echo keyboard\necho "{version}:$*"\nexit 3\n'
        (self._origin / "install.sh").write_text(stub, newline="\n")
        self._git("add", ".")
        self._git("commit", "-m", version)

    def _run(self, *cmd: str, code: int = 3, **env: str) -> str:
        """Return the output of an installation, which reaches the stub unless another code is expected."""

        result = subprocess.run(cmd, cwd=self._script.parent, env=self._env | env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=60)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        return output

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("git"), "Windows PowerShell with Git")
    def test_windows_clones_then_updates(self) -> None:
        """Install from the file, then from a terminal that has to stay open afterwards."""

        shell = ("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass")
        self.assertIn("first:--piper --whisper cpu",
                      self._run(*shell, "-File", str(self._script), "--piper", "--whisper", "cpu"))
        self._publish("second")
        piped = "Get-Content -Raw install.ps1 | Invoke-Expression; Write-Host 'still open'; exit $LASTEXITCODE"
        self.assertRegex(self._run(*shell, "-Command", piped), r"second:\s+still open")
        self._origin.rename(self._root / "offline")
        output = self._run(*shell, "-Command", piped)
        self.assertIn("Continuing with the version already there", output)
        self.assertIn("second:", output)
        (self._root / "my clone/install.ps1").unlink()
        self.assertIn("antivirus", self._run(*shell, "-File", str(self._script), code=1))

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("git"), "Windows PowerShell with Git")
    def test_windows_installs_missing_git(self) -> None:
        """Explain a missing WinGet and a refused permission dialog, then install once it is accepted."""

        script = r"""
        function Get-Command([string]$Name) { if ($Name -eq 'git.exe') { $global:hasGit } else { $hasWinget } }
        function winget { Write-Host "winget $args"; $global:hasGit = $accepted }
        foreach ($case in @($false, $false), @($true, $false), @($true, $true)) {
            $hasWinget, $accepted = $case
            Get-Content -Raw install.ps1 | Invoke-Expression
            if ($accepted) { exit $LASTEXITCODE }
            if ($LASTEXITCODE -ne 1 -or (Test-Path -LiteralPath $env:LEXIFLUENT_DIR)) { throw 'Continued without Git' }
        }
        """
        output = self._run("powershell.exe", "-NoProfile", "-Command", script)
        steps = ("Git and WinGet are missing", "winget install --source winget --exact --id Git.Git",
                 "Git was not installed. Run this again and choose Yes", "first:")
        self.assertEqual(sorted(steps, key=output.index), list(steps), output)

    @unittest.skipUnless(sys.platform == "linux" and os.getuid() != 0, "Linux user installer")
    def test_linux_clones_then_updates(self) -> None:
        """Install from the file, then through a pipe that must give the keyboard back to the menu."""

        self.assertIn("first:--piper --whisper cpu", self._run("sh", "install.sh", "--piper", "--whisper", "cpu"))
        self._publish("second")
        output = self._run("script", "-qec", "cat install.sh | sh", "/dev/null")
        self.assertRegex(output, r"keyboard\s+second:")
        self._origin.rename(self._root / "offline")
        output = self._run("sh", "-c", "cat install.sh | bash")
        self.assertIn("Continuing with the version already there", output)
        self.assertIn("second:", output)

    @unittest.skipUnless(sys.platform == "linux" and os.getuid() != 0, "Linux user installer")
    def test_linux_installs_missing_git(self) -> None:
        """Ask the package manager for Git, e.g. in a new Chromebook container."""

        tools = self._root / "bin"
        tools.mkdir()
        for name in ("bash", "cat", "dirname", "id", "ln", "sh"):
            (tools / name).symlink_to(shutil.which(name))
        (tools / "apt-get").touch(0o700)
        sudo = tools / "sudo"
        sudo.write_text(f'#!/bin/sh\necho "sudo $*"\n[ "$2" = update ] || ln -s {shutil.which("git")} {tools}/git\n')
        sudo.chmod(0o700)
        output = self._run("sh", "-c", "cat install.sh | sh", PATH=str(tools))
        self.assertIn("sudo apt-get update\nsudo apt-get install -y git\n", output)
        self.assertIn("first:", output)
