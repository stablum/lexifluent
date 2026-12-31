"""Test package for lexifluent, kept away from real accounts and services.

Example: `python -m unittest discover -s tests`.
"""

import os
import socket

from lexifluent import cfg


_LOCAL = {None, "", "localhost", "127.0.0.1", "::1", "0.0.0.0"}
_lookup = socket.getaddrinfo


def _local_only(host: str | bytes | None, *args, **kwargs) -> list[tuple]:
    """Refuse outside hosts, because a tested window also starts its background jobs, e.g. an update check."""

    if (host.decode() if isinstance(host, bytes) else host) not in _LOCAL:
        raise socket.gaierror(socket.EAI_NONAME, f"Tests run offline: {host}")
    return _lookup(host, *args, **kwargs)


if not os.environ.get("LEXIFLUENT_LIVE_CLOUDFLARE_DB"):  # The opt-in live trial of tests.test_exercise_generation.
    # Explaining saved words in the background would otherwise spend the developer's own OpenAI credit.
    os.environ.pop("OPENAI_API_KEY", None)
    cfg.DEFAULT_OPENAI_ENV_FILE = cfg.PROJECT_DIR / "tests" / "absent.env"
    socket.getaddrinfo = _local_only
