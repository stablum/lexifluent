"""Native conjugation practice for one infinitive and a short typed answer."""

from lexifluent import i18n
from lexifluent import library_exercise_options
from lexifluent import library_written
from lexifluent import library_written_controls as written
from lexifluent import practice_tracks
from lexifluent import verb_practice as verbs
from lexifluent import verb_service


def meaning(row: dict) -> str:
    """Explain the practised verb in the feedback, e.g. ‘opbellen — to call; to phone’."""

    return f"{row['lemma']} — {row['meaning']}" if row["meaning"] else ""


class FormCard(written.WritingCard):
    """Show one infinitive, e.g. opbellen, with its requested subject and tense."""

    def __init__(self) -> None:
        """Size the editor for a form such as ‘zijn aangekomen’."""

        super().__init__(editor=written.SentenceEdit(lines=1))
        self.editor.setPlaceholderText(i18n.tr('Type the Dutch verb form…'))
        self.editor.setAccessibleName(i18n.tr('Your Dutch verb form'))

    def present(self, row: dict) -> None:
        """Give the conjugation target without requiring or revealing a sentence."""

        subject = i18n.tr(verbs.SUBJECTS[row["subject"]])
        tense = verbs.Tense(row["tense"]).label
        instruction = i18n.tr(
            'Use the verb form from a statement that starts with the given subject. Leave out the subject '
            'and include any auxiliary, separable particle or reflexive pronoun.'
        )
        self.show_question(written.Question(source=row["lemma"], hint=f"{subject}  ·  {tense}",
                                            instruction=instruction, draft=row["answer_text"]))

    def feedback(self, row: dict) -> None:
        """Show the corrected form, the verb's meaning and the audited explanation after submission."""

        grade = row["grade"]
        self.show_feedback(written.Feedback(correct=grade["correct"], corrected=grade["corrected"],
                                            translation=meaning(row), explanation=grade["explanation"], errors=[]))

    def learning_speech(self, row: dict) -> str:
        """Offer the cached model form once the learner has answered."""

        return row["grade"]["corrected"] if row["grade"] and row["outcome"] != "invalid" else ""


class FormPanel(library_written.WrittenPanel):
    """Use separate settings and resumable rounds for standalone conjugation; conjugation tables override the details."""

    _track = practice_tracks.Track.VERB_FORMS
    _card = FormCard
    _intro = i18n.mark('Conjugate a Dutch verb for a given subject and tense.')
    _check = i18n.mark('Check verb form')

    def __init__(self, db, *, engine: verb_service.VerbService | None = None) -> None:
        """Bind the card to the same durable typed-practice lifecycle as sentences."""

        track = self._track
        options = library_exercise_options.RoundMenu(db, track)
        label = track.label_for(db.pair)
        mode = library_written.Mode(key="verb", track=track, label=label, tab_name=label, intro=i18n.tr(self._intro),
                                    view=written.WritingView(options, self._card()), check_label=i18n.tr(self._check),
                                    ops=library_written.SessionOps.for_db(db, track.kind, track.stock_key))
        super().__init__(db, mode, engine=engine or verb_service.VerbService(db))
        self._unsent = None, ""  # Presentation and text of an answer that was not checked yet.

    def renew(self) -> None:
        """Remember an unsent answer, because a longer or shorter round returns to it, e.g. a half-filled table."""

        if (row := self._run.row) and row["answer_text"] is None:
            self._unsent = row["id"], self._view.card.editor.toPlainText()
        super().renew()

    def _present(self, row: dict, *, guard: bool = False) -> None:
        """Put an unsent answer back when its question returns."""

        super()._present(row, guard=guard)
        ident, text = self._unsent
        if row["id"] == ident and row["answer_text"] is None:
            self._view.card.editor.setPlainText(text)
