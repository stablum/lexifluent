#!/usr/bin/env pythonw
r"""Launch the installed native YouTube library application.

Example: `uv run --no-sync python yt_whisper_library.pyw`.
"""

from __future__ import annotations

from yt_whisper_subs import library_bootstrap


if __name__ == "__main__":
    raise SystemExit(library_bootstrap.main())
