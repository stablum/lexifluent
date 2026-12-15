"""Use the same mpv executable for playback and Windows setup checks."""

import os
import shutil
import subprocess
from pathlib import Path

from lexifluent import i18n
from lexifluent import proc

_ILLEGAL_INSTRUCTION = 0xC000001D  # Windows STATUS_ILLEGAL_INSTRUCTION.


def run(args: list[str | Path], *, probe: bool = False) -> None:
    """Launch a visible player or run a hidden version check during setup."""

    # CreateProcess uses mpv.exe when given mpv. Resolve that executable
    # explicitly so the error identifies the player even if mpv.com is on PATH.
    exe = shutil.which("mpv.exe" if os.name == "nt" else "mpv") or "mpv"
    try:
        proc.run(
            [exe, *args],
            window=proc.ChildWindow.HIDDEN if probe else proc.ChildWindow.VISIBLE,
            silence_seconds=None,
            timeout=10 if probe else None,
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
        raise RuntimeError(f"Timed out waiting for {exe} --no-config --version.") from exc
