"""Exercise the desktop window policy with Qt, including small panel-reduced screens."""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets

from lexifluent import library_layout


class Window(library_layout.LayoutMixin, QtWidgets.QMainWindow):
    """Use a real native layout with a simulated screen, e.g. a 1024px laptop."""

    def screen(self):
        """Keep desktop dimensions independent of the test host, e.g. Windows CI."""

        return self.desktop


class WindowFitTests(unittest.TestCase):
    """Check window state and usable content, e.g. after a hidden startup."""

    def setUp(self):
        """Represent a wide catalog with a fixed minimum, as on first launch."""

        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.window = Window()
        self.addCleanup(self.window.close)
        self.window.desktop = mock.Mock()
        catalog = QtWidgets.QWidget()
        catalog.setMinimumSize(1080, 620)
        self.window.setCentralWidget(catalog)
        self.window.setMinimumSize(1050, 650)
        self.window.resize(1480, 900)

    def test_open(self):
        """Maximize for either overflowing dimension and preserve a fitting normal size."""

        for width, height, maximized in [(1920, 1040, False), (1600, 870, True), (1366, 1000, True)]:
            with self.subTest(width=width, height=height):
                self.window.desktop.availableGeometry.return_value = QtCore.QRect(0, 0, width, height)
                self.window.show()
                self.app.processEvents()
                self.assertEqual(self.window.isMaximized(), maximized)
                if not maximized:
                    self.assertEqual(self.window.size(), QtCore.QSize(1480, 900))
                self.window.hide()
                self.window.setWindowState(QtCore.Qt.WindowState.WindowNoState)
                self.window.resize(1480, 900)

    def test_small_desktop(self):
        """Keep the catalog reachable even below the usual minimum, e.g. 800 by 560."""

        self.window.desktop.availableGeometry.return_value = QtCore.QRect(0, 0, 800, 560)
        self.window.show()
        self.app.processEvents()
        self.assertTrue(self.window.isMaximized())
        self.assertLess(self.window.minimumWidth(), 800)
        self.assertLess(self.window.minimumHeight(), 560)
        scroll = self.window.centralWidget()
        self.assertIsInstance(scroll, QtWidgets.QScrollArea)
        scroll.resize(780, 500)
        self.assertGreater(scroll.horizontalScrollBar().maximum(), 0)
        self.assertGreater(scroll.verticalScrollBar().maximum(), 0)
