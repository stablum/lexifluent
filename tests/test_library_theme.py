"""Exercise both library themes on an offscreen desktop."""

import os
import statistics
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from lexifluent import library_db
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
        combo.hidePopup()
        library_theme.apply_theme(light=True)
        self.addCleanup(library_theme.apply_theme, light=False)
        combo.showPopup()
        for widget in (bar, menu, tabs, editor, combo.view()):
            with self.subTest(light_control=type(widget).__name__):
                frame = widget.grab().toImage()
                self.assertFalse(frame.isNull())
                background = frame.pixelColor(frame.width() - 3, frame.height() // 2).lightness()
                self.assertGreater(background, 160)
                self.assertLess(widget.palette().color(widget.foregroundRole()).lightness(), 110)

    def test_toggle_keeps_open_widgets_and_restores_shared_preference(self):
        """Click in one window and recolor cached controls without replacing a draft."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        library_theme.install(app)
        self.addCleanup(library_theme.apply_theme, light=False)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.sqlite3"
            db = library_db.LibraryDb(path)
            db.initialize()
            windows = [QtWidgets.QWidget(), QtWidgets.QWidget()]
            first, second = [library_theme.ThemeButton(db) for _ in windows]
            for window, toggle in zip(windows, (first, second), strict=True):
                self.addCleanup(window.deleteLater)
                QtWidgets.QVBoxLayout(window).addWidget(toggle)
            windows[0].show()
            editor = QtWidgets.QLineEdit(windows[1])
            editor.setText("My answer")
            label = QtWidgets.QLabel(windows[1])
            library_theme.rich_text(label, '<span style="color:#ffd166">#ffd166</span>')
            rail = QtWidgets.QListWidget(windows[1])
            item = QtWidgets.QListWidgetItem("Correct", rail)
            library_theme.item_color(rail, item, "#83e5af")
            dark_accent = item.foreground().color()
            self.assertFalse(first.isChecked())
            self.assertEqual(first.text(), "")
            self.assertTrue(first.accessibleName())
            self.assertTrue(first.toolTip())
            self.assertFalse(first.icon().isNull())
            sun = first.icon().pixmap(first.iconSize()).toImage()
            sun_tip = first.toolTip()
            QtTest.QTest.mouseClick(first, QtCore.Qt.MouseButton.LeftButton)
            self.assertTrue(second.isChecked())
            self.assertNotEqual(second.toolTip(), sun_tip)
            moon = second.icon().pixmap(second.iconSize()).toImage()
            self.assertNotEqual(moon, sun)
            self.assertEqual(first.icon().pixmap(first.iconSize()).toImage(), moon)
            self.assertEqual(editor.text(), "My answer")
            self.assertIn('color:#785205">#ffd166', label.text())
            self.assertNotEqual(item.foreground().color(), dark_accent)

            library_theme.apply_theme(light=False)
            self.assertFalse(first.isChecked())
            library_theme.restore_theme(library_db.LibraryDb(path))
            self.assertTrue(first.isChecked())
            QtTest.QTest.keyClick(first, QtCore.Qt.Key.Key_Space)
            self.assertFalse(second.isChecked())
            self.assertEqual(second.icon().pixmap(second.iconSize()).toImage(), sun)
            self.assertEqual(db.setting("ui_theme", ""), "dark")
            self.assertEqual(item.foreground().color(), dark_accent)
