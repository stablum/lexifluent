"""Discover stable versions from the project's public GitHub tags."""

from typing import NamedTuple
import json
import re
from urllib import error, request

from lexifluent import __version__


REPOSITORY = "https://github.com/stablum/lexifluent"
_API = "https://api.github.com/repos/stablum/lexifluent/git/matching-refs/tags/"
_TAG_PREFIX = "refs/tags/"
_VERSION = re.compile(r"v?(0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})")


class Release(NamedTuple):
    """Identify a stable tag such as 0.7.15 and its trusted update instructions."""

    tag: str

    @property
    def version(self) -> str:
        """Show the version number without the optional Git tag prefix."""

        return self.tag.removeprefix("v")

    @property
    def url(self) -> str:
        """Open the upgrade instructions from the available version."""

        return f"{REPOSITORY}/blob/{self.tag}/docs/install.md#first-launch-and-updates"


def latest() -> Release | None:
    """Return a newer stable tag, or None when this version is current."""

    req = request.Request(_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "lexifluent"})
    try:
        with request.urlopen(req, timeout=5) as response:
            body = response.read(1_000_001)
            if len(body) > 1_000_000:
                raise ValueError("Oversized tag response")
            payload = json.loads(body)
    except error.HTTPError as exc:
        raise RuntimeError(f"GitHub could not check for updates (HTTP {exc.code}).") from exc
    except (OSError, ValueError, RecursionError) as exc:
        raise RuntimeError("Could not check for updates. Check your connection and try again.") from exc

    if not isinstance(payload, list):
        raise RuntimeError("GitHub sent unrecognized version information.")
    local = _VERSION.fullmatch(__version__)
    if not local:
        return None
    local_version = tuple(map(int, local.groups()))
    newer = []
    for item in payload:
        ref = item.get("ref") if isinstance(item, dict) else None
        if not isinstance(ref, str) or not ref.startswith(_TAG_PREFIX):
            continue
        tag = ref.removeprefix(_TAG_PREFIX)
        if match := _VERSION.fullmatch(tag):
            version = tuple(map(int, match.groups()))
            if version > local_version:
                newer.append((version, -len(tag), tag))
    return Release(max(newer)[-1]) if newer else None
