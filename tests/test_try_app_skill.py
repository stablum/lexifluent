"""Protect the real library from the try-app skill's sandbox script.

Example: `python -m unittest tests.test_try_app_skill -v` copies a tiny catalog.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from lexifluent import ai_profiles
from lexifluent import library_db

_SCRIPT = Path(__file__).parents[1] / ".claude" / "skills" / "try-app" / "sandbox.py"


def _load():
    """Import the script by path, since a skill folder is not a package."""

    spec = importlib.util.spec_from_file_location("try_app_sandbox", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sandbox = _load()


class SandboxTests(unittest.TestCase):
    """Check what a copy may contain and which folders are off limits."""

    def setUp(self) -> None:
        """Create a library with an account and one automatic channel, e.g. a normal user's."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self._real, self._copy = Path(tmp.name).resolve() / "real", Path(tmp.name).resolve() / "copy"
        db = library_db.LibraryDb.at_root(self._real)
        db.initialize()
        db.set_setting("ai_provider_profiles", json.dumps({"text_ids": [ai_profiles.ENV.id]}))
        with db.catalog.connect() as conn:
            conn.execute("PRAGMA foreign_keys = OFF")
            conn.execute("INSERT INTO media(video_id,path,downloaded_at,size_bytes) VALUES('v',?,0,1)",
                         (str(self._real / "videos" / "v.mkv"),))
        self._catalog = db.path
        self._before = self._catalog.read_bytes()

    def _make(self) -> library_db.LibraryDb:
        """Copy the library quietly and open the result."""

        with contextlib.redirect_stdout(io.StringIO()):
            sandbox.make(self._copy, self._real)
        return library_db.LibraryDb.at_root(self._copy)

    def test_copy_cannot_spend_money_or_reach_real_media(self) -> None:
        """Turn accounts off explicitly; an absent order would still use a key from the environment."""

        db = self._make()
        settings = ai_profiles.load(db)
        self.assertEqual((settings.profiles, settings.text_ids, settings.speech_ids), ((), (), ()))
        with closing(sqlite3.connect(db.path)) as conn:
            path = conn.execute("SELECT path FROM media").fetchone()[0]
        self.assertEqual(Path(path), self._copy / "videos" / "v.mkv")
        self.assertEqual(self._catalog.read_bytes(), self._before)

    def test_only_its_own_folders_are_opened_or_removed(self) -> None:
        """Recognize sandboxes by their marker, e.g. never accept a library passed by mistake."""

        with self.assertRaises(SystemExit):
            sandbox.check(self._real)
        for folder in (self._real, self._real / "trial", self._real.parent):
            with self.subTest(folder=folder.name), self.assertRaises(SystemExit):
                sandbox.make(folder, self._real)
        self.assertFalse((self._real / sandbox.MARKER).exists())
        self._make()
        self.assertEqual(sandbox.check(self._copy), self._copy)
        with self.assertRaises(SystemExit):
            self._make()


if __name__ == "__main__":
    unittest.main()
