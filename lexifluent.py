#!/usr/bin/env python
"""Thin launcher for the modular lexifluent package.

Example: `python lexifluent.py --help`.
"""

from __future__ import annotations

from lexifluent import app


if __name__ == "__main__":
    raise SystemExit(app.main())
