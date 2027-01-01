"""Run the real desktop app on a sandbox, cut off from the outside, and execute commands sent to it.

Example: `python drive.py DIR` opens the window; `sandbox.py send DIR` then clicks in it.
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

import sandbox

SB = sandbox.check(Path(sys.argv[1]))
_DEAD_PROXY = "http://127.0.0.1:9"
_LOCAL = {"127.0.0.1", "::1", "localhost"}
_WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_FILE_CHANGES = {"os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.truncate", "shutil.rmtree"}
_REGISTRY_CHANGES = {"winreg.SetValue", "winreg.CreateKey", "winreg.DeleteValue", "winreg.DeleteKey"}
_LOG = open(SB / "app.log", "a", encoding="utf-8", buffering=1)


def log(kind: str, text: str) -> None:
    """Record one event, e.g. a blocked request or an uncaught exception."""

    _LOG.write(f"{time.strftime('%H:%M:%S')} [{kind}] {text}\n")


def _inside(target) -> bool:
    """Accept only paths in the sandbox, e.g. never the real catalog."""

    if isinstance(target, int):
        return True  # An already open file descriptor.
    text = os.fsdecode(target)
    return text.lower() in {"", "nul", ":memory:"} or Path(os.path.abspath(text)).is_relative_to(SB)


def _allowed(event: str, args: tuple) -> bool:
    """Judge one Python-level action. Native code, such as Qt itself, does not pass through here."""

    match event:
        case "socket.connect":
            return not isinstance(args[1], tuple) or str(args[1][0]) in _LOCAL
        case "socket.getaddrinfo":
            return str(args[0]) in _LOCAL
        case "subprocess.Popen" | "os.startfile":
            return False
        case "sqlite3.connect":
            return str(args[0]).startswith("file:") or _inside(args[0])
        case "open":
            writes = any(char in (args[1] or "") for char in "wax+") or (args[2] or 0) & _WRITE
            return not writes or _inside(args[0])
    return event not in _REGISTRY_CHANGES and (event not in _FILE_CHANGES or _inside(args[0]))


def _guard(event: str, args: tuple) -> None:
    """Stop anything that would leave the sandbox, e.g. a paid request or a download."""

    if not _allowed(event, args):
        log(f"BLOCKED {event}", str(args)[:300])
        raise PermissionError(f"sandbox blocked {event}")


class _Tee(io.TextIOBase):
    """Send the app's console output to the log, e.g. progress lines from workers."""

    def __init__(self, kind: str) -> None:
        self._kind = kind

    def writable(self) -> bool:
        """Present a normal text stream to `print`."""

        return True

    def write(self, text: str) -> int:
        """Log each non-empty piece, e.g. a warning."""

        if text.strip():
            log(self._kind, text.rstrip())
        return len(text)


def _isolate() -> None:
    """Close the ways out before any app code loads, including the user's stored API keys."""

    import keyring
    from keyring.backends import null

    tmp = str(SB / "tmp")
    os.environ.update({"TEMP": tmp, "TMP": tmp, "TMPDIR": tmp, "OPENAI_API_KEY": "", "HTTP_PROXY": _DEAD_PROXY,
                       "HTTPS_PROXY": _DEAD_PROXY, "ALL_PROXY": _DEAD_PROXY})
    tempfile.tempdir = tmp
    sys.dont_write_bytecode = True
    keyring.set_keyring(null.Keyring())
    if sys.platform == "win32":
        import winsound

        winsound.PlaySound = lambda *_: None  # Listening exercises play recordings aloud.
    sys.addaudithook(_guard)
    sys.excepthook = lambda *error: log("EXCEPTION", "".join(traceback.format_exception(*error)))
    threading.excepthook = lambda error: log("EXCEPTION", "".join(traceback.format_exception(error.exc_value)))
    sys.stdout, sys.stderr = _Tee("out"), _Tee("err")


_isolate()

from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

from lexifluent import library_app  # noqa: E402 The rest loads behind the loading screen, as in a normal launch.

app = QtWidgets.QApplication(["lexifluent"])
_LEFT = QtCore.Qt.MouseButton.LeftButton


def win():
    """Return the window on screen; after a language switch the previous one stays loaded but hidden."""

    from lexifluent import library_gui

    windows = [w for w in app.topLevelWidgets() if isinstance(w, library_gui.LibraryWindow)]
    return next((w for w in windows if w.isVisible()), windows[0])


def db():
    """Open the shown library's database API, e.g. `db().practice.active()`."""

    return win()._service.db


def query(sql: str, *params) -> list[tuple]:
    """Read saved rows, e.g. to confirm that an answer was stored."""

    with db().catalog.connect() as conn:
        return [tuple(row) for row in conn.execute(sql, params)]


def visible(kind=QtWidgets.QWidget, root=None) -> list:
    """List widgets the user can see, e.g. `visible(QtWidgets.QTableView)`."""

    return [w for w in (root or win()).findChildren(kind) if w.isVisible()]


def label(widget) -> str:
    """Join a widget's text and tooltip, e.g. to find an icon-only button."""

    names = ("text", "toolTip", "accessibleName")
    return " ".join(str(getattr(widget, name)()) for name in names if hasattr(widget, name)).replace("\n", " ").strip()


def buttons(root=None) -> list[str]:
    """Describe the visible buttons, marking disabled ones, e.g. before choosing what to click."""

    found = visible(QtWidgets.QAbstractButton, root)
    return [f"{type(b).__name__} {label(b)[:90]!r}{'' if b.isEnabled() else ' (off)'}" for b in found]


def texts(root=None) -> list[str]:
    """Read the visible labels, e.g. the current question and its feedback."""

    return [text for w in visible(QtWidgets.QLabel, root) if (text := w.text().strip())]


def click(target, root=None) -> str:
    """Click a widget, or the first visible button containing a text, once this command has returned.

    The delay lets a click open a dialog without blocking the answer. Look at the result in the next command.
    """

    if isinstance(target, str):
        wanted = target.lower()
        found = [b for b in visible(QtWidgets.QAbstractButton, root) if wanted in label(b).lower()]
        if not found:
            raise LookupError(f"no visible button {target!r}")
        target = found[0]
    QtCore.QTimer.singleShot(0, target, lambda: QtTest.QTest.mouseClick(target, _LEFT))
    return label(target)


def enter(text: str, widget=None) -> str:
    """Type into a field, by default the page's answer box. `QTest.keyClicks` aborts on letters such as é."""

    if widget is None:
        kinds = (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)
        fields = [w for kind in kinds for w in visible(kind, page()) if w.isEnabled() and not w.isReadOnly()]
        if not fields:
            raise LookupError("no answer box is open; a correction may still be showing")
        widget = fields[0]
    widget.setFocus()
    event = QtGui.QInputMethodEvent()
    event.setCommitString(text)
    app.sendEvent(widget, event)
    return type(widget).__name__


def tab(idx: int) -> None:
    """Open a main tab: 0 library, 1 vocabulary, 2 practice, 3 exercise settings, 4 settings, 5 AI, 6 resources, 7 trace."""

    bar = win()._workspace_tabs
    QtTest.QTest.mouseClick(bar, _LEFT, pos=bar.tabRect(idx).center())


def page():
    """Return the open practice page, or the whole window before Practice has been opened."""

    view = win()._practice
    return view._tabs.currentWidget() if view and view.isVisible() else win()


def modes() -> list:
    """List the practice sidebar's buttons in order, e.g. `click(modes()[3])`."""

    return visible(QtWidgets.QAbstractButton, win()._practice._nav)


def reuse_rounds() -> None:
    """Open rounds already saved in the copy, since preparing newer ones needs AI. Skips the normal round loading."""

    from lexifluent import practice_tracks

    data = db()

    def loader(track):
        """Bind one practice track, e.g. dictation."""

        def load(*_args, **_options):
            """Return the track's unfinished round as if it had just been prepared."""

            active, scope = data.practice_op(track.kind, "active"), track.session_filter
            if found := active(scope[1]) if scope else active():
                return found
            raise RuntimeError("No saved round for this mode")

        return load

    for idx, track in enumerate(practice_tracks.Track):
        panel = win()._practice._panels.get(idx)
        if panel is not None and hasattr(panel, "load_round"):
            panel.load_round = loader(track)


def switch_pair() -> str:
    """Choose the next language pair from the menu, which is filled only when it opens."""

    menu = win().pair_menu
    menu.aboutToShow.emit()
    action = next(a for a in menu.actions() if a.isCheckable() and not a.isChecked())
    QtCore.QTimer.singleShot(0, action.trigger)
    return action.text()


def shot(name: str, widget=None) -> Path:
    """Save a picture of the window, e.g. `shot("quiz")`, even if other windows cover it."""

    path = SB / "shots" / f"{name}.png"
    (widget or win()).grab().save(str(path))
    return path


def leave() -> str:
    """Quit through the app's own button so its normal shutdown runs."""

    return click(next(b for b in visible(QtWidgets.QAbstractButton) if type(b).__name__ == "QuitButton"))


def _poll(names: dict) -> None:
    """Run a command left by `sandbox.py send`; names it defines stay available to later ones."""

    cmd = SB / "cmd.py"
    if not cmd.is_file():
        return
    code = cmd.read_text(encoding="utf-8")
    cmd.unlink()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            exec(compile(code, "command", "exec"), names)
        except Exception:
            traceback.print_exc(file=out)
    partial = SB / "out.tmp"
    partial.write_text(out.getvalue(), encoding="utf-8")
    partial.replace(SB / "out.txt")


def main() -> int:
    """Open the app and serve commands until it quits, e.g. through `leave()`."""

    QtCore.qInstallMessageHandler(lambda _mode, _context, text: log("qt", text))
    # Leaving out the module's own dunder names keeps this file's lines out of a command's traceback.
    names = {name: value for name, value in globals().items() if not name.startswith("__")}
    timer = QtCore.QTimer()
    timer.timeout.connect(lambda: _poll(names))
    timer.start(60)
    log("driver", "starting")
    code = library_app.main(["--out-dir", str(SB)])
    log("driver", f"exit {code}")
    return code


if __name__ == "__main__":
    status = main()
    _LOG.flush()
    os._exit(status)  # The replaced streams cannot survive interpreter shutdown.
