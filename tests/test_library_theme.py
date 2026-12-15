"""Exercise dark library controls on a light desktop, e.g. Windows 10."""

import os
import statistics
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtGui, QtWidgets

from lexifluent import library_theme


class LibraryThemeTests(unittest.TestCase):
    """Check actual paints because native styles can ignore colors, e.g. on menu bars."""

    def test_light_desktop(self):
        """Start with white surfaces and include popup widgets, e.g. the language list."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.addCleanup(app.setPalette, app.palette())
        self.addCleanup(app.setStyle, app.style().objectName())
        app.setStyle("Windows")
        app.setPalette(QtGui.QPalette(QtGui.QColor("white"), QtGui.QColor("white")))
        library_theme.install(app)

        window = QtWidgets.QMainWindow()
        self.addCleanup(window.deleteLater)
        library_theme.style_widget(window, library_theme.STYLE)
        bar = window.menuBar()
        menu = bar.addMenu("Channel")
        menu.addAction("Settings")
        tabs = QtWidgets.QTabBar(window)
        tabs.addTab("History")
        editor = QtWidgets.QTextEdit("Example", window)
        combo = QtWidgets.QComboBox(window)
        combo.addItems(["Dutch", "Italian"])
        combo.resize(240, 32)
        combo.showPopup()
        self.addCleanup(combo.hidePopup)
        for widget in (bar, menu, tabs, editor, combo.view()):
            with self.subTest(control=type(widget).__name__):
                widget.resize(240, max(32, widget.sizeHint().height()))
                frame = widget.grab().toImage()
                self.assertFalse(frame.isNull())
                # The median ignores glyph positions, borders and focus outlines.
                background = statistics.median(
                    frame.pixelColor(x, y).lightness()
                    for x in range(2, frame.width(), 5)
                    for y in range(2, frame.height(), 5)
                )
                fg = widget.palette().color(widget.foregroundRole())
                self.assertLess(background, 100)
                self.assertGreater(fg.lightness(), 200)
