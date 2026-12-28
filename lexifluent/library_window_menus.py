"""Own translated menu and tray actions separately from runtime scheduling.

Example: the menu opens the Settings tab and the tray can open Practice directly.
"""

from functools import cached_property

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtWidgets

import lexifluent
from lexifluent import i18n


class MenusMixin:
    """Keep action construction cohesive; e.g. shortcuts and localized captions are defined beside their menu entries."""

    @cached_property
    def _quit_action(self) -> QtGui.QAction:
        """Share graceful shutdown across the header, app menu and tray menu."""

        action = QtGui.QAction(i18n.tr('Quit'), self)
        action.triggered.connect(self._quit)
        return action

    @cached_property
    def _restart_action(self) -> QtGui.QAction:
        """Share one restart request across menus, e.g. when only the tray is visible."""

        action = QtGui.QAction(i18n.tr("Restart"), self)
        action.triggered.connect(self._restart)
        return action

    def _restart(self) -> None:
        """Defer relaunch until shutdown releases the library lock, even from a secondary pair."""

        QtWidgets.QApplication.instance().setProperty("restartRequested", True)
        self._quit()

    def _build_menus(self) -> None:
        """Expose less-frequent channel, settings, and quit actions natively.

        Example: called once after action wiring.
        """

        app_menu = self.menuBar().addMenu(lexifluent.APP_NAME)
        app_menu.addAction(i18n.tr('Exercise settings…'), self._show_exercise_settings)
        app_menu.addAction(i18n.tr('Settings…'), self._show_settings)
        app_menu.addAction(i18n.tr("Configure AI providers…"), self._show_ai_providers)
        app_menu.addSeparator()
        app_menu.addAction(self._restart_action)
        app_menu.addAction(self._quit_action)
        channel_menu = self.menuBar().addMenu(i18n.tr('Channel'))
        channel_menu.addAction(i18n.tr('Track channel…'), self._add_source)
        self._pin_channel_action = channel_menu.addAction(i18n.tr('Pin selected channel'), self._toggle_channel_pin)
        self._pin_channel_action.setShortcut(QtGui.QKeySequence("Alt+P"))
        channel_menu.addAction(i18n.tr('Toggle automatic download'), self._toggle_channel_auto)
        channel_menu.addAction(i18n.tr('Stop tracking'), self._remove_channel)
        video_menu = self.menuBar().addMenu(i18n.tr('Video'))
        video_menu.addAction(i18n.tr("Add video…"), self._add_source)
        video_menu.addSeparator()
        video_menu.addAction(i18n.tr('Download or repair selected'), self._download_selected)
        video_menu.addAction(i18n.tr('Play selected'), self._play_selected)
        video_menu.addAction(i18n.tr('Generate chapters'), self._generate_chapters_selected)
        video_menu.addAction(i18n.tr('Open on YouTube'), self._open_selected_url)
        self._watched_action = video_menu.addAction(i18n.tr('Mark as watched'), self._mark_watched)
        self._watched_action.setIcon(self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DialogApplyButton))
        self._watched_action.setToolTip(i18n.tr('Mark the selected video watched without changing its playback percentage'))
        self._ui.header.watched.setDefaultAction(self._watched_action)
        video_menu.addSeparator()
        self._pause_action = video_menu.addAction(i18n.tr('Pause current pipeline'), self._pause_active_task)
        self._pause_action.setShortcut(QtGui.QKeySequence("Ctrl+Shift+P"))
        self._cancel_action = video_menu.addAction(i18n.tr('Cancel current operation'), self._cancel_active_task)
        self._cancel_action.setShortcut(QtGui.QKeySequence("Ctrl+Shift+X"))
        self._cancel_waiting_action = video_menu.addAction(
            i18n.tr('Cancel selected queued pipeline'), self._cancel_selected_pipeline,
        )
        self._remove_action = video_menu.addAction(i18n.tr('Remove download and yields…'), self._remove_selected)
        self._remove_action.setShortcut(QtGui.QKeySequence("Shift+Delete"))
        self._remove_action.setIconText(i18n.tr('Remove…'))
        self._remove_action.setToolTip(
            i18n.tr('Remove the selected download and all generated files (Shift+Delete). Download and watch history stay in the catalog.')
        )
        # Let Qt share activation and availability with the menu and shortcut.
        self._ui.header.remove.setDefaultAction(self._remove_action)
        self._remove_filtered_action = video_menu.addAction(
            i18n.tr('Remove filtered downloads…'), self._remove_filtered,
        )
        self._remove_filtered_action.setToolTip(
            i18n.tr('Remove downloads and generated files for all current filter matches. Choose Watched to reclaim space while keeping watch history.')
        )
        self._ui.catalog.filters.set_removal_action(self._remove_filtered_action)
        view_menu = self.menuBar().addMenu(i18n.tr('View'))
        search_action = view_menu.addAction(i18n.tr('Focus search'))
        search_action.setShortcut(QtGui.QKeySequence.StandardKey.Find)
        search_action.triggered.connect(self._focus_search)
        clear_filters = view_menu.addAction(i18n.tr('Clear filters'))
        clear_filters.setShortcut(QtGui.QKeySequence("Ctrl+Shift+F"))
        clear_filters.triggered.connect(self._clear_filters)
        view_menu.addSeparator()
        increase_font = view_menu.addAction(i18n.tr("Increase interface font size"), lambda: self._adjust_font_size(1))
        increase_font.setShortcuts([QtGui.QKeySequence("Ctrl++"), QtGui.QKeySequence("Ctrl+=")])
        decrease_font = view_menu.addAction(i18n.tr("Decrease interface font size"), lambda: self._adjust_font_size(-1))
        decrease_font.setShortcut(QtGui.QKeySequence("Ctrl+-"))
        view_menu.addSeparator()
        view_menu.addAction(self._ui.catalog.splitter.toggle)
        view_menu.addAction(i18n.tr('Reset column layout'), self._reset_table_layout)
        view_menu.addAction(i18n.tr('Reset video inspector size'), self._reset_catalog_layout)
        view_menu.addSeparator()
        trace_action = self._ui.trace.toggleViewAction()
        trace_action.setText(i18n.tr('Activity trace'))
        trace_action.setShortcut(QtGui.QKeySequence("Ctrl+Shift+L"))
        view_menu.addAction(trace_action)
        # Alt+P plays dictation in Practice, and catalog edit keys belong to the catalog.
        catalog = self._workspaces.widget(0)
        for action in (self._pin_channel_action, self._remove_action, clear_filters):
            action.setShortcutContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
            catalog.addAction(action)

    def _build_tray(self) -> QtWidgets.QSystemTrayIcon:
        """Create the system-tray lifetime needed for unattended checks.

        Example: closing the window leaves `_build_tray()` visible by default.
        """

        tray = QtWidgets.QSystemTrayIcon(self.windowIcon(), self)
        tray.setToolTip(lexifluent.APP_NAME)
        menu = QtWidgets.QMenu(self)
        menu.addAction(i18n.tr('Open lexifluent'), self._show_library)
        menu.addAction(i18n.tr('Practice…'), self._show_practice)
        menu.addAction(i18n.tr('Practice activity…'), lambda: self._show_practice(True))
        menu.addAction(i18n.tr('Check now'), self.check_now)
        menu.addSeparator()
        menu.addAction(self._restart_action)
        menu.addAction(self._quit_action)
        self._tray_menu = menu
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_activated)
        # Qt registers visible icons when a late panel becomes available.
        tray.show()
        return tray

    def show_at_startup(self, quiet: bool) -> None:
        """Allow a login panel to start, e.g. LXQt may launch alongside the app."""

        if not quiet:
            self.show()
        elif not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            QtCore.QTimer.singleShot(10000, self, self._check_login_tray)

    def _check_login_tray(self) -> None:
        """Keep the library reachable, e.g. on desktops without a tray host."""

        if not self._quitting and self._tray.isVisible() and not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            self.show()
