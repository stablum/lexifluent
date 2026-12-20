"""Check for stable releases and hand off installation to the checkout updater."""

import os
from pathlib import Path
import subprocess
import sys

from PySide6 import QtCore, QtGui, QtWidgets

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_workers
from lexifluent import proc
from lexifluent import releases


def offer_install(window: QtWidgets.QWidget, release: releases.Release, out_dir: Path) -> bool:
    """Hand off to the platform updater, reopening the same library after success."""

    root = cfg.PROJECT_DIR
    script = {"win32": "update.cmd", "linux": "lexifluent/linux_updater.py"}.get(sys.platform)
    if script is None or not (root / ".git").exists() or not (root / script).is_file():
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(release.url))
        return False

    buttons = QtWidgets.QMessageBox.StandardButton
    answer = QtWidgets.QMessageBox.question(
        window, i18n.tr("Update {version} available", version=release.version),
        i18n.tr("Quit Lexifluent and run the updater now?"), buttons.Yes | buttons.Cancel, buttons.Cancel,
    )
    if answer != buttons.Yes:
        return False

    env = os.environ | {"UV_PROJECT_ENVIRONMENT": str(proc.venv_paths()["venv_dir"].resolve())}
    try:
        if sys.platform == "win32":
            env["LEXIFLUENT_UPDATE_OUT_DIR"] = str(out_dir)
            subprocess.Popen(_windows_update_cmd(), cwd=root, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
        else:
            env["GIT_TERMINAL_PROMPT"] = "0"
            cmd = [sys.executable, "-m", "lexifluent.linux_updater", str(os.getpid()), str(out_dir), i18n.language()]
            subprocess.Popen(cmd, cwd=root, env=env, start_new_session=True, stdin=subprocess.DEVNULL)
    except OSError as exc:
        QtWidgets.QMessageBox.warning(window, i18n.tr("Could not start the updater"), str(exc))
        return False
    return True


def _windows_update_cmd() -> list[str]:
    """Use a separate console while Windows replaces files used by the desktop."""

    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    powershell = system / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Wait for the process to release its workers and Python DLLs before changing the environment.
    command = rf"""
Wait-Process -Id {os.getpid()} -ErrorAction SilentlyContinue
& .\update.cmd --from-app
if ($LASTEXITCODE -ne 0) {{ exit $LASTEXITCODE }}
Write-Host 'Reopening Lexifluent...'
try {{
    $ErrorActionPreference = 'Stop'
    & .\tools\launch-windows.ps1 -Detach $env:UV_PROJECT_ENVIRONMENT --out-dir $env:LEXIFLUENT_UPDATE_OUT_DIR
    if ($LASTEXITCODE -ne 0) {{ throw "Launcher exited with code $LASTEXITCODE." }}
}} catch {{
    Write-Host 'Lexifluent could not reopen. Open launch.cmd to try again.' -ForegroundColor Red
    Write-Host $_
    & $env:ComSpec /d /c pause
    exit 1
}}
"""
    return [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command]


class UpdateStatusBar(QtWidgets.QStatusBar):
    """Use a click on the footer to request a fresh version check."""

    check_requested = QtCore.Signal()

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        super().__init__(parent)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip(i18n.tr("Check for updates"))
        self._feedback = QtWidgets.QLabel()
        self.addPermanentWidget(self._feedback)
        self._feedback.hide()
        self._feedback_timer = QtCore.QTimer(self)
        self._feedback_timer.setSingleShot(True)
        self._feedback_timer.timeout.connect(self._feedback.hide)

    @QtCore.Slot(str)
    def show_correction(self, message: str) -> None:
        """Expire the last heartbeat automatically, e.g. when grading ends."""
        self.showMessage(message, 3000)

    @QtCore.Slot(str)
    def show_check_status(self, message: str) -> None:
        """Display check feedback alongside existing pipeline activity."""

        self._feedback.setText(message)
        self._feedback.show()
        self._feedback_timer.start(6000)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        """Handle footer and label clicks while child buttons retain their actions."""

        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.check_requested.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


class UpdateCheck(QtCore.QObject):
    """Check once after startup and daily while the desktop app stays open."""

    available = QtCore.Signal(object)
    status = QtCore.Signal(str)

    def __init__(self, parent: QtCore.QCoreApplication) -> None:
        """Delay the first network request until startup settles."""

        super().__init__(parent)
        self._stopped = False
        self._checking = False
        self._manual = False
        # A manual check must be able to start even when every practice worker is busy.
        self._pool = QtCore.QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._check)
        self._timer.start(20_000)
        parent.aboutToQuit.connect(self._stop)

    def _stop(self) -> None:
        """Prevent a late HTTP result from starting another timer during shutdown."""

        self._stopped = True
        self._timer.stop()

    @QtCore.Slot()
    def check_now(self) -> None:
        """Check immediately, coalescing clicks during an in-flight request."""

        if self._stopped:
            return
        self._manual = True
        self.status.emit(i18n.tr("Checking for updates…"))
        self._check()

    def _check(self) -> None:
        """Start a small independent worker so update checks never delay playback."""

        if self._stopped or self._checking:
            return
        self._timer.stop()
        self._checking = True
        task = library_workers.BackgroundTask(self._latest)
        task.signals.finished.connect(self._finished)
        task.signals.failed.connect(self._failed)
        self._pool.start(task)

    @staticmethod
    def _latest(_report) -> releases.Release | None:
        """Fetch stable version tags on the worker thread."""

        return releases.latest()

    @QtCore.Slot(object)
    def _finished(self, release: releases.Release | None) -> None:
        """Publish a successful result without clearing an existing notice on network errors."""

        if self._stopped:
            return
        if release:
            self.available.emit(release)
        if self._manual:
            self.status.emit(i18n.tr("Update {version} available", version=release.version) if release
                             else i18n.tr("Lexifluent is up to date"))
        self._reschedule()

    @QtCore.Slot(str, str)
    def _failed(self, _message: str, _trace: str) -> None:
        """Report manual failures and keep background failures quiet."""

        if self._stopped:
            return
        if self._manual:
            self.status.emit(i18n.tr("Could not check for updates"))
        self._reschedule()

    def _reschedule(self) -> None:
        """Resume the daily schedule after the sole outstanding check completes."""

        self._checking = self._manual = False
        self._timer.start(24 * 60 * 60 * 1000)
