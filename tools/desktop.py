"""Register an application menu entry and launch it with the installed environment."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

import lexifluent
from lexifluent import cfg
from lexifluent import yield_files


_WINDOWS_SHORTCUT = """
$ErrorActionPreference = 'Stop'
$programs = [Environment]::GetFolderPath('Programs', 'Create')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $programs "$env:LEXIFLUENT_SHORTCUT_NAME.lnk"))
$link.TargetPath = $env:LEXIFLUENT_SHORTCUT_EXE
$link.Arguments = $env:LEXIFLUENT_SHORTCUT_ARGS
$link.WorkingDirectory = $env:LEXIFLUENT_SHORTCUT_ROOT
$link.Description = 'Language learning with videos and subtitles'
$link.Save()
"""


def register(paths: dict[str, Path]) -> None:
    """Create the current user's menu entry, e.g. after installing from a checkout with spaces in its path."""

    root = cfg.PROJECT_DIR
    python = paths["python_gui"].absolute()
    args = ["-m", "tools.desktop", str(paths["venv_dir"].absolute())]
    if os.name == "nt":
        env = os.environ | {"LEXIFLUENT_SHORTCUT_EXE": str(python), "LEXIFLUENT_SHORTCUT_ARGS": subprocess.list2cmdline(args),
                            "LEXIFLUENT_SHORTCUT_ROOT": str(root), "LEXIFLUENT_SHORTCUT_NAME": lexifluent.APP_NAME}
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SHORTCUT],
                       env=env, check=True)
        return
    data_home = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not data_home.is_absolute():
        data_home = Path.home() / ".local/share"
    path = data_home / "applications" / f"{lexifluent.APP_NAME}.desktop"
    # GIO checks the executable before expanding %% field codes in arguments.
    command = "/usr/bin/env " + " ".join(_exec_arg(arg) for arg in (str(python), *args))
    entry = (
        "[Desktop Entry]\nType=Application\n"
        f"Name={lexifluent.APP_NAME}\nExec={command}\nPath={_desktop_value(str(root))}\n"
        "Comment=Language learning with videos and subtitles\n"
        "Icon=applications-multimedia\nTerminal=false\nCategories=AudioVideo;Education;\n"
    )
    yield_files.atomic_write(path, entry)


def _desktop_value(value: str) -> str:
    """Escape desktop-file string values, e.g. a checkout containing a literal backslash."""

    return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _exec_arg(value: str) -> str:
    """Quote one Exec token, e.g. a path containing a space, dollar sign or percent."""

    value = value.replace("%", "%%")
    quoted = "".join("\\" + char if char in '\\"$`' else char for char in value)
    return _desktop_value(f'"{quoted}"')


def _launch() -> int:
    """Start the installed desktop app from its menu entry, including WSLg keyring prompts."""

    from lexifluent import library_bootstrap

    os.environ["UV_PROJECT_ENVIRONMENT"] = sys.argv.pop(1)
    os.environ["PATH"] = str(Path.home() / ".local/bin") + os.pathsep + os.environ.get("PATH", "")
    if sys.platform == "linux":
        # A WSL login can start D-Bus before WSLg supplies its display environment.
        display_vars = [name for name in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR") if name in os.environ]
        if display_vars and os.environ.get("DBUS_SESSION_BUS_ADDRESS") and shutil.which("dbus-update-activation-environment"):
            try:
                subprocess.run(["dbus-update-activation-environment", "--systemd", *display_vars], timeout=3,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
    return library_bootstrap.main()


if __name__ == "__main__":
    raise SystemExit(_launch())
