"""Open the lexifluent desktop app with `python -m lexifluent`.

Example: `python -m lexifluent --help`.
"""

from __future__ import annotations

from lexifluent import library_bootstrap


if __name__ == "__main__":
    raise SystemExit(library_bootstrap.main())
