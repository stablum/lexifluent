"""Present verb transformations and their optional help in the source sentence.

Example: source-English help is available for a transformation, while corrected English appears after submission.
"""

from __future__ import annotations

from PySide6 import QtCore
from PySide6 import QtGui

from lexifluent import i18n
from lexifluent import library_exercise_options
from lexifluent import library_written_controls as written
from lexifluent import practice_tracks
from lexifluent import verb_practice as verbs


class VerbCard(written.WritingCard):
    """Format verb targets without coupling the shared renderer to a conjugation syllabus."""

    def present(self, row: dict) -> None:
        """Expose the source and locally owned transformation requirements; e.g. the target answer stays hidden."""

        self.editor.setPlaceholderText(i18n.tr('Type the transformed Dutch sentence…'))
        self.editor.setAccessibleName(i18n.tr('Your transformed Dutch sentence'))
        self.show_question(written.Question(source=row["content"]["source"],
                                            hint=f"{row['lemma']}  ·  {verbs.target_label(row)}",
                                            instruction=row["content"]["instruction"], draft=row["answer_text"],
                                            source_meaning=row["content"].get("source_english"), allow_meaning=True))

    def feedback(self, row: dict) -> None:
        """Display the corrected form and its English meaning; e.g. prior typing remains visible above the correction."""

        grade = row["grade"]
        self.show_feedback(written.Feedback(correct=grade["correct"], corrected=grade["corrected"],
                                            spoken_answer=self.learning_speech(row),
                                            translation=grade["reference_translation"], explanation=grade["explanation"],
                                            errors=grade["errors"], vocabulary=grade.get("vocabulary", [])))

    def learning_speech(self, row: dict) -> str:
        """Read the example before writing and the transformed sentence in feedback."""

        if row['outcome'] == 'invalid':
            return ''
        return row['content']['answer'] if row['grade'] else row['content']['source']


class VerbView(written.WritingView):
    """Compose grammar options with the common typing surface and a scoped source-help shortcut."""

    def __init__(self, db) -> None:
        """Keep Alt+E within visible verb practice; e.g. typing in other modes cannot reveal a hidden source meaning."""

        super().__init__(library_exercise_options.RoundMenu(db, practice_tracks.Track.VERBS), VerbCard())
        self._english_key = QtGui.QShortcut(QtGui.QKeySequence("Alt+E"), self)
        self._english_key.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._english_key.setAutoRepeat(False)
        self._english_key.activated.connect(self.card.meaning.toggle)
