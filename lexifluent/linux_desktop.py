"""Share the installed Linux launcher between menu shortcuts and login sessions."""

import os
import sys
from pathlib import Path

import lexifluent
from lexifluent import cfg
from lexifluent import yield_files


def xdg_home(key: str, default: str) -> Path:
    """Ignore relative XDG base paths, e.g. a config path relative to the checkout."""

    path = Path(os.environ.get(key, ""))
    return path if path.is_absolute() else Path.home() / default


def _desktop_value(value: str) -> str:
    """Escape desktop-file string values, e.g. a checkout containing a literal backslash."""

    return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _exec_arg(value: str) -> str:
    """Quote one Exec token, e.g. a path containing a space, dollar sign or percent."""

    value = value.replace("%", "%%")
    quoted = "".join("\\" + char if char in '\\"$`' else char for char in value)
    return _desktop_value(f'"{quoted}"')


def entry(venv: Path, *extra: str, icon: Path) -> str:
    """Reuse the managed launcher with optional arguments, e.g. for quiet login.

    The icon is a file because a running desktop cannot find a theme name in folders created after login.
    """

    root = cfg.PROJECT_DIR
    args = [f"UV_PROJECT_ENVIRONMENT={venv.absolute()}", "/bin/sh", str(root / "launch.sh")]
    args.extend(extra)
    # GIO checks the executable before expanding %% field codes in arguments.
    command = "/usr/bin/env " + " ".join(_exec_arg(arg) for arg in args)
    return (
        "[Desktop Entry]\nType=Application\n"
        f"Name={lexifluent.APP_NAME}\nExec={command}\nPath={_desktop_value(str(root))}\n"
        "Comment=Language learning with videos and subtitles\n"
        f"Icon={_desktop_value(str(icon))}\nTerminal=false\nCategories=AudioVideo;Education;\n"
    )


def supported() -> bool:
    """Offer login registration on Linux desktops, e.g. LXQt."""

    return sys.platform == "linux"


def _login_path() -> Path:
    """Respect the user’s config directory, e.g. a custom XDG_CONFIG_HOME."""

    return xdg_home("XDG_CONFIG_HOME", ".config") / "autostart" / f"{lexifluent.APP_NAME}.desktop"


def _login_entry(out_dir: Path) -> str:
    """Preserve the shared library root, e.g. across language pair switches."""

    # Keep existing login files valid even when menu shortcuts are disabled.
    return entry(cfg.venv_dir(), "--out-dir", str(out_dir.resolve()), "--start-hidden", icon=cfg.APP_LOGO)


def is_enabled(out_dir: Path) -> bool:
    """Check the actual login file so external changes, e.g. Hidden=true, take effect."""

    try:
        return supported() and _login_path().read_bytes() == _login_entry(out_dir).encode()
    except OSError:
        return False


def set_enabled(enabled: bool, out_dir: Path) -> None:
    """Change only the login shortcut, e.g. keep manual launches visible."""

    path = _login_path()
    if enabled:
        yield_files.atomic_write(path, _login_entry(out_dir))
    else:
        path.unlink(missing_ok=True)
