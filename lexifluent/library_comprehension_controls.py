"""Native comprehension options and mixed-format question cards.

Example: a multiple-choice answer uses the same guarded continuation as a corrected open response.
"""

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import i18n
from lexifluent import comprehension as comp
from lexifluent import library_exercise_options
from lexifluent import library_practice_controls
from lexifluent import library_practice_labels as labels
from lexifluent import library_sentence_review
from lexifluent import library_written_controls as written


class RoundMenu(library_exercise_options.RoundMenu):
    """Contrast the open passage with the settings for the next one, e.g. eight questions now and four later."""

    def __init__(self, db, track) -> None:
        """Head the shared form with the question mix of the displayed round."""

        super().__init__(db, track)
        self._current = QtWidgets.QLabel()
        self._current.setWordWrap(True)
        self._current.hide()
        heading = QtWidgets.QLabel(i18n.tr('Settings for new text'))
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        for idx, label in enumerate((self._current, heading)):
            self._panel.insertWidget(idx, label)

    def set_round_counts(self, counts: tuple[int, int] | None) -> None:
        """Show the displayed question mix independently of editable settings, e.g. when resuming an older round."""

        if counts is not None:
            mc, open_count = counts  # Multiple-choice and open questions.
            self._current.setText(i18n.tr('This round · {mc} multiple-choice · {open} open', mc=mc, open=open_count))
        self._current.setVisible(counts is not None)


class Card(written.WritingCard):
    """Render choices and open responses in the passage language, e.g. hover corrections use the submitted wording."""

    chosen = QtCore.Signal(int)

    def __init__(self) -> None:
        """Compose existing input and choice controls; e.g. four long choices wrap inside the passage/question split."""

        super().__init__(editor=library_sentence_review.ReviewEdit())
        self.choices = library_practice_controls.AnswerButtons(count=4)
        self.choices.selected.connect(self.chosen)
        self.layout().insertWidget(4, self.choices)
        self.editor.setPlaceholderText(i18n.tr('Write your answer…'))
        self.editor.setAccessibleName(i18n.tr('Your open answer'))

    def idle(self, title, message) -> None:
        """Clear both formats while keeping a recoverable state; e.g. a failed preparation cannot leave old answer buttons visible."""

        super().idle(title, message)
        self.choices.hide()
        self.choices.shortcuts(False)

    def present(self, row, draft='') -> None:
        """Show only the public question and saved learner text; e.g. answer keys and criterion solutions remain concealed."""

        q = row['content']
        self.show_question(written.Question(source=q['prompt'], hint=i18n.tr(comp.SKILLS[q['skill']]),
                           instruction=i18n.tr('Choose one answer.') if q['kind'] == 'mc' else i18n.tr('Answer in the language of the passage. You may use your own wording.'),
                           draft=row['answer_text']))
        if q['kind'] == 'mc':
            self.editor.hide()
            self.choices.present(q['choices'], guard=True)
            self.choices.shortcuts(row['answer_text'] is None)
        else:
            self.choices.hide()
            self.choices.shortcuts(False)
            if row['answer_text'] is None:
                self.editor.setPlainText(draft)

    def feedback(self, row) -> None:
        """Show the rubric and relevant corrections, e.g. exact answers need only the approved criteria."""

        grade, q = row['grade'], row['content']
        exact = row['model'] == comp.EXACT_MATCH
        explanation = '' if exact else grade['explanation']
        # A fluent non-answer can be returned unchanged, e.g. "Ich weiß es nicht." is no correction.
        corrected = grade['corrected']
        if q['kind'] == 'open' and row['score'] < 1 and corrected.strip().casefold() == row['answer_text'].strip().casefold():
            corrected = q['answer']
        self.show_feedback(written.Feedback(correct=row['score'] == 1, corrected=corrected, translation='',
                                            explanation=explanation, errors=[]))
        title = i18n.tr('Well understood') if row['score'] == 1 else i18n.tr('Partly understood') if row['score'] else i18n.tr('Review the explanation')
        language = '' if row['language_correct'] is None else i18n.tr(' · language correct') if row['language_correct'] else i18n.tr(' · language errors corrected')
        self._verdict.setText(i18n.tr('{title} · comprehension {score:.0%}{language}', title=title, score=row['score'], language=language))
        details = [explanation] if explanation else []
        criteria = {c['key']: c['text'] for c in q['rubric']}
        for item in grade.get('criteria', []):
            line = f"{'✓' if item['met'] else '✕'} {criteria[item['key']]}"
            note = item['explanation']
            details.append(f"{line} — {note}" if note and not exact else line)
        details.extend(f"{e['evidence'] or i18n.tr('Missing')} → {e['correction']}\n{e['explanation']}" for e in grade.get('errors', []))
        details.extend(i18n.tr('Paragraph {paragraph}: ‘{quote}’', paragraph=e['paragraph'], quote=e['quote']) for e in grade['evidence'])
        self._details.setText('\n\n'.join(details))
        if q['kind'] == 'mc':
            self.choices.reveal(q['correct_idx'], row['selected_idx'])
            self.editor.hide()
        else:
            self.editor.annotate(grade, 'to_learning')

    def pending(self, row, *, withheld=False) -> None:
        """Keep a submitted first attempt immutable while grading runs; e.g. listening feedback cannot reveal the source before the last answer."""

        state = row['check_state']
        message = (i18n.tr('Answer saved. Explanations appear after all answers are submitted.') if withheld else
                   i18n.tr('Preparing correction…') if state == 'checking' else
                   i18n.tr('Correction failed. Your answer is saved; retry the correction.') if state == 'failed' else
                   labels.retry_note(row['retry_at']) if row['retry_at'] else
                   i18n.tr('Answer saved · correction queued.'))
        self.message(message)
        self.choices.shortcuts(False)
        self.arm()
