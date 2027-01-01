"""Check that a launch shows early what it is loading, and leaves nothing behind.

Example: `python -m unittest tests.test_startup`.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtWidgets

import lexifluent
from lexifluent import catalog
from lexifluent import i18n
from lexifluent import library_app
from lexifluent import library_db
from lexifluent import library_locale
from lexifluent import library_splash
from lexifluent import startup

_SMALL = "colorsys"  # A module of Python itself that nothing in the app imports.


class ProgressTests(unittest.TestCase):
    """Divide the bar like the previous launch on the same computer."""

    def setUp(self) -> None:
        """Use a clock that only moves when a test says so, e.g. 8 seconds for the modules."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self._record = Path(temp.name) / "library" / "last-launch.json"
        self._record.parent.mkdir()
        self._now = 100.0
        clock = mock.patch.object(startup.time, "monotonic", lambda: self._now)
        clock.start()
        self.addCleanup(clock.stop)

    def _launch(self, modules: int = 4) -> tuple[startup.Progress, list[float]]:
        """Run a launch of 12 seconds, 8 of them for modules, and note the bar before each step is completed."""

        progress = startup.Progress(self._record)
        shares = [progress.fraction()]
        for stage in startup.Stage:
            loading = stage is startup.Stage.MODULES
            steps = modules if loading else 2
            for number in range(steps):
                progress.module(f"part{number}") if loading and number else progress.step(stage, "detail")
                shares.append(progress.fraction())
                self._now += (8 if loading else 1) / steps
        return progress, shares

    def test_bar_follows_the_previous_launch_on_this_computer(self) -> None:
        """Give slow modules most of the bar, e.g. two thirds when they took two thirds of the time."""

        first, shares = self._launch()
        self.assertEqual(shares, sorted(shares))
        self.assertEqual((first.same_version, first.last_seconds), (False, None))
        first.save()

        second, shares = self._launch()
        self.assertEqual((second.same_version, second.last_seconds), (True, 12))
        expected = [0, 0, 2 / 12, 4 / 12, 6 / 12] + [part / 24 for part in range(16, 24)]
        for share, wanted in zip(shares, expected, strict=True):
            self.assertAlmostEqual(share, wanted)
        self.assertEqual(second.seconds(), 12)

    def test_more_modules_than_last_time_stay_within_their_share(self) -> None:
        """Keep the numbers sensible after an update, e.g. never `9 / 4`."""

        self._launch()[0].save()
        progress, shares = self._launch(modules=9)
        self.assertEqual(shares, sorted(shares))
        self.assertAlmostEqual(shares[9], 8 / 12)
        self.assertEqual(progress.details[startup.Stage.MODULES], "8 / 8 · part8")

    def test_unusable_record_counts_as_a_first_launch(self) -> None:
        """Open the app regardless, e.g. after a crash or an update that renamed a stage."""

        stages = {stage.name: [1, 1] for stage in startup.Stage}
        for content in ("", "null", "[]", "{}", json.dumps({"version": "1", "stages": stages | {"MODULES": "x"}}),
                        json.dumps({"version": "1", "stages": {"MODULES": [1, 1]}})):
            with self.subTest(content=content):
                self._record.write_text(content, encoding="utf-8")
                progress, shares = self._launch()
                self.assertEqual((progress.same_version, progress.last_seconds), (False, None))
                self.assertEqual(shares, sorted(shares))

    def test_another_version_is_told_apart(self) -> None:
        """Keep the pace but announce a slower start, since Python compiles the new modules first."""

        self._launch()[0].save()
        with mock.patch.object(lexifluent, "__version__", "999.0.0"):
            progress = startup.Progress(self._record)
        self.assertEqual((progress.same_version, progress.last_seconds), (False, 12))

    def test_unwritable_record_does_not_stop_the_launch(self) -> None:
        """Ignore a full disk, e.g. only the next progress bar would have used the record."""

        progress, _ = self._launch()
        with mock.patch.object(startup.yield_files, "atomic_write", side_effect=OSError("disk full")):
            progress.save()
        self.assertFalse(self._record.exists())


class EarlyStartTests(unittest.TestCase):
    """Keep everything needed before the loading screen small and harmless."""

    def test_entrypoint_leaves_the_large_modules_to_the_loading_screen(self) -> None:
        """Catch an import that would delay the first window, e.g. Polars through a helper module."""

        code = ("import sys; from lexifluent import library_app; "
                "print([name for name in ('numpy', 'polars', 'pydantic', 'lexifluent.library_gui') if name in sys.modules])")
        child = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(child.stdout.strip(), "[]")

    def test_import_watch_names_modules_and_is_always_removed(self) -> None:
        """Only look on, e.g. the import itself and its errors stay as Python makes them."""

        finders = list(sys.meta_path)
        names = []
        sys.modules.pop(_SMALL, None)
        with startup.watch_imports(names.append):
            self.assertEqual(importlib.import_module(_SMALL).__name__, _SMALL)
        with self.assertRaises(ModuleNotFoundError), startup.watch_imports(names.append):
            importlib.import_module("lexifluent.no_such_module")
        self.assertEqual(names, [_SMALL, "lexifluent.no_such_module"])
        self.assertEqual(sys.meta_path, finders)

    def test_preferences_never_create_or_change_a_catalog(self) -> None:
        """Read the saved language early, and use the default when there is none yet."""

        with tempfile.TemporaryDirectory() as tmp:
            file = catalog.Catalog.at_root(Path(tmp))
            prefs = startup.Preferences(file)
            self.assertEqual(prefs.setting("ui_language", "en"), "en")
            self.assertFalse(file.path.exists())
            file.path.parent.mkdir()
            file.path.touch()
            self.assertEqual(prefs.setting("ui_language", "en"), "en")
            self.assertEqual(file.path.stat().st_size, 0)
            db = library_db.LibraryDb.at_root(Path(tmp))
            db.initialize()
            db.set_setting("ui_language", "it")
            self.assertEqual(prefs.setting("ui_language", "en"), "it")

    def test_catalog_upgrade_is_announced(self) -> None:
        """Name the longest wait an update can bring, e.g. copying a large library before changing it."""

        with tempfile.TemporaryDirectory() as tmp:
            db = library_db.LibraryDb.at_root(Path(tmp))
            db.initialize()
            steps = []
            startup.listen(lambda stage, detail: steps.append((stage, detail)))
            self.addCleanup(startup.listen, None)
            db.initialize()
            self.assertEqual(steps, [])
            with db._connect() as conn:
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                conn.execute(f"PRAGMA user_version = {version - 1}")
            db.initialize()
            self.assertEqual(steps, [
                (startup.Stage.LIBRARY, "Backing up the library before upgrading it"),
                (startup.Stage.LIBRARY, f"Upgrading the library · step {version} of {version}"),
            ])


class LoadingScreenTests(unittest.TestCase):
    """Show the launch from the first moment until the main window is ready."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share the one Qt application of the test process."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self) -> None:
        """Open a library folder of its own, e.g. without an earlier launch."""

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self._root = Path(temp.name)
        (self._root / "library").mkdir()
        sys.modules.pop(_SMALL, None)

    def _screens(self) -> list[QtWidgets.QWidget]:
        """Find the loading screens the user can see, e.g. none after the launch."""

        return [w for w in self._app.topLevelWidgets() if w.objectName() == "loadingScreen" and w.isVisible()]

    @staticmethod
    def _texts(screen: QtWidgets.QWidget) -> list[str]:
        """Read all the text on the screen, e.g. to look for the current step."""

        return [label.text() for label in screen.findChildren(QtWidgets.QLabel)]

    def test_screen_reports_each_stage_and_hands_over(self) -> None:
        """Follow one launch to its end, e.g. modules, library, main window."""

        with library_splash.VisibleLaunch(self._root) as launch:
            screen, = self._screens()
            bar = screen.findChild(QtWidgets.QProgressBar)
            self.assertIn(f"v{lexifluent.__version__}", self._texts(screen))
            self.assertIn("The first start after installing or updating takes longer.", self._texts(screen))
            self.assertEqual(launch.load(_SMALL).__name__, _SMALL)
            startup.step(startup.Stage.LIBRARY, "Dutch · English")
            self.assertIn("1 module", self._texts(screen))
            self.assertIn("Dutch · English", self._texts(screen))
            before, size = bar.value(), screen.size()
            startup.step(startup.Stage.WINDOW, "a detail far too long for one line " * 20)
            self.assertGreater(bar.value(), before)
            self.assertEqual(screen.size(), size)
            self.assertTrue(any(text.startswith("a detail") and text.endswith("…") for text in self._texts(screen)))
            startup.step(startup.Stage.VIDEOS)
            startup.step(startup.Stage.TASKS)
            launch.finish()
            self.assertEqual(self._screens(), [])
            startup.step(startup.Stage.LIBRARY, "another profile, opened later")
        with library_splash.VisibleLaunch(self._root):
            texts = self._texts(self._screens()[0])
            self.assertNotIn("The first start after installing or updating takes longer.", texts)
            self.assertTrue(any("last time" in text for text in texts))

    def test_failed_import_closes_the_screen_and_keeps_the_error(self) -> None:
        """Make room for the error message, e.g. after an incomplete installation."""

        finders = list(sys.meta_path)
        with self.assertRaises(ModuleNotFoundError), library_splash.VisibleLaunch(self._root) as launch:
            launch.load("lexifluent.no_such_module")
        self.assertEqual(self._screens(), [])
        self.assertEqual(sys.meta_path, finders)
        self.assertIsNone(startup._listener)
        self.assertFalse((self._root / "library" / "last-launch.json").exists())

    def test_polars_survives_threads_that_come_and_go(self) -> None:
        """Use Polars from many short threads after a launch, e.g. practice jobs. A crash would end the child process."""

        # Windows soon gives a new thread the address of one that ended, which is fatal if that one had loaded Polars.
        code = """
import pathlib, sys, threading
from PySide6 import QtWidgets
from lexifluent import library_splash

app = QtWidgets.QApplication([])
with library_splash.VisibleLaunch(pathlib.Path(sys.argv[1])) as launch:
    pl = launch.load("polars")
for _ in range(1024):
    thread = threading.Thread(target=lambda: pl.Series([1]).item())
    thread.start()
    thread.join()
print("survived")
"""
        child = subprocess.run([sys.executable, "-c", code, str(self._root)], capture_output=True, text=True)
        self.assertEqual((child.returncode, child.stdout.strip()), (0, "survived"), child.stderr)

    def test_tray_start_shows_nothing(self) -> None:
        """Stay quiet at sign-in, and keep the record of visible launches."""

        with library_splash.QuietLaunch() as launch:
            self.assertEqual(launch.load(_SMALL).__name__, _SMALL)
            startup.step(startup.Stage.LIBRARY, "Dutch · English")
            self.assertEqual(self._screens(), [])
            launch.finish()
        self.assertFalse((self._root / "library" / "last-launch.json").exists())

    def test_screen_speaks_the_saved_language(self) -> None:
        """Use the interface language from the first moment, e.g. Italian."""

        library_locale.install(self._app, "it")
        self.addCleanup(library_locale.install, self._app, "en")
        with library_splash.VisibleLaunch(self._root):
            texts = self._texts(self._screens()[0])
        for stage in startup.Stage:
            self.assertNotEqual(i18n.tr(stage.value), stage.value)
            self.assertIn(i18n.tr(stage.value), texts)

    def test_startup_check_still_loads_everything(self) -> None:
        """Let the installer find a missing dependency, e.g. a broken Polars build."""

        with mock.patch.object(library_app.importlib, "import_module", side_effect=ImportError("polars")) as load:
            with self.assertRaises(ImportError):
                library_app.main(["--check-startup"])
        load.assert_called_once_with(library_app._LIBRARY)


if __name__ == "__main__":
    unittest.main()
