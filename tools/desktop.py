"""Register app shortcuts and launch them with the installed environment."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import lexifluent
from lexifluent import cfg
from lexifluent import windows_startup
from lexifluent import yield_files


_WINDOWS_SHORTCUT = """
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in 'Programs', 'DesktopDirectory') {
    $dir = [Environment]::GetFolderPath($folder, 'Create')
    $link = $shell.CreateShortcut((Join-Path $dir "$env:LEXIFLUENT_SHORTCUT_NAME.lnk"))
    $link.TargetPath = $env:LEXIFLUENT_SHORTCUT_EXE
    $link.Arguments = $env:LEXIFLUENT_SHORTCUT_ARGS
    $link.WorkingDirectory = $env:LEXIFLUENT_SHORTCUT_ROOT
    $link.IconLocation = $env:LEXIFLUENT_SHORTCUT_ICON
    $link.Description = 'Language learning with videos and subtitles'
    $link.Save()
}
"""


def check_runtime(paths: dict[str, Path]) -> None:
    """Verify Qt before publishing a shortcut, e.g. with the current Wayland display."""

    print("Checking the desktop runtime...", flush=True)
    cmd = [str(paths["python"]), "-X", "faulthandler", "-m", "lexifluent", "--check-startup"]
    env = os.environ | {"QT_FORCE_STDERR_LOGGING": "1", "UV_PROJECT_ENVIRONMENT": str(paths["venv_dir"])}
    if sys.platform == "linux" and not any(env.get(name) for name in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")):
        print("No graphical session detected. Checking Qt offscreen.", flush=True)
        env["QT_QPA_PLATFORM"] = "offscreen"
    try:
        result = subprocess.run(cmd, check=False, cwd=cfg.PROJECT_DIR, env=env, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Could not check the desktop runtime: {exc}") from exc
    if result.returncode:
        if os.name == "nt":
            code = result.returncode & 0xFFFFFFFF  # Windows process status is a 32-bit value.
            hint = "See Windows installation or startup fails in README.md."
            status = f"0x{code:08X}"
        else:
            hint = "Run ./install.sh --install-tools to set up Qt libraries or see Linux troubleshooting in README.md."
            status = str(result.returncode)
        raise RuntimeError(f"The desktop runtime failed to initialize (exit {status}). {hint}")


def register(paths: dict[str, Path]) -> None:
    """Create per-user shortcuts, e.g. after installing from a checkout with spaces in its path."""

    root = cfg.PROJECT_DIR
    if os.name == "nt":
        exe, *args = windows_startup.launch_args(paths["venv_dir"], [])
        env = os.environ | {
            "LEXIFLUENT_SHORTCUT_EXE": exe,
            "LEXIFLUENT_SHORTCUT_ARGS": subprocess.list2cmdline(args),
            "LEXIFLUENT_SHORTCUT_ROOT": str(root),
            "LEXIFLUENT_SHORTCUT_NAME": lexifluent.APP_NAME,
            "LEXIFLUENT_SHORTCUT_ICON": f"{cfg.APP_LOGO.with_suffix('.ico')},0",
        }
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SHORTCUT],
                       env=env, check=True)
        return
    args = [f"UV_PROJECT_ENVIRONMENT={paths['venv_dir'].absolute()}", "/bin/sh", str(root / "launch.sh")]
    data_home = _xdg_home("XDG_DATA_HOME", ".local/share")
    path = data_home / "applications" / f"{lexifluent.APP_NAME}.desktop"
    # GIO checks the executable before expanding %% field codes in arguments.
    command = "/usr/bin/env " + " ".join(_exec_arg(arg) for arg in args)
    entry = (
        "[Desktop Entry]\nType=Application\n"
        f"Name={lexifluent.APP_NAME}\nExec={command}\nPath={_desktop_value(str(root))}\n"
        "Comment=Language learning with videos and subtitles\n"
        f"Icon={_desktop_value(str(cfg.APP_LOGO))}\nTerminal=false\nCategories=AudioVideo;Education;\n"
    )
    yield_files.atomic_write(path, entry)
    print(f"Application menu shortcut: {path}")
    try:
        folder = _desktop_dir()
        if folder is None:
            print("No active desktop folder found. Open Lexifluent from the application menu.")
            return
        launcher = folder / path.name
        # Keep file-manager trust metadata on repeat installs with unchanged paths.
        if launcher.is_symlink() or not launcher.exists() or launcher.read_bytes() != entry.encode():
            yield_files.atomic_write(launcher, entry)
        launcher.chmod(0o700)
        print(f"Desktop shortcut: {launcher}")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Could not refresh the desktop shortcut: {exc}. Use the application menu.", file=sys.stderr)


def _xdg_home(key: str, default: str) -> Path:
    """Ignore relative XDG base paths, e.g. a config path relative to the checkout."""

    path = Path(os.environ.get(key, ""))
    return path if path.is_absolute() else Path.home() / default


def _desktop_dir() -> Path | None:
    """Locate the user's desktop, e.g. Scrivania, respecting a disabled XDG directory."""

    home = Path.home()
    folder = home / "Desktop"
    config = _xdg_home("XDG_CONFIG_HOME", ".config") / "user-dirs.dirs"
    if helper := shutil.which("xdg-user-dir"):
        result = subprocess.run([helper, "DESKTOP"], capture_output=True, text=True, check=True, timeout=5)
        folder = Path(result.stdout.rstrip("\n"))
    elif config.is_file():
        # Minimal desktops may have the settings without the utility. Never source shell code.
        for line in config.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "XDG_DESKTOP_DIR":
                raw, = shlex.split(value, comments=True)
                folder = home / raw[6:].lstrip("/") if raw.startswith("$HOME/") else Path(raw)
    if not folder.is_absolute() or folder.resolve() == home.resolve():
        return None
    return folder if folder.is_dir() or config.is_file() else None


def _desktop_value(value: str) -> str:
    """Escape desktop-file string values, e.g. a checkout containing a literal backslash."""

    return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _exec_arg(value: str) -> str:
    """Quote one Exec token, e.g. a path containing a space, dollar sign or percent."""

    value = value.replace("%", "%%")
    quoted = "".join("\\" + char if char in '\\"$`' else char for char in value)
    return _desktop_value(f'"{quoted}"')


def _launch() -> int:
    """Start the Windows app from a shortcut with repaired tool paths."""

    from lexifluent import library_bootstrap
    from lexifluent import windows_tools

    os.environ["UV_PROJECT_ENVIRONMENT"] = sys.argv.pop(1)
    windows_tools.refresh_path()
    os.environ["PATH"] = str(Path.home() / ".local/bin") + os.pathsep + os.environ.get("PATH", "")
    return library_bootstrap.main()


if __name__ == "__main__":
    raise SystemExit(_launch())
