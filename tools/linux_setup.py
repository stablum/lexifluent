"""Choose Linux components and provision their system dependencies."""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import NamedTuple
from urllib import request

from lexifluent import cfg
from lexifluent import yield_files


class Packages(NamedTuple):
    """Map components to one distro family, e.g. Qt's XCB libraries on Debian."""

    manager: str
    query: tuple[str, ...]
    qt: tuple[str, ...]
    ffmpeg: str = "ffmpeg"

    def missing(self, names: list[str]) -> list[str]:
        """Skip packages already installed, e.g. libraries supplied by the desktop."""
        missing = []
        for name in names:
            result = subprocess.run([*self.query, name], capture_output=True, text=True, check=False)
            installed = result.returncode == 0
            if self.manager == "apt-get":
                installed = installed and result.stdout == "installed"
            if not installed:
                missing.append(name)
        return missing


_DISTROS = {
    "debian": Packages(
        "apt-get", ("dpkg-query", "-W", "-f=${db:Status-Status}"),
        ("libegl1", "libgl1", "libxkbcommon0", "libxkbcommon-x11-0", "libxcb-icccm4",
         "libxcb-keysyms1", "libxcb-xkb1", "libxcb-cursor0", "libpulse0", "libfontconfig1",
         "libva-drm2", "libva-x11-2", "gnome-keyring", "dbus-user-session"),
    ),
    "fedora": Packages(
        "dnf", ("rpm", "-q"),
        ("libglvnd-egl", "libglvnd-glx", "libxkbcommon", "libxkbcommon-x11", "xcb-util-wm",
         "xcb-util-keysyms", "xcb-util-cursor", "pulseaudio-libs", "fontconfig", "libva",
         "gnome-keyring", "dbus-daemon"),
        "ffmpeg-free",
    ),
    "arch": Packages(
        "pacman", ("pacman", "-Q"),
        ("libglvnd", "libxkbcommon", "libxkbcommon-x11", "xcb-util-wm", "xcb-util-keysyms",
         "xcb-util-cursor", "libpulse", "fontconfig", "libva", "gnome-keyring", "dbus"),
    ),
}
_VIDEO = {"ffmpeg": ("ffmpeg", "ffprobe"), "mpv": ("mpv",)}
_SYSTEM = ("desktop_libs", *_VIDEO)
_COMPONENTS = (*_SYSTEM, "deno", "shortcut")
_MIN_JS = {"deno": (2, 3, 0), "node": (22, 0, 0)}  # Required by the locked yt-dlp.


def distro() -> Packages | None:
    """Read the distribution ID and family, e.g. Ubuntu uses Debian packages."""
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        return None
    for name in (info["ID"], *info.get("ID_LIKE", "").split()):
        family = _DISTROS.get(name)
        if family and shutil.which(family.manager):
            return family
    return None


def receipt() -> Path:
    """Keep Linux choices beside the installed Python options for this checkout."""
    path = cfg.install_receipt()
    return path.with_name(path.name.replace(".install-options.json", ".linux.install-options.json"))


def _menu(args: argparse.Namespace, saved: dict[str, bool], system_available: bool) -> dict[str, bool] | None:
    """Toggle components in any terminal and commit choices only on Enter."""
    rows = (
        ("piper", "Piper · local practice voices"),
        ("whisper", "Whisper · local audio transcription"),
        ("desktop_libs", "Qt and desktop keyring libraries"),
        ("ffmpeg", "FFmpeg · audio and video processing"),
        ("mpv", "mpv · playback with clickable subtitles"),
        ("deno", "Deno · YouTube downloads if no supported runtime is found"),
        ("shortcut", "App icon and shortcuts · menu, desktop or Chromebook Launcher"),
        ("zonos", "ZONOS3-Mini · local voices, requires C/C++ build tools and Rust"),
    )
    modes = ("none", "auto", "cpu", "cuda")
    components = {**saved, "shortcut": args.desktop}
    for key in _SYSTEM:
        if not system_available:
            components[key] = False

    print("\nLexifluent setup includes Python and the desktop app.")
    if not system_available:
        print("Install Qt, keyring, FFmpeg and mpv through your distribution's package manager.")
    while True:
        print()
        for idx, (key, label) in enumerate(rows, 1):
            if key == "whisper":
                mark = "Off" if args.whisper == "none" else args.whisper.upper()
            elif key in _SYSTEM and not system_available:
                mark = "Manual"
            else:
                checked = vars(args)[key] if key in {"piper", "zonos"} else components[key]
                mark = "x" if checked else " "
            print(f"  {idx}. [{mark:^6}] {label}")
        try:
            answer = input("Enter installs the selection. Type a number to change it, or Q to cancel. ").strip().lower()
        except EOFError:
            return None
        if not answer:
            args.desktop = components["shortcut"]
            return components
        if answer == "q":
            return None
        if len(answer) == 1 and answer in "12345678":
            key = rows[int(answer) - 1][0]
            if key == "whisper":
                args.whisper = modes[(modes.index(args.whisper) + 1) % len(modes)]
            elif key in {"piper", "zonos"}:
                setattr(args, key, not getattr(args, key))
            elif system_available or key not in _SYSTEM:
                components[key] = not components[key]


def supported_js() -> str | None:
    """Find a usable YouTube runtime, e.g. skip an old system Node."""
    for name in cfg.YT_DLP_JS_RUNTIMES:
        exe = shutil.which(name)
        if not exe:
            continue
        try:
            result = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        match = re.match(r"(?:deno |v)(\d+)\.(\d+)\.(\d+)", result.stdout)
        if match and tuple(map(int, match.groups())) >= _MIN_JS[name]:
            return name
    return None


def _install_deno() -> None:
    """Install the upstream release to the user's bin directory without overwriting existing tools."""
    arch = platform.machine()
    if arch not in {"x86_64", "aarch64"}:
        raise RuntimeError("Install a supported Deno or Node release for this CPU architecture.")
    target = Path.home() / ".local/bin/deno"
    if target.exists() or target.is_symlink():
        raise RuntimeError(f"Update the existing {target}, or select another supported Node runtime.")
    url = f"https://github.com/denoland/deno/releases/latest/download/deno-{arch}-unknown-linux-gnu.zip"
    print(f"Downloading Deno to {target}...", flush=True)
    with tempfile.TemporaryFile() as archive, yield_files.staged_path(target) as stage:
        with request.urlopen(url, timeout=60) as response:
            shutil.copyfileobj(response, archive)
        with zipfile.ZipFile(archive) as bundle, bundle.open("deno") as binary, stage.open("wb") as out:
            shutil.copyfileobj(binary, out)
        stage.chmod(0o755)
        subprocess.run([stage, "--version"], check=True, timeout=10)
        try:
            os.link(stage, target)
        except FileExistsError:
            if not supported_js():
                raise


def _prepare(selection: dict[str, bool], family: Packages | None, *, yes: bool) -> None:
    """Install selected prerequisites, e.g. reuse an existing FFmpeg on PATH."""
    video = {name: cmds for name, cmds in _VIDEO.items() if selection[name]}
    missing_video = [name for name, cmds in video.items() if not all(map(shutil.which, cmds))]
    if selection["desktop_libs"] or missing_video:
        if family is None:
            raise RuntimeError("Automatic system packages are unavailable here. See Linux and WSL in docs/install.md.")
        packages = list(family.qt) if selection["desktop_libs"] else []
        packages += [family.ffmpeg if name == "ffmpeg" else name for name in missing_video]
        if missing := family.missing(packages):
            _install_system(family.manager, missing, yes=yes)
        for name, cmds in video.items():
            if not all(map(shutil.which, cmds)):
                raise RuntimeError(f"{name} setup finished, but its commands are still missing from PATH: {', '.join(cmds)}.")
    if selection["deno"]:
        if runtime := supported_js():
            print(f"Using existing {runtime} for YouTube.", flush=True)
        else:
            try:
                _install_deno()
            except (OSError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
                raise RuntimeError(f"Could not install Deno: {exc}. Retry setup or install Deno or Node yourself.") from exc


def _install_system(manager: str, missing: list[str], *, yes: bool) -> None:
    """Run the native package manager with privilege only for the selected missing packages."""
    if not yes and not sys.stdin.isatty():
        raise RuntimeError("Run setup from a terminal for package confirmation, or use --install-tools --yes.")
    if not shutil.which("sudo"):
        raise RuntimeError(f"Ask your administrator to install these system packages: {', '.join(missing)}.")
    sudo = ["sudo", "-n"] if yes and not sys.stdin.isatty() else ["sudo"]
    cmd = ["pacman", "-S", "--needed"] if manager == "pacman" else [manager, "install"]
    if yes:
        cmd += ["--noconfirm" if manager == "pacman" else "-y"]
    print("System packages to install: " + ", ".join(missing), flush=True)
    try:
        if manager == "apt-get":
            subprocess.run([*sudo, manager, "update"], check=True)
        subprocess.run([*sudo, *cmd, *missing], check=True)
    except subprocess.CalledProcessError as exc:
        hint = " Refresh Arch with sudo pacman -Syu if its package database is stale." if manager == "pacman" else ""
        raise RuntimeError(f"{manager} failed (exit {exc.returncode}). Resolve the package manager error and retry.{hint}") from exc


def configure(args: argparse.Namespace, piper: bool, whisper: str, *, fresh: bool) -> dict[str, bool] | None:
    """Apply Linux setup defaults and provision components after confirmation, e.g. on first install."""
    path = receipt()
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if not isinstance(saved, dict) or any(type(value) is not bool for value in saved.values()):
        raise ValueError(f"{path} does not contain valid setup choices.")
    choices = {key: saved.get(key, True) for key in _COMPONENTS}
    args.desktop = choices["shortcut"] if args.desktop is None else args.desktop
    if not args.component_menu and not args.install_tools:
        return None

    family = distro()
    if args.component_menu:
        args.piper = (piper or fresh) if args.piper is None else args.piper
        args.whisper = args.whisper or whisper
        choices = _menu(args, choices, family is not None)
        if choices is None:
            return None
    else:
        choices = dict.fromkeys(_COMPONENTS, True) | {"shortcut": args.desktop}
    _prepare(choices, family, yes=args.yes)
    return choices
