"""Exercise desktop requests while practice occupies the shared pool."""

import os
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtTest, QtWidgets

from lexifluent import ai_models, ai_profiles, library_ai_models
from lexifluent import library_updates, library_workers, releases


class DesktopWorkerTests(unittest.TestCase):
    """Drive native controls on a busy laptop, e.g. during slow grading."""

    def setUp(self):
        """Occupy the last shared thread, e.g. with a pending provider response."""

        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        pool = QtCore.QThreadPool.globalInstance()
        limit = pool.maxThreadCount()
        busy, release = threading.Event(), threading.Event()

        def exercise():
            """Hold the last worker until the simulated correction completes."""
            busy.set()
            release.wait(5)

        pool.setMaxThreadCount(1)
        self.addCleanup(pool.waitForDone, 2000)
        self.addCleanup(pool.setMaxThreadCount, limit)
        self.addCleanup(release.set)
        pool.start(exercise)
        self.assertTrue(busy.wait(2))

    def test_catalog_during_synthesis(self):
        """Refresh model names while both speech workers and the provider pool are busy."""

        speech = library_workers.Pool.SPEECH.pool()
        release = threading.Event()
        self.addCleanup(speech.waitForDone, 2000)
        self.addCleanup(release.set)
        for _ in range(speech.maxThreadCount()):
            speech.start(lambda: release.wait(5))
        picker = library_ai_models.Picker(None)
        self.addCleanup(picker.deleteLater)
        provider = ai_profiles.Provider.OPENROUTER
        picker.select(provider)
        with mock.patch.object(ai_models, "catalog", return_value=()) as catalog:
            picker._refresh.click()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(2000))
            self.app.processEvents()
            catalog.assert_called_once_with(provider, refresh=True)
            self.assertTrue(picker._refresh.isEnabled())

    def test_busy_pool_does_not_delay_update(self):
        """Publish the new tag before a long-running exercise task finishes."""

        bar = library_updates.UpdateStatusBar(None)
        check = library_updates.UpdateCheck(self.app)
        self.addCleanup(bar.deleteLater)
        self.addCleanup(check.deleteLater)
        bar.check_requested.connect(check.check_now)
        found = QtTest.QSignalSpy(check.available)
        tag = releases.Release("0.8.12")
        with mock.patch.object(releases, "latest", return_value=tag):
            QtTest.QTest.mouseClick(bar, QtCore.Qt.MouseButton.LeftButton)
            for _ in range(100):
                if found.count():
                    break
                QtTest.QTest.qWait(10)
            self.assertEqual(found.count(), 1)
            self.assertEqual(found.at(0), [tag])
