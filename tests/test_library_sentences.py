"""Exercise the real native sentence page and its shared learning statistics.

Example: `python -m unittest tests.test_library_sentences` needs neither personal history nor API credits.
"""

import os
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore
from PySide6 import QtGui
from PySide6 import QtSvg
from PySide6 import QtTest
from PySide6 import QtWidgets
import shiboken6

from tests import listening_fixtures
from tests import practice_fixtures
from tests import sentence_fixtures as fixtures
from lexifluent import ai_health, ai_http, ai_profiles, openai_client
from lexifluent import correction_queue
from lexifluent import library_db
from lexifluent import library_listening
from lexifluent import library_practice
from lexifluent import library_practice_labels as labels
from lexifluent import library_pronunciation
from lexifluent import library_sentence_review
from lexifluent import library_theme
from lexifluent import practice
from lexifluent import practice_activity
from lexifluent import practice_service
from lexifluent import pronunciation
from lexifluent import sentence_generate
from lexifluent import sentence_practice
from lexifluent import sentence_service
from lexifluent import sentence_stats


class MarkerTests(unittest.TestCase):
    """Check the shared history list with real Qt layout, e.g. a compact laptop."""

    @staticmethod
    def _rows(count: int) -> list[dict]:
        """Build visited questions without answers, e.g. for a round of fifty."""

        return [dict(id=i, ordinal=i, answer_text=None, outcome=None, state=None,
                     viewed_at=None, shown_at=1, session_status="active", error=None, retry_at=None)
                for i in range(1, count + 1)]

    @staticmethod
    def _drawn(rail: library_sentence_review.QuestionRail) -> dict[tuple[int, str], tuple[int, str, float]]:
        """Read weight, text and end position by row and colour from an SVG, because offscreen Windows runs have no fonts to compare."""

        buffer, svg = QtCore.QBuffer(), QtSvg.QSvgGenerator()
        svg.setOutputDevice(buffer)
        svg.setSize(rail.viewport().size())
        with QtGui.QPainter(svg) as painter:
            rail.viewport().render(painter, QtCore.QPoint())
        found = {}
        # Qt writes one element per font, so a symbol can stand apart from its number.
        piece = r'<text fill="(.*?)".*? x="(.*?)" y="(.*?)".*? font-weight="(.*?)"[^>]*>([^<]*)'
        for color, x, y, weight, text in re.findall(piece, buffer.data().toStdString(), re.DOTALL):
            idx = rail.indexAt(QtCore.QPoint(int(float(x)), int(float(y)))).row() + 1
            _, before, _ = found.get((idx, color), (0, "", 0))
            found[idx, color] = int(weight), before + text.strip("\r\n"), float(x)
        return found

    def test_unread_corrections_blink_until_opened(self):
        """Alternate bold and regular lettering only for new feedback, e.g. never for an answer already read."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.addCleanup(app.setCursorFlashTime, app.cursorFlashTime())
        app.setCursorFlashTime(400)
        rows = self._rows(4)
        rows[0].update(answer_text="ok", outcome="correct", viewed_at=1)
        rows[1].update(answer_text="ok", state="checking")
        rows[2].update(answer_text="ok", state="failed")
        rail = library_sentence_review.QuestionRail()
        self.addCleanup(rail.close)
        rail.resize(82, 320)
        marker = 2, "#ff8b9e"

        def wait(weight: int) -> dict:
            """Let the real timer reach one half of the blink."""

            deadline = time.monotonic() + 5
            while (drawn := self._drawn(rail))[marker][0] != weight and time.monotonic() < deadline:
                QtTest.QTest.qWait(10)
            self.assertEqual(drawn[marker][0], weight)
            return drawn

        rail.refresh(rows, 4)
        rail.show()
        self.assertFalse(rail._blink.isActive())
        rows[1].update(outcome="wrong", state=None)
        rail.refresh(rows, 4)
        bold, thin = self._drawn(rail), wait(400)
        self.assertEqual(bold[marker][:2], (700, "  02 ✕•"))
        self.assertEqual(thin[marker][1], bold[marker][1])
        self.assertAlmostEqual(thin[marker][2], bold[marker][2], delta=.5)
        self.assertEqual(thin | {marker: bold[marker]}, bold)
        self.assertEqual(wait(700), bold)
        rail.hide()
        self.assertFalse(rail._blink.isActive())
        rail.show()
        self.assertEqual(self._drawn(rail), bold)
        rows[1]["viewed_at"] = 2
        rail.refresh(rows, 4)
        self.assertEqual(self._drawn(rail)[marker][:2], (400, "  02 ✕"))
        self.assertFalse(rail._blink.isActive())
        # A learner who turned off the blinking text cursor keeps the steady bold marker.
        app.setCursorFlashTime(0)
        rows[1]["viewed_at"] = None
        rail.refresh(rows, 4)
        self.assertEqual(self._drawn(rail), bold)
        self.assertFalse(rail._blink.isActive())

    def test_pointer_has_its_own_color(self):
        """Tell the open question apart from its outcome, e.g. a violet › before a grey 04 ○ in either theme."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.addCleanup(app.setPalette, app.palette())
        self.addCleanup(library_theme.apply_theme, light=False)
        rail = library_sentence_review.QuestionRail()
        self.addCleanup(rail.close)
        rail.show()
        for light, violet in ((False, "#c4a1ff"), (True, "#64469f")):
            library_theme.apply_theme(light=light)
            for current in (4, 2):
                rail.refresh(self._rows(4), current)
                app.processEvents()
                pointers = {idx: text for (idx, color), (_, text, _) in self._drawn(rail).items() if color == violet}
                self.assertEqual(pointers, {current: "›"})
    def test_scrolling_markers_fit(self):
        """Keep two digits and feedback visible, e.g. after enlarging exercise text."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        rows = self._rows(50)
        rows[-1].update(answer_text="ok", outcome="correct")
        for comprehension in (False, True):
            rail = library_sentence_review.QuestionRail(comprehension=comprehension)
            rail.resize(82, 320)
            rail.refresh(rows, 50)
            rail.show()
            for size in (12, 20, 14):
                rail.setStyleSheet(f"QListWidget {{font-size:{size}pt;}} QListWidget::item {{padding:9px 4px;}}")
                app.processEvents()
                self.assertTrue(rail.verticalScrollBar().isVisible())
                self.assertGreaterEqual(rail.viewport().width(), rail.sizeHintForColumn(0))
            rail.close()


class SentenceFlowTests(unittest.TestCase):
    """Drive native events against actual SQLite; e.g. viewing progress never starts a paid exercise."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share one native event loop; e.g. Enter follows the installed Qt behavior."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        # Mirror the tray app: closing practice must not quit its application-owned correction queue.
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        """Build a fresh saved vocabulary and offline provider; e.g. failures cannot alter the user's catalog."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        fixtures.seed(self.db)
        self.provider = fixtures.FakeSentenceProvider()
        self.engine = sentence_service.SentenceService(self.db, self.provider)
        opts = fixtures.options().model_copy(update={"count": 2})
        self.db.set_setting("sentence_options", opts.model_dump_json())
        self.dialog = None
        self.addCleanup(self._close)

    def _close(self) -> None:
        """Drain workers before removing the catalog; e.g. pending grading cannot outlive its test directory."""

        if self.dialog is not None and shiboken6.isValid(self.dialog):
            self.dialog.close()
        QtCore.QThreadPool.globalInstance().waitForDone(5000)
        self.app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def _open(self, *, activity=False) -> None:
        """Inject providers before selecting the automatic practice tab; e.g. no real model is contacted."""

        vocab = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        self.dialog = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=vocab)
        self.dialog.resize(1160, 900)
        self.dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        opts = fixtures.options().model_validate_json(self.db.setting("sentence_options", fixtures.options().model_dump_json()))
        self.panel = self.dialog._sentences[opts.direction]
        self.panel._engine = self.engine
        self.dialog.setStyleSheet(library_theme.STYLE + library_practice._STYLE)
        self.dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.dialog.show_page(True)
        if not activity:
            self.dialog._tabs.setCurrentIndex(library_practice.Page.SENTENCE_TO_LEARNING if opts.direction == practice.Direction.TO_LEARNING else library_practice.Page.SENTENCE_TO_REFERENCE)
        self.dialog.show()
        self.app.setActiveWindow(self.dialog)
        self.app.processEvents()

    def _wait(self, predicate) -> None:
        """Wait for observable asynchronous state; e.g. a native correction arrives from a background worker."""

        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            QtTest.QTest.qWait(10)
        if not predicate():
            session = self.panel._run.session
            history = self.db.written.history("sentence", session) if session else []
            self.fail(f"Sentence state did not arrive: {history}")

    def _answer(self, text: str) -> None:
        """Submit using the real editor event; e.g. one Enter creates one immutable attempt."""

        self.panel._view.card.editor.setPlainText(text)
        QtTest.QTest.keyClick(self.panel._view.card.editor, QtCore.Qt.Key.Key_Return)

    def test_dutch_translation_review_uses_prepared_model_audio(self) -> None:
        """Keep the English prompt silent and play the saved Dutch target when feedback opens."""

        self.db.set_setting(library_pronunciation.SETTING, 1)
        voice = listening_fixtures.Speech()
        audio = pronunciation.Audio(self.db, speech=voice)
        with (mock.patch.object(pronunciation, "Audio", return_value=audio),
              mock.patch.object(library_listening, "WavePlayer", listening_fixtures.Player)):
            self._open()
            self._wait(lambda: self.panel._run.row is not None)
            first = self.panel._run.row
            controls = self.dialog._pronunciation
            approved = first["content"]["learning_text"]
            card = self.panel._view.card
            self.assertFalse(card._audio_heading.isVisible())
            self.assertFalse(card._personal_correction.isVisible())
            self.assertFalse(controls._listen.isEnabled())
            self.assertFalse(controls._player.calls)
            cached = audio.cached([approved])
            self.assertTrue(cached)
            calls = len(voice.calls)
            voice.available = False
            variant = approved.upper()
            self._answer(variant)
            self._wait(lambda: self.db.sentence.get(first["id"])["outcome"] == "correct")
            self.panel._jump(first["id"])
            self._wait(lambda: bool(controls._player.calls))
            self.assertEqual(controls._player.calls, cached)
            self.assertEqual(card._correction.text(), approved)
            self.assertEqual(controls._listen.toolTip(), card._correction.text())
            self.assertTrue(card._audio_heading.isVisible())
            self.assertIn(variant, card._personal_correction.text())
            self.assertEqual(self.panel._run.row["grade"]["corrected"], variant)
            self.assertEqual(len(voice.calls), calls)

    def test_submit_advances_and_history_restores_highlighted_feedback(self) -> None:
        """Start source-only and continue immediately; e.g. the previous answer later exposes its actual superlative mistake."""

        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        card, first = self.panel._view.card, self.panel._run.row["id"]
        self.assertEqual(card._source.text(), fixtures.ENGLISH)
        self.assertFalse(card.meaning.isVisible())
        self.assertEqual((card._correction.text(), card._translation.text(), card._targets.text()), ("", "", ""))
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self.assertNotEqual(self.panel._run.row["id"], first)
        second = self.panel._run.row["id"]
        card.editor.setPlainText("Mijn onvoltooide vertaling")
        self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")
        self.assertEqual(card.editor.toPlainText(), "Mijn onvoltooide vertaling")
        rail = self.panel._rail
        QtTest.QTest.mouseClick(rail.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=rail.visualItemRect(rail.item(0)).center())
        self.assertEqual(self.panel._run.row["id"], first)
        self.assertIn("superlative", card._details.text())
        self.assertIn("Partial score: 89%", card._verdict.text())
        self.assertEqual(card._correction.text(), fixtures.DUTCH)
        self.assertFalse(card._audio_heading.isVisible())
        self.assertFalse(card._personal_correction.isVisible())
        self.assertEqual(card._translation.text(), fixtures.ENGLISH)
        self.assertIn("slimste", card._targets.text())
        self.assertEqual([item.cursor.selectedText() for item in card.editor.extraSelections()], ["slimmere"])
        self.panel._view.action.click()
        self.assertEqual(self.panel._run.row["id"], second)
        self.assertEqual(card.editor.toPlainText(), "Mijn onvoltooide vertaling")
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_dutch_correction_opens_the_grammar_mode_without_replacing_a_mixed_round(self) -> None:
        """Open an article round from real feedback, grade it, and restore the mixed draft."""

        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel._run.row["id"]
        real_grade = self.provider.grade

        def grade(document):
            """Record a supporting-word article error without failing the saved vocabulary."""

            correction = sentence_practice.Error(kind="article", word_ids=[], evidence="Het", correction="De",
                                                 explanation="Buurman is a de-word.", source_forms=[])
            return real_grade(document).model_copy(update={"correct": False, "corrected": fixtures.DUTCH,
                                                           "errors": [correction]})

        with mock.patch.object(self.provider, "grade", side_effect=grade):
            self._answer("Het" + fixtures.DUTCH[2:])
            self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")
        self.dialog._tabs.setCurrentIndex(library_practice.Page.GRAMMAR)
        grammar = self.dialog._grammar
        mixed = grammar.round_id
        self.assertIn("Validated questions 5/5 · 100%", grammar._view.status.text())
        card = grammar._view.card
        card.editor.setPlainText("mixed draft")
        self.dialog._tabs.setCurrentIndex(library_practice.Page.SENTENCE_TO_LEARNING)
        self.panel._jump(first)
        self.panel._view.card._grammar.click()
        self.assertEqual(self.dialog._tabs.currentIndex(), library_practice.Page.GRAMMAR)
        gap = grammar._run.row
        self.assertEqual(gap["topic"], "article")
        self.assertNotEqual(grammar.round_id, mixed)
        self.assertIn("____", card._source.text())
        self.assertTrue(gap["translation"])
        self.assertNotIn(gap["translation"], [label.text() for label in card.findChildren(QtWidgets.QLabel)])
        self.assertNotIn(gap["translation"], card._target.text())
        card.editor.setPlainText(gap["answer"])
        QtTest.QTest.keyClick(card.editor, QtCore.Qt.Key.Key_Return)
        self.assertIn("Correct", card._verdict.text())
        self.assertEqual(card._translation.text(), gap["translation"])
        self.assertTrue(card._translation.isVisible())
        self.assertIn("Next review", card._details.text())
        self.assertEqual(self.panel._run.row["id"], first)
        self.assertEqual(practice_activity.read(self.db).answers, 2)
        self.dialog._tabs.setCurrentIndex(library_practice.Page.PROGRESS)
        self.dialog._progress_tabs.setCurrentWidget(self.dialog._grammar_progress)
        self.assertEqual(self.dialog._grammar_progress._table.tables["Grammar"].rowCount(), 3)
        self.dialog._tabs.setCurrentIndex(library_practice.Page.GRAMMAR)
        grammar._view.options.select("")
        grammar._view.options.resume_requested.emit()
        self.assertEqual(grammar.round_id, mixed)
        self.assertEqual(card.editor.toPlainText(), "mixed draft")

    def test_both_directions_reach_main_progress_and_activity(self) -> None:
        """Integrate writing and comprehension into normal analytics; e.g. a typed sentence counts once despite three saved targets."""

        for direction in (practice.Direction.TO_LEARNING, practice.Direction.TO_REFERENCE):
            opts = fixtures.options(direction=direction)
            self.db.set_setting("sentence_options", opts.model_dump_json())
            self.engine.start(opts, lambda _: None)
            self._open()
            self._wait(lambda: self.panel._run.row is not None)
            source = fixtures.ENGLISH if direction == practice.Direction.TO_LEARNING else fixtures.DUTCH
            answer = fixtures.DUTCH if direction == practice.Direction.TO_LEARNING else fixtures.ENGLISH
            self.assertEqual(self.panel._view.card._source.text(), source)
            self.assertFalse(self.panel._view.card.meaning.isVisible())
            presentation_id = self.panel._run.row["id"]
            self._answer(answer)
            self._wait(lambda: self.db.sentence.get(presentation_id)["outcome"] == "correct")
            self.dialog._tabs.setCurrentIndex(library_practice.Page.PROGRESS)
            self.assertIn("100.0%", self.dialog._overall._latest.text())
            self.dialog._progress_tabs.setCurrentWidget(self.dialog._sentence_progress)
            self.assertIn("submitted", self.dialog._sentence_progress._totals.text())
            self.assertIn("100% partial score", self.dialog._sentence_progress._totals.text())
            self.assertTrue(any(series["points"] for series in self.dialog._sentence_progress._partial._series))
            self.assertGreater(self.dialog._sentence_progress._tabs.tables["Sentences"].rowCount(), 0)
            self.assertGreater(self.dialog._sentence_progress._tabs.tables["Forms"].rowCount(), 0)
            self._close()
        data = practice_activity.read(self.db)
        self.assertEqual((data.answers, data.week[-1].sentences, data.distinct_words), (2, 2, 3))
        self.assertEqual((data.week[-1].sentence_to_learning, data.week[-1].sentence_to_reference), (1, 1))

    def test_statistics_only_never_generate_or_expose(self) -> None:
        """Keep analytics read-only; e.g. inspecting sentence forms does not automatically start a round."""

        self._open(activity=True)
        self.dialog._tabs.setCurrentIndex(library_practice.Page.PROGRESS)
        self.dialog._progress_tabs.setCurrentWidget(self.dialog._sentence_progress)
        QtTest.QTest.qWait(100)
        self.assertEqual((self.provider.calls, self.provider.graded), ([], []))
        self.assertIsNone(self.db.sentence.active())
        self.assertEqual(sentence_stats.snapshot(self.db)["shown"], 0)

    def test_top_level_direction_switch_preserves_both_drafts(self) -> None:
        """Keep reading and writing drafts independent; e.g. switching directions never stops the sentence the learner was composing."""

        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel
        first._view.card.editor.setPlainText("Mijn eerste concept")
        second = self.dialog._sentences[practice.Direction.TO_REFERENCE]
        second._engine = self.engine
        self.dialog._nav._buttons.button(library_practice.Page.SENTENCE_TO_REFERENCE).click()
        self._wait(lambda: second._run.row is not None)
        second._view.card.editor.setPlainText("My other draft")
        self.dialog._nav._buttons.button(library_practice.Page.SENTENCE_TO_LEARNING).click()
        self.assertEqual(first._view.card.editor.toPlainText(), "Mijn eerste concept")
        self.assertEqual(self.db.written.draft("sentence", second._run.row["id"])["text"], "My other draft")
        self.assertEqual(self.db.sentence.active("to_learning"), first._run.session)
        self.assertEqual(self.db.sentence.active("to_reference"), second._run.session)

    def test_pending_correction_resumes_original_answer(self) -> None:
        """Do not turn network errors into learning failures; e.g. reopening retries the saved first attempt exactly once."""

        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel._run.row["id"]
        self.provider.available = False
        text = fixtures.DUTCH.replace("slimste", "slimmere")
        self._answer(text)
        self._wait(lambda: self.db.written.history("sentence", self.panel._run.session)[0]["state"] == "failed")
        self.panel._jump(first)
        self.assertEqual(self.panel._view.action.text(), "Retry correction")
        self.assertTrue(self.panel._view.problem.isVisible())
        self.assertNotIn("Sentence provider", self.panel._view.problem.advice.text())
        self.assertEqual(sentence_stats.snapshot(self.db)["wrong"], 0)
        self._close()
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        self.assertEqual(self.panel._view.card.editor.toPlainText(), text)
        self.assertTrue(self.panel._view.card.editor.isReadOnly())
        self.provider.available = True
        self.panel._view.action.click()
        self._wait(lambda: self.panel._run.row["outcome"] == "wrong")
        self.assertFalse(self.panel._view.problem.isVisible())
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def _outage(self) -> int:
        """Submit an answer while the provider returns HTTP 503 and wait until its retry is scheduled."""

        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel._run.row["id"]
        with mock.patch.object(self.provider, "grade", side_effect=ai_http.RequestError("Groq request failed with HTTP 503: down", status=503)):
            self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
            self._wait(lambda: self.db.written.history("sentence", self.panel._run.session)[0]["retry_at"])
            self._wait(lambda: self.panel._checks._task is None)
        return first

    def test_outage_is_announced_and_corrected_without_a_click(self) -> None:
        """Show the next try instead of an error, then deliver the feedback, e.g. after a short provider outage."""

        with mock.patch.object(correction_queue, "_PAUSES", (3,)):
            self._open()
            first = self._outage()
            self.panel._jump(first)
            row = self.db.written.history("sentence", self.panel._run.session)[0]
            self.assertIn(labels.retry_note(row["retry_at"]), self.panel._view.card._verdict.text())
            self.assertIn(labels.retry_note(row["retry_at"]), self.panel._rail.item(0).toolTip())
            self.assertIn("AI service did not answer", self.panel._rail.item(0).toolTip())
            self.assertNotIn("HTTP 503", self.panel._rail.item(0).toolTip())
            self.assertFalse(self.panel._view.problem.isVisible())
            self.assertEqual(self.panel._view.action.text(), "Next question →")
            self._wait(lambda: self.panel._run.row["outcome"] == "wrong")
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_new_provider_selection_ends_a_wait(self) -> None:
        """Leave a long wait at once, e.g. after adding a profile that still has quota."""

        self._open()
        first = self._outage()
        self.assertIsNone(self.db.sentence.get(first)["outcome"])
        self.panel._checks.provider_changed()
        self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")

    def test_retry_reaches_a_provider_added_after_a_rejected_correction(self) -> None:
        """Reproduce the Chromebook report: Workers AI alone fails validation, then Z.ai joins the order."""

        kinds = (ai_profiles.Provider.CLOUDFLARE, ai_profiles.Provider.ZAI)
        old, new = (ai_profiles.Profile.edited(kind.value, kind, "a" * 32, "fake") for kind in kinds)
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        row = self.panel._run.row
        text = fixtures.DUTCH.replace("zou eventueel", "eventueel zou")
        good = self.provider.grade({"exercise": row["content"], "direction": "to_learning", "learner_answer": text})
        # A word-order error blamed on a word marked correct contradicts itself, so validation refuses the grade.
        bad = good.model_copy(deep=True)
        bad.errors[0].word_ids = [bad.words[0].word_id]
        calls = []

        def generate(_args, profile, _payload):
            """Reply instantly from both accounts, e.g. so response speed cannot favor the new one."""
            calls.append(profile)
            return fixtures.response(good if profile == new else bad)

        self.panel._engine = sentence_service.SentenceService(self.db, sentence_generate.SentenceGenerator(pair=self.db.pair))
        with (mock.patch.object(ai_profiles, "_library_settings", ai_profiles.Settings((old,), (old.id,))),
              mock.patch.object(ai_health, "current", ai_health.Router()),
              mock.patch.object(openai_client, "_generate", side_effect=generate)):
            self._answer(text)
            self._wait(lambda: self.db.written.history("sentence", self.panel._run.session)[0]["state"] == "failed")
            self.panel._jump(row["id"])
            self.assertEqual(self.panel._view.action.text(), "Retry correction")
            self.assertEqual(set(calls), {old})
            calls.clear()
            ai_profiles.use_library_settings(ai_profiles.Settings((old, new), (old.id, new.id)))
            self.panel._view.action.click()
            self._wait(lambda: self.panel._run.row["outcome"] == "wrong")
        self.assertEqual(calls, [new])

    def test_slow_checks_queue_while_typing_and_survive_dialog_close(self) -> None:
        """Keep one paid request in flight while later answers queue; e.g. closing practice does not cancel a submitted correction."""

        opts = fixtures.options().model_copy(update={"count": 3})
        self.db.set_setting("sentence_options", opts.model_dump_json())
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        original = self.provider.grade

        def slow(document):
            """Hold a real grading operation at the network boundary; e.g. the GUI must keep accepting later sentences."""

            entered.set()
            if not release.wait(20):
                raise TimeoutError("Test did not release the delayed correction")
            return original(document)

        self.provider.grade = slow
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        session = self.panel._run.session
        first = self.panel._run.row["id"]
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(entered.is_set)
        self.assertNotEqual(self.panel._run.row["id"], first)
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
        self._answer(fixtures.DUTCH)
        self.assertEqual([row["state"] for row in self.db.written.history("sentence", session)][:2], ["checking", "queued"])
        self.panel._view.card.editor.setPlainText("Een bewaard concept")
        self.dialog.close()
        self.app.processEvents()
        release.set()
        self._wait(lambda: self.db.sentence.summary(session)["correct"] == 1)
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        self.assertEqual(self.panel._view.card.editor.toPlainText(), "Een bewaard concept")
        self.assertEqual(self.db.sentence.summary(session)["wrong"], 1)
        self.assertEqual(practice_activity.read(self.db).answers, 2)
        self.assertIn("✕", self.panel._rail.item(0).text())
        self.assertIn("✓", self.panel._rail.item(1).text())

    def test_report_pending_answer_wins_over_late_remote_result(self) -> None:
        """Quarantine safely while correction is in flight; e.g. its remote answer cannot restore an invalid exercise or duplicate activity."""

        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        original = self.provider.grade

        def slow(document):
            """Delay only the remote judgment; e.g. reporting happens before the grade transaction."""

            entered.set()
            release.wait(20)
            return original(document)

        self.provider.grade = slow
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel._run.row["id"]
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(entered.is_set)
        self.panel._jump(first)
        self.panel._view.flag.click()
        release.set()
        self._wait(lambda: self.panel._checks._task is None)
        self.assertEqual(self.db.sentence.get(first)["outcome"], "invalid")
        self.assertEqual(sentence_stats.snapshot(self.db)["wrong"], 0)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_new_round_keeps_previous_corrections_and_new_draft_independent(self) -> None:
        """Correct earlier submissions after guided replacement, e.g. late feedback leaves the new draft intact."""

        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        original = self.provider.grade

        def slow(document):
            """Hold only correction while preparation remains available; e.g. a new round can be built concurrently."""

            entered.set()
            release.wait(20)
            return original(document)

        self.provider.grade = slow
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        previous = self.panel._run.session
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(entered.is_set)
        self.panel.enter_sequence(None)
        self._wait(lambda: self.panel._run.session != previous and self.panel._run.row is not None)
        self.assertEqual(self.panel._run.row["ordinal"], 1)
        new_round = self.db.sentence.summary(self.panel.round_id)
        self.assertEqual((new_round["planned"], new_round["submitted"]), (2, 0))
        current = self.panel._run.row["id"]
        self.panel._view.card.editor.setPlainText("Mijn nieuwe concept")
        release.set()
        self._wait(lambda: self.db.sentence.summary(previous)["wrong"] == 1)
        self.assertEqual(self.panel._run.row["id"], current)
        self.assertEqual(self.panel._view.card.editor.toPlainText(), "Mijn nieuwe concept")
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_final_submission_opens_unseen_feedback_and_page_clicks_walk_all_answers(self) -> None:
        """Review automatically after writing and continue in session order; e.g. a later already-viewed answer still opens before the end summary."""

        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        reviewed = []
        self.panel.round_reviewed.connect(lambda: reviewed.append(True))
        first = self.panel._run.row["id"]
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")
        self.assertIsNone(self.db.sentence.get(first)["viewed_at"])
        self._wait(lambda: "•" in self.panel._rail.item(0).text())
        second = self.panel._run.row["id"]
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
        self._answer(fixtures.DUTCH)
        self.assertEqual(self.panel._run.row["id"], first)
        self.assertIsNotNone(self.db.sentence.get(first)["viewed_at"])
        self.assertIn("cleverest", self.panel._view.card._source.text())
        self.assertIn('href="error:', self.panel._view.card._source.text())
        self._wait(lambda: self.db.sentence.get(second)["outcome"] == "correct")
        self.assertIsNone(self.db.sentence.get(second)["viewed_at"])
        self.assertFalse(reviewed)
        for expected in (second, None):
            QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
            card = self.panel._view.card
            QtTest.QTest.mouseClick(card, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(card.width() - 8, card.height() - 8))
            self.assertEqual(self.panel._run.row["id"] if self.panel._run.row else None, expected)
        self.assertEqual(self.panel._view.card._source.text(), "Round reviewed")
        self.assertEqual(reviewed, [True])
        self.assertIn("1 correct", self.panel._view.card._instruction.text())
        self.assertIn("1 to revisit", self.panel._view.card._instruction.text())
        self.assertNotIn("•", self.panel._rail.item(1).text())
        viewed = self.db.sentence.get(first)["viewed_at"]
        self.panel._jump(first)
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
        self.panel._view.card._source.linkActivated.emit("error:0")
        self.assertEqual(self.panel._run.row["id"], second)
        self.assertEqual(self.db.sentence.get(first)["viewed_at"], viewed)
        self.assertEqual(practice_activity.read(self.db).answers, 2)

    def test_hidden_feedback_stays_unseen_and_opens_when_returning(self) -> None:
        """Wait meaningfully while grading and never mark hidden feedback viewed; e.g. Progress cannot consume an unread correction."""

        opts = fixtures.options()
        self.db.set_setting("sentence_options", opts.model_dump_json())
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        original = self.provider.grade

        def slow(document):
            """Let the learner leave before the response arrives; e.g. a hidden result needs to remain unread."""

            entered.set()
            release.wait(20)
            return original(document)

        self.provider.grade = slow
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel._run.row["id"]
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(entered.is_set)
        self.assertEqual(self.panel._view.card._source.text(), "Waiting for corrections")
        self.dialog._tabs.setCurrentIndex(library_practice.Page.PROGRESS)
        self.assertFalse(self.dialog._overall._latest.isVisible())
        release.set()
        self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")
        self._wait(self.dialog._overall._latest.isVisible)
        self.assertIsNone(self.db.sentence.get(first)["viewed_at"])
        self.dialog._tabs.setCurrentIndex(library_practice.Page.SENTENCE_TO_LEARNING)
        self._wait(lambda: self.panel._run.row is not None)
        self.assertEqual(self.panel._run.row["id"], first)
        self.assertIsNotNone(self.db.sentence.get(first)["viewed_at"])

    def test_reopen_reviews_unseen_feedback_before_unused_prepared_stock(self) -> None:
        """Resume the review backlog after restart without wasting new stock; e.g. a completed round's unseen feedback outranks a never-opened prepared round."""

        opts = fixtures.options().model_copy(update={"include_early": True})
        self.db.set_setting("sentence_options", opts.model_dump_json())
        previous = self.engine.start(opts, lambda _: None)
        row = self.db.sentence.current(previous)
        self.db.sentence.submit(row["id"], fixtures.DUTCH, 1000)
        self.engine.check(row["id"], lambda _: None)
        following = self.engine.start(opts, lambda _: None)
        generations = len(self.provider.calls)
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        self.assertEqual(self.panel._run.session, previous)
        self.assertEqual(self.panel._run.row["id"], row["id"])
        self.assertIsNotNone(self.db.sentence.get(row["id"])["viewed_at"])
        self.assertEqual(self.db.sentence.summary(following)["shown"], 0)
        self.assertEqual(len(self.provider.calls), generations)

    def test_explicit_new_round_takes_priority_over_old_unseen_feedback(self) -> None:
        """Respect a deliberate New round action; e.g. automatic review restoration must not return to the round just replaced."""

        opts = fixtures.options().model_copy(update={"count": 2, "include_early": True})
        self.db.set_setting("sentence_options", opts.model_dump_json())
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        previous = self.panel._run.session
        first = self.panel._run.row["id"]
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")
        self.panel._prepare(cached_first=True)
        self._wait(lambda: self.panel._run.session != previous and self.panel._run.row is not None)
        self.assertEqual(self.panel._run.session, self.db.sentence.active())
        self.assertIsNone(self.db.sentence.get(first)["viewed_at"])

    def test_feedback_in_unfocused_window_stays_unseen_until_focus_returns(self) -> None:
        """Do not confuse background rendering with consultation; e.g. a correction arriving while another app is active stays unread."""

        self.db.set_setting("sentence_options", fixtures.options().model_dump_json())
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        original = self.provider.grade

        def slow(document):
            """Let the window lose focus before feedback arrives; e.g. drawing an off-focus correction cannot count as reading it."""

            entered.set()
            release.wait(20)
            return original(document)

        self.provider.grade = slow
        self._open()
        self._wait(lambda: self.panel._run.row is not None)
        first = self.panel._run.row["id"]
        self._answer(fixtures.DUTCH.replace("slimste", "slimmere"))
        self._wait(entered.is_set)
        self.app.setActiveWindow(None)
        release.set()
        self._wait(lambda: self.db.sentence.get(first)["outcome"] == "wrong")
        self.assertIsNone(self.db.sentence.get(first)["viewed_at"])
        self.app.setActiveWindow(self.dialog)
        self._wait(lambda: self.db.sentence.get(first)["viewed_at"] is not None)
