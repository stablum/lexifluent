"""Edit provider orders and run one explicit account check in place."""

from PySide6 import QtCore, QtWidgets

from lexifluent import ai_models, ai_probe, ai_profiles, cfg, i18n, library_problem_view
from lexifluent import library_theme, library_workers, resource_usage


class _Order(QtWidgets.QGroupBox):
    """Edit one visible ranking of accounts. Subclasses decide which one, e.g. for a text task or transcription."""

    changed = QtCore.Signal()
    selected = QtCore.Signal(str)

    def __init__(self, title, note):
        """Show only included accounts and keep removing a step separate from deleting a profile."""
        super().__init__(title)
        self.setProperty("settingsSection", True)
        self._profiles = {}
        self._list = QtWidgets.QListWidget()
        self._list.setAccessibleName(title)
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
        self._header = QtWidgets.QHBoxLayout()
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self._empty, 1)
        row.addWidget(self._list, 1)
        tools = QtWidgets.QVBoxLayout()
        for button in (self._up, self._down, self._remove):
            tools.addWidget(button)
        row.addLayout(tools)
        self._note = QtWidgets.QLabel(note)
        self._note.setWordWrap(True)
        self._note.setObjectName("settingsNote")
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(self._header)
        layout.addLayout(row)
        layout.addWidget(self._note)

    @property
    def _ids(self) -> tuple[str, ...]:
        """Provide the visible order as profile IDs. Subclasses also accept a new one."""
        raise NotImplementedError

    def _editable(self) -> bool:
        """Lock an order that only mirrors another one, e.g. a task that uses the default."""
        return True

    def _label(self, profile) -> str:
        """Name the model that would do the work, or nothing if the account cannot do it."""
        raise NotImplementedError

    def _placeholder(self) -> str:
        """Explain an empty order, e.g. that Whisper runs locally."""
        raise NotImplementedError

    def _usable(self, ids) -> tuple[str, ...]:
        """Drop deleted accounts without adding a replacement automatically."""
        return tuple(key for key in ids if key in self._profiles and self._label(self._profiles[key]))

    def _render(self, row=0):
        """List the included accounts by priority and offer the unused ones."""
        ids = self._ids
        self._list.clear()
        self._menu.clear()
        for key in dict.fromkeys((*ids, *self._profiles)):
            profile = self._profiles[key]
            if not (model := self._label(profile)):
                continue
            label = f"{profile.name}  ·  {model}"
            if key in ids:
                self._list.addItem(f"{self._list.count() + 1}.    {label}")
                item = self._list.item(self._list.count() - 1)
                item.setToolTip(label)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
            elif self._offers(key):
                self._menu.addAction(label).setData(key)
        self._add.setEnabled(self._editable() and not self._menu.isEmpty())
        self._empty.setText(self._placeholder())
        self._empty.setVisible(not ids)
        self._list.setVisible(bool(ids))
        self._list.setCurrentRow(min(row, len(ids) - 1))
        self._buttons()

    def _offers(self, key) -> bool:
        """Hide accounts that cannot work right now, e.g. .env without a key."""
        return True

    def _hint(self) -> str:
        """Point to the next step for an empty order."""
        if self._menu.isEmpty():
            return i18n.tr("Add a profile above to get started.")
        return i18n.tr("Choose Add to order to include a profile.")

    def _buttons(self):
        """Disable impossible moves, e.g. moving the first entry up."""
        idx = self._list.currentRow()
        for button in (self._up, self._down, self._remove):
            button.setVisible(self._list.count() > 0 and self._editable())
        self._up.setEnabled(idx > 0)
        self._down.setEnabled(0 <= idx < self._list.count() - 1)
        self._remove.setEnabled(idx >= 0)

    def append(self, key):
        """Append an explicitly chosen provider, e.g. .env after Workers AI."""
        self._ids += (key,)
        self._render(len(self._ids) - 1)
        self.changed.emit()

    def _move(self, step):
        """Reorder adjacent entries or drop one without deleting the account."""
        idx = self._list.currentRow()
        ids = list(self._ids)
        key = ids.pop(idx)
        if step:
            ids.insert(idx + step, key)
        self._ids = tuple(ids)
        self._render(idx + step)
        self.changed.emit()


class Orders(_Order):
    """Edit a shared text order or an independent copy, e.g. use free models for practice."""

    def __init__(self):
        """Put the task beside its inheritance switch, above the order they apply to."""
        super().__init__(i18n.tr("Text provider order"), i18n.tr(
            "This order is a starting point. Lexifluent learns from speed and failures and retries recovered providers. "
            "Groq joins the free group. Check your plan. Listed providers may receive the same text and charge for it."))
        self._orders = {None: ()}
        self._purpose = QtWidgets.QComboBox()
        self._purpose.setAccessibleName(self.title())
        for purpose, label in ai_profiles.TASKS.items():
            self._purpose.addItem(i18n.tr(label), purpose)
        self._inherit = QtWidgets.QCheckBox(i18n.tr("Use default order"))
        self._inherit.clicked.connect(self._toggle)
        self._purpose.currentIndexChanged.connect(lambda: self._render())
        task = QtWidgets.QLabel(i18n.tr("Task"))
        task.setBuddy(self._purpose)
        self._header.addWidget(task)
        self._header.addWidget(self._purpose, 1)
        self._header.addWidget(self._inherit)
        self._header.addWidget(self._add)

    @property
    def _ids(self) -> tuple[str, ...]:
        """Show the default order for a task without its own."""
        return self._orders.get(self._purpose.currentData(), self._orders[None])

    @_ids.setter
    def _ids(self, ids):
        """Any edit of the default replaces the automatic use of .env."""
        purpose = self._purpose.currentData()
        if purpose is None:
            self._implicit = False
        self._orders[purpose] = ids

    def _editable(self) -> bool:
        """Show inherited priorities read-only."""
        return self._purpose.currentData() in self._orders

    def _label(self, profile) -> str:
        """Include the billing tier, e.g. [Free] for an OpenRouter variant."""
        if not profile.spec.text_model:
            return ""
        label = ai_models.model_label(profile)
        return label if self._offers(profile.id) else f"{label} · {i18n.tr('Key missing')}"

    def _offers(self, key) -> bool:
        """Offer .env only while it holds a key."""
        return key != ai_profiles.ENV.id or self._has_key

    def _placeholder(self) -> str:
        """Say that text jobs are off, and how to turn them on unless the default decides."""
        missing = i18n.tr(ai_profiles.NO_TEXT_PROVIDER)
        return f"{missing}. {self._hint()}" if self._editable() else missing

    def load(self, settings, profiles, has_key):
        """Preserve legacy .env use until the user explicitly edits the default."""
        self._implicit = settings.text_ids is None
        default = (ai_profiles.ENV.id,) if self._implicit and has_key else settings.text_ids or ()
        self._orders = {None: default, **dict(settings.overrides)}
        self._profiles = profiles
        self._has_key = has_key
        self._render()

    def update_profiles(self):
        """Prune deleted accounts in every order, not only in the visible one."""
        self._orders = {purpose: self._usable(ids) for purpose, ids in self._orders.items()}
        self._render()

    def _render(self, row=0):
        """Mark independent tasks in the menu before showing the order of the current one."""
        self._inherit.setVisible(self._purpose.currentData() is not None)
        self._inherit.setChecked(not self._editable())
        for idx, (key, label) in enumerate(ai_profiles.TASKS.items()):
            custom = key is not None and key in self._orders
            self._purpose.setItemText(idx, i18n.tr(label) + (" · " + i18n.tr("Custom") if custom else ""))
        super()._render(row)

    def _toggle(self, inherit):
        """Copy the current default on opt-out, e.g. start a custom vocabulary order."""
        purpose = self._purpose.currentData()
        if inherit:
            self._orders.pop(purpose)
        else:
            self._orders[purpose] = self._orders[None]
        self._render()
        self.changed.emit()

    def values(self):
        """Keep custom empty orders distinct from inherited ones after reopening."""
        overrides = tuple((key, self._orders[key]) for key in ai_profiles.Purpose if key in self._orders)
        return None if self._implicit else self._orders[None], overrides


class SpeechOrder(_Order):
    """Choose who transcribes: the listed accounts, or Whisper on this computer while the list is empty."""

    manage = QtCore.Signal()
    _ids = ()  # The list itself is the whole choice, so it needs no computed view.

    def __init__(self):
        """Give the local model its own row, so that the section also fits a compact laptop window."""
        super().__init__(i18n.tr("Transcription"), i18n.tr(
            "Each audio clip goes to the provider that has worked best recently. After a limit or an outage, another one "
            "takes over. Listed providers may receive the audio and charge for it. Remove them all to use local Whisper."))
        self._model = QtWidgets.QComboBox()
        self._model.addItems(cfg.MODEL_CHOICES)
        self._device = QtWidgets.QComboBox()
        if cfg.whisper_device() == "cuda":
            self._device.addItem("NVIDIA CUDA", "cuda")
        self._device.addItem("CPU", "cpu")
        self._local = QtWidgets.QWidget()
        controls = QtWidgets.QHBoxLayout(self._local)
        controls.setContentsMargins(0, 0, 0, 0)
        for title, combo in ((i18n.tr("Local Whisper model"), self._model),
                             (i18n.tr("Local Whisper device"), self._device)):
            label = QtWidgets.QLabel(title)
            label.setBuddy(combo)
            controls.addWidget(label)
            controls.addWidget(combo)
            combo.currentIndexChanged.connect(self.changed)
        manage = QtWidgets.QPushButton(i18n.tr("Manage Whisper models"))
        manage.clicked.connect(self.manage)
        controls.addStretch()
        self._header.addStretch()
        self._header.addWidget(manage)
        self._header.addWidget(self._add)
        self.layout().addWidget(self._local)

    def _label(self, profile) -> str:
        """Name the hosted Whisper model and its billing tier, e.g. [Workers Free]."""
        return ai_models.model_label(profile.speech_route) if profile.spec.speech_model else ""

    def _placeholder(self) -> str:
        """Say who transcribes now, then how to use the cloud instead if an account can do it."""
        local = i18n.tr("Local Whisper transcribes on this computer.")
        return local if self._menu.isEmpty() else f"{local} {self._hint()}"

    def _render(self, row=0):
        """Show the local model only while it is in use, and the cloud note only when it applies."""
        super()._render(row)
        self._local.setVisible(not self._ids)
        self._note.setVisible(bool(self._ids))

    def load(self, settings, profiles):
        """Restore the saved order and the local choice behind it."""
        self._ids, self._profiles = settings.speech_ids, profiles
        self._model.setCurrentText(settings.local_model)
        self._device.setCurrentIndex(self._device.findData(settings.local_device))
        self._render()

    def update_profiles(self):
        """Return to local Whisper once the last listed account is deleted."""
        self._ids = self._usable(self._ids)
        self._render()

    def values(self):
        """Return the order, local model and local device as saved in the settings."""
        return self._ids, self._model.currentText(), self._device.currentData()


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
                return revision, True, target.run(keys), None
            except ai_probe.Failure as exc:
                return revision, False, str(exc), exc.status
            except Exception:
                # Suppress unexpected details which might contain credentials.
                return revision, False, "", None

        self._run.setEnabled(False)
        self._show(i18n.tr("Testing provider…"), "saving")
        task = library_workers.BackgroundTask(check)
        task.signals.finished.connect(self._finished)
        QtCore.QThreadPool.globalInstance().start(task)

    @QtCore.Slot(object)
    def _finished(self, result):
        """Display only a matching result, e.g. ignore a reply after an edit."""
        revision, ok, message, status = result
        if revision == self._revision:
            self._run.setEnabled(True)
            title = i18n.tr("Test passed.") if ok else i18n.tr("Test failed.")
            if not ok:
                # The status says more to a helper than to the user, e.g. HTTP 401.
                library_problem_view.report(self, title.rstrip("."), f"HTTP {status} · {message}" if status else message)
            self._show(f"{title} {message}", "success" if ok else "error")

    def _show(self, message, state):
        """Keep success and failure visible near the profile until its inputs change."""
        library_theme.feedback(self._result, message, state)
        self._result.show()
