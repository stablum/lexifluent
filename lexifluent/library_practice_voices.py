"""Choose and edit the voice shared by every Dutch practice mode."""

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import library_practice_controls
from lexifluent import library_voice_config
from lexifluent import listening_voices


class VoiceBar(QtWidgets.QWidget):
    """Keep speech preferences at the Practice level, e.g. changing pages keeps the selected preset."""

    changed = QtCore.Signal()
    configuring = QtCore.Signal()

    def __init__(self, db) -> None:
        """Show all enabled presets beside the editor entry point."""

        super().__init__()
        self._db = db
        self._pick = QtWidgets.QComboBox()
        self._pick.setMinimumContentsLength(9)
        self._pick.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._pick.activated.connect(self._select)
        self._pick.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        label = QtWidgets.QLabel(i18n.tr('Voice'))
        label.setBuddy(self._pick)
        self._pick.setAccessibleName(label.text())
        self._configure = library_practice_controls.HelperButton(i18n.tr('Configure voices…'))
        self._configure.clicked.connect(self._edit)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label)
        layout.addWidget(self._pick, 1)
        layout.addWidget(self._configure)
        self._load()

    def _load(self) -> None:
        """Refresh labels and fallbacks after editing, e.g. disabling the current voice selects an enabled one."""

        voices = listening_voices.read(self._db)
        self._pick.clear()
        for preset in voices.enabled:
            self._pick.addItem(preset.name, preset.id)
        self._pick.setCurrentIndex(self._pick.findData(voices.selected.id))
        self._pick.setToolTip(voices.selected.name)

    def _select(self, idx: int) -> None:
        """Publish one selection to all playback and background preparation."""

        preset_id = self._pick.itemData(idx)
        if preset_id and preset_id != listening_voices.read(self._db).selected.id:
            listening_voices.select(self._db, preset_id)
            self._pick.setToolTip(self._pick.itemText(idx))
            self.changed.emit()

    def _edit(self) -> None:
        """Pause practice audio so previews can be heard, then refresh the enabled presets."""

        self.configuring.emit()
        dialog = library_voice_config.VoiceDialog(self._db, self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._load()
            self.changed.emit()
        dialog.deleteLater()


class Header(QtWidgets.QWidget):
    """Wrap whole control groups, e.g. keep replay beside Stop on narrow laptops."""

    def __init__(self, voices, playback, sequence) -> None:
        """Give surplus width to the preset name while keeping actions together."""

        super().__init__()
        self._groups = voices, playback, sequence
        self._positions = ()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 1)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self._arrange()

    def event(self, event) -> bool:
        """Remeasure translated controls after changes such as starting Full practice."""

        if event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.LayoutRequest):
            self._arrange()
        return super().event(event)

    def _arrange(self) -> None:
        """Pack visible groups by measured width, e.g. dictation omits read-aloud."""

        grid = self.layout()
        positions = []
        row = col = used = 0
        for group in self._groups:
            if group.isHidden() and group.parentWidget() is self:
                positions.append(None)
                continue
            width = group.sizeHint().width()
            if col and used + width > self.width():
                row, col, used = row + 1, 0, 0
            positions.append((row, col))
            used += width + grid.horizontalSpacing()
            col += 1
        if positions == self._positions:
            return
        self._positions = positions
        for group in self._groups:
            grid.removeWidget(group)
        for group, pos in zip(self._groups, positions):
            if pos:
                line, column = pos
                span = -1 if (line, column + 1) not in positions else 1
                grid.addWidget(group, line, column, 1, span)
            else:
                # Keep hidden groups registered so showing them requests another layout.
                grid.addWidget(group, 0, 0)
