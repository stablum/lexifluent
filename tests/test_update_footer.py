"""Exercise the desktop update path, e.g. while practice occupies the shared pool."""

import os
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtTest, QtWidgets

from lexifluent import library_updates, releases


class FooterTests(unittest.TestCase):
    """Drive native footer clicks, e.g. on a laptop with no spare shared workers."""

    def test_busy_pool_does_not_delay_update(self):
        """Publish the new tag before a long-running exercise task finishes."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        bar = library_updates.UpdateStatusBar(None)
        check = library_updates.UpdateCheck(app)
        bar.check_requested.connect(check.check_now)
        found = QtTest.QSignalSpy(check.available)
        pool = QtCore.QThreadPool.globalInstance()
        limit = pool.maxThreadCount()
        busy, release = threading.Event(), threading.Event()

        def exercise():
            """Hold the last worker until the simulated correction completes."""
            busy.set()
            release.wait(5)

        pool.setMaxThreadCount(1)
        pool.start(exercise)
        tag = releases.Release("0.8.12")
        with mock.patch.object(releases, "latest", return_value=tag):
            try:
                self.assertTrue(busy.wait(2))
                QtTest.QTest.mouseClick(bar, QtCore.Qt.MouseButton.LeftButton)
                for _ in range(100):
                    if found.count():
                        break
                    QtTest.QTest.qWait(10)
                self.assertEqual(found.count(), 1)
                self.assertEqual(found.at(0), [tag])
            finally:
                release.set()
                pool.setMaxThreadCount(limit)
                pool.waitForDone(2000)
                check.deleteLater()
                bar.deleteLater()
