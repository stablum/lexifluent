"""Edit task orders and run one explicit account check in place."""

from PySide6 import QtCore, QtWidgets

from lexifluent import ai_models, ai_probe, ai_profiles, i18n
from lexifluent import library_theme, library_workers, resource_usage


_TASKS = {
    None: i18n.mark("Default for text"),
    ai_profiles.Purpose.TRANSLATION: i18n.mark("Translation"),
    ai_profiles.Purpose.TRANSLATION_REVIEW: i18n.mark("Translation review"),
    ai_profiles.Purpose.TRANSCRIPT_REVIEW: i18n.mark("Transcription review"),
    ai_profiles.Purpose.CHAPTERS: i18n.mark("Chapters"),
    ai_profiles.Purpose.VOCABULARY: i18n.mark("Vocabulary"),
    ai_profiles.Purpose.PRACTICE: i18n.mark("Practice"),
}


class Orders(QtWidgets.QGroupBox):
    """Edit a shared order or an independent copy, e.g. use free models for practice."""

    changed = QtCore.Signal()
    selected = QtCore.Signal(str)

    def __init__(self):
        """Show only included accounts and keep removing a step separate from deleting a profile."""
        super().__init__(i18n.tr("Text provider order"))
        self.setProperty("providerSection", True)
        self._orders = {None: ()}
        self._profiles = {}
        self._purpose = QtWidgets.QComboBox()
        self._purpose.setAccessibleName(self.title())
        for purpose, label in _TASKS.items():
            self._purpose.addItem(i18n.tr(label), purpose)
        self._inherit = QtWidgets.QCheckBox(i18n.tr("Use default order"))
        self._inherit.clicked.connect(self._toggle)
        self._purpose.currentIndexChanged.connect(lambda: self._render())
        self._list = QtWidgets.QListWidget()
        self._list.setAccessibleName(self.title())
        self._list.setFixedHeight(self.fontMetrics().height() * 7 + 10)
        self._empty = QtWidgets.QLabel()
        self._empty.setWordWrap(True)
        self._add = QtWidgets.QPushButton(i18n.tr("Add to order"))
        self._menu = QtWidgets.QMenu(self._add)
        self._add.setMenu(self._menu)
        self._menu.triggered.connect(lambda action: self.append(action.data()))
        self._up = QtWidgets.QPushButton(i18n.tr("Move up"))
        self._down = QtWidgets.QPushButton(i18n.tr("Move down"))
        self._remove = QtWidgets.QPushButton(i18n.tr("Remove"))
        self._up.clicked.connect(lambda: self._move(-1))
        self._down.clicked.connect(lambda: self._move(1))
        self._remove.clicked.connect(lambda: self._move(0))
        self._list.currentRowChanged.connect(self._buttons)
        self._list.itemClicked.connect(lambda item: self.selected.emit(item.data(QtCore.Qt.ItemDataRole.UserRole)))
        layout = QtWidgets.QVBoxLayout(self)
        header = QtWidgets.QHBoxLayout()
        task = QtWidgets.QLabel(i18n.tr("Task"))
        task.setBuddy(self._purpose)
        header.addWidget(task)
        header.addWidget(self._purpose, 1)
        header.addWidget(self._inherit)
        header.addWidget(self._add)
        layout.addLayout(header)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._empty, 1)
        row.addWidget(self._list, 1)
        tools = QtWidgets.QVBoxLayout()
        for button in (self._up, self._down, self._remove):
            tools.addWidget(button)
        row.addLayout(tools)
        layout.addLayout(row)
        note = QtWidgets.QLabel(i18n.tr(
            "This order is a starting point. Lexifluent learns from speed and failures and retries recovered providers. "
            "Groq joins the free group. Check your plan. Listed providers may receive the same text and charge for it."))
        note.setWordWrap(True)
        note.setObjectName("settingsNote")
        layout.addWidget(note)

    def load(self, settings, profiles, has_key):
        """Preserve legacy .env use until the user explicitly edits the default."""
        self._implicit = settings.text_ids is None
        default = (ai_profiles.ENV.id,) if self._implicit and has_key else settings.text_ids or ()
        self._orders = {None: default, **dict(settings.overrides)}
        self._profiles = profiles
        self._has_key = has_key
        self._render()

    def update_profiles(self):
        """Prune deleted accounts in each order without adding a replacement automatically."""
        for purpose, ids in self._orders.items():
            self._orders[purpose] = tuple(key for key in ids if key in self._profiles and self._profiles[key].spec.text_model)
        self._render()

    def _render(self, row=0):
        """Display inherited priorities read-only and offer unused profiles for editable orders."""
        purpose = self._purpose.currentData()
        inherited = purpose not in self._orders
        self._inherit.setVisible(purpose is not None)
        self._inherit.setChecked(inherited)
        for idx, (key, label) in enumerate(_TASKS.items()):
            custom = key is not None and key in self._orders
            self._purpose.setItemText(idx, i18n.tr(label) + (" · " + i18n.tr("Custom") if custom else ""))
        ids = self._orders.get(purpose, self._orders[None])
        self._list.clear()
        self._menu.clear()
        for key in dict.fromkeys((*ids, *self._profiles)):
            profile = self._profiles[key]
            if not profile.spec.text_model:
                continue
            label = f"{profile.name}  ·  {ai_models.model_label(profile)}"
            if key == ai_profiles.ENV.id and not self._has_key:
                label += " · " + i18n.tr("Key missing")
            if key in ids:
                self._list.addItem(f"{self._list.count() + 1}.    {label}")
                item = self._list.item(self._list.count() - 1)
                item.setToolTip(label)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
            elif key != ai_profiles.ENV.id or self._has_key:
                self._menu.addAction(label).setData(key)
        self._add.setEnabled(not inherited and not self._menu.isEmpty())
        hint = i18n.tr("Choose Add to order to include a profile.") if not self._menu.isEmpty() else i18n.tr(
            "Add a profile above to get started.")
        self._empty.setText(i18n.tr(ai_profiles.NO_TEXT_PROVIDER) + ("" if inherited else ". " + hint))
        self._empty.setVisible(not ids)
        self._list.setVisible(bool(ids))
        self._list.setCurrentRow(min(row, len(ids) - 1))
        self._buttons()

    def _buttons(self):
        """Disable impossible moves, e.g. moving the first entry up."""
        idx = self._list.currentRow()
        for button in (self._up, self._down, self._remove):
            button.setVisible(self._list.count() > 0 and not self._inherit.isChecked())
        self._up.setEnabled(idx > 0)
        self._down.setEnabled(0 <= idx < self._list.count() - 1)
        self._remove.setEnabled(idx >= 0)

    def _toggle(self, inherit):
        """Copy the current default on opt-out, e.g. start a custom vocabulary order."""
        purpose = self._purpose.currentData()
        if inherit:
            self._orders.pop(purpose)
        else:
            self._orders[purpose] = self._orders[None]
        self._render()
        self.changed.emit()

    def append(self, key):
        """Append an explicitly chosen provider, e.g. .env after Workers AI."""
        purpose = self._purpose.currentData()
        if purpose is None:
            self._implicit = False
        self._orders[purpose] += (key,)
        self._render(len(self._orders[purpose]) - 1)
        self.changed.emit()

    def _move(self, step):
        """Reorder adjacent entries or drop one without deleting the account."""
        purpose = self._purpose.currentData()
        idx = self._list.currentRow()
        ids = list(self._orders[purpose])
        key = ids.pop(idx)
        if step:
            ids.insert(idx + step, key)
        if purpose is None:
            self._implicit = False
        self._orders[purpose] = tuple(ids)
        self._render(idx + step)
        self.changed.emit()

    def values(self):
        """Keep custom empty orders distinct from inherited ones after reopening."""
        overrides = tuple((key, self._orders[key]) for key in ai_profiles.Purpose if key in self._orders)
        return None if self._implicit else self._orders[None], overrides


class Probe(QtWidgets.QWidget):
    """Test the selected or draft account inline, e.g. before saving a replacement key."""

    def __init__(self, source):
        """Resolve credentials only on click and keep the sample cost next to the button."""
        super().__init__()
        self._source = source
        self._revision = 0
        self._choice = QtWidgets.QComboBox()
        self._choice.setAccessibleName(i18n.tr("Test provider"))
        self._run = QtWidgets.QPushButton(i18n.tr("Run test"))
        self._run.setAutoDefault(False)
        self._description = QtWidgets.QLabel()
        self._result = QtWidgets.QLabel()
        for label in (self._description, self._result):
            label.setWordWrap(True)
            label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        actions = QtWidgets.QHBoxLayout()
        actions.addWidget(self._run)
        actions.addWidget(self._choice)
        actions.addWidget(self._description, 1)
        layout.addLayout(actions)
        layout.addWidget(self._result)
        self._run.clicked.connect(self._start)
        self._choice.currentIndexChanged.connect(self.reset)

    def select(self, provider, name=""):
        """Offer just the roles of the selected account, e.g. Groq text or Whisper."""
        short = self.fontMetrics().elidedText(name, QtCore.Qt.TextElideMode.ElideRight, 175)
        self._run.setText(i18n.tr("Test {name}", name=short.replace("&", "&&")) if name else i18n.tr("Run test"))
        self._run.setToolTip(name)
        spec = ai_profiles.SPECS[provider]
        roles = resource_usage.Kind
        with QtCore.QSignalBlocker(self._choice):
            self._choice.clear()
            for model, role, label in ((spec.text_model, roles.TEXT, i18n.tr("Text generation")),
                                       (spec.speech_model, roles.TRANSCRIPTION, i18n.tr("Transcription")),
                                       (spec.tts_model, roles.SPEECH, i18n.tr("Text to speech"))):
                if model:
                    self._choice.addItem(label, role)
        self._choice.setVisible(self._choice.count() > 1)
        self.reset()

    def reset(self):
        """A result for a previous key or model must never appear under a new selection."""
        self._revision += 1
        self._run.setEnabled(True)
        self._result.clear()
        self._result.hide()
        self._description.setText(ai_probe.description(self._choice.currentData()))

    def _start(self):
        """Freeze only the selected account's credentials, allowing navigation during a slow test."""
        try:
            profile, keys = self._source()
        except ValueError as exc:
            self._show(str(exc), "error")
            return
        target = ai_probe.Target(profile, resource_usage.Kind(self._choice.currentData()))
        revision = self._revision

        def check(_report):
            """Send a synthetic sample and return a sanitized result for this revision."""
            try:
                return revision, True, target.run(keys)
            except RuntimeError as exc:
                return revision, False, str(exc)
            except Exception:
                # Suppress unexpected details which might contain credentials.
                return revision, False, ""

        self._run.setEnabled(False)
        self._show(i18n.tr("Testing provider…"), "saving")
        task = library_workers.BackgroundTask(check)
        task.signals.finished.connect(self._finished)
        QtCore.QThreadPool.globalInstance().start(task)

    @QtCore.Slot(object)
    def _finished(self, result):
        """Display only a matching result, e.g. ignore a reply after an edit."""
        revision, ok, message = result
        if revision == self._revision:
            self._run.setEnabled(True)
            title = i18n.tr("Test passed.") if ok else i18n.tr("Test failed.")
            self._show(f"{title} {message}", "success" if ok else "error")

    def _show(self, message, state):
        """Keep success and failure visible near the profile until its inputs change."""
        library_theme.feedback(self._result, message, state)
        self._result.show()
