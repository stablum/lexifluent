#!/usr/bin/env python
"""Launch the lexifluent subtitle pipeline from a terminal.

Example: `python lexifluent_cli.py --help`.
"""

from __future__ import annotations

from lexifluent import app


if __name__ == "__main__":
    raise SystemExit(app.main())
