"""Make, drive and remove a throwaway copy of the library for trying the running app.

Example: `python sandbox.py make DIR`, start `drive.py DIR`, then `python sandbox.py send DIR` with code on stdin.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from lexifluent import catalog_backup  # noqa: E402
from lexifluent import cfg  # noqa: E402
from lexifluent import language_pairs  # noqa: E402

# Only folders holding this file are ever started or deleted.
MARKER = ".lexifluent-sandbox"
# An empty text order is explicit, so the app never falls back to an API key in the environment.
_NO_AI = json.dumps({"profiles": [], "text_ids": [], "speech_ids": [], "overrides": {}})


def check(sandbox: Path) -> Path:
    """Refuse any folder that `make` did not create, e.g. the real library."""

    sandbox = sandbox.resolve()
    if not (sandbox / MARKER).is_file():
        raise SystemExit(f"Not a sandbox made by this skill: {sandbox}")
    return sandbox


def make(sandbox: Path, source: Path, *, audio: bool = False) -> None:
    """Copy every learner's catalog without media, e.g. while the user's own app is open."""

    sandbox, source = sandbox.resolve(), source.resolve()
    if sandbox.is_relative_to(source) or source.is_relative_to(sandbox):
        raise SystemExit("Keep the sandbox outside the real library.")
    if sandbox.exists() and any(sandbox.iterdir()):
        raise SystemExit(f"The sandbox folder is not empty: {sandbox}")
    for name in ("library", "tmp", "shots"):
        (sandbox / name).mkdir(parents=True, exist_ok=True)
    (sandbox / MARKER).touch()
    registry = source / "library" / "language-pairs.json"
    if registry.is_file():
        shutil.copy2(registry, sandbox / "library")
    for profile in language_pairs.Registry(source).profiles:
        real, copy = profile.root(source), profile.root(sandbox)
        catalog = real / "library" / "catalog.sqlite3"
        if not catalog.is_file():
            continue
        disarm(catalog_backup.publish(catalog, copy / "library" / "catalog.sqlite3"), source, sandbox)
        recordings = real / "library" / "practice-audio"
        if audio and recordings.is_dir():
            shutil.copytree(recordings, copy / "library" / "practice-audio")
        print("copied", profile.key)


def disarm(catalog: Path, source: Path, sandbox: Path) -> None:
    """Remove accounts, reminders and automatic downloads from a copied catalog, and point its media at the copy.

    This writes SQL directly: `ai_profiles.save` would also delete the user's real API keys from the credential store.
    """

    settings = {"ai_provider_profiles": _NO_AI, "notify_enabled": "0", "practice_reminder_enabled": "0",
                "cookies_from_browser": "", "last_check_at": str(int(time.time()))}
    old = str(source)
    with closing(sqlite3.connect(catalog)) as conn, conn:
        conn.executemany("INSERT INTO settings(key,value) VALUES(?,?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", settings.items())
        conn.execute("UPDATE channels SET auto_download=0")
        conn.execute("UPDATE media SET path=?||substr(path,?) WHERE substr(path,1,?)=?",
                     (str(sandbox), len(old) + 1, len(old), old))


def send(sandbox: Path, code: str, timeout: float) -> str:
    """Run code inside the open app and return what it printed, e.g. `print(texts())`."""

    answer, draft = sandbox / "out.txt", sandbox / "cmd.new"
    answer.unlink(missing_ok=True)
    draft.write_text(code, encoding="utf-8")
    draft.replace(sandbox / "cmd.py")
    deadline = time.monotonic() + timeout
    while not answer.is_file():
        if time.monotonic() > deadline:
            (sandbox / "cmd.py").unlink(missing_ok=True)
            raise SystemExit(f"No answer in {timeout:.0f} s. Is the app running? See {sandbox / 'app.log'}")
        time.sleep(0.05)
    return answer.read_text(encoding="utf-8")


def main() -> None:
    """Dispatch one sandbox action, e.g. `sandbox.py remove DIR` after quitting the app."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("make", "send", "remove"))
    parser.add_argument("sandbox", type=Path)
    parser.add_argument("--source", type=Path, default=cfg.default_output_dir(), help="library to copy")
    parser.add_argument("--audio", action="store_true", help="also copy practice recordings, often over 1 GB")
    parser.add_argument("--timeout", type=float, default=20)
    args = parser.parse_args()
    if args.action == "make":
        make(args.sandbox, args.source, audio=args.audio)
        return
    sandbox = check(args.sandbox)
    if args.action == "send":
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        print(send(sandbox, sys.stdin.read(), args.timeout), end="")
    else:
        shutil.rmtree(sandbox)


if __name__ == "__main__":
    main()
