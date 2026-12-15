"""Show Linux setup output while the desktop is closed, including under WSLg."""

import codecs
import os
import subprocess
import sys

from PySide6 import QtCore, QtGui, QtWidgets

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_locale


class UpdateWindow(QtWidgets.QDialog):
    """Keep the installer transcript visible without relying on a terminal emulator."""

    def __init__(self, desktop_pid: int, out_dir: str) -> None:
        """Wait for the old desktop to release its library before running setup."""

        super().__init__()
        self._desktop_pid = desktop_pid
        self._out_dir = out_dir
        self.setWindowTitle("Lexifluent")
        self.resize(720, 390)
        self._log = QtWidgets.QPlainTextEdit(readOnly=True, maximumBlockCount=2000)
        self._log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self._buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        self._buttons.rejected.connect(self.reject)
        self._buttons.hide()
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self._log)
        layout.addWidget(self._buttons)

        self._decode = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._installer = QtCore.QProcess(self)
        self._installer.setWorkingDirectory(str(cfg.PROJECT_DIR))
        self._installer.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.MergedChannels)
        self._installer.readyReadStandardOutput.connect(self._read_output)
        self._installer.errorOccurred.connect(self._process_error)
        self._installer.finished.connect(self._installed)
        self._log.setPlainText(i18n.tr("Waiting for Lexifluent to close…") + "\n")
        self._timer = QtCore.QTimer(self, interval=200)
        self._timer.timeout.connect(self._wait_for_desktop)
        self._timer.start()

    def reject(self) -> None:
        """Keep setup running if the user tries to dismiss its window mid-update."""

        if self._buttons.isVisible():
            super().reject()

    def _wait_for_desktop(self) -> None:
        """Start the usual noninteractive installer once the app process exits."""

        try:
            os.kill(self._desktop_pid, 0)
        except ProcessLookupError:
            self._timer.stop()
            self._installer.start("/bin/sh", ["./install.sh", "--update"], QtCore.QIODevice.OpenModeFlag.ReadOnly)

    def _read_output(self) -> None:
        """Append complete text even when the pipe splits a UTF-8 character."""

        output = bytes(self._installer.readAllStandardOutput())
        self._log.moveCursor(QtGui.QTextCursor.MoveOperation.End)
        self._log.insertPlainText(self._decode.decode(output))
        self._log.ensureCursorVisible()

    def _process_error(self, error: QtCore.QProcess.ProcessError) -> None:
        """Expose failures starting the installer, which have no finished signal."""

        if error == QtCore.QProcess.ProcessError.FailedToStart:
            self._log.appendPlainText(self._installer.errorString())
            self._buttons.show()

    def _installed(self, code: int, status: QtCore.QProcess.ExitStatus) -> None:
        """Reopen the original library only after the installer exits successfully."""

        self._read_output()
        self._log.insertPlainText(self._decode.decode(b"", final=True))
        if code or status != QtCore.QProcess.ExitStatus.NormalExit:
            self._log.appendPlainText(i18n.tr("Lexifluent update failed (exit {code}).", code=code))
            self._buttons.show()
            return
        self._log.appendPlainText(i18n.tr("Reopening Lexifluent…"))
        try:
            subprocess.Popen(
                ["/bin/sh", "./launch.sh", "--out-dir", self._out_dir], cwd=cfg.PROJECT_DIR,
                stdin=subprocess.DEVNULL, start_new_session=True,
            )
        except OSError as exc:
            self._log.appendPlainText(i18n.tr("Could not reopen Lexifluent") + "\n" + str(exc))
            self._buttons.show()
            return
        self.accept()


def main(argv: list[str]) -> int:
    """Run the updater as a separate desktop process, e.g. after a confirmed update."""

    pid, out_dir, locale = argv
    app = QtWidgets.QApplication(["Lexifluent"])
    library_locale.install(app, locale)
    window = UpdateWindow(int(pid), out_dir)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
