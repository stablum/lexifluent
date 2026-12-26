"""Register app shortcuts and launch them with the installed environment."""

import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

import lexifluent
from lexifluent import cfg
from lexifluent import linux_desktop
from lexifluent import windows_startup
from lexifluent import yield_files


_GVFS_REPAIR = 65  # GVfs rebuilds a damaged metadata journal 60 seconds after a failed write.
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
            hint = "See Windows installation or startup fails in docs/troubleshooting.md."
            status = f"0x{code:08X}"
        else:
            hint = "Run ./install.sh --install-tools to set up Qt libraries or see Linux installation or startup fails in docs/troubleshooting.md."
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
            "LEXIFLUENT_SHORTCUT_ICON": f"{cfg.WINDOWS_ICON},0",
        }
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_SHORTCUT],
                       env=env, check=True)
        return
    data_home = linux_desktop.xdg_home("XDG_DATA_HOME", ".local/share")
    # ChromeOS rejects icons larger than 1 MiB. Publish the small PNG before the menu entry.
    icon = data_home / "icons/hicolor/256x256/apps" / f"{lexifluent.APP_NAME}.png"
    yield_files.atomic_copy(cfg.LAUNCHER_ICON, icon)
    path = data_home / "applications" / f"{lexifluent.APP_NAME}.desktop"
    entry = linux_desktop.entry(paths["venv_dir"], icon=icon)
    yield_files.atomic_write(path, entry)
    print(f"Launcher icon: {icon}")
    print(f"Application menu shortcut: {path}")
    try:
        folder = _desktop_dir()
        if folder is None:
            print("Open Lexifluent from the application menu or Chromebook Launcher.")
            return
        launcher = folder / path.name
        # Keep file-manager trust metadata on repeat installs with unchanged paths.
        if launcher.is_symlink() or not launcher.exists() or launcher.read_bytes() != entry.encode():
            yield_files.atomic_write(launcher, entry)
        launcher.chmod(0o700)
        print(f"Desktop shortcut: {launcher}")
        _trust(launcher)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Could not refresh the desktop shortcut: {exc}. Use the application menu.", file=sys.stderr)


def _trust(launcher: Path) -> None:
    """Approve the launcher we just wrote, e.g. so LXQt opens it without a warning badge.

    File managers keep this approval in the user's GVfs metadata, under a different flag per desktop.
    """

    gio = shutil.which("gio")
    if gio is None:
        return
    flags = {
        "metadata::trust": "true",  # LXQt.
        "metadata::trusted": "true",  # GNOME.
        "metadata::xfce-exe-checksum": hashlib.sha256(launcher.read_bytes()).hexdigest(),
    }
    env = os.environ | {"LC_ALL": "C"}  # Keep the error text below in English.
    for delay in (_GVFS_REPAIR, 0):
        errors = []
        for name, value in flags.items():
            cmd = [gio, "set", "-t", "string", str(launcher), name, value]
            result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=10)
            if result.returncode:
                errors.append(result.stderr.strip())
        if not errors:
            launcher.touch()  # A running desktop rereads the flags only when the file changes.
            return
        if "not supported" in errors[0]:
            return  # No GVfs here, e.g. on a minimal desktop, so there are no flags to set.
        if delay:
            print(f"Your desktop is repairing its file settings. Trying again in {delay} seconds.", flush=True)
            time.sleep(delay)
    print(f"Could not mark the desktop shortcut as trusted: {errors[0]}", file=sys.stderr)


def _desktop_dir() -> Path | None:
    """Locate the user's desktop, e.g. Scrivania, respecting a disabled XDG directory."""

    home = Path.home()
    folder = home / "Desktop"
    config = linux_desktop.xdg_home("XDG_CONFIG_HOME", ".config") / "user-dirs.dirs"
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
