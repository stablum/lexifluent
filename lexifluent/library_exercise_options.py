"""Edit one exercise's options with the same native fields beside its question and on the Exercise settings tab.

Example: `Fields(Track.GRAMMAR, "nl")` offers a topic, a length and early review.
"""

from typing import NamedTuple

import pydantic as pd
from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import comprehension
from lexifluent import exercise_options
from lexifluent import grammar_practice
from lexifluent import i18n
from lexifluent import practice_tracks
from lexifluent import sentence_practice
from lexifluent import verb_practice


class _Row(NamedTuple):
    """Describe one option's field, e.g. a drop-down list when it has choices."""

    name: str
    label: str
    choices: dict[str, str] | None = None  # Saved values with their untranslated captions.


def _layout(track: practice_tracks.Track, language: str) -> tuple[list[_Row], str]:
    """List an exercise's fields in reading order with an optional note, e.g. topics of the learned language only."""

    words_early = _Row("include_early", i18n.tr('Include words not due yet'))
    forms_early = _Row("include_early", i18n.tr('Include forms not due yet'))
    match track.kind:
        case "practice":
            typed = _Row("typed", i18n.tr('Type answers instead of choosing'))
            rows = [_Row("count", i18n.tr('Round length')), words_early]
            return rows + [typed] * (track == practice_tracks.Track.WORD_TO_LEARNING), ""
        case "sentence":
            scenes = {"mixed": i18n.mark('Varied everyday situations'), **sentence_practice.SCENES}
            rows = [_Row("scene", i18n.tr('Life context'), scenes), _Row("count", i18n.tr('Sentences')),
                    _Row("words", i18n.tr('Maximum saved words per sentence')), words_early]
            return rows, i18n.tr('Saved words appear in new forms and situations.\nOther words are included naturally.')
        case "verb":
            opts, every = track.defaults, {"all": i18n.mark('All · adaptive')}
            rows = [_Row("source", i18n.tr('Verbs'), verb_practice.SOURCES), _Row("focus", i18n.tr('Focus'), opts.focuses)]
            if len(opts.subjects) > 1:  # A conjugation table always asks for every person.
                rows.append(_Row("subject", i18n.tr('Subject'), every | opts.subjects))
            length = [_Row("count", i18n.tr('Exercises')), forms_early]
            if not opts.structures:
                return rows + length, ""
            situation = _Row("structure", i18n.tr('Situation'), every | opts.structures)
            return [*rows, situation, *length], i18n.tr(
                'Subjunctives use established formal expressions.\nOnly grammatically valid combinations are offered.')
        case "word_order":
            return [_Row("count", i18n.tr('Questions per round')), _Row("extras", i18n.tr('Extra blocks per sentence')),
                    words_early], ""
        case "grammar":
            topics = {topic: grammar_practice.TOPICS[topic].label for topic in grammar_practice.topics(language)}
            return [_Row("topic", i18n.tr('Focus'), {"": i18n.mark('Mixed')} | topics), _Row("count", i18n.tr('Exercises')),
                    forms_early], ""
        case _:
            levels = {level.value: level.value for level in comprehension.Level}
            rows = [_Row("genre", i18n.tr('Text type'), comprehension.GENRES), _Row("level", i18n.tr('Language level'), levels),
                    _Row("paragraphs", i18n.tr('Paragraphs')), _Row("mc", i18n.tr('Multiple-choice questions')),
                    _Row("open", i18n.tr('Open questions')), _Row("words", i18n.tr('Maximum words from your vocabulary')),
                    words_early]
            return rows, i18n.tr('1–30 questions in total. Each multiple-choice question has one correct answer.\n'
                                 'Open answers also receive partial comprehension credit.')


class Fields(QtWidgets.QWidget):
    """Show an exercise's options as a form whose limits come from the options model itself."""

    changed = QtCore.Signal(object)  # Emits each valid set of options as it is edited.

    def __init__(self, track: practice_tracks.Track, language: str) -> None:
        """Build the fields with default values; `load` then shows the saved ones."""

        super().__init__()
        self._opts = track.defaults
        self._inputs = {}
        self._problem = QtWidgets.QLabel()
        self._problem.setObjectName("provider_error")
        form = QtWidgets.QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        rows, text = _layout(track, language)
        for row in rows:
            field = self._inputs[row.name] = self._field(row)
            if isinstance(field, QtWidgets.QCheckBox):
                form.addRow(field)
            else:
                form.addRow(row.label, field)
        note = QtWidgets.QLabel(text)
        note.setObjectName("settingsNote")
        for label in (note, self._problem):
            label.setWordWrap(True)
            form.addRow(label)
            # Only now, because a label without a parent would open as a window of its own.
            label.setVisible(bool(label.text()))
        self.load(self._opts)

    def __getitem__(self, name: str) -> QtWidgets.QWidget:
        """Reach one option's field by its saved name, e.g. `fields["count"]`."""

        return self._inputs[name]

    def _field(self, row: _Row) -> QtWidgets.QWidget:
        """Pick the control that fits the option, e.g. a number box with the model's own limits."""

        info = type(self._opts).model_fields[row.name]
        if row.choices is not None:
            field = QtWidgets.QComboBox()
            for value, label in row.choices.items():
                field.addItem(i18n.tr(label), value)
            field.setMinimumWidth(120)  # A long choice in the list must not widen the whole form.
            field.currentIndexChanged.connect(self._edited)
        elif info.annotation is bool:
            field = QtWidgets.QCheckBox(row.label)
            field.toggled.connect(self._edited)
        else:
            field = QtWidgets.QSpinBox()
            limits = {key: getattr(rule, key) for rule in info.metadata for key in ("ge", "le") if hasattr(rule, key)}
            field.setRange(limits["ge"], limits["le"])
            field.valueChanged.connect(self._edited)
        return field

    def load(self, opts) -> None:
        """Show saved options without reporting them as an edit, e.g. after New round was used elsewhere."""

        self._opts = opts
        with QtCore.QSignalBlocker(self):
            for name, field in self._inputs.items():
                value = getattr(opts, name)
                match field:
                    case QtWidgets.QComboBox():
                        # Fall back to the first choice, e.g. for a topic that this language does not offer.
                        field.setCurrentIndex(max(0, field.findData(value)))
                    case QtWidgets.QCheckBox():
                        field.setChecked(value)
                    case _:
                        field.setValue(value)
            self._edited()

    def options(self):
        """Validate the visible values as one model, e.g. a passage with no questions raises an error."""

        values = {}
        for name, field in self._inputs.items():
            match field:
                case QtWidgets.QComboBox():
                    values[name] = field.currentData()
                case QtWidgets.QCheckBox():
                    values[name] = field.isChecked()
                case _:
                    values[name] = field.value()
        return type(self._opts)(**{**dict(self._opts), **values})

    @property
    def problem(self) -> str:
        """Say why the visible values cannot be used, e.g. more than 30 questions about one passage."""

        return self._problem.text()

    def _edited(self) -> None:
        """Report valid options and explain an impossible combination next to its fields."""

        try:
            opts = self.options()
        except pd.ValidationError as exc:
            error = exc.errors()[0]
            self._problem.setText(str(error.get("ctx", {}).get("error", error["msg"])))
            self._problem.show()
        else:
            self._problem.clear()
            self._problem.hide()
            self.changed.emit(opts)


class _Captions(NamedTuple):
    """Name the menu and its actions after the exercise, e.g. End this verb round."""

    menu: str
    start: str
    finish: str


def _captions(track: practice_tracks.Track) -> _Captions:
    """Choose the wording for an exercise's round menu, e.g. a passage is prepared as a new text."""

    if track == practice_tracks.Track.LISTENING:
        return _Captions(i18n.tr('Listening round options'), i18n.tr('New listening round'), i18n.tr('End this listening round'))
    if track.kind == "sentence":
        return _Captions(i18n.tr('Sentence round options'), i18n.tr('New sentence round'), i18n.tr('End this sentence round'))
    if track.kind == "verb":
        return _Captions(i18n.tr('Verb round options'), i18n.tr('New verb round'), i18n.tr('End this verb round'))
    if track.kind == "word_order":
        return _Captions(i18n.tr('Round options'), i18n.tr('Prepare new round'), "")  # These rounds only pause.
    start = i18n.tr('Prepare new text') if track.kind == "comprehension" else i18n.tr('New round')
    return _Captions(i18n.tr('Round options'), start, i18n.tr('End this round'))


class RoundMenu(QtWidgets.QWidget):
    """Keep occasional setup outside the question path, e.g. choose twelve words and start a new round."""

    restart_requested = QtCore.Signal()
    resize_requested = QtCore.Signal()
    finish_requested = QtCore.Signal()
    editing = QtCore.Signal(bool)

    def __init__(self, db, track: practice_tracks.Track) -> None:
        """Show the saved options in a popover, together with the actions that start or end a round."""

        super().__init__()
        self.prefs = exercise_options.Store(db, track)
        self.fields = Fields(track, db.pair.learning)
        captions = _captions(track)
        start = QtWidgets.QPushButton(captions.start)
        start.setObjectName("primaryButton")
        start.setAutoDefault(False)
        start.clicked.connect(self._restart)
        note = QtWidgets.QLabel(i18n.tr('Use these settings for a new round. Your answers so far stay saved.'))
        note.setObjectName("settingsNote")
        note.setWordWrap(True)
        panel = QtWidgets.QWidget()
        panel.setMinimumWidth(330)
        self._panel = QtWidgets.QVBoxLayout(panel)
        for widget in (self.fields, note, start):
            self._panel.addWidget(widget)
        self.menu = QtWidgets.QMenu(self)
        content = QtWidgets.QWidgetAction(self.menu)
        content.setDefaultWidget(panel)
        self.menu.addAction(content)
        self.menu.addSeparator()
        self._finish = self.menu.addAction(captions.finish, self.finish_requested)
        self._finish.setEnabled(False)
        self._finish.setVisible(bool(captions.finish))
        self.menu.aboutToShow.connect(lambda: self.editing.emit(True))
        self.menu.aboutToHide.connect(lambda: self.editing.emit(False))
        button = QtWidgets.QToolButton()
        button.setObjectName("practiceOptions")
        button.setText(captions.menu)
        button.setMinimumHeight(32)
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setMenu(self.menu)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(button)
        if "count" in type(track.defaults).model_fields:
            note.setText(i18n.tr('Use these settings for a new round. If you change only the number of questions, you can also '
                                 'apply it to this round. Your answers so far stay saved.'))
            self._add_resize()
        self.reload()

    def reload(self) -> None:
        """Show the saved options again, e.g. after a change on the Exercise settings tab."""

        self.fields.load(self.prefs.load())

    def save(self):
        """Keep the visible options and return them for the round about to start."""

        opts = self.fields.options()
        self.prefs.save(opts)
        return opts

    def set_active(self, active: bool) -> None:
        """Offer to end only a live round, e.g. not on its summary."""

        self._finish.setEnabled(active)

    def _add_resize(self) -> None:
        """Let a change of length alone reach the open round, e.g. ten questions but not another topic."""

        button = QtWidgets.QPushButton(i18n.tr('Apply to this round'))
        button.setAutoDefault(False)
        button.clicked.connect(self._apply_length)
        self._panel.insertWidget(self._panel.count() - 1, button)

        def offer(opts) -> None:
            """Compare with the round itself, because its settings may have changed on another tab."""

            button.setEnabled(self.prefs.changed(opts) and self.prefs.resizable(opts) is not None)

        self.fields.changed.connect(offer)
        self.menu.aboutToShow.connect(lambda: offer(self.fields.options()))

    def _apply_length(self) -> None:
        """Save the new length and let the exercise continue its round with it."""

        self.menu.close()
        self.prefs.change(self.fields.options())
        self.resize_requested.emit()

    def _restart(self) -> None:
        """Close the popover first, so it cannot cover the next question or take its keys."""

        self.menu.close()
        self.restart_requested.emit()
