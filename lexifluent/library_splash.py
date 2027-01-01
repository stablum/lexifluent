"""Show what is loading until the main window is ready, e.g. on a computer with a slow disk.

Only small modules belong here: the loading screen has to appear before the large ones load.
Example: `with VisibleLaunch(out_dir) as launch: launch.load("lexifluent.library_language_pairs")`.
"""

from __future__ import annotations

import importlib
from concurrent import futures
from pathlib import Path
from types import ModuleType

from PySide6 import QtCore, QtGui, QtWidgets

import lexifluent
from lexifluent import cfg
from lexifluent import i18n
from lexifluent import library_theme
from lexifluent import startup


_WIDTH = 580
_LOGO = 56
_BAR = 1000  # Steps of the progress bar, fine enough to move with single modules.
_FRAME = 0.05  # Seconds between updates while modules load.
# Its thread stays until the app quits. Polars' memory allocator on Windows takes the thread that loads it for the main
# one, and crashes when a later thread gets the address of that one after it ended (pola-rs/polars#31525).
_LOADER = futures.ThreadPoolExecutor(1, thread_name_prefix="module-loader")
_STYLE = """
QFrame#loadingScreen { background: #171a21; border: 1px solid #485567; }
QLabel { font-family: "Segoe UI"; font-size: 10pt; color: #8f9aaa; }
QLabel#loadingName { font-size: 18pt; font-weight: 700; color: #ffffff; }
QLabel#loadingPercent { font-size: 14pt; font-weight: 600; color: #eef2f7; }
QLabel[state="done"] { color: #83e5b3; }
QLabel[state="current"] { color: #8fc7ff; }
QProgressBar { border: 0; border-radius: 4px; background: #303844; }
QProgressBar::chunk { border-radius: 4px; background: #63adfa; }
"""


class QuietLaunch:
    """Open the app without showing anything, e.g. in the tray at sign-in."""

    def __enter__(self) -> QuietLaunch:
        return self

    def __exit__(self, *_error) -> None:
        """Leave nothing behind; a visible launch also closes its window here, e.g. before an error message."""

    def load(self, module: str) -> ModuleType:
        """Import the large part of the app, e.g. everything behind the main window."""

        return importlib.import_module(module)

    def finish(self) -> None:
        """Mark the launch as successful once the main window is ready."""


class VisibleLaunch(QuietLaunch):
    """Keep a loading screen up to date until the main window takes over."""

    def __init__(self, out_dir: Path) -> None:
        """Compare with the previous launch of the same library, e.g. to divide the progress bar."""

        self._progress = startup.Progress(out_dir / "library" / "last-launch.json")
        self._screen: _LoadingScreen | None = _LoadingScreen(self._progress, str(out_dir))

    def __enter__(self) -> VisibleLaunch:
        """Paint the window before any slow work starts."""

        startup.listen(self._step)
        self._step(startup.Stage.MODULES)
        self._screen.show()
        QtWidgets.QApplication.processEvents()
        return self

    def __exit__(self, *_error) -> None:
        self._close()

    def _close(self) -> None:
        """Take the window down once, e.g. after the launch or before an error message."""

        startup.listen(None)
        if self._screen is not None:
            self._screen.close()
            self._screen.deleteLater()
            self._screen = None

    def _step(self, stage: startup.Stage, detail: str = "") -> None:
        """Repaint at once, since the work that follows blocks the event loop, e.g. building the main window.

        Handling events here would also fire the timers of a half-built main window.
        """

        self._progress.step(stage, detail)
        self._screen.refresh()

    def load(self, module: str) -> ModuleType:
        """Import on another thread, so that the window keeps responding when one module takes seconds to read."""

        with startup.watch_imports(self._progress.module):
            job = _LOADER.submit(importlib.import_module, module)
            while futures.wait([job], timeout=_FRAME).not_done:
                self._screen.refresh()
                QtWidgets.QApplication.processEvents()
        loaded = job.result()
        count = self._progress.paces()[startup.Stage.MODULES].steps - 1  # The first step opened this window.
        self._progress.details[startup.Stage.MODULES] = i18n.nt("{count} module", "{count} modules", count)
        return loaded

    def finish(self) -> None:
        """Hand over to the main window and remember the pace of this launch."""

        self._progress.save()
        self._close()


class _Row:
    """Show one stage of the launch on a line, e.g. `● Library   Dutch · English   0.1 s`."""

    # Symbols of the interface font itself. Windows searches 0.2 s for a font with others, e.g. a check mark.
    _MARKS = {"waiting": "○", "current": "●", "done": "●"}

    def __init__(self, grid: QtWidgets.QGridLayout, number: int, stage: startup.Stage) -> None:
        self._stage = stage
        self._state = ""
        self._mark, self._title, self._detail, self._time = labels = [QtWidgets.QLabel() for _ in range(4)]
        self._title.setText(i18n.tr(stage.value))
        self._detail.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        # A long detail must not widen the window, e.g. a module name or the name of a learner.
        self._detail.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self._time.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        for column, label in enumerate(labels):
            grid.addWidget(label, number, column)

    def refresh(self, progress: startup.Progress, paces: dict[startup.Stage, startup.Pace]) -> None:
        """Mark the stage as waiting, current or done, e.g. with its duration once the next one has begun."""

        begun = self._stage in paces
        current = begun and self._stage is next(reversed(paces))
        state = "current" if current else "done" if begun else "waiting"
        if state == self._state and not current:
            return
        detail = progress.details.get(self._stage, "")
        width = self._detail.width()
        self._detail.setText(self._detail.fontMetrics().elidedText(detail, QtCore.Qt.TextElideMode.ElideRight, width))
        if state == self._state:
            return
        self._state = state
        self._mark.setText(self._MARKS[state])
        if state == "done":
            self._time.setText(i18n.tr("{seconds:.1f} s", seconds=paces[self._stage].seconds))
        for label in (self._mark, self._title):
            label.setProperty("state", state)
            label.style().unpolish(label)
            label.style().polish(label)


class _LoadingScreen(QtWidgets.QFrame):
    """List the stages of a launch above a progress bar, in the saved theme, language and font size."""

    def __init__(self, progress: startup.Progress, library: str) -> None:
        """Name the library too, e.g. when `--out-dir` opens another one than usual."""

        flags = QtCore.Qt.WindowType.SplashScreen | QtCore.Qt.WindowType.FramelessWindowHint
        super().__init__(None, flags)
        self._progress = progress
        self.setObjectName("loadingScreen")
        self.setWindowTitle(lexifluent.APP_NAME)
        library_theme.style_widget(self, _STYLE)
        scale = (QtWidgets.QApplication.instance().property("uiFontSize") or library_theme.BASE_SIZE) / library_theme.BASE_SIZE

        logo = QtWidgets.QLabel()
        pixmap = QtGui.QPixmap(str(cfg.LAUNCHER_ICON))
        pixmap.setDevicePixelRatio(pixmap.width() / _LOGO)
        logo.setPixmap(pixmap)
        name = QtWidgets.QLabel(lexifluent.APP_NAME)
        name.setObjectName("loadingName")
        version = QtWidgets.QLabel(f"v{lexifluent.__version__}")
        folder = QtWidgets.QLabel()
        folder.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        header = QtWidgets.QGridLayout()
        header.setHorizontalSpacing(14)
        header.setVerticalSpacing(0)
        header.addWidget(logo, 0, 0, 2, 1)
        header.addWidget(name, 0, 1)
        header.addWidget(version, 0, 2, QtCore.Qt.AlignmentFlag.AlignRight)
        header.addWidget(folder, 1, 1, 1, 2)
        header.setColumnStretch(1, 1)

        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setColumnMinimumWidth(0, round(16 * scale))  # The marks differ in width.
        grid.setVerticalSpacing(7)
        grid.setColumnStretch(2, 1)
        self._rows = [_Row(grid, number, stage) for number, stage in enumerate(startup.Stage)]

        self._bar = QtWidgets.QProgressBar()
        self._bar.setRange(0, _BAR)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)
        self._time = QtWidgets.QLabel()
        self._percent = QtWidgets.QLabel()
        self._percent.setObjectName("loadingPercent")
        footer = QtWidgets.QHBoxLayout()
        footer.addWidget(self._time, 1)
        footer.addWidget(self._percent)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 18)
        layout.setSpacing(18)
        layout.addLayout(header)
        layout.addLayout(grid)
        layout.addWidget(self._bar)
        layout.addLayout(footer)
        if not progress.same_version:
            note = QtWidgets.QLabel(i18n.tr("The first start after installing or updating takes longer."))
            note.setWordWrap(True)
            layout.addWidget(note)

        self.setFixedWidth(round(_WIDTH * scale))
        self.refresh()
        self.adjustSize()
        room = folder.width()
        folder.setText(folder.fontMetrics().elidedText(library, QtCore.Qt.TextElideMode.ElideMiddle, room))
        area = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.center() - self.rect().center())

    def refresh(self) -> None:
        """Paint the current state immediately, without waiting for the event loop."""

        paces = self._progress.paces()
        for row in self._rows:
            row.refresh(self._progress, paces)
        fraction = self._progress.fraction()
        self._bar.setValue(round(_BAR * fraction))
        self._percent.setText(f"{int(100 * fraction)}%")
        times = [i18n.tr("{seconds} s so far", seconds=self._progress.seconds())]
        if self._progress.last_seconds is not None:
            times.append(i18n.tr("{seconds} s last time", seconds=self._progress.last_seconds))
        self._time.setText(" · ".join(times))
        self.layout().activate()
        self.repaint()
