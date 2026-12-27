"""Persist adjustable catalog geometry independently from window construction.

Example: `LayoutMixin._store_ui_layout(window)` saves columns and pane sizes.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_model


_TABLE_LAYOUT_SETTING = "video_table_header_v1"
_CATALOG_LAYOUT_SETTING = "video_catalog_splitter_v1"
_DETAILS_SETTING = "video_details_visibility"
LAYOUT_SAVE_DELAY_MS = 250


def _decode_state(encoded: str) -> QtCore.QByteArray | None:
    """Decode persisted Qt state without trusting a corrupt setting.

    Example: `_decode_state(db.setting(key, ""))` feeds `restoreState()`.
    """

    if not encoded:
        return None
    try:
        state = QtCore.QByteArray.fromBase64(encoded.encode("ascii"))
    except UnicodeEncodeError:
        return None
    return state if not state.isEmpty() else None


def _encode_state(widget: QtWidgets.QHeaderView | QtWidgets.QSplitter) -> str:
    """Encode a native header or splitter state for the settings table.

    Example: `_encode_state(splitter)` preserves its manual sizes.
    """

    return bytes(widget.saveState().toBase64()).decode("ascii")


def _overflows(size: QtCore.QSize, available: QtCore.QSize) -> bool:
    """Compare both axes independently, e.g. a wide desktop with a bottom panel."""

    return not available.isEmpty() and size.boundedTo(available) != size


class CatalogSplitter(QtWidgets.QSplitter):
    """Adapt to available table height until the user chooses, e.g. on a laptop."""

    preference_changed = QtCore.Signal(str)

    def __init__(self, table: QtWidgets.QTableView, detail: QtWidgets.QWidget):
        """Keep both panes alive so collapsing preserves e.g. chapter selection."""

        super().__init__(QtCore.Qt.Orientation.Vertical)
        self.setObjectName("catalogSplitter")
        self.setChildrenCollapsible(False)
        self.setHandleWidth(9)
        self.addWidget(table)
        self.addWidget(detail)
        self._table = table
        self._detail = detail
        self._mode = "auto"
        self.toggle = QtGui.QAction(i18n.tr("Details"), self)
        self.toggle.setCheckable(True)
        self.toggle.setToolTip(i18n.tr("Show or hide video details and chapters"))
        self.toggle.triggered.connect(self._choose)
        self._detail.hide()

    def _choose(self, visible: bool) -> None:
        """Save explicit visibility separately from e.g. the last divider position."""

        self.restore_visibility("open" if visible else "closed")
        self.preference_changed.emit(self._mode)
        if visible:
            QtCore.QTimer.singleShot(0, self, self._reveal_selection)

    def _reveal_selection(self) -> None:
        """Keep the selected row in sight after expansion, e.g. near the bottom."""

        index = self._table.currentIndex()
        if index.isValid():
            horizontal = self._table.horizontalScrollBar()
            offset = horizontal.value()
            self._table.scrollTo(index)
            horizontal.setValue(offset)

    def restore_visibility(self, mode: str) -> None:
        """Reserve room for six rows plus headers and a normal 240px inspector."""

        self._mode = mode
        rows = 6 * self._table.verticalHeader().defaultSectionSize()
        threshold = rows + self._table.horizontalHeader().sizeHint().height() + 240 + self.handleWidth()
        visible = mode == "open" or (mode != "closed" and self.height() >= threshold)
        self.toggle.setChecked(visible)
        self._detail.setVisible(visible)

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """Reevaluate automatic visibility, e.g. when maximizing the window."""

        super().resizeEvent(event)
        if self._mode == "auto":
            self.restore_visibility("auto")


class LayoutMixin:
    """Own default, persisted, and resettable catalog geometry behavior.

    Example: `LibraryWindow` mixes this beside its UI-construction concern.
    """

    def show(self) -> None:
        """Fit explicit opens, including the first tray restore after a quiet login."""

        if self.isVisible() or self.isFullScreen():
            super().show()
            return

        available = self.screen().availableGeometry().size()
        if not available.isEmpty():
            self._fit_workspace(available)
            if _overflows(self.frameSize(), available):
                self.showMaximized()
                return
        super().show()
        # Some window managers only supply title bar dimensions after mapping.
        QtCore.QTimer.singleShot(0, self, self._check_frame)

    def _check_frame(self) -> None:
        """Catch a late frame overflow, e.g. a 900px client on a 900px desktop."""

        if not self.isVisible() or self.windowState() != QtCore.Qt.WindowState.WindowNoState:
            return
        available = self.screen().availableGeometry().size()
        if _overflows(self.frameSize(), available):
            self.showMaximized()

    def _fit_workspace(self, available: QtCore.QSize) -> None:
        """Let the desktop shrink the window and keep wide controls reachable, e.g. at 1024px."""

        minimum = self.minimumSize()
        if _overflows(minimum, available):
            # Explicit dimensions override Qt's automatic layout minimum.
            self.setMinimumSize(
                minimum.width() if minimum.width() <= available.width() else 1,
                minimum.height() if minimum.height() <= available.height() else 1,
            )
        hint = self.minimumSizeHint()
        if not _overflows(hint, available) or isinstance(self.centralWidget(), QtWidgets.QScrollArea):
            return
        scroll = QtWidgets.QScrollArea()
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        # A click on an empty area must not take the caret out of an answer.
        scroll.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.takeCentralWidget())
        self.setCentralWidget(scroll)

    @contextmanager
    def _preserve_catalog_scroll(self) -> Iterator[None]:
        """Keep browsing anchored while channel results replace the model.

        Example: new uploads above the visible rows do not move the reading position.
        """

        ui = self._ui.catalog
        table = ui.table
        top = table.indexAt(QtCore.QPoint(0, 0))
        record = ui.proxy.data(top, QtCore.Qt.ItemDataRole.UserRole) if top.isValid() else None
        anchor_id = record.meta.identity.video_id if record else None
        vertical = table.verticalScrollBar().value()
        horizontal = table.horizontalScrollBar().value()
        sidebar = ui.channels.verticalScrollBar().value()
        try:
            yield
        finally:
            table.doItemsLayout()
            row = ui.model.row_for(anchor_id) if anchor_id else None
            anchor = ui.proxy.mapFromSource(ui.model.index(row, 0)) if row is not None else QtCore.QModelIndex()
            if anchor.isValid() and vertical:
                # At the top, keep new uploads visible; elsewhere, follow the previous top video.
                table.scrollTo(anchor, QtWidgets.QAbstractItemView.ScrollHint.PositionAtTop)
            else:
                table.verticalScrollBar().setValue(vertical)
            table.horizontalScrollBar().setValue(horizontal)
            ui.channels.verticalScrollBar().setValue(sidebar)

    @staticmethod
    def _apply_default_catalog_layout(splitter: QtWidgets.QSplitter) -> None:
        """Give the table most space while retaining a useful inspector.

        Example: View -> Reset video inspector size restores this proportion.
        """

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([600, 240])

    @staticmethod
    def _apply_default_table_layout(
        table: QtWidgets.QTableView,
        model: library_model.VideoTableModel,
    ) -> None:
        """Enable interactive columns and apply readable shipped defaults.

        Example: View -> Reset column layout restores widths and order.
        """

        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionsMovable(True)
        header.setFirstSectionMovable(True)
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        for visual_idx, column in enumerate(range(model.columnCount())):
            header.moveSection(header.visualIndex(column), visual_idx)
            size = model.headerData(
                column,
                QtCore.Qt.Orientation.Horizontal,
                QtCore.Qt.ItemDataRole.SizeHintRole,
            )
            if isinstance(size, QtCore.QSize):
                table.setColumnWidth(column, size.width())

    def _restore_table_layout(self) -> None:
        """Restore Qt's versioned header state after safe defaults.

        Example: reopening restores column widths and positions.
        """

        encoded = self._service.db.setting(_TABLE_LAYOUT_SETTING, "")
        state = _decode_state(encoded)
        if state is not None:
            self._ui.catalog.table.horizontalHeader().restoreState(state)

    def _restore_catalog_layout(self) -> None:
        """Restore the user-selected table-to-inspector height proportion.

        Example: reopening keeps the detail pane where it was dragged.
        """

        splitter = self._ui.catalog.splitter
        splitter.restore_visibility(self._service.db.setting(_DETAILS_SETTING, "auto"))
        encoded = self._service.db.setting(_CATALOG_LAYOUT_SETTING, "")
        state = _decode_state(encoded)
        if state is not None:
            splitter.restoreState(state)

    def _store_visibility(self, mode: str) -> None:
        """Save intentional choices only, e.g. closing Details on a large display."""

        self._service.db.set_setting(_DETAILS_SETTING, mode)

    def _schedule_layout_store(self, *_change: int) -> None:
        """Debounce repeated header and splitter drags into one settings write.

        Example: resizing the inspector restarts the short save timer.
        """

        self._layout_timer.start(LAYOUT_SAVE_DELAY_MS)

    def _store_ui_layout(self) -> None:
        """Flush both independently restorable catalog layout states.

        Example: shutdown preserves columns and inspector height.
        """

        self._store_table_layout()
        self._store_catalog_layout()

    def _store_table_layout(self) -> None:
        """Persist the native header state containing widths and order.

        Example: shutdown flushes the latest table arrangement.
        """

        header = self._ui.catalog.table.horizontalHeader()
        self._service.db.set_setting(_TABLE_LAYOUT_SETTING, _encode_state(header))

    def _store_catalog_layout(self) -> None:
        """Persist the adjustable table-to-inspector splitter position.

        Example: dragging stores `video_catalog_splitter_v1`.
        """

        splitter = self._ui.catalog.splitter
        self._service.db.set_setting(_CATALOG_LAYOUT_SETTING, _encode_state(splitter))

    def _reset_table_layout(self) -> None:
        """Return every video column to its shipped order and width.

        Example: View -> Reset column layout repairs an awkward arrangement.
        """

        catalog = self._ui.catalog
        self._apply_default_table_layout(catalog.table, catalog.model)
        self._layout_timer.stop()
        self._store_table_layout()

    def _reset_catalog_layout(self) -> None:
        """Return the resizable video inspector to its shipped height.

        Example: View -> Reset video inspector size recovers an awkward split.
        """

        self._store_visibility("auto")
        self._ui.catalog.splitter.restore_visibility("auto")
        self._apply_default_catalog_layout(self._ui.catalog.splitter)
        self._layout_timer.stop()
        self._store_catalog_layout()
