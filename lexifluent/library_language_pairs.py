"""Switch between catalog-bound desktop sessions in one Qt application."""

from __future__ import annotations

import sqlite3
from functools import partial

from PySide6 import QtCore
from PySide6 import QtWidgets
from babel import Locale

from lexifluent import ai_profiles
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_backup
from lexifluent import library_checks
from lexifluent import library_db
from lexifluent import library_gui
from lexifluent import library_lanes
from lexifluent import library_practice_ready
from lexifluent import library_problem_view as problem_view
from lexifluent import library_service
from lexifluent import library_updates
from lexifluent import releases
from lexifluent import startup


class Sessions(QtCore.QObject):
    """Keep live work attached to its own catalog when bringing another pair forward."""

    def __init__(self, registry, paths, app) -> None:
        """Share the app-wide preferences and heavy video lanes across windows."""

        super().__init__(app)
        startup.step(startup.Stage.LIBRARY, i18n.tr("Reading the settings"))
        self._registry = registry
        self._paths = paths
        self._sessions = {}
        self._lane_locks = library_lanes.Lane.locks()
        self._app_settings = library_db.LibraryDb.at_root(registry.base)
        self._app_settings.initialize()
        ai_profiles.use_library_settings(ai_profiles.load(self._app_settings))
        self._new_release: releases.Release | None = None
        self._updates = library_updates.UpdateCheck(app)
        self._updates.available.connect(self._show_update)

    def window(self, profile: language_pairs.Profile):
        """Reuse only the selected learner's window, e.g. keep two Dutch searches apart."""

        if profile not in self._sessions:
            startup.step(startup.Stage.LIBRARY, self._registry.label(profile, i18n.language()))
            root = profile.root(self._registry.base)
            service = library_service.LibraryService(root, self._paths, profile=profile)
            window = library_gui.LibraryWindow(
                service, app_settings=(self._app_settings, self._registry.base), lane_locks=self._lane_locks,
            )
            startup.step(startup.Stage.TASKS, i18n.tr("Backup, unfinished work and exercises"))
            if QtWidgets.QApplication.platformName() == "windows":
                from lexifluent import windows_taskbar

                windows_taskbar.configure(window, self._registry.base)
            window.statusBar().check_requested.connect(self._updates.check_now)
            self._updates.status.connect(window.statusBar().show_check_status)
            window.set_pair_menu(partial(self._menu, window), self._registry)
            backup = library_backup.StartupBackup(service.db.path, self)
            backup.message.connect(window._ui.trace.append_message)
            self.parent().aboutToQuit.connect(backup.stop)
            for checks in library_checks.Checks.for_catalog(service.db):
                checks.status.connect(window.statusBar().requests.update)
                window.practice_provider_changed.connect(checks.provider_changed)
                checks.resume()
            preparation = library_practice_ready.PracticeReady(service.db, self)
            preparation.status.connect(window.statusBar().requests.update)
            window._practice_preparation = preparation
            window.practice_changed.connect(preparation.check)
            window.practice_provider_changed.connect(preparation.provider_changed)
            window.voice_changed.connect(preparation.voice_changed)
            self.parent().aboutToQuit.connect(preparation.stop)
            self._sessions[profile] = (window, preparation)
            if self._new_release:
                window.show_update(self._new_release)
        return self._sessions[profile][0]

    def _show_update(self, release: releases.Release) -> None:
        """Share one notice with every language-pair window."""

        self._new_release = release
        for window, _preparation in self._sessions.values():
            window.show_update(release)

    def _menu(self, window) -> None:
        """Rebuild choices on demand, e.g. after another learner was added."""

        menu = window.pair_menu
        menu.clear()
        for profile in self._registry.profiles:
            label = self._registry.label(profile, i18n.language())
            action = menu.addAction(label.replace("&", "&&"), partial(self._switch, profile))
            action.setCheckable(True)
            action.setChecked(profile == self._registry.active)
        menu.addSeparator()
        menu.addAction(i18n.tr("Rename current profile…"), self._rename)
        menu.addAction(i18n.tr("Add language pair or profile…"), self._add)

    def _rename(self) -> None:
        """Edit or clear just the active name, e.g. give a pre-upgrade catalog a name."""

        profile = self._registry.active
        name, accepted = QtWidgets.QInputDialog.getText(
            self.window(profile), i18n.tr("Rename current profile"), i18n.tr("Profile name (optional)"),
            text=self._registry.name(profile),
        )
        if accepted:
            self._switch(profile, name=name)

    def _add(self) -> None:
        """Always open a new profile, e.g. a second learner with identical languages."""

        active = self._registry.active
        dialog = PairDialog(self.window(active), reference=active.pair.reference)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._switch(self._registry.next_profile(dialog.pair()), name=dialog.name())

    def _switch(self, profile: language_pairs.Profile, *, name: str | None = None) -> None:
        """Save before transferring tray ownership, e.g. leave the old window up on failure."""

        previous = self._registry.active
        old, prep = self._sessions[previous]
        try:
            new = self.window(profile)
            if profile != previous:
                new._set_pair_foreground(False)
                self._sessions[profile][1].set_active(False)
            self._registry.select(profile, name)
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            problem_view.warn(old, i18n.tr("Could not open or save profile"), str(exc))
            return
        if name is not None:
            for window, _preparation in self._sessions.values():
                window.refresh_profiles()
        if profile == previous:
            return
        prep.set_active(False)
        old._set_pair_foreground(False)
        geometry = old.normalGeometry()
        if geometry.isValid():
            new.setGeometry(geometry)
        new.setWindowState(old.windowState() & ~QtCore.Qt.WindowState.WindowMinimized)
        new.show()
        new._set_pair_foreground(True)
        self._sessions[profile][1].set_active(True)
        new.raise_()
        new.activateWindow()
        old.hide()


class PairDialog(QtWidgets.QDialog):
    """Choose distinct learning and reference languages before opening a catalog."""

    def __init__(self, parent, *, reference: str) -> None:
        """Start with the current reference language so adding a new course takes one choice."""

        super().__init__(parent)
        self.setWindowTitle(i18n.tr("Add language pair or profile"))
        names = Locale.parse(i18n.language()).languages
        refs = {code for code in names if code.isascii() and code.isalpha() and 2 <= len(code) <= 3}
        refs.difference_update({"mul", "und", "zxx"})
        refs.add(reference)
        self._learning = self._languages(language_pairs.SPEECH_CODES, None)
        self._learning.setPlaceholderText(i18n.tr('Choose a language'))
        self._reference = self._languages(refs | language_pairs.SPEECH_CODES, reference)
        self._name = QtWidgets.QLineEdit()
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        ok.setText(i18n.tr("Create profile"))
        ok.setEnabled(self._distinct())
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self._learning.currentIndexChanged.connect(lambda: ok.setEnabled(self._distinct()))
        self._reference.currentIndexChanged.connect(lambda: ok.setEnabled(self._distinct()))
        layout = QtWidgets.QFormLayout(self)
        layout.addRow(i18n.tr("Language to learn"), self._learning)
        layout.addRow(i18n.tr("Reference language"), self._reference)
        layout.addRow(i18n.tr("Profile name (optional)"), self._name)
        layout.addRow(buttons)

    @staticmethod
    def _languages(codes, default):
        """List localized names with their codes for keyboard selection."""

        field = QtWidgets.QComboBox()
        choices = sorted((language_pairs.language_name(code, i18n.language()), code) for code in codes)
        for name, code in choices:
            field.addItem(f"{name} ({code})", code)
        field.setCurrentIndex(field.findData(default))
        return field

    def _distinct(self) -> bool:
        """Require two distinct language roles, for example Spanish and English."""

        learning, reference = self._learning.currentData(), self._reference.currentData()
        return bool(learning and reference and learning != reference)

    def pair(self) -> language_pairs.LanguagePair:
        """Return the validated choice, ready to use as an output root."""

        return language_pairs.LanguagePair.parse(f"{self._learning.currentData()}-{self._reference.currentData()}")

    def name(self) -> str:
        """Return the optional display name, e.g. blank to use automatic numbering."""

        return self._name.text().strip()
