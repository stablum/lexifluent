"""Stdlib-only bootstrap that enters the installed Qt runtime.

Example: `library_bootstrap.main()` is called by the `.pyw` launcher.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from lexifluent import proc


def main() -> int:
    """Relaunch in the managed environment or enter Qt when already there.

    Example: `raise SystemExit(main())` from `lexifluent.pyw`.
    """

    paths = proc.venv_paths()
    if sys.platform == "win32" and sys.stderr is None:
        from lexifluent import windows_startup

        cmd = windows_startup.launch_args(paths["venv_dir"], sys.argv[1:])
        kwargs = proc.child_process_kwargs(proc.ChildWindow.VISIBLE)
        return subprocess.run(cmd, check=False, **kwargs).returncode
    proc.configure_stdio()
    if not paths["python"].is_file():
        print("Install lexifluent first with `uv sync --locked` from the project directory.", file=sys.stderr)
        return 1
    if Path(sys.prefix).resolve() == paths["venv_dir"].resolve():
        from lexifluent import library_app

        return library_app.main(sys.argv[1:])

    gui_python = paths["python_gui"] if paths["python_gui"].exists() else paths["python"]
    cmd = [str(gui_python), "-m", "lexifluent.library_app", *sys.argv[1:]]
    try:
        result = proc.run(
            cmd, check=False, silence_seconds=None, window=proc.ChildWindow.VISIBLE,
        )
    except KeyboardInterrupt:
        return 130
    return result.returncode
