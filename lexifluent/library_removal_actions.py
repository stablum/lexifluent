"""Confirm selected and filtered cleanup through the same native removal flow.

Example: select Watched, then choose Remove filtered downloads to reclaim space.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_lanes as lanes
from lexifluent import library_model
from lexifluent import library_types as types
from lexifluent import library_workers
from lexifluent import library_yields


class RemovalActionsMixin:
    """Keep removal scope, confirmation, and worker dispatch in one UI concern.

    Example: `LibraryWindow` shares these slots with toolbar and menu actions.
    """

    def _can_remove(self, record: types.VideoRecord | None) -> bool:
        """Refuse only this video's own processing, e.g. allow it while another one is transcribed."""

        return bool(
            record and self._cleanup_task is None
            and not self._is_video_active(record.meta.identity.video_id)
            and self._service.removable(record)
        )

    def _remove_selected(self) -> None:
        """Confirm one selected video's files; e.g. Shift+Delete preserves its history."""

        record = self._selected_record()
        if not self._can_remove(record):
            return
        video_id = record.meta.identity.video_id
        manifest = self._service.video_yields(video_id)
        selection = library_yields.YieldSelection((
            library_yields.YieldItem(record.meta.identity.title, manifest),
        ))
        if not manifest.paths or not self._confirm_yields(selection):
            return
        if not self._can_remove(record):
            # The queue may have reached this video while the dialog was open.
            message = i18n.tr('Already queued or processing · {title}', title=record.meta.identity.title)
            self.statusBar().showMessage(message, 4_000)
            return

        def remove(report: Callable[[str], None]) -> int:
            """Bind the exact approved manifest; e.g. the worker reports each unlink."""

            return self._service.remove_yields(manifest, report)

        self._run_cleanup(i18n.tr('Removing download…'), remove, lambda _: self._drop_request(video_id))

    def _remove_filtered(self) -> None:
        """Snapshot all matching rows, independent of selection or scrolling.

        Example: Watched plus a channel and search cleans up only that intersection.
        """

        if self._cleanup_task:
            return
        proxy = self._ui.catalog.proxy
        video_ids: list[str] = []
        for row in range(proxy.rowCount()):
            record = proxy.index(row, 0).data(QtCore.Qt.ItemDataRole.UserRole)
            video_ids.append(record.meta.identity.video_id)
        excluded = frozenset(self._video_queue)

        def inspect(report: Callable[[str], None]) -> library_yields.YieldSelection:
            """Inventory files outside the GUI thread; e.g. a library with 500 matches."""

            return self._service.yield_selection(video_ids, report, excluded=excluded)

        self._run_cleanup(i18n.tr('Inspecting filtered downloads…'), inspect, self._remove_inspected)

    def _remove_inspected(self, selection: library_yields.YieldSelection) -> None:
        """Review a frozen preview before starting removal; e.g. filters may have changed."""

        if not selection.items:
            message = i18n.tr('No removable downloads or generated files matched the captured filters.')
            if selection.skipped:
                message += i18n.tr(' Skipped {len} active or pending video(s).', len=len(selection.skipped))
            QtWidgets.QMessageBox.information(self, i18n.tr('Remove filtered downloads'), message)
            return
        if not self._confirm_yields(selection, filtered=True):
            return
        excluded = frozenset(self._video_queue)

        def remove(report: Callable[[str], None]) -> library_yields.RemovalResult:
            """Recheck protected videos before executing; e.g. a newly queued repair."""

            return self._service.remove_yield_selection(selection, report, excluded=excluded)

        self._run_cleanup(i18n.tr('Removing filtered downloads…'), remove, self._removed_filtered)

    def _run_cleanup(
        self, label: str, fn: Callable[[Callable[[str], None]], object], finished: Callable[[object], None],
    ) -> None:
        """Start at once, beside other work if needed; e.g. free disk space during a long transcription.

        An idle window lends it the processing lane, because then Cancel can stop a large cleanup.
        """

        task = library_workers.BackgroundTask(fn)
        self._cleanup_task = task

        def release(*_result: object) -> None:
            """Permit the next cleanup before any completion handler runs; e.g. removal after its preview."""

            self._cleanup_task = None

        if not self._busy:
            for signal in (task.signals.finished, task.signals.failed, task.signals.cancelled):
                signal.connect(release)
            self._run_task(lanes.Lane.PROCESS, lanes.Run(label, task), finished)
            return

        # Beside the lane, only `_cleanup_task` keeps the worker's signals alive. A separate release
        # slot would delete them before Qt delivers the outcome, so each handler releases by itself.

        def done(result: object) -> None:
            """Publish the outcome, then start the video that waited; e.g. the next queued download."""

            release()
            if self._quitting:
                return
            self._ui.trace.append_message(f"✓ {label}")
            finished(result)
            self._continue_video_queue()

        def failed(message: str, trace: str) -> None:
            """Explain the problem without touching the active pipeline; e.g. a file open in mpv."""

            release()
            if self._quitting:
                return
            self.refresh()
            self._report_failure(label, message, trace, heading=i18n.tr('Library task failed'))
            self._continue_video_queue()

        task.signals.progress.connect(self._report_progress)
        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)
        self._ui.trace.append_message(f"▶ {label}")
        self._update_actions()
        library_workers.Pool.UTILITY.pool().start(task)

    def _confirm_yields(
        self, selection: library_yields.YieldSelection, *, filtered: bool = False,
    ) -> bool:
        """Share exact-file confirmation and retained-history wording across removal scopes.

        Example: Cancel is the default even for a filter matching the whole library.
        """

        count = len(selection.items)
        title = i18n.tr('Remove filtered downloads?') if filtered else i18n.tr('Remove download and yields?')
        scope = i18n.tr('{count} matching video(s)', count=count) if filtered else selection.items[0].title
        text = i18n.tr('Remove downloads and generated files for {scope}?\n{file_count} managed file(s)', scope=scope, file_count=selection.file_count)
        if filtered:
            text += i18n.tr(' · approximately {value}', value=library_model.format_size(selection.size_bytes))
        box = QtWidgets.QMessageBox(
            QtWidgets.QMessageBox.Icon.Warning, title, text,
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.Cancel,
            self,
        )
        box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.Cancel)
        info = i18n.tr('Entries are marked Removed. Catalog entries, download and watch history stay, and you can download again.')
        if filtered:
            info += i18n.tr(' This uses the filter matches captured when you clicked, including rows outside the viewport.')
            info += i18n.tr(' Playing videos and pending or interrupted pipelines are skipped.')
        box.setInformativeText(info)
        details = [f"{item.title}\n" + "\n".join(map(str, item.yields.paths)) for item in selection.items]
        if selection.skipped:
            details.append(i18n.tr('Skipped active or pending videos:\n') + "\n".join(selection.skipped))
        box.setDetailedText("\n\n".join(details))
        return box.exec() == QtWidgets.QMessageBox.StandardButton.Yes

    def _removed_filtered(self, result: library_yields.RemovalResult) -> None:
        """Refresh the catalog and show the completed scope; e.g. 12 watched downloads."""

        self.refresh()
        message = i18n.tr('Removed {videos} download(s) and {files} file(s).', videos=result.videos, files=result.files)
        if result.skipped:
            message += i18n.tr(' Skipped {skipped} active or pending video(s).', skipped=result.skipped)
        self.statusBar().showMessage(message, 10_000)
        self._ui.trace.append_message(message)
