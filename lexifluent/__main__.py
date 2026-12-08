"""Module execution entry point for `python -m lexifluent`.

Example: `python -m lexifluent --help`.
"""

from __future__ import annotations

from lexifluent import app


if __name__ == "__main__":
    raise SystemExit(app.main())
