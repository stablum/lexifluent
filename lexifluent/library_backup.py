"""Verified catalog snapshots and their independent startup worker.

Example: `StartupBackup(db.path, app)` keeps ten backups without delaying Qt.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore

from lexifluent import i18n
from lexifluent import library_workers
from lexifluent import catalog_backup


KEEP = 10
_NAME = re.compile(r"catalog-\d{8}T\d{12}Z")


class Backups:
    """Publish complete SQLite snapshots before rotating older ones; e.g. a live WAL catalog."""

    def __init__(self, path: Path) -> None:
        """Keep backups beside their catalog; e.g. a custom output root stays self-contained."""

        self._path = path.resolve()
        self._folder = self._path.parent / "backups"

    def run(self, report: Callable[[str], None]) -> Path:
        """Copy committed state and retain ten verified snapshots; e.g. on every library launch."""

        for stale in self._files(".partial"):
            catalog_backup.discard(stale)
        target = self._folder / f"catalog-{catalog_backup.timestamp()}.sqlite3"
        catalog_backup.publish(
            self._path, target, started=lambda: report(i18n.tr("Backup · Saving catalog in the background…")),
        )
        # Finish rotation even if Quit arrives after publication.
        for old in self._files(".sqlite3")[:-KEEP]:
            old.unlink()
        report(i18n.tr("Backup · Saved {target} · newest {keep} retained", target=target, keep=KEEP))
        return target

    def _files(self, suffix: str) -> list[Path]:
        """Select only owned timestamped files; e.g. a manual rescue copy is never rotated."""

        paths = self._folder.glob(f"catalog-*{suffix}")
        return sorted(
            path for path in paths
            if _NAME.fullmatch(path.stem) and path.is_file() and not path.is_symlink()
        )


class StartupBackup(QtCore.QObject):
    """Schedule one cancellable backup outside the pipeline queue; e.g. quiet tray startup."""

    message = QtCore.Signal(str)

    def __init__(self, path: Path, parent: QtCore.QObject) -> None:
        """Defer all backup I/O until a worker runs; e.g. the window can show immediately."""

        super().__init__(parent)
        self._pool = QtCore.QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._task: library_workers.BackgroundTask | None = library_workers.BackgroundTask(Backups(path).run)
        self._task.signals.progress.connect(self.message)
        self._task.signals.failed.connect(self._failed)
        self._task.signals.finished.connect(self._finished)
        self._task.signals.cancelled.connect(self._finished)
        QtCore.QTimer.singleShot(0, self, self._start)

    def _start(self) -> None:
        """Dispatch at most once after Qt starts; e.g. no copying happens in the constructor."""

        if self._task:
            self._pool.start(self._task)

    def _failed(self, message: str, _trace: str) -> None:
        """Keep failures nonmodal and visible in the activity trace; e.g. a full backup disk."""

        self.message.emit(f"✗ Catalog backup · {message}")
        self._finished()

    def _finished(self, *_args: object) -> None:
        """Release the completed worker reference; e.g. later Quit has nothing left to cancel."""

        self._task = None

    def stop(self) -> None:
        """Cancel without waiting on the GUI thread; e.g. Quit during a locked-source retry."""

        if self._task:
            self._task.cancel()
        self._pool.clear()
