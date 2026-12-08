#!/usr/bin/env pythonw
r"""Launch the installed lexifluent desktop app.

Example: `uv run --no-sync python lexifluent.pyw`.
"""

from __future__ import annotations

from lexifluent import library_bootstrap


if __name__ == "__main__":
    raise SystemExit(library_bootstrap.main())
