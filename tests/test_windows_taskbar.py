"""Exercise Windows taskbar grouping independently of desktop shortcuts."""

import ctypes as ct
import sys
import unittest

from lexifluent import cfg
from lexifluent import windows_taskbar


@unittest.skipUnless(sys.platform == "win32", "Requires Windows Explorer properties")
class TaskbarTests(unittest.TestCase):
    """Check the shell properties that Qt window icons alone cannot verify."""

    def test_native_icon(self):
        """Read back the running window icon, e.g. after a language switch."""

        from PySide6 import QtWidgets

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        if app.platformName() != "windows":
            self.skipTest("Requires a native Windows handle")
        window = QtWidgets.QMainWindow()
        windows_taskbar.configure(window, cfg.PROJECT_DIR)
        store = ct.c_void_p()
        hwnd = ct.c_void_p(window.winId())
        ct.OleDLL("shell32").SHGetPropertyStoreForWindow(hwnd, windows_taskbar._STORE, ct.byref(store))
        self.addCleanup(ct.WINFUNCTYPE(ct.c_ulong)(2, "Release"), store)
        read = ct.WINFUNCTYPE(ct.HRESULT, ct.c_void_p, ct.c_void_p)(5, "GetValue")
        props = {}
        for key in (2, 3, 4, 5):
            value = windows_taskbar._StringValue()
            read(store, windows_taskbar._FAMILY + key.to_bytes(4, "little"), ct.byref(value))
            props[key] = value.text
            ct.windll.ole32.PropVariantClear(ct.byref(value))
        self.assertIn("lexifluent.pyw", props[2])
        self.assertNotIn("--start-hidden", props[2])
        self.assertEqual(props[3], f"{cfg.WINDOWS_ICON},0")
        self.assertTrue(props[4])
        self.assertEqual(props[5], windows_taskbar.APP_ID)

    def test_icon_refresh_after_show(self):
        """Get a fresh icon after Qt resumes, e.g. following a slow catalog open."""

        from PySide6 import QtWidgets, QtTest

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        if app.platformName() != "windows":
            self.skipTest("Requires a native Windows handle")
        window = QtWidgets.QMainWindow()
        self.addCleanup(window.close)
        windows_taskbar.configure(window, cfg.PROJECT_DIR)
        window.show()
        initial = window.windowIcon().cacheKey()
        QtTest.QTest.qWait(650)
        self.assertFalse(window.windowIcon().isNull())
        self.assertNotEqual(initial, window.windowIcon().cacheKey())
