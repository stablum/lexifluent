"""Apply the native library theme and sizing to running and new widgets.

Example: `library_theme.style_widget(window, library_theme.STYLE)`.
"""

import re
import sqlite3
from contextlib import contextmanager

from PySide6 import QtCore, QtGui, QtWidgets

from lexifluent import i18n
from lexifluent import library_colors

SIDEBAR_WIDTH = 252
BASE_SIZE = 10
MIN_SIZE = 5
MAX_SIZE = 20
FONT_SIZE_KEY = "ui_font_size"
EXERCISE_SCALE_KEY = "exercise_scale"
EXERCISE_SCALE_DEFAULT = 100
EXERCISE_SCALE_RANGE = (25, 200)
_THEME_KEY = "ui_theme"
_HEADER_ICON_SIZE = QtCore.QSize(18, 18)
_ITEM_COLOR = QtCore.Qt.ItemDataRole.UserRole + 4
_HEX_COLOR = re.compile(r"#[\da-fA-F]{6}\b")
_HTML_STYLE = re.compile(r"""(?<=style=")[^"]*|(?<=style=')[^']*""")
_FONT_SIZE = re.compile(r"font-size:\s*(\d+)pt")
_PIXELS = re.compile(r"\b(\d+)px\b")


def save_label() -> QtWidgets.QLabel:
    """Keep feedback next to the action, e.g. Save in either settings tab."""

    label = QtWidgets.QLabel()
    label.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
    label.setWordWrap(True)
    label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    return label


def feedback(label: QtWidgets.QLabel, message: str, state: str) -> None:
    """Apply the theme for the current operation, e.g. clear a red error on retry."""

    label.setObjectName(f"provider_{state}")
    label.style().unpolish(label)
    label.style().polish(label)
    label.setText(message)


def install(app: QtWidgets.QApplication) -> None:
    """Set up Fusion so standalone controls such as combo popups use the app palette."""

    # Native Windows styles can paint light system backgrounds despite a dark palette.
    app.setStyle("Fusion")
    _set_palette(app, light=False)


def _is_light() -> bool:
    """Read the active appearance, defaulting to dark before an app is installed."""

    app = QtWidgets.QApplication.instance()
    return app is not None and app.property("lightTheme") is True


def color(dark: str) -> QtGui.QColor:
    """Resolve a paint color at draw time, e.g. for a practice chart axis."""

    return QtGui.QColor(library_colors.LIGHT.get(dark, dark) if _is_light() else dark)


def themed(style: str) -> str:
    """Resolve stylesheet colors, e.g. in a correction tooltip generated on hover."""

    if not _is_light():
        return style
    return _HEX_COLOR.sub(lambda match: library_colors.LIGHT.get(match[0].lower(), match[0]), style)


def restore_theme(db) -> None:
    """Load the desktop-wide appearance before opening the first language pair."""

    light = db.setting(_THEME_KEY, "dark") == "light"
    if light != _is_light():
        apply_theme(light=light)


def _set_palette(app: QtWidgets.QApplication, *, light: bool) -> None:
    """Set native colors, for example before any workspace widgets exist."""

    app.setProperty("lightTheme", light)
    role = QtGui.QPalette.ColorRole
    palette = QtGui.QPalette(color("#2b313c"), color("#171a21"))
    for surface, hex_color in {
        role.Base: "#1c2028",
        role.AlternateBase: "#191d24",
        role.ToolTipBase: "#2b313c",
        role.Highlight: "#294467",
        role.Link: "#8fc7ff",
        role.LinkVisited: "#c4a1ff",
        role.PlaceholderText: "#aeb8c6",
    }.items():
        palette.setColor(surface, color(hex_color))
    for text in (role.WindowText, role.Text, role.ButtonText, role.ToolTipText, role.HighlightedText):
        palette.setColor(text, color("#eef2f7"))
        palette.setColor(QtGui.QPalette.ColorGroup.Disabled, text, color("#9ba6b4"))
    app.setPalette(palette)


def apply_theme(*, light: bool) -> None:
    """Recolor open controls in place, including the hidden language-pair windows."""

    app = QtWidgets.QApplication.instance()
    _set_palette(app, light=light)
    for widget in app.allWidgets():
        if isinstance(widget, ThemeButton):
            widget._sync_theme(light)
        elif isinstance(widget, QuitButton):
            widget._sync_icon()
        if style := widget.property("baseStyle"):
            _apply_style(widget, style)
        if markup := widget.property("themeHtml"):
            rich_text(widget, markup)
        if widget.property("themeItems"):
            for idx in range(widget.count()):
                item = widget.item(idx)
                if dark := item.data(_ITEM_COLOR):
                    item.setForeground(color(dark))
        widget.update()


@contextmanager
def _header_icon_canvas():
    """Paint a crisp, palette-aware glyph for header controls such as Quit."""

    pixmap = QtGui.QPixmap(_HEADER_ICON_SIZE * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(pixmap) as painter:
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(color("#eef2f7"), 1.5)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        yield pixmap, painter


class ThemeButton(QtWidgets.QToolButton):
    """Offer the other theme as a sun or moon beside the workspace tabs."""

    def __init__(self, db) -> None:
        """Bind one click to a saved appearance, e.g. light mode across every pair."""

        super().__init__()
        self._db = db
        self.setObjectName("themeToggle")
        self.setAccessibleName(i18n.tr("Light mode"))
        self.setIconSize(_HEADER_ICON_SIZE)
        self.setCheckable(True)
        self._sync_theme(_is_light())
        self.clicked.connect(self._select)

    def _sync_theme(self, light: bool) -> None:
        """Draw the destination at high DPI, e.g. a crescent while light mode is active."""

        self.setChecked(light)
        tip = i18n.tr("Switch to dark mode") if light else i18n.tr("Switch to light mode")
        self.setToolTip(tip)
        with _header_icon_canvas() as (pixmap, painter):
            if light:
                disc, cutout = QtGui.QPainterPath(), QtGui.QPainterPath()
                disc.addEllipse(2.5, 2.5, 13, 13)
                cutout.addEllipse(7, 0, 11, 11)
                painter.fillPath(disc.subtracted(cutout), painter.pen().color())
            else:
                painter.translate(9, 9)
                painter.drawEllipse(QtCore.QPointF(), 3.1, 3.1)
                for _ in range(8):
                    painter.drawLine(QtCore.QLineF(0, -5.8, 0, -7.5))
                    painter.rotate(45)
        self.setIcon(QtGui.QIcon(pixmap))

    def _select(self, light: bool) -> None:
        """Persist the chosen mode before applying it to every window."""

        try:
            self._db.set_setting(_THEME_KEY, "light" if light else "dark")
        except sqlite3.Error as exc:
            from lexifluent import library_problem_view  # Large, and the loading screen needs this module early.

            self.setChecked(_is_light())
            library_problem_view.warn(self, i18n.tr("Could not save the theme"), str(exc))
            return
        apply_theme(light=light)


class QuitButton(QtWidgets.QToolButton):
    """Make the shared Quit action available as a power button in the header."""

    def __init__(self, action: QtGui.QAction) -> None:
        """Use the menu action's label and activation, e.g. for keyboard access."""

        super().__init__()
        self.setObjectName("quitButton")
        self.setDefaultAction(action)
        self.setAccessibleName(action.text())
        self.setIconSize(_HEADER_ICON_SIZE)
        self._sync_icon()

    def _sync_icon(self) -> None:
        """Redraw the power glyph so it stays legible when the palette changes."""

        with _header_icon_canvas() as (pixmap, painter):
            painter.drawArc(QtCore.QRectF(3, 3.5, 12, 12), 125 * 16, 290 * 16)
            painter.drawLine(QtCore.QLineF(9, 2, 9, 8))
        self.setIcon(QtGui.QIcon(pixmap))


def item_color(widget: QtWidgets.QListWidget, item: QtWidgets.QListWidgetItem, dark: str) -> None:
    """Keep row accents, e.g. pinned channels, through a live appearance change."""

    widget.setProperty("themeItems", True)
    item.setData(_ITEM_COLOR, dark)
    item.setForeground(color(dark))


def rich_text(widget: QtWidgets.QLabel | QtWidgets.QTextBrowser, markup: str) -> None:
    """Recolor inline styles and retain the original markup for a live switch."""

    widget.setProperty("themeHtml", markup)
    rendered = _HTML_STYLE.sub(lambda match: themed(match[0]), markup) if _is_light() else markup
    if isinstance(widget, QtWidgets.QTextBrowser):
        scroll = widget.verticalScrollBar()
        position = scroll.value()
        widget.setHtml(rendered)
        scroll.setValue(position)
    else:
        QtWidgets.QLabel.setText(widget, rendered)


def _saved_int(db, key: str, default: int, bounds: tuple[int, int]) -> int:
    """Reject invalid sizing preferences, e.g. a manually edited SQLite value."""

    try:
        value = int(db.setting(key, str(default)))
    except (ValueError, TypeError):
        return default
    low, high = bounds
    return value if low <= value <= high else default


def saved_size(db) -> int:
    """Read the base interface font size, e.g. 10 pt on a fresh install."""

    return _saved_int(db, FONT_SIZE_KEY, BASE_SIZE, (MIN_SIZE, MAX_SIZE))


def saved_exercise_scale(db) -> int:
    """Read the size percentage shared by exercises in every language pair."""

    return _saved_int(db, EXERCISE_SCALE_KEY, EXERCISE_SCALE_DEFAULT, EXERCISE_SCALE_RANGE)


def size_sidebar(widget: QtWidgets.QWidget) -> None:
    """Give longer captions extra space, e.g. in practice navigation."""

    size = QtWidgets.QApplication.instance().property("uiFontSize") or BASE_SIZE
    widget.setProperty("fontSidebar", True)
    widget.setFixedWidth(SIDEBAR_WIDTH + 12 * (size - BASE_SIZE))


def scaled(style: str, *, exercise: bool = False) -> str:
    """Preserve the type hierarchy and scale exercise padding with its text."""

    app = QtWidgets.QApplication.instance()
    size = (app.property("uiFontSize") if app else None) or BASE_SIZE
    percent = app.property("exerciseScale") if app and exercise else None
    zoom = (percent or EXERCISE_SCALE_DEFAULT) / 100
    font_scale = size / BASE_SIZE * zoom
    # Keep compact exercise settings readable even when the interface is small.
    floor = min(size, 8) if exercise else MIN_SIZE
    if font_scale != 1:
        style = _FONT_SIZE.sub(lambda m: f"font-size: {max(floor, round(int(m[1]) * font_scale))}pt", style)
    if zoom != 1:
        style = _PIXELS.sub(lambda m: f"{round(int(m[1]) * zoom)}px", style)
    return style


def _apply_style(widget: QtWidgets.QWidget, style: str) -> None:
    """Use exercise sizing only inside a registered exercise page."""

    parent = widget
    while parent is not None and not parent.property("exerciseContent"):
        parent = parent.parentWidget()
    widget.setStyleSheet(themed(scaled(style, exercise=parent is not None)))


def style_widget(widget: QtWidgets.QWidget, style: str) -> None:
    """Keep the original stylesheet on its owner so repeated changes never compound."""

    widget.setProperty("baseStyle", style)
    _apply_style(widget, style)


def style_exercise(panel: QtWidgets.QWidget, style: str) -> None:
    """Size an assembled exercise, including labels styled before they were parented."""

    panel.setProperty("exerciseContent", True)
    style_widget(panel, f"QWidget {{ font-size: {BASE_SIZE}pt; }}\n" + style)
    for widget in panel.findChildren(QtWidgets.QWidget):
        if child_style := widget.property("baseStyle"):
            _apply_style(widget, child_style)


def apply_size(size: int, *, exercise_scale: int | None = None) -> None:
    """Update open windows across language pairs and seed future widgets at startup."""

    app = QtWidgets.QApplication.instance()
    app.setProperty("uiFontSize", size)
    if exercise_scale is not None:
        app.setProperty("exerciseScale", exercise_scale)
    for widget in app.allWidgets():
        if widget.property("fontSidebar"):
            size_sidebar(widget)
        if style := widget.property("baseStyle"):
            _apply_style(widget, style)


STYLE = """
QMainWindow, QDialog { background: #171a21; color: #eef2f7; }
QDialog#trayBalloon { border: 1px solid #4b617c; border-radius: 10px; }
QLabel#notificationHeading { color: #ffffff; font-size: 11pt; font-weight: 600; }
QTextBrowser#notificationVideos { background: transparent; border: 0; }
QToolButton#dismissNotification { border: 0; padding: 2px 8px; font-size: 18pt; }
QToolButton#dismissNotification:hover { background: #49292d; border-radius: 5px; }
QScrollArea#settingsScroll, QWidget#settingsFields { background: #171a21; border: 0; }
QGroupBox#notificationSettings, QGroupBox#practiceReminderSettings { border: 1px solid #343b47; border-radius: 7px; margin-top: 12px; padding: 12px 8px 8px; }
QGroupBox#notificationSettings::title, QGroupBox#practiceReminderSettings::title { subcontrol-origin: margin; left: 10px; color: #f1c75b; }
QGroupBox[settingsSection="true"] { border: 1px solid #343b47; border-radius: 7px; margin-top: 12px; padding: 8px; }
QGroupBox[settingsSection="true"]::title { subcontrol-origin: margin; left: 10px; padding: 0 3px; font-weight: 600; }
QLabel#practiceDay { font-size: 15pt; font-weight: 600; color: #ffffff; }
QLabel#practiceStats { font-size: 12pt; color: #c4d5e9; padding: 12px 0; }
QWidget { font-family: "Segoe UI"; font-size: 10pt; }
QFrame#sidebar, QScrollArea#practiceNav { background: #11141a; border: 0; border-right: 1px solid #2a303b; }
QWidget#practiceNavItems { background: #11141a; }
QLabel#provider_success { color: #83e5b3; font-weight: 600; }
QLabel#provider_error { color: #ff9393; font-weight: 600; }
QLabel#provider_saving, QLabel#provider_info { color: #9dcfff; }
QLabel#statLabel, QLabel#settingsNote { color: #8f9aaa; }
QFrame#resourceCard { background: #20252e; border: 1px solid #303844; border-radius: 7px; }
QLabel#resourceChartTitle { color: #eef2f7; font-weight: 600; }
QLabel#resourceTotal { color: #eef2f7; font-size: 15pt; font-weight: 700; }
QProgressBar#outputDriveMeter { border: 0; border-radius: 3px; background: #303844; }
QProgressBar#outputDriveMeter::chunk { border-radius: 3px; background: #63adfa; }
QTabBar#resourceViews::tab { background: #20252e; color: #aeb8c6; padding: 6px 15px; margin-right: 5px; border-radius: 5px; }
QTabBar#resourceViews::tab:hover { background: #303844; color: #eef2f7; }
QTabBar#resourceViews::tab:selected { background: #263d58; color: #eef2f7; }
QWidget#resourcesPage QScrollBar:vertical { background: #171a21; width: 9px; margin: 0; }
QWidget#resourcesPage QScrollBar::handle:vertical { background: #485567; border-radius: 4px; min-height: 24px; }
QWidget#resourcesPage QScrollBar::handle:vertical:hover { background: #5e7188; }
QWidget#resourcesPage QScrollBar::add-line:vertical, QWidget#resourcesPage QScrollBar::sub-line:vertical { height: 0; }
QWidget#resourcesPage QScrollBar::add-page:vertical, QWidget#resourcesPage QScrollBar::sub-page:vertical { background: transparent; }
QTabBar#workspaceTabs { background: #11141a; border-bottom: 1px solid #303844; }
QTabBar#workspaceTabs::tab {
  background: #11141a; color: #aeb8c6; font-weight: 600;
  padding: 9px 22px; border-bottom: 3px solid transparent;
}
QTabBar#workspaceTabs::tab:hover { background: #20252e; color: #ffffff; }
QTabBar#workspaceTabs::tab:selected { background: #222b38; color: #ffffff; border-color: #63adfa; }
QTabBar#workspaceTabs::tab:focus { color: #8fc7ff; }
QToolButton#themeToggle, QToolButton#quitButton { background: #2b313c; border: 1px solid #3a424f; border-radius: 6px; padding: 5px 6px; }
QToolButton#themeToggle:hover { background: #353d49; }
QToolButton#quitButton:hover { background: #49292d; }
QToolButton#themeToggle:checked { background: #26364d; color: #8fc7ff; border-color: #649bd0; }
QToolButton#themeToggle:focus, QToolButton#quitButton:focus { border-color: #4ea1f3; }
QListWidget { background: transparent; border: 0; outline: 0; padding: 4px; }
QListWidget::item { padding: 9px 10px; margin: 2px 0; border-radius: 6px; }
QListWidget::item:selected { background: #26364d; color: #8fc7ff; }
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QDateEdit {
  background: #222730; border: 1px solid #343b47; border-radius: 7px; padding: 7px 9px;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus { border-color: #4ea1f3; }
QTabWidget::pane { background: #171a21; border: 0; }
QStackedWidget, QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget { background: #171a21; }
QPushButton, QToolButton#dangerButton, QToolButton#watchedButton { background: #2b313c; border: 1px solid #3a424f; border-radius: 7px; padding: 7px 13px; }
QPushButton:hover, QToolButton#dangerButton:hover, QToolButton#watchedButton:hover { background: #353d49; }
QPushButton:disabled, QToolButton#dangerButton:disabled, QToolButton#watchedButton:disabled { color: #697381; background: #22262d; }
QPushButton#primaryButton { background: #2474c6; border-color: #328be2; color: white; font-weight: 600; }
QPushButton#primaryButton:hover { background: #2b83db; }
QPushButton#primaryButton:disabled { color: #697381; background: #22262d; border-color: #343b47; }
QPushButton#practicePageButton { background: transparent; border-color: transparent; text-align: left; padding: 3px 9px; }
QPushButton#practicePageButton[exercise="true"] { padding-left: 23px; padding-right: 23px; }
QPushButton#practicePageButton:hover { background: #202936; }
QPushButton#practicePageButton:checked { background: #26364d; color: #8fc7ff; }
QPushButton#practicePageButton:focus { border-color: #649bd0; }
QPushButton#dangerButton, QToolButton#dangerButton { background: #49292d; border-color: #87434b; color: #ffd9dc; font-weight: 600; }
QPushButton#dangerButton:hover, QToolButton#dangerButton:hover { background: #633238; border-color: #b65661; color: #ffffff; }
QPushButton#dangerButton:disabled, QToolButton#dangerButton:disabled { color: #8b676a; background: #2d2427; border-color: #493136; }
QToolButton#detailsToggle, QToolButton#expandDescription { background: #2b313c; border: 1px solid #485567; border-radius: 6px; padding: 5px 8px; }
QToolButton#detailsToggle:hover, QToolButton#expandDescription:hover { background: #353d49; }
QToolButton#detailsToggle:checked { background: #26364d; color: #8fc7ff; border-color: #649bd0; }
QFrame#filterBar { background: #1e232c; border: 1px solid #303844; border-radius: 9px; }
QLabel#filterEyebrow { color: #778292; font-size: 8pt; font-weight: 700; padding: 0 5px 0 2px; }
QLabel#filterResult { color: #8f9aaa; padding: 0 3px 0 8px; }
QToolButton#filterActions { background: transparent; border: 1px solid #353e4b; border-radius: 7px; padding: 0 6px; font-size: 16pt; }
QToolButton#filterActions:hover { background: #303946; border-color: #485567; }
QToolButton#filterActions::menu-indicator { image: none; }
QToolBar#filterViews { background: transparent; border: 0; spacing: 6px; padding: 0; }
QToolBar#filterViews QToolButton {
  background: #272d37; border: 1px solid #353e4b; border-radius: 13px;
  color: #aeb8c6; padding: 5px 10px;
}
QToolBar#filterViews QToolButton:hover { background: #303946; border-color: #485567; color: #e6edf5; }
QToolBar#filterViews QToolButton:checked {
  background: #254f78; border-color: #4ea1f3; color: white; font-weight: 600;
}
QToolBar#filterViews QToolButton:disabled { background: #20252d; border-color: #2b313b; color: #5f6875; }
QToolBar#filterViews QToolButton#qt_toolbar_ext_button { background: transparent; border: 0; padding: 0; }
QPushButton#clearFilters { background: transparent; border: 0; color: #8fc7ff; padding: 5px 7px; }
QPushButton#clearFilters:hover { background: #293440; color: #ffffff; }
QTreeWidget#aiProfiles::item, QTreeWidget#whisperModels::item { padding: 0.24em 0.5em; }
QTableView { background: #1c2028; alternate-background-color: #191d24; border: 1px solid #2d3440; border-radius: 8px; gridline-color: transparent; }
QTableView::item { padding: 7px; border-bottom: 1px solid #262c35; }
QTableView::item:selected { background: #294467; color: #ffffff; }
QHeaderView::section { background: #222730; color: #aeb8c6; border: 0; border-bottom: 1px solid #363e4a; padding: 8px; font-weight: 600; }
QFrame#detailPanel { background: #20252e; border: 1px solid #2d3440; border-radius: 9px; }
QFrame#chapterPanel { background: #1b2028; border-left: 1px solid #303844; }
QLabel#detailTitle, QLabel#dialogHeading { font-size: 14pt; font-weight: 700; color: #ffffff; }
QLabel#detailFacts { color: #8fc7ff; }
QFrame#problemCard { background: #351f26; border: 1px solid #88404c; border-radius: 7px; }
QLabel#problemTitle { color: #ff9393; font-size: 11pt; font-weight: 700; }
QScrollArea#detailScroll, QWidget#detailInfo { background: transparent; border: 0; }
QTextEdit#detailDescription {
  background: transparent; color: #b4bdc9; border: 0; padding: 0;
  selection-background-color: #294467;
}
QMessageBox QTextEdit, QTextBrowser#providerGuide {
  background: #1c2028; color: #d8dee8; border: 1px solid #363e4a;
  selection-background-color: #294467;
}
QTextEdit#detailDescription QScrollBar:vertical,
QTextBrowser#notificationVideos QScrollBar:vertical,
QTextBrowser#providerGuide QScrollBar:vertical {
  background: #1b2028; width: 9px; margin: 0;
}
QTextEdit#detailDescription QScrollBar::handle:vertical,
QTextBrowser#notificationVideos QScrollBar::handle:vertical,
QTextBrowser#providerGuide QScrollBar::handle:vertical {
  background: #485567; border-radius: 4px; min-height: 28px;
}
QTextEdit#detailDescription QScrollBar::handle:vertical:hover,
QTextBrowser#notificationVideos QScrollBar::handle:vertical:hover,
QTextBrowser#providerGuide QScrollBar::handle:vertical:hover { background: #5e7188; }
QTextEdit#detailDescription QScrollBar::add-line:vertical,
QTextEdit#detailDescription QScrollBar::sub-line:vertical,
QTextBrowser#notificationVideos QScrollBar::add-line:vertical,
QTextBrowser#notificationVideos QScrollBar::sub-line:vertical,
QTextBrowser#providerGuide QScrollBar::add-line:vertical,
QTextBrowser#providerGuide QScrollBar::sub-line:vertical { height: 0; }
QTextEdit#detailDescription QScrollBar::add-page:vertical,
QTextEdit#detailDescription QScrollBar::sub-page:vertical,
QTextBrowser#notificationVideos QScrollBar::add-page:vertical,
QTextBrowser#notificationVideos QScrollBar::sub-page:vertical,
QTextBrowser#providerGuide QScrollBar::add-page:vertical,
QTextBrowser#providerGuide QScrollBar::sub-page:vertical { background: transparent; }
QSplitter#catalogSplitter::handle {
  background: #171a21; border-top: 1px solid #303844; border-bottom: 1px solid #303844;
}
QSplitter#catalogSplitter::handle:hover { background: #26364d; border-color: #4ea1f3; }
QLabel#chapterHeading { color: #f2f5f9; font-size: 10pt; font-weight: 700; }
QLabel#chapterHint { color: #8f9aaa; }
QPushButton#chapterGenerate { color: #f5bde0; background: transparent; border: 0; padding: 4px 7px; }
QPushButton#chapterGenerate:hover { background: #352a3b; }
QListWidget#chapterList { background: transparent; border: 0; padding: 0; }
QListWidget#chapterList::item { padding: 7px 9px; margin: 1px 0; border-radius: 5px; }
QListWidget#chapterList::item:hover { background: #29313c; }
QListWidget#chapterList::item:selected { background: #3b3150; color: #ffffff; }
QDockWidget { color: #d8dee8; background: #151920; }
QDockWidget::title { background: #20252e; padding: 7px 10px; border-top: 1px solid #303744; }
QLabel#traceNote { color: #8f9aaa; }
QPlainTextEdit#activityTrace {
  background: #0f1217; color: #c9d2df; border: 1px solid #303744;
  selection-background-color: #294467; font-family: Consolas; font-size: 9pt;
}
QPlainTextEdit#vocabularyDetail {
  background: #1c2028; color: #d8dee8; border: 1px solid #303744; padding: 8px;
  selection-background-color: #294467;
}
QStatusBar { background: #11141a; color: #9ba6b4; border-top: 1px solid #2a303b; }
QMenu { background: #222730; border: 1px solid #3a424f; padding: 5px; }
QMenu::item { padding: 7px 26px; border-radius: 4px; }
QMenu::item:selected { background: #294467; }
QToolTip { background: #2b313c; color: #ffffff; border: 1px solid #4b5564; }
"""
