"""Reusable native bar charts for the Resources workspace."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import NamedTuple

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_theme


_BLUE = "#63adfa"
_PALETTE = (_BLUE, "#e5b968", "#af95ef")
_MUTED = "#aeb8c6"


def byte_size(n: int) -> str:
    """Display logical or transferred bytes, for example 1.5 GiB."""

    size = float(n)
    if size < 1024:
        return f"{i18n.number(n, ',')} B"
    for unit in ("KiB", "MiB", "GiB", "TiB", "PiB"):
        size /= 1024
        if size < 1024:
            break
    return f"{i18n.number(size, '.1f')} {unit}"


def count(n: int) -> str:
    """Group large exact counts with the selected interface locale."""

    return i18n.number(n, ",")


def duration(ms: int) -> str:
    """Format submitted audio time, including seconds for a short clip."""

    seconds = (ms + 500) // 1000
    if seconds < 60:
        return f"{count(seconds)} s"
    if seconds < 3600:
        return f"{i18n.number(seconds / 60, '.1f')} min"
    return f"{i18n.number(seconds / 3600, '.1f')} h"


class Ranking(QtWidgets.QFrame):
    """Show comparable magnitudes with values, for example the largest storage categories."""

    def __init__(self, title: str, formatter: Callable[[int], str], *, color: str = _BLUE) -> None:
        """Create a small chart with the exact values next to the bars."""

        super().__init__()
        self.setObjectName("resourceCard")
        self.setAccessibleName(title)
        self._fmt = formatter
        outer = QtWidgets.QVBoxLayout(self)
        heading = QtWidgets.QLabel(title)
        heading.setObjectName("resourceChartTitle")
        outer.addWidget(heading)
        self._grid = QtWidgets.QGridLayout()
        self._grid.setColumnStretch(1, 1)
        self._grid.setHorizontalSpacing(8)
        self._grid.setVerticalSpacing(6)
        self._rows = []
        for idx in range(7):
            name, value = QtWidgets.QLabel(), QtWidgets.QLabel()
            name.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            value.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            meter = QtWidgets.QProgressBar()
            meter.setTextVisible(False)
            meter.setRange(0, 1000)
            meter.setFixedHeight(8)
            library_theme.style_widget(
                meter,
                f"QProgressBar {{ border: 0; border-radius: 3px; background: #303844; }}"
                f"QProgressBar::chunk {{ border-radius: 3px; background: {color}; }}"
            )
            for col, widget in enumerate((name, meter, value)):
                self._grid.addWidget(widget, idx, col)
            self._rows.append((name, meter, value))
        outer.addLayout(self._grid)
        self._empty = QtWidgets.QLabel(i18n.tr("No data for this view"))
        self._empty.setObjectName("settingsNote")
        outer.addWidget(self._empty)
        outer.addStretch()
        self.set_rows(())

    def set_rows(self, rows: Sequence[tuple[str, int]]) -> None:
        """Rank positive values, with the largest item occupying the full scale."""

        ranked = sorted((row for row in rows if row[1] > 0), key=lambda row: row[1], reverse=True)
        self._empty.setVisible(not ranked)
        metrics = self.fontMetrics()
        shown = [(label, n, self._fmt(n)) for label, n in ranked[:len(self._rows)]]
        name_width = min(185, max((metrics.horizontalAdvance(label) + 2 for label, _n, _text in shown), default=0))
        value_width = max((metrics.horizontalAdvance(exact) + 4 for _label, _n, exact in shown), default=0)
        for idx, (name, meter, value) in enumerate(self._rows):
            visible = idx < len(shown)
            for widget in (name, meter, value):
                widget.setVisible(visible)
            if visible:
                label, n, exact = shown[idx]
                name.setFixedWidth(name_width)
                value.setFixedWidth(value_width)
                name.setText(metrics.elidedText(label, QtCore.Qt.TextElideMode.ElideRight, name_width))
                name.setToolTip(label)
                name.setAccessibleName(label)
                value.setText(exact)
                meter.setAccessibleName(f"{label} · {exact}")
                meter.setValue(max(1, round(1000 * n / ranked[0][1])))


class Bar(NamedTuple):
    """Label one time bin and hold its component sizes for the tooltip."""

    label: str
    hint: str
    values: tuple[int, ...]


class Timeline(QtWidgets.QWidget):
    """Stack date-aligned usage series and show the exact figures on hover."""

    def __init__(self, title: str, legend: tuple[str, ...], formatter: Callable[[int], str]) -> None:
        """Draw comparable time bins in one unit, such as upload and download bytes."""

        super().__init__()
        self.setMinimumHeight(213)
        self.setAccessibleName(title)
        self._title, self._legend, self._fmt = title, legend, formatter
        self._bars: Sequence[Bar] = ()
        self._hits: list[tuple[QtCore.QRectF, str]] = []

    def set_bars(self, bars: Sequence[Bar]) -> None:
        """Replace the plotted period, preserving zero bins between active days."""

        self._bars = bars
        totals = tuple(sum(bar.values[idx] for bar in bars) for idx in range(len(self._legend)))
        self.setAccessibleDescription(" · ".join(f"{key} {self._fmt(n)}" for key, n in zip(self._legend, totals, strict=True)))
        self.update()

    def paintEvent(self, _event) -> None:
        """Render a labeled scale, date range, and stacked bars on a shared baseline."""

        self._hits.clear()
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(library_theme.color("#20252e"))
        painter.drawRoundedRect(self.rect(), 7, 7)
        painter.setPen(library_theme.color("#eef2f7"))
        painter.drawText(14, 23, self._title)
        peak = max((sum(bar.values) for bar in self._bars), default=0)
        if peak == 0:
            painter.setPen(library_theme.color(_MUTED))
            painter.drawText(self.rect(), QtCore.Qt.AlignmentFlag.AlignCenter, i18n.tr("No data for this view"))
            return
        self._draw_plot(painter, peak)

    def _draw_plot(self, painter: QtGui.QPainter, peak: int) -> None:
        """Lay out axis labels using their measured widths so they never overlap bars."""

        x = 14
        metrics = painter.fontMetrics()
        for idx, label in enumerate(self._legend):
            if not any(bar.values[idx] for bar in self._bars):
                continue
            painter.fillRect(x, 35, 8, 8, library_theme.color(_PALETTE[idx]))
            painter.setPen(library_theme.color(_MUTED))
            painter.drawText(x + 13, 43, label)
            x += metrics.horizontalAdvance(label) + 24
        left = max(metrics.horizontalAdvance(self._fmt(n)) for n in (peak, peak // 2, 0)) + 18
        plot = QtCore.QRectF(left, 58, max(1, self.width() - left - 15), self.height() - 88)
        for n in dict.fromkeys((peak, peak // 2, 0)):
            y = plot.bottom() - plot.height() * n / peak
            painter.setPen(library_theme.color("#394352"))
            painter.drawLine(QtCore.QPointF(plot.left(), y), QtCore.QPointF(plot.right(), y))
            painter.setPen(library_theme.color(_MUTED))
            painter.drawText(8, round(y) + 4, self._fmt(n))
        step = plot.width() / len(self._bars)
        for idx, bar in enumerate(self._bars):
            x = plot.left() + idx * step
            y = plot.bottom()
            for n, color in zip(bar.values, _PALETTE):
                height = plot.height() * n / peak
                y -= height
                painter.fillRect(QtCore.QRectF(x + step / 8, y, step * 0.75, height), library_theme.color(color))
            hint = "\n".join(f"{name} · {self._fmt(n)}" for name, n in zip(self._legend, bar.values, strict=True))
            self._hits.append((QtCore.QRectF(x, plot.top(), step, plot.height()), f"{bar.hint}\n{hint}"))
        painter.setPen(library_theme.color(_MUTED))
        painter.drawText(round(plot.left()), round(plot.bottom()) + 19, self._bars[0].label)
        if len(self._bars) > 1:
            label = self._bars[-1].label
            painter.drawText(round(plot.right()) - metrics.horizontalAdvance(label), round(plot.bottom()) + 19, label)

    def event(self, event: QtCore.QEvent) -> bool:
        """Expose the date and exact values of each bin through native tooltips."""

        if event.type() == QtCore.QEvent.Type.ToolTip:
            hint = next((hint for rect, hint in self._hits if rect.contains(event.pos())), "")
            QtWidgets.QToolTip.showText(event.globalPos(), hint, self)
            return True
        return super().event(event)
