"""Manage local Whisper checkpoints without importing PyTorch, e.g. on hosted installations."""

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from lexifluent import ai_profiles, cfg, i18n, library_model, library_problem_view, whisper_local


def confirm_change(parent, current: ai_profiles.Settings, proposed: ai_profiles.Settings) -> bool:
    """Warn before saving a new uncached local choice, e.g. switching from Turbo to Medium."""

    model = proposed.local_model
    if proposed.speech_ids or (not current.speech_ids and model == current.local_model):
        return True
    path = whisper_local.model_path(model)
    size = whisper_local.model_bytes(model)
    try:
        if path.stat().st_size == size:
            return True
    except OSError:
        pass
    message = i18n.tr(
        "Whisper will download {model} (about {size}) on first use. Other models will stay on disk. Save this choice?",
        model=model, size=library_model.format_size(size),
    )
    buttons = QtWidgets.QMessageBox.StandardButton
    result = QtWidgets.QMessageBox.question(parent, i18n.tr("Local Whisper model"), message,
                                           buttons.Save | buttons.Cancel, buttons.Cancel)
    return result == buttons.Save


class ModelDialog(QtWidgets.QDialog):
    """Present one row per checkpoint so aliases such as large and large-v3 share a single action."""

    def __init__(self, db, pipeline_busy, parent=None):
        """Read the shared cache on demand, e.g. after a background transcription."""

        super().__init__(parent)
        self._db = db
        self._pipeline_busy = pipeline_busy
        self.setWindowTitle(i18n.tr("Manage Whisper models"))
        layout = QtWidgets.QVBoxLayout(self)
        self._total = QtWidgets.QLabel()
        layout.addWidget(self._total)
        self._table = QtWidgets.QTreeWidget()
        self._table.setRootIsDecorated(False)
        self._table.setObjectName("whisperModels")
        self._table.setAlternatingRowColors(True)
        self._table.setHeaderLabels([
            i18n.tr("Model"), i18n.tr("Model size"), i18n.tr("On disk"), i18n.tr("Status"),
        ])
        self._table.header().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._table)
        note = QtWidgets.QLabel(i18n.tr("Models are shared across language pairs and other apps using this cache."))
        note.setWordWrap(True)
        layout.addWidget(note)
        location = QtWidgets.QLabel(str(whisper_local.whisper_cache_root()))
        location.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        location.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        location.setWordWrap(True)
        layout.addWidget(location)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Close).setText(i18n.tr("Close"))
        buttons.rejected.connect(self.reject)
        self._remove = buttons.addButton(i18n.tr("Remove"), QtWidgets.QDialogButtonBox.ButtonRole.DestructiveRole)
        self._remove.setObjectName("dangerButton")
        self._remove.setAutoDefault(False)
        self._remove.clicked.connect(self._remove_selected)
        self._table.itemSelectionChanged.connect(self._sync_action)
        layout.addWidget(buttons)
        self._refresh()
        self.ensurePolished()
        self._table.header().resizeSections(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        width = max(600, self._table.header().length() + 70)
        available = self.screen().availableGeometry().size()
        self.resize(QtCore.QSize(width, self.fontMetrics().height() * 26).boundedTo(available * 0.9))

    def _active_path(self) -> Path | None:
        """Protect the saved local choice even if the form has unsaved edits."""

        saved = ai_profiles.load(self._db)
        return None if saved.speech_ids else whisper_local.model_path(saved.local_model)

    def _refresh(self) -> None:
        """Account for actual file lengths, including other Whisper checkpoints in the total."""

        self._table.clear()
        active = self._active_path()
        files = {}
        for path in whisper_local.whisper_cache_root().glob("*.pt"):
            if not path.is_symlink() and path.is_file():
                try:
                    files[path] = path.stat().st_size
                except FileNotFoundError:
                    continue
        total = library_model.format_size(sum(files.values()))
        self._total.setText(i18n.tr("Whisper models on disk: {size}", size=total))
        for model, size in cfg.WHISPER_BYTES.items():
            path = whisper_local.model_path(model)
            aliases = [alias for alias, target in cfg.WHISPER_ALIASES.items() if target == model]
            name = " / ".join([model, *aliases])
            status = i18n.tr("Not downloaded")
            if path in files:
                status = i18n.tr("Downloaded") if files[path] == size else i18n.tr("Incomplete")
            if path == active:
                selected = i18n.tr("Selected")
                status = f"{selected} · {status}"
            disk_size = library_model.format_size(files.get(path))
            row = QtWidgets.QTreeWidgetItem([name, library_model.format_size(size), disk_size, status])
            if path in files and path != active:
                row.setData(0, QtCore.Qt.ItemDataRole.UserRole, model)
            self._table.addTopLevelItem(row)
        self._sync_action()

    def _sync_action(self) -> None:
        """Allow removal only for an explicitly selected inactive file, e.g. an old Medium model."""

        items = self._table.selectedItems()
        self._remove.setEnabled(bool(items and items[0].data(0, QtCore.Qt.ItemDataRole.UserRole)))

    def _remove_selected(self) -> None:
        """Recheck usage after confirmation, e.g. a queued job may have started meanwhile."""

        items = self._table.selectedItems()
        if not items or not (model := items[0].data(0, QtCore.Qt.ItemDataRole.UserRole)):
            return
        path = whisper_local.model_path(model)
        title = self.windowTitle()
        message = i18n.tr("Remove {file} ({size}) from the shared cache? Whisper will download it again if needed.",
                          file=path.name, size=items[0].text(2))
        buttons = QtWidgets.QMessageBox.StandardButton
        if QtWidgets.QMessageBox.question(self, title, message, buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
            return
        try:
            if (self._pipeline_busy and self._pipeline_busy()) or path == self._active_path():
                reason = i18n.tr("Removal is unavailable while processing a video or when this model is selected.")
                QtWidgets.QMessageBox.warning(self, title, reason)
            elif not path.is_symlink() and path.is_file():
                path.unlink()
        except OSError as exc:
            library_problem_view.warn(self, title, str(exc))
        self._refresh()
