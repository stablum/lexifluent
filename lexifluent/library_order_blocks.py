"""Native sentence blocks with drag placement and a diagram of corrected movement."""

from itertools import cycle
import math

from PySide6 import QtCore, QtGui, QtWidgets

from lexifluent import library_theme
from lexifluent import i18n
from lexifluent import word_order


_ROLE = QtCore.Qt.ItemDataRole.UserRole  # The block ID, followed by its color and whether it is being dragged.
_LEFT = QtCore.Qt.MouseButton.LeftButton
_COLORS = (
    "#90c7f3", "#c6b0f5", "#8ed6b2", "#f5bd8b", "#a5dce6", "#e6abcc",
    "#e5d189", "#b6c6fc", "#a9d2a8", "#f4abaa", "#9bd4d2", "#d6c1ae",
    "#ead59e", "#b6b5f4",
)
_COMMA = "#b8c7d9"  # Neutral, so that equal commas look equal and leave enough colors for the words.


def chip_size(metrics, label: str, available: int) -> QtCore.QSize:
    """Measure the complete label, wrapping long phrases instead of clipping the answer."""

    width = min(max(72, available), metrics.horizontalAdvance(label) + 32)
    box = metrics.boundingRect(QtCore.QRect(0, 0, width - 24, 400), QtCore.Qt.TextFlag.TextWordWrap, label)
    return QtCore.QSize(width, max(36, box.height() + 16))


def paint_chip(painter, rect, label, color, *, focused=False) -> None:
    """Keep bright text on dark tiles with a shared accent outline for each block."""

    accent = library_theme.color(color)
    base = library_theme.color("#192230")
    # A subtle tint keeps each fill dark while the outline carries the identity.
    fill = QtGui.QColor.fromRgbF(*(dark * .88 + bright * .12 for dark, bright in zip(base.getRgbF(), accent.getRgbF(), strict=True)))
    painter.setPen(QtGui.QPen(accent, 2 if focused else 1.4))
    painter.setBrush(fill)
    painter.drawRoundedRect(rect, 7, 7)
    if focused:
        painter.setPen(QtGui.QPen(library_theme.color("#edf5ff"), 1))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 4, 4)
    painter.setPen(library_theme.color("#f1f5fb"))
    inner = rect.adjusted(10, 0, -10, 0)
    flags = int(QtCore.Qt.AlignmentFlag.AlignCenter) | int(QtCore.Qt.TextFlag.TextWordWrap)
    painter.drawText(inner, flags, label)


def paint_slot(painter, rect, color, *, opacity=.34) -> None:
    """Outline a free destination, e.g. the gap below a dragged block or a stop in the replay."""

    painter.save()
    painter.setOpacity(opacity)
    painter.setPen(QtGui.QPen(library_theme.color(color), 1, QtCore.Qt.PenStyle.DashLine))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(rect, 7, 7)
    painter.restore()


class _Delegate(QtWidgets.QStyledItemDelegate):
    """Paint a large readable chip while retaining native keyboard and accessibility support."""

    def paint(self, painter, option, index) -> None:
        """Draw the chip and focus ring independently of the system highlight color, or a gap while it is dragged."""

        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setFont(option.font)
        rect, color = QtCore.QRectF(option.rect.adjusted(2, 2, -2, -2)), index.data(_ROLE + 1)
        if index.data(_ROLE + 2):
            paint_slot(painter, rect, color, opacity=.8)
        else:
            selected = bool(option.state & (QtWidgets.QStyle.StateFlag.State_Selected | QtWidgets.QStyle.StateFlag.State_HasFocus))
            paint_chip(painter, rect, index.data(), color, focused=selected)
        painter.restore()


class _Tiles(QtWidgets.QListWidget):
    """Provide a wrapping, accessible tile list, e.g. bank or assembled answer."""

    moved = QtCore.Signal(int, bool, int)

    def __init__(self, board, *, answer: bool) -> None:
        """Lay out the blocks while the board owns the one true ordering and `_Carrier` handles drags."""

        super().__init__(board)
        self.answer = answer
        self.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.setMovement(QtWidgets.QListView.Movement.Static)
        self.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setSpacing(3)
        self.setWordWrap(False)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(_Delegate(self))
        library_theme.style_widget(
            self, "QListWidget {font-size:12pt;background:#171f2d;border:1px solid #40516a;"
            "border-radius:8px;padding:5px;min-height:70px;max-height:105px;}",
        )

        self.itemClicked.connect(self._toggle)

    def _toggle(self, item) -> None:
        """A click appends to the answer or returns a block to its bank."""

        self.moved.emit(item.data(_ROLE), not self.answer, -1)

    def resizeEvent(self, event) -> None:
        """Reflow long blocks on narrow windows, including after a scrollbar appears."""

        super().resizeEvent(event)
        self._fit_items()

    def changeEvent(self, event) -> None:
        """Reflow tiles after an exercise size change even when their view keeps its width."""

        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange:
            self._fit_items()

    def _fit_items(self) -> None:
        """Measure existing items without rebuilding the learner's arrangement."""

        available = self.viewport().width() - 12
        for idx in range(self.count()):
            item = self.item(idx)
            size = chip_size(self.fontMetrics(), item.text(), available)
            if item.sizeHint() != size:
                item.setSizeHint(size)

    def grip(self, pos: QtCore.QPoint) -> QtWidgets.QListWidgetItem | None:
        """Find the block that can be picked up at a point, e.g. none once the answer is checked."""

        return self.itemAt(pos) if self.isEnabled() else None

    def keyPressEvent(self, event) -> None:
        """Let Space move a block and Ctrl+Left/Right adjust its position in the answer."""

        current = self.currentItem()
        if current is not None:
            if event.key() in (QtCore.Qt.Key.Key_Space, QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
                self._toggle(current)
                return
            arrows = (QtCore.Qt.Key.Key_Left, QtCore.Qt.Key.Key_Right)
            if self.answer and event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier and event.key() in arrows:
                offset = -1 if event.key() == arrows[0] else 2
                self.moved.emit(current.data(_ROLE), True, max(0, self.currentRow() + offset))
                return
        super().keyPressEvent(event)


class _Carrier(QtWidgets.QWidget):
    """Carry one block under the pointer while a gap shows where it will land, e.g. *graag* before *zwemmen*.

    It follows plain mouse events because a system drag cannot move the other blocks aside and varies by platform.
    """

    def __init__(self, board, bank: _Tiles, answer: _Tiles) -> None:
        """Watch both lists, since a block can leave either one and land in either one."""

        super().__init__(board)
        self._board, self._bank, self._answer = board, bank, answer
        self._block, self._face = None, ("", _COLORS[0])  # The pressed block's ID, then its label and color.
        self._offset = QtCore.QPoint()  # From the pointer in the pressed list to this chip's corner on the board.
        # Each place pairs a possible sentence with the corner of its gap. There are none unless a block is carried.
        self._places, self._order = [], None
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        for view in (bank, answer):
            view.viewport().setMouseTracking(True)  # The pointer turns into a hand above a movable block.
            for widget in (view, view.viewport()):
                widget.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:
        """Take over once a pressed block moves, while a plain click still reaches its list."""

        kind, cursor = QtCore.QEvent.Type, QtCore.Qt.CursorShape
        if isinstance(watched, _Tiles):  # Only keys go to the list itself; the rest goes to its viewport.
            if not self._places or event.type() != kind.KeyPress:
                return False
            if event.key() == QtCore.Qt.Key.Key_Escape:
                self._settle(drop=False)
            return True
        match event.type():
            case kind.Hide | kind.EnabledChange | kind.WindowDeactivate:
                self._settle(drop=False)
                watched.unsetCursor()
            case kind.MouseButtonPress | kind.MouseButtonDblClick if event.button() == _LEFT:
                self._press(watched.parent(), event.position().toPoint())
            case kind.MouseMove if self._block is not None and event.buttons() & _LEFT:
                self._carry(event.position().toPoint())
                if self._places:
                    watched.setCursor(cursor.ClosedHandCursor)
                return True
            case kind.MouseMove:
                movable = watched.parent().grip(event.position().toPoint())
                watched.setCursor(cursor.OpenHandCursor if movable else cursor.ArrowCursor)
            case kind.MouseButtonRelease if self._places and event.button() == _LEFT:
                self._settle(drop=True)
                watched.setCursor(cursor.OpenHandCursor)
                return True
        return False

    def _press(self, view: _Tiles, pos: QtCore.QPoint) -> None:
        """Take the place and look of the pressed block, in case the press becomes a drag."""

        self._settle(drop=False)
        self._block = None
        if (item := view.grip(pos)) is not None:
            rect = view.visualItemRect(item)
            self._block, self._face = item.data(_ROLE), (item.text(), item.data(_ROLE + 1))
            self.setGeometry(QtCore.QRect(view.viewport().mapTo(self._board, rect.topLeft()), rect.size()))
            self._offset = self.pos() - pos

    def _carry(self, pos: QtCore.QPoint) -> None:
        """Follow the pointer within the board and move the gap when another place is nearer."""

        corner = self._offset + pos
        if not self._places:
            if (corner - self.pos()).manhattanLength() < QtWidgets.QApplication.startDragDistance():
                return
            self._lift()
        room = self._board.size() - self.size()
        self.move(max(0, min(corner.x(), room.width())), max(0, min(corner.y(), room.height())))
        if (order := self._landing()) != self._order:
            self._order = order
            self._board.arrange(order, self._block, lifted=True)

    def _lift(self) -> None:
        """Try the block at every place in the sentence, so each gap is where the list really wraps it."""

        rest, scroll = [block for block in self._board.selected if block != self._block], self._answer.verticalScrollBar()
        for idx in range(len(rest) + 1):
            order = [*rest[:idx], self._block, *rest[idx:]]
            self._board.arrange(order, self._block, lifted=True)
            corner = self._answer.visualItemRect(self._answer.item(idx)).topLeft()
            self._places.append((order, corner + QtCore.QPoint(0, scroll.value())))
        self._order = None
        self.raise_()
        self.show()

    def _landing(self) -> list[int]:
        """Return the sentence that a drop here would give, e.g. without the block when it is over the bank."""

        if self.geometry().center().y() < (self._bank.geometry().bottom() + self._answer.y()) // 2:
            return self._places[0][0][1:]  # The first place has the block in front of all others.
        scroll = QtCore.QPoint(0, self._answer.verticalScrollBar().value())
        here = self._answer.viewport().mapFrom(self._board, self.pos()) + scroll

        def distance(place) -> tuple[int, int]:
            """Compare lines first, then positions along the line."""

            gap = place[1] - here
            return abs(gap.y()), abs(gap.x())

        return min(self._places, key=distance)[0]

    def _settle(self, *, drop: bool) -> None:
        """End a drag with the previewed sentence, or put the block back, e.g. after Esc or Alt+Tab."""

        if not self._places:
            return
        block, self._block = self._block, None
        self._places.clear()
        self.hide()
        if drop:
            self._board.place(self._order, block)
        else:
            self._board.arrange(self._board.selected, block)

    def paintEvent(self, _event) -> None:
        """Look like the block that was picked up, with the focus ring."""

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setFont(self._answer.font())
        paint_chip(painter, QtCore.QRectF(self.rect().adjusted(2, 2, -2, -2)), *self._face, focused=True)


class Board(QtWidgets.QWidget):
    """Coordinate the available blocks and the draft, with the same order for clicking and dragging."""

    changed = QtCore.Signal(list)

    def __init__(self, correction) -> None:
        """Show both destinations at once, so returning an unwanted block is always possible."""

        super().__init__()
        self._blocks, self._tray, self._selected = [], [], []
        self._colors = {}
        self._correction = correction
        self._bank, self._answer = _Tiles(self, answer=False), _Tiles(self, answer=True)
        self._bank_label = QtWidgets.QLabel(i18n.tr('Available blocks'))
        answer_label = QtWidgets.QLabel(i18n.tr('Your sentence'))
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for label, view in ((self._bank_label, self._bank), (answer_label, self._answer)):
            view.setAccessibleName(label.text())
            layout.addWidget(label)
            layout.addWidget(view)
            view.moved.connect(self._move)
        layout.addWidget(self._correction)
        self._correction.hide()
        self._carrier = _Carrier(self, self._bank, self._answer)

    @property
    def selected(self) -> list[int]:
        """Read a copy so callers cannot change the board without repainting."""

        return self._selected.copy()

    @property
    def colors(self) -> dict[int, str]:
        """Reuse shuffled, answer-neutral colors for the correction arrows."""

        return self._colors

    def open(self, blocks: list[str], tray: list[int], selected: list[int]) -> None:
        """Open a saved bank in its original random order and restore any unsent arrangement."""

        self._blocks, self._tray, self._selected = blocks, tray, selected.copy()
        colors = cycle(_COLORS)
        self._colors = {block: _COMMA if blocks[block] == word_order.COMMA else next(colors) for block in tray}
        self._correction.hide()
        self._bank_label.show()
        self._bank.show()
        self._bank.setEnabled(True)
        self._answer.setEnabled(True)
        self._answer.show()
        self.arrange(selected)

    def reveal(self, solution: list[int] | None) -> None:
        """Keep the answer area in place while switching from editing to feedback."""

        self._bank_label.hide()
        self._bank.hide()
        self._answer.setEnabled(False)
        if solution is not None:
            self._correction.set_order(self._blocks, self._colors, self._selected, solution)
            self._answer.hide()
            self._correction.show()

    def clear_answer(self) -> None:
        """Send all selected blocks back to the bank in its original order."""

        self.place([])

    def _move(self, block: int, to_answer: bool, index: int) -> None:
        """Apply one click or key, including adjusting an index measured before removal."""

        selected = self.selected
        if block in selected:
            previous = selected.index(block)
            selected.remove(block)
            index -= int(index > previous)
        if to_answer:
            selected.insert(len(selected) if index < 0 else index, block)
        self.place(selected, block)

    def place(self, selected: list[int], focus: int | None = None) -> None:
        """Adopt a sentence and announce it for saving, e.g. after a click or a drop."""

        self._selected = selected
        self.arrange(selected, focus)
        self.changed.emit(self.selected)

    def arrange(self, selected: list[int], focus: int | None = None, *, lifted=False) -> None:
        """Show a sentence, or preview it with a gap for the lifted block, and keep the keyboard focus on that block.

        Available blocks stay in their original order.
        """

        available = [block for block in self._tray if block not in selected]
        for view, blocks in ((self._bank, available), (self._answer, selected)):
            view.clear()
            for block in blocks:
                label = self._blocks[block]
                item = QtWidgets.QListWidgetItem(label, view)
                item.setData(_ROLE, block)
                item.setData(_ROLE + 1, self._colors[block])
                item.setData(_ROLE + 2, lifted and block == focus)
                item.setToolTip(label)
                item.setSizeHint(chip_size(view.fontMetrics(), label, view.viewport().width() - 12))
                if block == focus:
                    view.setCurrentItem(item)
                    view.scrollToItem(item)
                    view.setFocus()


class Moves(QtWidgets.QWidget):
    """Draw how each submitted block moves to the correction, including additions and exclusions."""

    def __init__(self) -> None:
        """Animate movement once when a correction appears, with replay on demand."""

        super().__init__()
        self._blocks, self._colors, self._before, self._after = [], {}, [], []
        self._t = 0.0
        self._animation = QtCore.QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(1150)
        self._animation.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._phase)

    def set_order(self, blocks, colors, before, after) -> None:
        """Show the actual and closest valid order, e.g. an omitted finite verb enters from the center."""

        self._blocks, self._colors, self._before, self._after = blocks, colors, before, after
        self._fit_height()
        self.setAccessibleDescription(" → ".join((" ".join(blocks[idx] for idx in before), " ".join(blocks[idx] for idx in after))))
        self.replay()

    def replay(self) -> None:
        """Run the same transition again without changing the saved answer."""

        self._animation.stop()
        self._animation.start()

    def _phase(self, value) -> None:
        """Update only the painted progress, leaving both labelled columns stable."""

        self._t = value
        self.update()

    def resizeEvent(self, event) -> None:
        """Give both columns room for wrapped phrase labels."""

        super().resizeEvent(event)
        self._fit_height()

    def changeEvent(self, event) -> None:
        """Refit both sets of arrows when chip text wraps at a new font size."""

        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.FontChange:
            self._fit_height()

    def _fit_height(self) -> None:
        """Fit the longest side of the before/after diagram."""

        col, right = self._columns()
        _, left_height = self._slots(self._before, 5, col)
        _, right_height = self._slots(self._after, right, col)
        self.setMinimumHeight(max(left_height, right_height) + 6)

    def _columns(self) -> tuple[float, float]:
        """Leave a center lane wide enough to see crossing arrows."""

        lane = min(150, self.width() * .26)
        col = (self.width() - lane - 10) / 2
        return col, col + lane + 5

    def _slots(self, ids, x, width) -> tuple[dict[int, QtCore.QRectF], int]:
        """Lay out a legible chip per row, allowing long blocks to wrap."""

        slots, y = {}, self.fontMetrics().height() + 10  # Below the column caption.
        for block in ids:
            height = chip_size(self.fontMetrics(), self._blocks[block], int(width)).height()
            slots[block] = QtCore.QRectF(x, y, width, height - 4)
            y += height + 2
        return slots, y

    def paintEvent(self, _event) -> None:
        """Link color-matched blocks across two columns and animate the moved blocks along the arrows."""

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(library_theme.color("#d7e2ee"))
        width = self.width()
        col, right = self._columns()
        baseline = 4 + painter.fontMetrics().ascent()
        painter.drawText(5, baseline, i18n.tr('Your sentence'))
        painter.drawText(int(right), baseline, i18n.tr('Correct order'))
        lhs, _ = self._slots(self._before, 5, col)
        rhs, _ = self._slots(self._after, right, col)
        for block in (*self._before, *[idx for idx in self._after if idx not in lhs]):
            left, dest = lhs.get(block), rhs.get(block)
            color = self._colors[block]
            if left is not None:
                paint_chip(painter, left, self._blocks[block], color)
            if dest is not None:
                paint_chip(painter, dest, self._blocks[block], color)
            start = QtCore.QPointF(col + 11, left.center().y()) if left else QtCore.QPointF(width / 2, dest.center().y())
            end = QtCore.QPointF(right - 6, dest.center().y()) if dest else QtCore.QPointF(width / 2, left.center().y())
            self._arrow(painter, start, end, color, left is None or dest is None)

    def _arrow(self, painter, start, end, color, dashed: bool) -> None:
        """Indicate the destination with an arrowhead and animate a colored block marker along the path."""

        path = QtGui.QPainterPath(start)
        x = (start.x() + end.x()) / 2
        path.cubicTo(QtCore.QPointF(x, start.y()), QtCore.QPointF(x, end.y()), end)
        pen = QtGui.QPen(library_theme.color(color), 1.7)
        if dashed:
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.drawLine(end, end + QtCore.QPointF(-6, -4))
        painter.drawLine(end, end + QtCore.QPointF(-6, 4))
        if 0 < self._t < 1:
            pos = path.pointAtPercent(self._t)
            painter.setBrush(library_theme.color(color))
            radius = 4 + 3 * math.sin(math.pi * self._t)
            painter.drawEllipse(pos, radius, radius)
