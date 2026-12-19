"""Native model and fallback controls for the shared provider editor."""

from PySide6 import QtCore, QtWidgets

from lexifluent import ai_models, ai_profiles, i18n, library_workers


class Picker(QtWidgets.QWidget):
    """Refresh public choices off the GUI thread while keeping the selected ID pinned."""

    def __init__(self, previous):
        """Keep a saved choice through network failures, e.g. when editing just the API key."""
        super().__init__()
        self._previous = previous
        self._provider = None
        self._models = ()
        self._tasks = {}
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
        row.addWidget(self._all)
        row.addStretch()
        row.addWidget(self._refresh)
        layout.addLayout(row)
        layout.addWidget(self._status)
        self._refresh.clicked.connect(lambda: self._fetch(True))
        self._all.toggled.connect(self._filter)
        self._combo.currentIndexChanged.connect(self._selection)

    def _selection(self):
        """Repeat paid status outside the editable field, e.g. when a long ID scrolls."""
        model = self._combo.currentData()
        if not model or self._provider in self._tasks:
            return
        self._combo.lineEdit().home(False)
        if self._models and model.id not in {entry.id for entry in self._models}:
            message = i18n.tr("The selected model is no longer listed. Choose another model.")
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
        if provider not in ai_models.SOURCES:
            return
        prev = self._previous
        if prev and prev.provider == provider:
            model = ai_models.Model(prev.spec.text_model, prev.prompt_schema, prev.funding)
        else:
            model = ai_models.Model(ai_profiles.SPECS[provider].text_model)
        self._all.setVisible(provider == ai_profiles.Provider.OPENROUTER)
        with QtCore.QSignalBlocker(self._all):
            self._all.setChecked(not model.free)
        self._fill(model)
        if self.isVisible():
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

        def load(_report):
            """Tag completion with its provider so a late reply cannot replace another list."""
            try:
                return provider, ai_models.catalog(provider, refresh=refresh)
            except Exception:
                return provider, ()

        task = library_workers.BackgroundTask(load)
        self._tasks[provider] = task
        task.signals.finished.connect(self._loaded)
        QtCore.QThreadPool.globalInstance().start(task)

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
        self._fill(current)
        if editing:
            self._combo.setEditText(typed)

    def _filter(self):
        """Return to the free suggestion when the user explicitly hides paid models."""
        model = self._combo.currentData()
        if not self._all.isChecked() and not model.free:
            model = ai_models.Model(ai_profiles.SPECS[self._provider].text_model)
        self._fill(model)

    def _fill(self, current):
        """Keep the suggestion first, followed by free alternatives and then paid options."""
        default = ai_profiles.SPECS[self._provider].text_model
        models = {model.id: model for model in self._models}
        models.setdefault(current.id, current)
        if not self._models:
            models.setdefault(default, ai_models.Model(default))
        self._combo.clear()
        for model in sorted(models.values(), key=lambda m: (m.id != default, not m.free, m.id)):
            if model.free or self._all.isChecked():
                self._combo.addItem(ai_models.label(model), model)
                if model.id == current.id:
                    self._combo.setCurrentIndex(self._combo.count() - 1)
        self._selection()

    def choice(self) -> ai_models.Model:
        """Reject arbitrary typed routes, e.g. a model ID with the free suffix removed."""
        index = self._combo.findText(self._combo.currentText())
        if index < 0 or self._combo.itemText(index) != self._combo.currentText():
            raise ValueError(i18n.tr("Select a model from the list."))
        return self._combo.itemData(index)


class Fallbacks(QtWidgets.QWidget):
    """Check and order additional text profiles without affecting the speech selection."""

    changed = QtCore.Signal()

    def __init__(self):
        """Use explicit opt-in per profile, e.g. Workers AI followed by free GLM."""
        super().__init__()
        self._list = QtWidgets.QListWidget()
        self._list.setAccessibleName(i18n.tr("Text fallbacks"))
        self._list.setFixedHeight(self.fontMetrics().height() * 5 + 12)
        self._list.itemChanged.connect(lambda _: self.changed.emit())
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QtWidgets.QLabel(i18n.tr("On quota or rate limits, try checked profiles from top to bottom. "
                                       "They receive the same text and may charge you."))
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        row.addWidget(self._list, 1)
        controls = QtWidgets.QVBoxLayout()
        row.addLayout(controls)
        for label, step in ((i18n.tr("Move up"), -1), (i18n.tr("Move down"), 1)):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(lambda _, delta=step: self._move(delta))
            controls.addWidget(button)

    def populate(self, profiles, primary, selected):
        """Remove the primary from alternatives and preserve checked order through edits."""
        with QtCore.QSignalBlocker(self._list):
            self._list.clear()
            for key in dict.fromkeys((*selected, *profiles)):
                profile = profiles.get(key)
                if not profile or key == primary or not profile.spec.text_model:
                    continue
                label = f"{profile.name} · {profile.spec.label} · {ai_models.model_label(profile)}"
                item = QtWidgets.QListWidgetItem(label, self._list)
                item.setToolTip(label)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
                state = QtCore.Qt.CheckState
                item.setCheckState(state.Checked if key in selected else state.Unchecked)
        self._list.setCurrentRow(0)

    def _move(self, step):
        """Move one account without changing its check state."""
        idx = self._list.currentRow()
        if idx >= 0 and 0 <= idx + step < self._list.count():
            self._list.insertItem(idx + step, self._list.takeItem(idx))
            self._list.setCurrentRow(idx + step)
            self.changed.emit()

    def ids(self) -> tuple[str, ...]:
        """Serialize checked rows in priority order, e.g. after moving Groq up."""
        rows = (self._list.item(i) for i in range(self._list.count()))
        return tuple(row.data(QtCore.Qt.ItemDataRole.UserRole) for row in rows
                     if row.checkState() == QtCore.Qt.CheckState.Checked)
