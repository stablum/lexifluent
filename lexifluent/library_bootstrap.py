"""Stdlib-only bootstrap that enters the installed Qt runtime.

Example: `library_bootstrap.main()` is called by the `.pyw` launcher.
"""

from __future__ import annotations

import sys
from pathlib import Path

from lexifluent import proc


def main() -> int:
    """Relaunch in the managed environment or enter Qt when already there.

    Example: `raise SystemExit(main())` from `lexifluent_library.pyw`.
    """

    proc.configure_stdio()
    paths = proc.venv_paths()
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
