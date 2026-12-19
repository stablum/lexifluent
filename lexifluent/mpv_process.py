"""Use the same mpv executable for playback and Windows setup checks."""

import functools
import os
import re
import shutil
import subprocess
from pathlib import Path

from lexifluent import APP_NAME
from lexifluent import i18n
from lexifluent import proc

_ILLEGAL_INSTRUCTION = 0xC000001D  # Windows STATUS_ILLEGAL_INSTRUCTION.


def managed_root() -> Path:
    """Keep installed Windows players in the user's app data, e.g. beside Lexifluent logs."""

    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return local / APP_NAME / "tools" / "mpv"


def managed_exe() -> Path | None:
    """Read the installer selection, e.g. keep using the previous version during an update."""

    root = managed_root()
    try:
        name = (root / "active").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    if not re.fullmatch(r"\d+\.\d+\.\d+-(?:x86_64|aarch64)-[a-f0-9]{32}", name):
        return None
    exe = root / name / "mpv.exe"
    return exe if exe.is_file() else None


def find() -> str | None:
    """Resolve the same player for setup and playback, e.g. bypass a broken Windows PATH entry."""

    if os.name == "nt":
        if exe := managed_exe():
            return str(exe)
        # CreateProcess appends .exe to a bare name. Skip .com console wrappers.
        return shutil.which("mpv.exe")
    return shutil.which("mpv")


def require() -> str:
    """Keep the CLI's early dependency check aware of the installed Windows player."""

    if exe := find():
        return exe
    raise RuntimeError("required command not found: mpv")


@functools.lru_cache(maxsize=8)
def supports(exe: str, option: str) -> bool:
    """Test an optional flag once per player, e.g. secondary ASS styling on Lubuntu."""

    try:
        result = subprocess.run(
            [exe, "--no-config", option, "--version"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def run(args: list[str | Path], *, probe: bool = False, exe: str | Path | None = None) -> None:
    """Launch a visible player or run a hidden version check during setup."""

    exe = exe or find() or "mpv"
    try:
        proc.run(
            [exe, *args],
            window=proc.ChildWindow.HIDDEN if probe else proc.ChildWindow.VISIBLE,
            silence_seconds=None,
            timeout=45 if probe else None,
        )
    except proc.CommandFailed as exc:
        if (exc.returncode & 0xFFFFFFFF) != _ILLEGAL_INSTRUCTION:
            raise
        message = i18n.tr(
            "mpv stopped with Windows error 0xC000001D (illegal CPU instruction).\n"
            "Player: {exe}\n"
            "On an older Intel or AMD PC, try the standard x86_64 build of mpv.",
            exe=exe,
        )
        raise RuntimeError(message) from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Timed out checking {exe}.") from exc
