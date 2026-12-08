"""Advance a clean checkout to a tagged version without discarding local work."""

from pathlib import Path
import subprocess
import tomllib

from lexifluent import releases


def advance(root: Path) -> bool:
    """Fast-forward to the latest stable tag, returning whether files changed."""

    if not (root / ".git").exists():
        raise RuntimeError(f"Download and extract the new source archive at {releases.REPOSITORY}/tags.")
    if _git(root, "branch", "--show-current") != "main":
        raise RuntimeError("Switch the lexifluent checkout to main before updating.")
    if _git(root, "status", "--porcelain"):
        raise RuntimeError("Commit or stash local checkout changes before updating.")
    release = releases.latest()
    if not release:
        print("No newer tagged version. Checking the current installation.")
        return False

    tag_ref = f"refs/tags/{release.tag}"
    print(f"Downloading lexifluent {release.version}…", flush=True)
    _git(root, "fetch", "--no-tags", releases.REPOSITORY + ".git", tag_ref)
    target = _git(root, "rev-parse", "FETCH_HEAD^{commit}")
    try:
        metadata = tomllib.loads(_git(root, "show", f"{target}:pyproject.toml"))
    except tomllib.TOMLDecodeError as exc:
        raise RuntimeError(f"Git tag {release.tag} has invalid project metadata.") from exc
    if metadata.get("project", {}).get("version") != release.version:
        raise RuntimeError(f"Git tag {release.tag} does not match the project's version.")
    try:
        _git(root, "merge-base", "--is-ancestor", "HEAD", target)
    except RuntimeError as exc:
        raise RuntimeError("This checkout cannot fast-forward to the release. Preserve local commits before updating.") from exc
    if _git(root, "status", "--porcelain"):
        raise RuntimeError("The checkout changed during the download. Commit or stash those changes before updating.")
    _git(root, "merge", "--ff-only", target)
    print(f"Source updated to {release.version}. Installing locked dependencies…", flush=True)
    return True


def _git(root: Path, *args: str) -> str:
    """Run Git in the selected checkout, keeping diagnostic output on failure."""

    try:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise RuntimeError("Git is required to update a checkout.") from exc
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Git {args[0]} failed.")
    return result.stdout.strip()
