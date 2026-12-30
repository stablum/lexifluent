"""Edit every exercise's settings on one page, where each change is saved as soon as it is made.

Example: set Word quiz to ten questions here and the next visit to that exercise starts a round of ten.
"""

from functools import partial
import sqlite3

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import exercise_options
from lexifluent import i18n
from lexifluent import library_exercise_options
from lexifluent import library_problem_view as problem_view
from lexifluent import library_pronunciation
from lexifluent import library_settings
from lexifluent import library_theme
from lexifluent import listening_voices
from lexifluent import practice_tracks


_PAUSE_MS = 600  # Wait for the last of several quick clicks, so background work starts only for the final value.
_GAP = 12  # Pixels between two blocks.


class _WheelGuard(QtCore.QObject):
    """Let the mouse wheel scroll the page past a field instead of changing its value on the way."""

    def __init__(self, page: QtWidgets.QWidget) -> None:
        """Cover each field of the page, e.g. a round length that nobody clicked."""

        super().__init__(page)
        for kind in (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox):
            for field in page.findChildren(kind):
                field.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)  # The wheel alone gives no focus.
                field.installEventFilter(self)

    def eventFilter(self, field, event) -> bool:
        """Pass the wheel on to the scroll area unless the field was selected first."""

        if event.type() == QtCore.QEvent.Type.Wheel and not field.hasFocus():
            event.ignore()
            return True
        return False


class _Shared(QtWidgets.QGroupBox):
    """Group the settings that apply to several exercises at once, e.g. the size of their text."""

    edited = QtCore.Signal(str, object)  # Emits the setting's name and its new value.

    def __init__(self) -> None:
        """Offer size, slow speech and automatic reading in one block above the exercises."""

        super().__init__(i18n.tr('All exercises'))
        self.setProperty("settingsSection", True)
        self.scale = QtWidgets.QSpinBox()
        self.scale.setObjectName("exerciseScale")
        self.scale.setRange(*library_theme.EXERCISE_SCALE_RANGE)
        self.scale.setSingleStep(5)
        self.scale.setSuffix(" %")
        self.scale.setToolTip(i18n.tr("Adjust the size of questions, answers, and feedback in Practice."))
        self.slowdown = QtWidgets.QDoubleSpinBox()
        self.slowdown.setObjectName("listenSlowdown")
        self.slowdown.setRange(*listening_voices.SLOWDOWN_RANGE)
        self.slowdown.setDecimals(1)
        self.slowdown.setSingleStep(0.1)
        self.slowdown.setSuffix(" ×")
        self.slowdown.setToolTip(i18n.tr(
            "With 1.6, slow speech lasts 1.6 times as long as normal speech. Changing this records the slow clips again, "
            "which can use cloud speech quota."
        ))
        self.auto_read = QtWidgets.QCheckBox(i18n.tr('Auto-read'))
        self.auto_read.setObjectName("autoRead")
        self.auto_read.setToolTip(i18n.tr('Read questions and answers aloud automatically.'))
        form = QtWidgets.QFormLayout(self)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        form.addRow(i18n.tr("Exercise scale"), self.scale)
        form.addRow(i18n.tr("Slowdown factor for Listen slowly"), self.slowdown)
        form.addRow(self.auto_read)
        self.scale.valueChanged.connect(partial(self.edited.emit, "scale"))
        self.slowdown.valueChanged.connect(partial(self.edited.emit, "slowdown"))
        self.auto_read.toggled.connect(partial(self.edited.emit, "auto_read"))


class ExerciseSettingsPage(QtWidgets.QWidget):
    """Show what every exercise is set to and save edits without a Save button."""

    options_changed = QtCore.Signal(object)  # Emits the track whose saved options changed.
    voice_changed = QtCore.Signal()

    def __init__(self, db, app_db, parent: QtWidgets.QWidget | None = None) -> None:
        """Arrange the exercises like the Practice sidebar; `app_db` holds what all language pairs share."""

        super().__init__(parent)
        self._db, self._app_db = db, app_db
        self._edits = {}  # What to save, by track or shared setting, once the learner pauses.
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_PAUSE_MS)
        self._timer.timeout.connect(self.save)
        self._shared = _Shared()
        self._shared.edited.connect(self._edit)
        self._blocks, self.fields = {}, {}
        self._grids = []  # Each group's grid with its blocks in reading order.
        body = QtWidgets.QWidget()
        body.setObjectName("settingsFields")
        content = QtWidgets.QVBoxLayout(body)
        content.setSpacing(10)
        note = QtWidgets.QLabel(i18n.tr(
            'Changes are saved immediately. If you change only the number of questions, an open round continues with the '
            'new number. After any other change, the exercise starts a new round the next time you open it. Your answers '
            'so far stay saved.'
        ))
        note.setObjectName("settingsNote")
        note.setWordWrap(True)
        content.addWidget(note)
        content.addWidget(self._shared)
        for title, tracks in practice_tracks.groups_for(db.pair):
            heading = QtWidgets.QLabel(i18n.tr(title))
            heading.setObjectName("resourceChartTitle")
            content.addWidget(heading)
            grid = QtWidgets.QGridLayout()
            grid.setSpacing(_GAP)
            content.addLayout(grid)
            self._grids.append((grid, [self._block(track) for track in tracks]))
        content.addStretch()
        self._arrange(1)
        self._scroll = QtWidgets.QScrollArea()
        self._scroll.setObjectName("settingsScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self._scroll.setWidget(body)
        self._feedback = library_theme.save_label()
        layout = library_settings.page_layout(self)
        layout.addWidget(self._scroll, 1)
        layout.addWidget(self._feedback)
        _WheelGuard(self)
        self.retranslate_ui()
        self.reload()
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.save)

    def _block(self, track: practice_tracks.Track) -> QtWidgets.QGroupBox:
        """Frame one exercise with the same fields as its round options."""

        block = self._blocks[track] = QtWidgets.QGroupBox()
        block.setProperty("settingsSection", True)
        fields = self.fields[track] = library_exercise_options.Fields(track, self._db.pair.learning)
        fields.changed.connect(partial(self._edit, track))
        layout = QtWidgets.QVBoxLayout(block)
        layout.addWidget(fields)
        return block

    def _arrange(self, columns: int) -> None:
        """Fill each group row by row, e.g. both directions of the word quiz beside each other."""

        for grid, blocks in self._grids:
            for idx, block in enumerate(blocks):
                grid.addWidget(block, idx // columns, idx % columns, QtCore.Qt.AlignmentFlag.AlignTop)
            for col in range(2):
                grid.setColumnStretch(col, int(col < columns))

    def _fit(self) -> None:
        """Use two columns only where they fit, e.g. one with a large interface font."""

        widest = max(block.minimumSizeHint().width() for block in self._blocks.values())
        self._arrange(2 if 2 * widest + _GAP <= self._scroll.viewport().width() else 1)

    def resizeEvent(self, event) -> None:
        """Rearrange the blocks for a new window width."""

        super().resizeEvent(event)
        self._fit()

    def retranslate_ui(self) -> None:
        """Title the blocks, because directions such as Dutch → English are composed from several captions."""

        for track, block in self._blocks.items():
            block.setTitle(track.label_for(self._db.pair).replace("\n", " · "))

    def reload(self) -> None:
        """Read everything that is saved, e.g. after New round was used in Practice."""

        shared = self._shared
        with QtCore.QSignalBlocker(shared):
            shared.scale.setValue(library_theme.saved_exercise_scale(self._app_db))
            shared.slowdown.setValue(listening_voices.slowdown(self._db))
            shared.auto_read.setChecked(self._db.setting(library_pronunciation.SETTING, '0') == '1')
        for track, fields in self.fields.items():
            fields.load(exercise_options.Store(self._db, track).load())

    def _edit(self, key, value) -> None:
        """Hold an edit until the learner pauses, e.g. between two clicks on a round length."""

        self._edits[key] = value
        self._feedback.clear()
        self._timer.start()

    def save(self) -> None:
        """Save waiting edits and tell the exercises, at the latest when the page is left."""

        self._timer.stop()
        if not self._edits:
            return
        try:
            for key, value in list(self._edits.items()):
                self._save(key, value)
                del self._edits[key]
        except sqlite3.Error as exc:
            text = problem_view.line(self, i18n.tr("Could not save the settings"), str(exc))
            library_theme.feedback(self._feedback, text, "error")
            return
        library_theme.feedback(self._feedback, i18n.tr("Settings saved"), "success")

    def _save(self, key, value) -> None:
        """Apply one setting where it takes effect, e.g. a new scale resizes the open question."""

        match key:
            case "scale":
                self._app_db.set_setting(library_theme.EXERCISE_SCALE_KEY, value)
                library_theme.apply_size(library_theme.saved_size(self._app_db), exercise_scale=value)
            case "slowdown":
                self._db.set_setting(listening_voices.SLOWDOWN_KEY, value)
                self.voice_changed.emit()  # Record slow clips for ready rounds before the next listen.
            case "auto_read":
                self._db.set_setting(library_pronunciation.SETTING, int(value))
            case _:
                prefs = exercise_options.Store(self._db, key)
                if value != prefs.load():
                    prefs.change(value)
                    self.options_changed.emit(key)

    def showEvent(self, event) -> None:
        """Show current values on every visit, e.g. after a change in an exercise's own menu."""

        super().showEvent(event)
        self._fit()  # The interface font may have changed since the last visit.
        if not self._edits:
            self._feedback.clear()
            self.reload()

    def hideEvent(self, event) -> None:
        """Save before another tab opens, so an exercise never starts with the previous settings."""

        self.save()
        super().hideEvent(event)
