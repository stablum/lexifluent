"""Native model controls for the shared provider editor."""

from PySide6 import QtCore, QtWidgets

from lexifluent import ai_models, ai_profiles, ai_thinking, i18n, library_workers

SAMBA_BILLING = i18n.mark("Free quota without a payment method. Linked payment methods enable paid usage.")


class Picker(QtWidgets.QWidget):
    """Refresh public choices off the GUI thread while keeping the selected ID pinned."""

    edited = QtCore.Signal()

    def __init__(self, previous, source=None):
        """Keep a saved choice through network failures, e.g. when editing just the API key."""
        super().__init__()
        self._previous = previous
        self._source = source
        self._provider = None
        self._models = ()
        self._tasks = {}
        self._choices = {}
        if previous:
            self._choices[previous.provider, previous.spec.text_model] = previous.effort
        self._effort = QtWidgets.QComboBox()
        self._effort_label = QtWidgets.QLabel(i18n.tr("Thinking effort"))
        self._effort_label.setBuddy(self._effort)
        self._effort.setAccessibleName(self._effort_label.text())
        self._effort.currentIndexChanged.connect(self._remember)
        self._combo = QtWidgets.QComboBox()
        self._combo.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._combo.setMinimumContentsLength(46)
        self._combo.setEditable(True)
        self._combo.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
        self._combo.completer().setCompletionMode(QtWidgets.QCompleter.CompletionMode.PopupCompletion)
        self._combo.completer().setFilterMode(QtCore.Qt.MatchFlag.MatchContains)
        self._combo.setAccessibleName(i18n.tr("Text model"))
        self._all = QtWidgets.QCheckBox(i18n.tr("Include paid models"))
        self._refresh = QtWidgets.QPushButton(i18n.tr("Refresh models"))
        self._refresh.setAutoDefault(False)
        self._status = QtWidgets.QLabel()
        self._status.setWordWrap(True)
        self._status.setMinimumHeight(3 * self.fontMetrics().lineSpacing())
        self._status.setObjectName("settingsNote")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._combo)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._effort_label)
        row.addWidget(self._effort)
        row.addWidget(self._all)
        row.addStretch()
        row.addWidget(self._refresh)
        layout.addLayout(row)
        layout.addWidget(self._status)
        self._refresh.clicked.connect(lambda: self._fetch(True))
        self._all.toggled.connect(self._filter)
        self._combo.currentIndexChanged.connect(self._selection)
        self._combo.editTextChanged.connect(lambda _: self.edited.emit())

    def _remember(self):
        """Keep edits per model while browsing, e.g. switching back to Qwen."""
        model = self._combo.currentData()
        if model:
            self._choices[self._provider, model.id] = self._effort.currentData()
            self.edited.emit()

    def effort(self) -> str:
        """Return the chosen override, e.g. empty keeps the task default."""
        return self._choices.get((self._provider, self.choice().id), "")

    def _sync_effort(self, model):
        """Show only supported levels and retain saved choices during offline editing."""
        key = self._provider, model.id
        selected = self._choices.get(key, "")
        levels = model.efforts or ai_thinking.levels(*key)
        if selected and selected not in levels:
            if not self._models or model not in self._models:
                levels = (*levels, selected)
            else:
                self._choices.pop(key, None)
                selected = ""
        with QtCore.QSignalBlocker(self._effort):
            self._effort.clear()
            automatic = i18n.tr("Automatic")
            if self._provider == ai_profiles.Provider.CLAUDE:
                automatic += " (low)"
            elif self._provider == ai_profiles.Provider.CLOUDFLARE:
                automatic += " (off)"
            self._effort.addItem(automatic, "")
            for level in levels:
                self._effort.addItem(level, level)
            self._effort.setCurrentIndex(self._effort.findData(selected))
        self._effort.setVisible(bool(levels))
        self._effort_label.setVisible(bool(levels))

    def _selection(self):
        """Repeat paid status outside the editable field, e.g. when a long ID scrolls."""
        model = self._combo.currentData()
        if not model:
            return
        self._sync_effort(model)
        if self._provider in self._tasks:
            return
        self._combo.lineEdit().home(False)
        if self._models and model.id not in {entry.id for entry in self._models}:
            message = i18n.tr("The selected model is no longer listed. Choose another model.")
        elif self._provider == ai_profiles.Provider.SAMBANOVA and model.quota(self._provider):
            message = i18n.tr(SAMBA_BILLING)
        elif model.quota(self._provider):
            message = i18n.tr("Each request uses ModelScope credits. Free quota depends on your account.")
        elif not model.free:
            message = i18n.tr("This model may require credits. Tests and automatic fallback can incur charges.")
        else:
            message = i18n.tr("Type to search. Free models have usage limits.")
        self._status.setText(message)

    def select(self, provider):
        """Choose the suggestion for a new account or the exact saved model when editing."""
        self._provider = provider
        self._models = ()
        self._status.clear()
        if provider not in ai_models.SELECTABLE:
            return
        prev = self._previous
        if prev and prev.provider == provider:
            model = ai_models.Model(prev.spec.text_model, prev.prompt_schema, prev.funding)
        else:
            model = ai_models.Model(ai_profiles.SPECS[provider].text_model)
        self._refresh.setVisible(provider != ai_profiles.Provider.CLAUDE)
        self._refresh.setEnabled(provider not in self._tasks)
        if provider in ai_models.OPTIONS:
            names = (ai_profiles.SPECS[provider].text_model, *ai_models.OPTIONS[provider])
            self._models = tuple(map(ai_models.Model, names))
        self._all.setVisible(provider == ai_profiles.Provider.OPENROUTER)
        with QtCore.QSignalBlocker(self._all):
            self._all.setChecked(not model.free)
        self._fill(model)
        if self.isVisible() and provider in ai_models.SOURCES:
            self._fetch(False)

    def showEvent(self, event):
        """Delay network access until the user actually opens the picker."""
        super().showEvent(event)
        if self._provider in ai_models.SOURCES:
            self._fetch(False)

    def _fetch(self, refresh):
        """Coalesce requests for the same provider, e.g. when switching back during loading."""
        provider = self._provider
        self._refresh.setEnabled(False)
        self._status.setText(i18n.tr("Loading models…"))
        if provider in self._tasks:
            return

        credential = None
        if provider in ai_models.ACCOUNT_CATALOGS:
            try:
                credential = self._source()
            except ValueError as exc:
                self._refresh.setEnabled(True)
                self._status.setText(str(exc))
                return

        def load(_report):
            """Tag completion with its provider so a late reply cannot replace another list."""
            try:
                if credential:
                    key = credential() if callable(credential) else credential
                    return provider, ai_models.account_models(provider, key)
                return provider, ai_models.catalog(provider, refresh=refresh)
            except Exception:
                return provider, ()

        task = library_workers.BackgroundTask(load)
        self._tasks[provider] = task
        task.signals.finished.connect(self._loaded)
        library_workers.Pool.UTILITY.pool().start(task)

    @QtCore.Slot(object)
    def _loaded(self, result):
        """Keep the previous selection and surface a failed or changed catalog."""
        provider, models = result
        self._tasks.pop(provider, None)
        if provider != self._provider:
            return
        self._refresh.setEnabled(True)
        if not models:
            self._status.setText(i18n.tr("Could not refresh models. Kept the previous selection."))
            return
        self._models = models
        typed = self._combo.currentText()
        editing = typed != self._combo.itemText(self._combo.currentIndex())
        current = self._combo.currentData()
        # A background catalog refresh that preserves the choice must not clear a test in progress.
        with QtCore.QSignalBlocker(self):
            self._fill(current)
            if editing:
                self._combo.setEditText(typed)

    def _filter(self):
        """Return to the free suggestion when the user explicitly hides paid models."""
        model = self._combo.currentData()
        if not self._all.isChecked() and not model.free:
            model = ai_models.Model(ai_profiles.SPECS[self._provider].text_model)
        self._fill(model)
        self.edited.emit()

    def _fill(self, current):
        """Keep the suggestion first, followed by free alternatives and then paid options."""
        default = ai_profiles.SPECS[self._provider].text_model
        models = {model.id: model for model in self._models}
        models.setdefault(current.id, current)
        if not self._models:
            models.setdefault(default, ai_models.Model(default))
        blocker = QtCore.QSignalBlocker(self._combo)
        self._combo.clear()
        for model in sorted(models.values(), key=lambda m: (m.id != default, not m.free, m.id)):
            if model.free or self._all.isChecked():
                self._combo.addItem(ai_models.label(model, self._provider), model)
                if model.id == current.id:
                    self._combo.setCurrentIndex(self._combo.count() - 1)
        blocker.unblock()
        self._selection()

    def choice(self) -> ai_models.Model:
        """Reject arbitrary typed routes, e.g. a model ID with the free suffix removed."""
        index = self._combo.findText(self._combo.currentText())
        if index < 0 or self._combo.itemText(index) != self._combo.currentText():
            raise ValueError(i18n.tr("Select a model from the list."))
        return self._combo.itemData(index)
