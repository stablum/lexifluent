"""Edit desktop and catalog preferences in the Settings tab.

Example: the window saves `SettingsPage.values()` when the user chooses Save.
"""

import os
from typing import NamedTuple

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import library_theme
from lexifluent import cfg
from lexifluent import download_prefs
from lexifluent import i18n
from lexifluent import library_notifications
from lexifluent import library_practice_reminders
from lexifluent import listening_voices
from lexifluent import playback
from lexifluent import playback_progress
if os.name == "nt":
    from lexifluent import windows_startup as startup
else:
    from lexifluent import linux_desktop as startup


class SettingsValues(NamedTuple):
    """Compose playback, download, and background policies for the Settings tab.

    Example: `SettingsValues(4, "firefox", True, False, 50, "2026-04-01")`.
    """

    check_hours: float
    cookies_from_browser: str
    minimize_to_tray: bool
    start_at_login: bool
    channel_recent_limit: int
    channel_published_after: str
    download: download_prefs.VideoPrefs = download_prefs.VideoPrefs()
    watch: playback_progress.WatchPolicy = playback_progress.WatchPolicy()
    notifications: library_notifications.NotificationPrefs = library_notifications.NotificationPrefs()
    playback: playback.PlaybackPrefs = playback.PlaybackPrefs.defaults()
    practice_reminders: library_practice_reminders.ReminderPrefs = library_practice_reminders.ReminderPrefs()
    ui_language: str = "en"
    ui_font_size: int = library_theme.BASE_SIZE
    exercise_scale: int = library_theme.EXERCISE_SCALE_DEFAULT
    slowdown: float = listening_voices.SLOWDOWN


def page_layout(page: QtWidgets.QWidget) -> QtWidgets.QVBoxLayout:
    """Keep settings forms readable on wide windows, e.g. on a maximized desktop."""

    layout = QtWidgets.QHBoxLayout(page)
    layout.setContentsMargins(24, 16, 24, 16)
    layout.addStretch()
    panel = QtWidgets.QWidget()
    panel.setMaximumWidth(880)
    layout.addWidget(panel, 1)
    layout.addStretch()
    content = QtWidgets.QVBoxLayout(panel)
    content.setContentsMargins(0, 0, 0, 0)
    content.setSpacing(12)
    return content


class SettingsPage(QtWidgets.QWidget):
    """Edit playback, downloads, scheduling, retention, browser, tray, and login preferences.

    Example: `page.values()` supplies preferences when the user clicks Save.
    """

    save_requested = QtCore.Signal()
    cancel_requested = QtCore.Signal()

    def __init__(self, values: SettingsValues, parent: QtWidgets.QWidget | None = None) -> None:
        """Build one scrollable form with Save and Cancel always in view."""

        super().__init__(parent)
        layout = page_layout(self)
        form = QtWidgets.QFormLayout()
        form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        self._language = QtWidgets.QComboBox()
        self._language.setObjectName("uiLanguage")
        for code, name in i18n.LANGUAGES.items():
            self._language.addItem(name, code)
        form.addRow(i18n.tr("Interface language"), self._language)
        self._font_size = QtWidgets.QSpinBox()
        self._font_size.setObjectName("uiFontSize")
        self._font_size.setRange(library_theme.MIN_SIZE, library_theme.MAX_SIZE)
        self._font_size.setSuffix(" pt")
        form.addRow(i18n.tr("Interface font size"), self._font_size)
        self._exercise_scale = QtWidgets.QSpinBox()
        self._exercise_scale.setObjectName("exerciseScale")
        self._exercise_scale.setRange(*library_theme.EXERCISE_SCALE_RANGE)
        self._exercise_scale.setSingleStep(5)
        self._exercise_scale.setSuffix(" %")
        self._exercise_scale.setToolTip(i18n.tr("Adjust the size of questions, answers, and feedback in Practice."))
        form.addRow(i18n.tr("Exercise scale"), self._exercise_scale)
        self._slowdown = QtWidgets.QDoubleSpinBox()
        self._slowdown.setObjectName("listenSlowdown")
        self._slowdown.setRange(*listening_voices.SLOWDOWN_RANGE)
        self._slowdown.setDecimals(1)
        self._slowdown.setSingleStep(0.1)
        self._slowdown.setSuffix(" ×")
        self._slowdown.setToolTip(i18n.tr(
            "With 1.6, slow speech lasts 1.6 times as long as normal speech. Changing this records the slow clips again, "
            "which can use cloud speech quota."
        ))
        form.addRow(i18n.tr("Slowdown factor for Listen slowly"), self._slowdown)
        self._hours = QtWidgets.QDoubleSpinBox()
        self._hours.setRange(0.25, 168)
        self._hours.setDecimals(2)
        self._hours.setSuffix(" h")
        self._watched = QtWidgets.QDoubleSpinBox()
        self._watched.setObjectName("watchedPercent")
        self._watched.setRange(1, 100)
        self._watched.setDecimals(1)
        self._watched.setSuffix(" %")
        self._watched.setToolTip(
            i18n.tr('Mark watched after more than this percentage is reached, or at the end of the video. Already watched entries keep their status.')
        )
        self._speed = QtWidgets.QSpinBox()
        self._speed.setObjectName("mpvSpeedPercent")
        self._speed.setRange(*cfg.MPV_SPEED_PERCENT_RANGE)
        self._speed.setSingleStep(5)
        self._speed.setSuffix(" %")
        self._seek = QtWidgets.QDoubleSpinBox()
        self._seek.setObjectName("mpvSeekSeconds")
        self._seek.setRange(*cfg.MPV_SEEK_SECONDS_RANGE)
        self._seek.setDecimals(2)
        self._seek.setSingleStep(0.25)
        self._seek.setSuffix(" s")
        self._seek.setToolTip(
            i18n.tr("Seconds to seek backward/forward with mpv's Left/Right arrows. Applies to newly opened players.")
        )
        self._cookies = QtWidgets.QComboBox()
        self._cookies.setEditable(True)
        self._cookies.addItems(["", "firefox", "chrome", "edge", "brave"])
        self._resolution = QtWidgets.QComboBox()
        self._resolution.setObjectName("videoResolution")
        for resolution in cfg.VIDEO_RESOLUTIONS:
            label = f"{resolution}p" if resolution else i18n.tr('Best available')
            self._resolution.addItem(label, resolution)
        self._higher = QtWidgets.QCheckBox(i18n.tr('Allow higher resolution when preferred is unavailable'))
        self._higher.setObjectName("allowHigherResolution")
        self._resolution.currentIndexChanged.connect(
            lambda _idx: self._higher.setEnabled(bool(self._resolution.currentData()))
        )
        self._resolution.setToolTip(
            i18n.tr('Try this resolution, the next lower option, higher resolutions, then remaining lower ones. Applies to future downloads; existing videos are reused.')
        )
        self._higher.setToolTip(
            i18n.tr('Higher resolutions are tried only after the preferred resolution and next lower option. Turn off to keep the preferred resolution as a ceiling.')
        )
        self._recent = QtWidgets.QSpinBox()
        self._recent.setRange(1, cfg.MAX_LIBRARY_CHANNEL_RECENT_LIMIT)
        self._recent.setSuffix(i18n.tr(' per section'))
        self._cutoff = QtWidgets.QDateEdit()
        self._cutoff.setCalendarPopup(True)
        self._cutoff.setDisplayFormat("yyyy-MM-dd")
        self._cutoff.setMinimumDate(QtCore.QDate(2005, 1, 1))
        self._cutoff.setMaximumDate(QtCore.QDate.currentDate())
        self._cutoff.setSpecialValueText(i18n.tr('No cutoff'))
        self._tray = QtWidgets.QCheckBox(i18n.tr('Keep checking when the window is closed'))
        self._startup = QtWidgets.QCheckBox(i18n.tr('Start quietly in the system tray when I sign in'))
        self._startup.setObjectName("startAtLogin")
        self._startup.setEnabled(startup.supported())
        form.addRow(i18n.tr('Check every'), self._hours)
        form.addRow(i18n.tr('Watched threshold'), self._watched)
        form.addRow(i18n.tr('Default mpv speed'), self._speed)
        form.addRow(i18n.tr('mpv seek step'), self._seek)
        form.addRow(i18n.tr('Cookies from browser'), self._cookies)
        form.addRow(i18n.tr('Preferred video resolution'), self._resolution)
        form.addRow(i18n.tr('Resolution fallback'), self._higher)
        form.addRow(i18n.tr('Recent history'), self._recent)
        form.addRow(i18n.tr('Published since'), self._cutoff)
        form.addRow(i18n.tr('Background'), self._tray)
        form.addRow(i18n.tr('Startup'), self._startup)
        self._notifications = library_notifications.NotificationSettings()
        form.addRow(self._notifications)
        self._practice_reminders = library_practice_reminders.ReminderSettings()
        form.addRow(self._practice_reminders)
        note = QtWidgets.QLabel(
            i18n.tr(
                'Scheduled checks run while the app is open or living in the system tray. Automatic '
                'startup is per-user and needs no administrator rights. Recent history applies '
                'independently to Videos and Streams; Shorts are ignored. Older untouched remote entries '
                'are removed; download, watch, and removal history are always preserved.',
            )
        )
        note.setWordWrap(True)
        note.setObjectName("settingsNote")
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Cancel | QtWidgets.QDialogButtonBox.StandardButton.Save
        )
        buttons.accepted.connect(self.save_requested)
        buttons.rejected.connect(self.cancel_requested)
        fields = QtWidgets.QWidget()
        fields.setObjectName("settingsFields")
        form.addRow(note)
        fields.setLayout(form)
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setWidget(fields)
        layout.addWidget(scroll, 1)
        footer = QtWidgets.QHBoxLayout()
        self.feedback = library_theme.save_label()
        footer.addWidget(self.feedback, 1)
        footer.addWidget(buttons)
        layout.addLayout(footer)
        self.load(values)
        for kind, signal in (
            (QtWidgets.QCheckBox, "toggled"),
            (QtWidgets.QComboBox, "currentTextChanged"),
            (QtWidgets.QSpinBox, "valueChanged"),
            (QtWidgets.QDoubleSpinBox, "valueChanged"),
            (QtWidgets.QDateEdit, "dateChanged"),
        ):
            for field in fields.findChildren(kind):
                getattr(field, signal).connect(self._edited)

    def _edited(self) -> None:
        """Replace stale confirmations on edits, e.g. a new reminder interval."""

        dirty = self.values() != self.saved_values
        library_theme.feedback(self.feedback, i18n.tr("Unsaved changes") if dirty else "", "info")

    def load(self, values: SettingsValues) -> None:
        """Replace the draft with saved controls, e.g. after Cancel."""

        self._playback = values.playback
        self._font_size.setValue(values.ui_font_size)
        self._exercise_scale.setValue(values.exercise_scale)
        self._slowdown.setValue(values.slowdown)
        self._language.setCurrentIndex(self._language.findData(i18n.normalize(values.ui_language)))
        self._hours.setValue(values.check_hours)
        self._watched.setValue(values.watch.percent)
        self._speed.setValue(values.playback.speed_percent)
        self._seek.setValue(values.playback.seek_seconds)
        self._cookies.setCurrentText(values.cookies_from_browser)
        self._resolution.setCurrentIndex(self._resolution.findData(values.download.resolution))
        self._higher.setChecked(values.download.allow_higher)
        self._higher.setEnabled(bool(values.download.resolution))
        self._recent.setValue(values.channel_recent_limit)
        cutoff = QtCore.QDate.fromString(values.channel_published_after, "yyyy-MM-dd")
        self._cutoff.setDate(cutoff if cutoff.isValid() else self._cutoff.minimumDate())
        self._tray.setChecked(values.minimize_to_tray)
        self._startup.setChecked(values.start_at_login)
        self._notifications.load(values.notifications)
        self._practice_reminders.load(values.practice_reminders)
        self.saved_values = self.values()
        self.feedback.clear()

    def refresh_shared(self, language: str, startup: bool, font_size: int, exercise_scale: int) -> None:
        """Reflect changes made in another pair while retaining any edits in this tab."""

        saved = self.saved_values
        language = i18n.normalize(language)
        if self._language.currentData() == saved.ui_language:
            self._language.setCurrentIndex(self._language.findData(language))
        if self._startup.isChecked() == saved.start_at_login:
            self._startup.setChecked(startup)
        if self._exercise_scale.value() == saved.exercise_scale:
            self._exercise_scale.setValue(exercise_scale)
        self.saved_values = saved._replace(
            ui_language=language, start_at_login=startup, exercise_scale=exercise_scale,
        )
        self.refresh_font_size(font_size)

    def refresh_font_size(self, size: int) -> None:
        """Reflect a shortcut or pair switch while preserving edits in this tab."""

        if self._font_size.value() == self.saved_values.ui_font_size:
            self._font_size.setValue(size)
        self.saved_values = self.saved_values._replace(ui_font_size=size)

    def values(self) -> SettingsValues:
        """Return all edited settings as one compositional value.

        Example: `settings = page.values()` when Save is clicked.
        """

        cutoff = self._cutoff.date()
        published_after = cutoff.toString("yyyy-MM-dd")
        if cutoff == self._cutoff.minimumDate():
            published_after = ""
        return SettingsValues(
            self._hours.value(),
            self._cookies.currentText().strip(),
            self._tray.isChecked(),
            self._startup.isChecked(),
            self._recent.value(),
            published_after,
            download_prefs.VideoPrefs(self._resolution.currentData(), self._higher.isChecked()),
            playback_progress.WatchPolicy(self._watched.value()),
            self._notifications.values(),
            playback=self._playback._replace(
                seek_seconds=self._seek.value(), speed_percent=self._speed.value(),
            ),
            practice_reminders=self._practice_reminders.values(),
            ui_language=self._language.currentData(),
            ui_font_size=self._font_size.value(),
            exercise_scale=self._exercise_scale.value(),
            slowdown=self._slowdown.value(),
        )
