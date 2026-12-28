"""Route library tabs and keep the first visit recoverable, e.g. opening Practice."""

from functools import partial
import traceback

from PySide6 import QtCore, QtGui, QtWidgets

from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_problem_view as problem_view
from lexifluent import library_settings
from lexifluent import library_theme
from lexifluent import library_vocabulary


(_LIBRARY_TAB, VOCABULARY_TAB, _PRACTICE_TAB, _EXERCISES_TAB, _SETTINGS_TAB, _AI_PROVIDERS_TAB, _RESOURCES_TAB,
 _TRACE_TAB) = range(8)


class WorkspaceOpening(QtWidgets.QWidget):
    """Own loading and retry feedback until a tab is ready."""

    def __init__(self, parent, loading: str, failure: str) -> None:
        """Put the explanation of a failure between the message and Try again, e.g. for a locked catalog."""

        super().__init__(parent)
        self._loading = loading
        self._failure = failure
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._run)
        self._message = QtWidgets.QLabel()
        self._message.setWordWrap(True)
        self._message.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._message.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self._problem = problem_view.ProblemCard(video=False)
        self._retry = QtWidgets.QPushButton(i18n.tr("Try again"))
        self._retry.clicked.connect(lambda: self.start(self._load))
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(self._message)
        layout.addWidget(self._problem)
        layout.addWidget(self._retry, alignment=QtCore.Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)

    def start(self, load) -> None:
        """Let Qt paint the new tab before loading panels, e.g. on a cold start."""

        self._load = load
        self._message.setText(self._loading)
        self._problem.set_error(None)
        self._retry.hide()
        self._timer.start(0)

    def _run(self) -> None:
        """Paint even if the timer fires before the first queued update."""

        self.repaint()
        self._load()

    def failed(self, exc: Exception) -> None:
        """Explain the cause inline, e.g. a locked catalog, without trapping navigation."""

        self._message.setText(self._failure)
        trace = "".join(traceback.format_exception(exc))
        self._problem.report(self._failure, str(exc) or type(exc).__name__, trace)
        self._retry.show()
        self._retry.setFocus()


class WorkspacesMixin:
    """Share tab routing between menus, keyboard shortcuts and reminder clicks."""

    def set_pair_menu(self, build, registry: language_pairs.Registry | None = None) -> None:
        """Bind the shared selector across tabs, e.g. while answering a question."""

        self._profiles = registry or language_pairs.Registry(self._app_root)
        self.pair_menu = QtWidgets.QMenu(self._pair_button)
        self.pair_menu.aboutToShow.connect(build)
        self._pair_button.setMenu(self.pair_menu)
        self.refresh_profiles()
        self._pair_button.show()

    def refresh_profiles(self) -> None:
        """Refresh open views together, e.g. the first learner now needs a number."""

        if self._profiles is None:
            return
        profile = self._service.db.catalog.profile
        label = self._profiles.label(profile, i18n.language())
        button = self._pair_button
        # Bound long names to keep workspace navigation usable on small screens.
        metrics = button.fontMetrics()
        width = 36 * metrics.averageCharWidth()
        text = metrics.elidedText(label, QtCore.Qt.TextElideMode.ElideMiddle, width)
        button.setText(text.replace("&", "&&"))
        button.setToolTip(label + "\n" + i18n.tr("Language to learn · reference language"))
        if self._resources is not None:
            self._resources.refresh_profiles()

    def _show_vocabulary(self) -> None:
        """Reuse the vocabulary page so returning to it preserves the inspected occurrence."""

        if self._vocabulary is None:
            self._vocabulary = library_vocabulary.VocabularyView(self._service, self._workspaces)
            self._vocabulary.play_requested.connect(self._play_word)
            self._workspaces.addWidget(self._vocabulary)
        self._select_workspace(VOCABULARY_TAB, self._vocabulary)

    def _show_exercise_settings(self) -> None:
        """Open the settings of all exercises, building their page on the first visit."""

        if self._exercise_settings is None:
            from lexifluent import library_exercise_settings

            page = library_exercise_settings.ExerciseSettingsPage(self._service.db, self._app_db, self._workspaces)
            page.options_changed.connect(self._exercise_changed)
            page.voice_changed.connect(self.voice_changed)
            self._exercise_settings = page
            self._workspaces.addWidget(page)
        self._select_workspace(_EXERCISES_TAB, self._exercise_settings)

    def _exercise_changed(self, track) -> None:
        """Update the open Practice page and prepare matching questions, e.g. for a longer round."""

        if self._practice is not None:
            self._practice.reload_options(track)
        self.practice_changed.emit()

    def _show_settings(self) -> None:
        """Open the catalog preferences from the tab, menu, or notification balloon."""

        if self._settings is None:
            page = library_settings.SettingsPage(self._load_settings(), self._workspaces)
            page.save_requested.connect(self._apply_settings)
            page.cancel_requested.connect(lambda: page.load(self._load_settings()))
            self._settings = page
            self._workspaces.addWidget(page)
        self._select_workspace(_SETTINGS_TAB, self._settings)

    def _apply_settings(self) -> None:
        """Keep the editor on screen and confirm when the preferences have been saved."""

        page = self._settings
        assert page is not None
        values = page.values()
        if values == page.saved_values:
            library_theme.feedback(page.feedback, i18n.tr("No changes to save."), "info")
            return
        try:
            if not self._save_settings(values, page.saved_values):
                library_theme.feedback(page.feedback, i18n.tr("Unsaved changes"), "error")
                return
            page.load(self._load_settings())
        except Exception as exc:
            text = problem_view.line(self, i18n.tr("Could not save the settings"), str(exc), traceback.format_exc())
            library_theme.feedback(page.feedback, text, "error")
            return
        library_theme.feedback(page.feedback, i18n.tr("Settings saved"), "success")
        self._settings_saved()

    def _show_ai_providers(self) -> None:
        """Open the shared provider configuration, building its editor on the first visit."""

        if self._ai_providers is not None:
            self._select_workspace(_AI_PROVIDERS_TAB, self._ai_providers)
            return
        if self._provider_opening is None:
            self._provider_opening = WorkspaceOpening(
                self._workspaces, i18n.tr("Opening AI providers…"), i18n.tr("Could not open AI providers."),
            )
            self._workspaces.addWidget(self._provider_opening)
        self._start_opening(_AI_PROVIDERS_TAB, self._provider_opening, self._open_providers)

    def _start_opening(self, idx: int, opening: WorkspaceOpening, build) -> None:
        """Share deferred loading and failure handling across the Practice and AI providers tabs."""

        def load() -> None:
            """Skip stale callbacks, e.g. when the user has already switched tabs."""

            if self._quitting or self._workspaces.currentWidget() is not opening:
                return
            try:
                page = build()
            except Exception as exc:
                opening.failed(exc)
                return
            self._workspaces.addWidget(page)
            self._workspaces.setCurrentWidget(page)
            self._workspaces.removeWidget(opening)
            opening.deleteLater()

        self._select_workspace(idx, opening)
        opening.start(load)

    def _open_providers(self) -> QtWidgets.QWidget:
        """Publish only a working form so a failed import or database read can be retried."""

        from lexifluent import library_ai_settings

        page = library_ai_settings.ProfilesPage(
            self._app_db,
            pipeline_busy=lambda: self._active_video_id is not None or (
                self._pipeline_lane is not None and self._pipeline_lane.locked()
            ),
        )
        page.saved.connect(self._settings_saved)
        page.text_changed.connect(self.practice_provider_changed)
        self._ai_providers = page
        self._provider_opening = None
        return page

    def _settings_saved(self) -> None:
        """Acknowledge a successful save while leaving the tab available for further edits."""

        self.statusBar().showMessage(i18n.tr("Settings saved"), 5000)

    def _show_resources(self) -> None:
        """Open resource measurements without slowing down initial library startup."""

        if self._resources is None:
            from lexifluent import library_resources

            self._resources = library_resources.ResourcesPage(
                self._profiles or language_pairs.Registry(self._app_root),
                self._service.paths.get("venv_dir"), self._workspaces,
            )
            self._workspaces.addWidget(self._resources)
        self._select_workspace(_RESOURCES_TAB, self._resources)

    def show_trace(self, error: str = "", label: str = "") -> None:
        """Open the technical log, e.g. at the original text of an error explained on the Library tab."""

        self._select_workspace(_TRACE_TAB, self._ui.trace.page)
        if error:
            self._ui.trace.reveal(error, label)

    def _workspace_changed(self, idx: int) -> None:
        """Route top tabs through the same entry points as their shortcuts and tray actions."""

        show = {
            _LIBRARY_TAB: self._show_library,
            VOCABULARY_TAB: self._show_vocabulary,
            _PRACTICE_TAB: self._show_practice,
            _EXERCISES_TAB: self._show_exercise_settings,
            _SETTINGS_TAB: self._show_settings,
            _AI_PROVIDERS_TAB: self._show_ai_providers,
            _RESOURCES_TAB: self._show_resources,
            _TRACE_TAB: self.show_trace,
        }[idx]
        show()

    def _select_workspace(self, idx: int, page: QtWidgets.QWidget) -> None:
        """Select by widget so visiting Vocabulary first does not change Practice routing."""

        with QtCore.QSignalBlocker(self._workspace_tabs):
            self._workspace_tabs.setCurrentIndex(idx)
        self._workspaces.setCurrentWidget(page)
        self._ui.metadata_status.setVisible(idx == _LIBRARY_TAB)
        self._ui.check_status.setVisible(idx == _LIBRARY_TAB)
        if not self.isActiveWindow() or not self.isVisible() or self.isMinimized():
            self._show_window()

    def _show_library(self) -> None:
        """Return to the same catalog view; e.g. Escape leaves the current practice round in place."""

        self._select_workspace(_LIBRARY_TAB, self._workspaces.widget(_LIBRARY_TAB))

    def _show_practice(self, activity: bool = False, *, sequence: bool = False) -> None:
        """Show feedback before first use and preserve the current question on return."""

        if self._practice is not None:
            self._select_workspace(_PRACTICE_TAB, self._practice)
            if activity or sequence:
                self._practice.show_page(activity, sequence=sequence)
            self._notifications.snooze_practice()
            return
        if self._opening is None:
            self._opening = WorkspaceOpening(
                self._workspaces, i18n.tr("Opening Practice…"), i18n.tr("Could not open Practice."),
            )
            self._workspaces.addWidget(self._opening)
        self._start_opening(_PRACTICE_TAB, self._opening, partial(self._open_practice, activity, sequence))

    def _open_practice(self, activity: bool, sequence: bool) -> QtWidgets.QWidget:
        """Commit a usable page only after initialization, e.g. retry a failed catalog read."""

        from lexifluent import library_practice

        page = library_practice.PracticeView(self._service, preparation=self._practice_preparation)
        try:
            page.activity_changed.connect(self._notifications.check_practice)
            page.activity_changed.connect(self.practice_changed)
            page.preparation_requested.connect(self.practice_changed)
            page.track_changed.connect(self.statusBar().requests.select)
            page.voice_changed.connect(self.voice_changed)
            page.show_page(activity, sequence=sequence)
        except Exception:
            page.deleteLater()
            raise
        self._practice = page
        self._opening = None
        self._notifications.snooze_practice()
        return page

    def _practice_in_foreground(self) -> bool:
        """Defer reminders only while the Practice tab is visible in the foreground window."""

        return self._workspace_tabs.currentIndex() == _PRACTICE_TAB and self.isActiveWindow() and not self.isMinimized()

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        """Let Escape return to Library after the focused control handles its own keys."""

        if event.key() == QtCore.Qt.Key.Key_Escape and self._workspace_tabs.currentIndex() != _LIBRARY_TAB:
            self._show_library()
            event.accept()
        else:
            super().keyPressEvent(event)
