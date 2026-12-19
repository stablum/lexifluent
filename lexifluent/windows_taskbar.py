"""Give Explorer explicit taskbar metadata for Python-hosted library windows."""

import ctypes as ct
import logging
from pathlib import Path
import uuid

from PySide6 import QtCore, QtGui

import lexifluent
from lexifluent import cfg
from lexifluent import windows_startup


APP_ID = "Lexifluent.Desktop"
# Windows SDK IPropertyStore and PKEY_AppUserModel property family.
_STORE = uuid.UUID("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99").bytes_le
_FAMILY = uuid.UUID("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3").bytes_le
_COMMAND, _ICON, _NAME, _ID = 2, 3, 4, 5


class _StringValue(ct.Structure):
    """Represent a borrowed VT_LPWSTR PROPVARIANT, e.g. a shell icon path."""

    _fields_ = [("kind", ct.c_ushort), ("reserved", ct.c_ushort * 3),
                ("text", ct.c_wchar_p), ("padding", ct.c_void_p)]


def _write(hwnd: int, props: dict[int, str]) -> None:
    """Set window properties before Explorer groups the button, e.g. on first show."""

    store = ct.c_void_p()
    shell = ct.OleDLL("shell32")
    shell.SHGetPropertyStoreForWindow(ct.c_void_p(hwnd), _STORE, ct.byref(store))
    # IUnknown::Release and IPropertyStore::SetValue occupy slots 2 and 6.
    release = ct.WINFUNCTYPE(ct.c_ulong)(2, "Release")
    assign = ct.WINFUNCTYPE(ct.HRESULT, ct.c_void_p, ct.c_void_p)(6, "SetValue")
    try:
        for key, text in props.items():
            value = _StringValue(kind=31, text=text)
            assign(store, _FAMILY + key.to_bytes(4, "little"), ct.byref(value))
    finally:
        release(store)


class _TaskbarIcon(QtCore.QObject):
    """Retry after Explorer times out, e.g. while the first catalog is loading."""

    def eventFilter(self, window, event) -> bool:
        """Wait for Qt to process events after startup or a restore from the tray."""

        if event.type() == QtCore.QEvent.Type.Show:
            QtCore.QTimer.singleShot(400, self, self._refresh)
        return False

    def _refresh(self) -> None:
        """Create fresh native handles so Explorer reloads even unchanged artwork."""

        self.parent().setWindowIcon(QtGui.QIcon(str(cfg.WINDOWS_ICON)))


def configure(window, root: Path) -> None:
    """Brand each native library window, including one opened by switching pairs."""

    window.installEventFilter(_TaskbarIcon(window))
    command = windows_startup.launch_command(root, hidden=False)
    try:
        _write(int(window.winId()), {
            _COMMAND: command,
            _ICON: f"{cfg.WINDOWS_ICON},0",
            _NAME: lexifluent.APP_NAME,
            _ID: APP_ID,
        })
    except OSError:
        logging.exception("Explorer could not register the Lexifluent taskbar icon")
