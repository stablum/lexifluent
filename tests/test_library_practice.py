"""Native practice flows, resumable rounds, and rendered progress with isolated data.

Example: `python -m unittest tests.test_library_practice` uses an injected fake question provider.
"""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, time as day_time, timedelta
import json
import os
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
from PySide6 import QtTest
from PySide6 import QtWidgets
import shiboken6

from tests import listening_fixtures
from tests import practice_fixtures
from lexifluent import comprehension
from lexifluent import library_workers
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_practice
from lexifluent import library_pronunciation
from lexifluent import library_theme
from lexifluent import practice
from lexifluent import practice_activity
from lexifluent import practice_service
from lexifluent import practice_stats
from lexifluent import practice_tracks
from lexifluent import pronunciation


class PracticeViewTests(unittest.TestCase):
    """Exercise large native buttons and saved outcomes rather than implementation-only layout assertions."""

    @classmethod
    def setUpClass(cls) -> None:
        """Share a Qt event loop with other desktop tests; e.g. background preparation replies are queued."""

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        """Build a complete catalog and injectable strategy; e.g. no API key or user's database is required."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        practice_fixtures.seed(self.db)
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=4)
        self.db.set_setting("practice_options", opts.model_dump_json())
        self.engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        self.dialog = self._dialog()
        self.addCleanup(self._close)

    def _close(self) -> None:
        """Drain owned work before removing its temporary catalog; e.g. a dialog already deleted by closing cannot be closed twice."""

        if shiboken6.isValid(self.dialog):
            self.dialog.close()
        QtCore.QThreadPool.globalInstance().waitForDone(10000)
        for group in library_workers.Pool:
            group.pool().waitForDone(10000)
        self.app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def _dialog(self):
        """Render actual native widgets without showing desktop windows; e.g. use Windows font rendering for previews."""

        dialog = library_practice.PracticeView(SimpleNamespace(db=self.db), engine=self.engine)
        dialog.resize(1160, 900)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.quiz = dialog._quizzes[practice.Direction.TO_REFERENCE]
        dialog.setStyleSheet(library_theme.STYLE + library_practice._STYLE)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show_page(True)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_header_reflows_and_restores_playback(self) -> None:
        """Fit one row on wide screens and keep playback reachable after dictation."""

        self.dialog.show_page(False)
        self._wait_ready()
        voice = self.dialog._voice_bar
        playback = self.dialog._pronunciation
        header = voice.parentWidget()
        for width in (1600, 800, 1600):
            self.dialog.resize(width, 540)
            playback.hide()
            self.app.processEvents()
            playback.show()
            for _ in range(3):
                self.app.processEvents()
            self.assertEqual(self.dialog.height(), 540)
            self.assertFalse(voice.geometry().intersects(playback.geometry()))
            self.assertEqual(voice.y() == playback.y(), width == 1600)
            for group in (voice, playback, self.dialog._sequence):
                self.assertTrue(header.rect().contains(group.geometry()))
            self.assertLessEqual(abs(voice._pick.geometry().center().y() - voice._configure.geometry().center().y()), 1)

    def test_choice_rewraps_with_pane(self) -> None:
        """A narrow passage can grow again without losing the choice shortcut."""

        self.dialog.show_page(False)
        self._wait_ready()
        answers = self.quiz._answers
        button = answers._buttons[0]
        text = "Hij heeft gisteren een brief geschreven aan zijn beste vriend."
        answers.present([{"text": text}] * 3)
        for width, wrapped in ((220, True), (1400, False)):
            button.setFixedWidth(width)
            button.show()
            self.app.processEvents()
            self.assertEqual("\n" in button.text(), wrapped)
            self.assertEqual(button.shortcut().toString(), "1")

    def _wait_ready(self) -> None:
        """Wait for the worker's meaningful completion; e.g. avoid sleep-only assertions about API preparation."""

        deadline = time.monotonic() + 10
        while self.quiz._current is None:
            # Release the GIL for cold worker imports such as wordfreq on Windows.
            self.app.processEvents()
            time.sleep(.01)
            if time.monotonic() > deadline:
                self.fail(self.quiz._status.text())

    def test_answer_report_and_next_use_real_saved_history(self) -> None:
        """A wrong answer highlights feedback, reporting removes it, and Next presents a different word."""

        self.quiz._controls.fields["count"].setValue(3)
        self.dialog.show_page(False)
        self._wait_ready()
        row = self.quiz._current
        wrong = (row["correct_idx"] + 1) % 3
        QtTest.QTest.mouseClick(self.quiz._answers._buttons[wrong], QtCore.Qt.MouseButton.LeftButton)
        self.assertIn("Not quite", self.quiz._result.text())
        self.assertTrue(all(button.isEnabled() for button in self.quiz._answers._buttons))
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["wrong"], 1)
        self.quiz._flag.click()
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["attempts"], 0)
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
        self.quiz._next.click()
        self.assertNotEqual(row["word_id"], self.quiz._current["word_id"])
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
        self.quiz._unsure.setChecked(True)
        self.quiz._answers._buttons[self.quiz._current["correct_idx"]].click()
        self.assertEqual(self.quiz._current["rating"], 2)
        self.assertIn("1 correct", self.quiz._status.text())
        self.quiz._controls.finish_requested.emit()
        self.assertIn("Round saved", self.quiz._prompt.text())
        self.dialog._tabs.setCurrentIndex(library_practice.Page.PROGRESS)
        self.dialog._progress_tabs.setCurrentWidget(self.dialog._progress)
        self.assertGreater(self.dialog._progress._terms.rowCount(), 0)

    def test_continue_works_again_after_the_next_question_was_held_back(self) -> None:
        """Survive an interrupted wait for audio, e.g. minimizing the window while the next word is being recorded."""

        self.quiz._controls.fields["count"].setValue(2)
        self.dialog.show_page(False)
        self._wait_ready()
        first = self.quiz._current["id"]
        pause = QtWidgets.QApplication.doubleClickInterval() + 20
        self.quiz._answers._buttons[0].click()
        QtTest.QTest.qWait(pause)
        with mock.patch.object(self.quiz, "before_question", return_value=False):
            self.quiz._next.click()
        self.assertEqual(self.quiz._current["id"], first)
        QtTest.QTest.qWait(pause)
        self.quiz._next.click()
        self.assertNotEqual(self.quiz._current["id"], first)

    def test_insufficient_targets_offer_options_without_a_partial_round(self) -> None:
        """Keep unavailable sizes recoverable in the native flow; e.g. four saved terms cannot silently turn a 35-question request into four."""

        self.quiz._controls.fields["count"].setValue(35)
        self.dialog.show_page(False)
        deadline = time.monotonic() + 5
        while self.quiz._task is not None:
            QtTest.QTest.qWait(10)
            if time.monotonic() > deadline:
                self.fail("Round availability did not resolve")
        self.assertEqual(self.quiz._prompt.text(), "Choose a smaller round")
        self.assertIsNone(self.quiz._current)
        self.assertIsNone(self.db.practice.active())

    def test_grouped_navigation_separates_practice_from_tracking_without_extra_steps(self) -> None:
        """Use actual grouped page buttons and native page state; e.g. visiting Progress records no exposure, then one Word quiz click opens a question."""

        self.assertEqual([self.dialog._tabs.tabText(idx) for idx in range(self.dialog._tabs.count())],
                         ["Word quiz\nDutch → English", "Word quiz\nEnglish → Dutch", "Sound alike\nListen and choose",
                          "Word dictation\nListen and type", "Verbs\nDutch transformations", "Verb forms", "Conjugation table",
                          "Sentences\nDutch → English", "Sentences\nEnglish → Dutch", "Word order",
                          "Phrase and clause order", "Grammar practice",
                          "Listening\nDutch dictation",
                          'Reading comprehension\nText and questions', 'Listening comprehension\nText and questions', "Progress", "Activity"])
        self.assertFalse(self.dialog._tabs.tabBar().isVisible())
        labels = {label.text() for label in self.dialog._nav.findChildren(QtWidgets.QLabel)}
        self.assertEqual(labels, {"WORDS", "VERBS", "SENTENCES", "PASSAGES", "TRACKING", "Today"})
        buttons = self.dialog._nav._buttons
        buttons.button(library_practice.Page.PROGRESS).click()
        self.assertEqual(self.dialog._tabs.currentIndex(), library_practice.Page.PROGRESS)
        self.assertEqual(self.dialog._progress_tabs.tabText(0), "Overall")
        self.assertIs(self.dialog._progress_tabs.currentWidget(), self.dialog._overall)
        self.assertFalse(self.dialog._overall._latest.isVisible())
        self.assertIsNone(self.quiz._current)
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 0)
        QtTest.QTest.keyClick(self.dialog._tabs, QtCore.Qt.Key.Key_Tab, QtCore.Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.dialog._tabs.currentIndex(), library_practice.Page.ACTIVITY)
        self.assertTrue(buttons.button(library_practice.Page.ACTIVITY).isChecked())
        self.app.processEvents()
        self.app.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        buttons.button(library_practice.Page.WORD_TO_REFERENCE).click()
        self._wait_ready()
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 1)
        self.dialog.show_page(True)
        self.assertTrue(buttons.button(library_practice.Page.ACTIVITY).isChecked())
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 1)

    def test_close_and_resume_does_not_recount_the_current_question(self) -> None:
        """Closing the dialog preserves the round; e.g. continue later with the same button ordering."""

        self.dialog.show_page(False)
        self._wait_ready()
        self.assertEqual(self.dialog._tabs.tabText(0), "Word quiz\nDutch → English")
        row = self.quiz._current
        self.dialog.close()
        self.app.processEvents()
        self.dialog = self._dialog()
        self.dialog.show_page(False)
        self._wait_ready()
        self.assertEqual(self.quiz._current["id"], row["id"])
        self.assertEqual(self.quiz._current["choices"], row["choices"])
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 1)

    def test_sidebar_tracks_today_independently_of_the_selected_exercise(self) -> None:
        """Distinguish previews, partial rounds and repeat completions across local midnight."""

        self.quiz._controls.fields["count"].setValue(2)
        self.dialog.show_page()
        self._wait_ready()
        page = library_practice.Page.WORD_TO_REFERENCE
        mode = self.dialog._nav._buttons.button(page)
        reverse = self.dialog._nav._buttons.button(library_practice.Page.WORD_TO_LEARNING)
        self.assertEqual(mode.accessibleDescription(), 'Not tried today')
        self.quiz._answer(self.quiz._current['correct_idx'])
        self.app.processEvents()
        self.assertEqual(mode.accessibleDescription(), 'Started today')
        self.quiz._advance()
        self.quiz._answer(self.quiz._current['correct_idx'])
        self.app.processEvents()
        self.assertEqual(mode.accessibleDescription(), 'Completed today')
        self.quiz._controls.fields["include_early"].setChecked(True)
        rounds = ('Completed today', 'Completed two rounds today', 'Completed at least three rounds today')
        for before, after in (*zip(rounds, rounds[1:]), (rounds[-1], rounds[-1])):
            self.quiz._advance()
            self.quiz._controls.restart_requested.emit()
            self._wait_ready()
            self.quiz._answer(self.quiz._current['correct_idx'])
            self.app.processEvents()
            self.assertEqual(mode.accessibleDescription(), before)
            self.quiz._advance()
            self.quiz._answer(self.quiz._current['correct_idx'])
            self.app.processEvents()
            self.assertEqual(mode.accessibleDescription(), after)
        self.assertEqual(reverse.accessibleDescription(), 'Not tried today')
        self.dialog.show_page(activity=True)
        self.dialog.hide()
        self.dialog.show()
        self.app.processEvents()
        self.assertEqual(mode.accessibleDescription(), 'Completed at least three rounds today')
        tomorrow = datetime.combine(datetime.now().date() + timedelta(days=1), day_time.min)
        with mock.patch.object(library_practice, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = tomorrow
            self.dialog._refresh_nav()
        self.assertEqual(mode.accessibleDescription(), 'Not tried today')

    def test_word_prompt_excludes_subtitle_and_renders_plain_text(self) -> None:
        """Exercise a native question and errors without interpreting text as markup, e.g. <b>."""

        self.dialog._tabs.setCurrentIndex(library_practice.Page.WORD_TO_REFERENCE)
        self._wait_ready()
        self.assertEqual(self.quiz._prompt.text(), self.quiz._current["content"]["surface"])
        self.assertEqual(self.quiz._context.text(), "")
        self.quiz._idle("Paused", "<b>Could not prepare & retry</b>", "Retry")
        self.assertEqual(self.quiz._context.textFormat(), QtCore.Qt.TextFormat.PlainText)
        self.assertEqual(self.quiz._context.text(), "<b>Could not prepare & retry</b>")

    def test_answer_shortcuts_do_not_intercept_round_length_entry(self) -> None:
        """Numeric answer access must respect native editing; e.g. type a twelve-term round before starting."""

        editor = self.quiz._controls.fields["count"].lineEdit()
        editor.selectAll()
        QtTest.QTest.keyClicks(editor, "12")
        self.assertEqual(self.quiz._controls.fields["count"].value(), 12)

    def test_top_level_direction_buttons_preserve_both_rounds_and_feedback(self) -> None:
        """Switch actual destinations directly; e.g. returning to Dutch-to-English preserves its answer and shuffled choices."""

        buttons = self.dialog._nav._buttons
        buttons.button(library_practice.Page.WORD_TO_REFERENCE).click()
        self._wait_ready()
        first = self.quiz._current
        self.quiz._answers._buttons[first["correct_idx"]].click()
        original = self.quiz
        self.quiz = self.dialog._quizzes[practice.Direction.TO_LEARNING]
        buttons.button(library_practice.Page.WORD_TO_LEARNING).click()
        self._wait_ready()
        self.assertEqual(self.quiz._current["direction"], "to_learning")
        self.assertNotEqual(self.quiz._session, original._session)
        buttons.button(library_practice.Page.WORD_TO_REFERENCE).click()
        self.assertEqual(original._current["id"], first["id"])
        self.assertEqual(original._current["choices"], first["choices"])
        self.assertEqual(original._current["outcome"], "correct")
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 2)

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_english_italian_full_practice_rejects_forward_round_in_reverse_slot(self, request) -> None:
        """Recover a misbound saved round and display Italian prompts with English choices in the second quiz."""

        self._close()
        pair = language_pairs.LanguagePair.parse("en-it")
        self.db = library_db.LibraryDb(pair.root(self.db.path.parent) / "library" / "catalog.sqlite3")
        self.db.initialize()
        practice_fixtures.seed(self.db, [("window", "finestra", "She opened the window.")])
        self.engine = practice_service.PracticeService(self.db)
        self.dialog = self._dialog()
        first = self.quiz
        reverse = practice_tracks.Track.WORD_TO_LEARNING
        second = self.dialog._panels[library_practice.Page.for_track(reverse)]
        first._controls.fields["count"].setValue(1)
        second._controls.fields["count"].setValue(1)

        def respond(_args, payload):
            """Return language-specific options and a separate approval for the fixed answer."""

            doc = json.loads(payload["input"])
            term = doc["terms"][0]
            if doc["direction"] == "to_reference":
                self.assertEqual(term["answer"], "finestra")
                choices = ("porta", "parete")
            else:
                self.assertEqual(doc["direction"], "to_learning")
                self.assertEqual(term["answer"], "window")
                choices = ("door", "wall")
            key = term["lookup_id"]
            if "questions" in doc:
                result = {"verdicts": [{"lookup_id": key, "valid": True, "reason": "Distinte."}]}
            else:
                distractors = [{"text": choice, "kind": "other", "explanation": "Significato diverso."} for choice in choices]
                result = {"questions": [{"lookup_id": key, "cue": "nome", "inflection": None, "distractors": distractors, "explanation": "Una finestra."}]}
            return {"output_text": json.dumps(result)}

        request.side_effect = respond
        bar = self.dialog._sequence
        bar.start()
        self._wait_ready()
        self.assertEqual(first._prompt.text(), "window")
        choices = {button.text().split(maxsplit=1)[1] for button in first._answers._buttons}
        self.assertEqual(choices, {"finestra", "porta", "parete"})
        forward_id = first.round_id
        bar.bind(reverse, forward_id)
        self.quiz = second
        bar._skip.click()
        self._wait_ready()
        self.assertEqual(bar.current, reverse)
        self.assertEqual(second._prompt.text(), "finestra")
        self.assertEqual(second._context.text(), "nome")
        choices = {button.text().split(maxsplit=1)[1] for button in second._answers._buttons}
        self.assertEqual(choices, {"window", "door", "wall"})
        self.assertEqual(second.round_id, self.db.practice.active(reverse.direction.value))
        self.assertEqual(self.db.practice.active(practice.Direction.TO_REFERENCE.value), forward_id)

    def test_pronunciation_respects_both_word_quiz_directions(self) -> None:
        """Read visible Dutch automatically and protect the reverse answer until feedback."""

        controls = self.dialog._pronunciation
        speech = listening_fixtures.Speech()
        controls._audio = pronunciation.Audio(self.db, speech=speech)
        buttons = self.dialog._nav._buttons
        with mock.patch.object(controls._player, 'play') as play:
            def wait_play(count):
                """Wait for round readiness and its queued cache-only playback."""

                deadline = time.monotonic() + 5
                while play.call_count < count and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.01)
                self.assertEqual(play.call_count, count)

            buttons.button(library_practice.Page.WORD_TO_REFERENCE).click()
            self._wait_ready()
            self.assertTrue(controls._listen.isEnabled())
            self.assertFalse(controls._auto.isChecked())
            controls._auto.click()
            self.assertEqual(self.db.setting(library_pronunciation.SETTING, ''), '1')
            wait_play(1)
            self.assertEqual(speech.calls[0][0], self.quiz._current['content']['surface'])
            self.assertEqual(play.call_count, 1)

            buttons.button(library_practice.Page.WORD_TO_LEARNING).click()
            self.quiz = self.dialog._quizzes[practice.Direction.TO_LEARNING]
            self._wait_ready()
            self.app.processEvents()
            self.assertFalse(controls._listen.isEnabled())
            self.assertFalse(controls._slow.isEnabled())
            self.assertEqual(play.call_count, 1)
            speech.available = False
            self.quiz._answers._buttons[self.quiz._current['correct_idx']].click()
            wait_play(2)
            self.assertTrue(controls._listen.isEnabled())
            self.assertEqual(play.call_count, 2)

            controls._auto.click()
            controls._listen.click()
            wait_play(3)
            self.assertEqual(play.call_count, 3)
            self.assertTrue(controls._slow.isVisible())
            controls._slow.click()
            wait_play(4)
            self.assertEqual(play.call_args.args[1], 0.2)
            self.dialog.show_page(True)
            self.assertFalse(controls.isVisible())
            self.assertEqual(self.db.setting(library_pronunciation.SETTING, ''), '0')

    def test_read_aloud_can_retry_after_a_cache_miss(self) -> None:
        """Handle a missing clip without synthesis on click, then play it after cache preparation."""

        controls = self.dialog._pronunciation
        speech = listening_fixtures.Speech()
        controls._audio = pronunciation.Audio(self.db, speech=speech)
        self.dialog._nav._buttons.button(library_practice.Page.WORD_TO_REFERENCE).click()
        self._wait_ready()
        text = self.quiz._current['content']['surface']
        pool = library_workers.Pool.UTILITY.pool()
        with mock.patch.object(controls._player, 'play') as play:
            controls._listen.click()
            self.assertTrue(pool.waitForDone(5000))
            self.app.processEvents()
            self.assertIn('Not ready yet', controls._status.text())
            self.assertTrue(controls._listen.isEnabled())
            self.assertFalse(controls._stop.isEnabled())
            self.assertEqual(speech.calls, [])
            play.assert_not_called()

            controls._round.error = 'Groq request failed: [Errno 11001] getaddrinfo failed'
            controls._listen.click()
            self.assertTrue(pool.waitForDone(5000))
            self.app.processEvents()
            self.assertIn('No internet connection', controls._status.text())

            clip, = controls._audio.prepare([text], lambda _: None)
            controls._listen.click()
            self.assertTrue(pool.waitForDone(5000))
            self.app.processEvents()
            play.assert_called_once_with(*clip)
            self.assertEqual(controls._status.text(), '')
            self.assertEqual(len(speech.calls), 1)

    def _until(self, predicate) -> None:
        """Wait for a visible state that follows a worker reply, e.g. a button turning gray."""

        deadline = time.monotonic() + 8
        while not predicate() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(predicate())

    def test_read_aloud_is_gray_while_the_open_round_records(self) -> None:
        """Hold both speeds during a cold round, but let Stop cancel the queued playback."""

        controls = self.dialog._pronunciation
        speech = listening_fixtures.Speech()
        controls._audio = pronunciation.Audio(self.db, speech=speech)
        release, render = threading.Event(), speech.render_many
        self.addCleanup(release.set)
        self.dialog._nav._buttons.button(library_practice.Page.WORD_TO_REFERENCE).click()
        self._wait_ready()
        text = self.quiz._current['content']['surface']
        buttons = controls._listen, controls._slow
        self.assertTrue(all(button.isEnabled() for button in buttons))
        self.assertEqual(controls._listen.toolTip(), text)
        with (mock.patch.object(controls._player, 'play') as play,
              mock.patch.object(speech, 'render_many', side_effect=lambda *args: release.wait(8) and render(*args))):
            controls._auto.click()
            self.assertFalse(any(button.isEnabled() for button in buttons))
            self.assertEqual(controls._listen.toolTip(), 'Preparing listening audio…')
            self.assertTrue(controls._stop.isEnabled())
            release.set()
            self._until(lambda: play.called)
        self.assertTrue(all(button.isEnabled() for button in buttons))
        self.assertEqual(controls._listen.toolTip(), text)

    def test_passage_buttons_unlock_once_every_clip_exists(self) -> None:
        """Follow a passage through background recording, a new slowdown and an abandoned preparation."""

        controls = self.dialog._pronunciation
        speech = listening_fixtures.Speech()
        audio = controls._audio = pronunciation.Audio(self.db, speech=speech)
        source = self.dialog._comprehension[comprehension.Direction.READ]._view.source
        paragraphs = ['De gemeente wil minder verkeer.', 'Dat is goed nieuws.']

        def states():
            """Read the normal and slow buttons together."""

            return source._read.isEnabled(), source._slow.isEnabled()

        def recorded():
            """Report another finished clip and let the cache check settle."""

            controls.follow_preparation(True)
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            self.app.processEvents()

        source.passage_changed.emit(paragraphs)
        self.assertEqual(states(), (True, True))
        recorded()
        self.assertEqual(states(), (False, False))
        audio.prepare(paragraphs[:1], lambda _: None)
        recorded()
        self.assertEqual(states(), (False, False))
        audio.prepare(paragraphs, lambda _: None)
        recorded()
        self.assertEqual(states(), (True, True))
        speech.slowdown = 2.0
        recorded()
        self.assertEqual(states(), (True, False))
        controls.follow_preparation(False)
        self.assertEqual(states(), (True, True))

    def test_sound_quiz_plays_prepared_target_and_only_grades_listening(self) -> None:
        """Consume a warmed round, replay it and reveal the gloss without advancing either meaning card."""

        opts = practice.RoundOptions(direction=practice.Direction.SOUND, count=1)
        speech = listening_fixtures.Speech()
        controls = self.dialog._pronunciation
        self.engine.audio = controls._audio = pronunciation.Audio(self.db, speech=speech)
        self.engine.start(opts, lambda _: None, background=True)
        self.assertEqual(len(speech.calls), 1)
        speech.available = self.engine._provider.available = False
        self.quiz = self.dialog._quizzes[practice.Direction.SOUND]
        self.quiz._controls.fields["count"].setValue(1)
        with mock.patch.object(controls._player, 'play') as play:
            self.dialog._nav._buttons.button(library_practice.Page.SOUND).click()
            self._wait_ready()
            deadline = time.monotonic() + 5
            while not play.called and time.monotonic() < deadline:
                QtTest.QTest.qWait(10)
            row = self.quiz._current
            self.assertEqual(speech.calls[0][0], row["content"]["surface"])
            self.assertTrue(play.called)
            self.assertFalse(controls._auto.isVisible())
            self.assertEqual(controls._listen.toolTip(), '')
            self.assertEqual(self.quiz._context.text(), '')
            self.assertEqual(self.quiz._result.text(), '')
            self.assertEqual(self.quiz._prompt.text(), 'Which word did you hear?')
            self.assertEqual(len({c["text"] for c in row["choices"]}), 3)
            controls._listen.click()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            self.app.processEvents()
            self.assertEqual(play.call_count, 2)
            paths = speech.calls[0][1]
            self.assertEqual(play.call_args.args[0], paths['normal'])
            self.assertTrue(controls._slow.isVisible())
            self.assertEqual(controls._slow.shortcut().toString(), 'Alt+L')
            controls._slow.click()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            self.app.processEvents()
            play.assert_called_with(paths['slow'], 0.2)
            self.assertEqual(self.quiz._result.text(), '')
            self.quiz._answers._buttons[(row["correct_idx"] + 1) % 3].click()
            self.assertIn(row["content"]["meaning"], self.quiz._result.text())
        self.assertEqual(practice_activity.read(self.db).week[-1].listening, 1)
        skill = self.db.reviews.candidates(opts.direction.value)
        self.assertEqual(sum(r["failures"] for r in skill), 1)
        for direction in (practice.Direction.TO_REFERENCE, practice.Direction.TO_LEARNING):
            self.assertTrue(all(r["card_json"] is None for r in self.db.reviews.candidates(direction.value)))
        self.assertEqual(len(speech.calls), 1)

    def test_full_practice_moves_on_after_feedback_and_resumes_after_close(self) -> None:
        """Use real single-question rounds to exercise the first two modes and a close at the handoff."""

        for quiz in self.dialog._quizzes.values():
            quiz._controls.fields["count"].setValue(1)
        self.dialog._sequence._start.click()
        self.assertEqual(self.dialog._tabs.currentIndex(), library_practice.Page.WORD_TO_REFERENCE)
        self._wait_ready()
        self.quiz._answers._buttons[self.quiz._current['correct_idx']].click()
        self.assertEqual(self.dialog._sequence.current, practice_tracks.Track.WORD_TO_REFERENCE)
        QtTest.QTest.qWait(QtWidgets.QApplication.doubleClickInterval() + 20)
        self.quiz._next.click()
        self.assertEqual(self.dialog._tabs.currentIndex(), library_practice.Page.WORD_TO_LEARNING)
        self.quiz = self.dialog._quizzes[practice.Direction.TO_LEARNING]
        self._wait_ready()
        self.quiz._answers._buttons[self.quiz._current['correct_idx']].click()
        self._close()

        self.dialog = self._dialog()
        self.assertEqual(self.dialog._sequence._start.text(), 'Resume full practice')
        nav = self.dialog._nav._buttons
        self.assertEqual(nav.button(library_practice.Page.WORD_TO_LEARNING).accessibleDescription(), 'Completed today')
        self.assertIn('Full practice resumes here', nav.button(library_practice.Page.SOUND).accessibleDescription())
        self.assertIn('3/15', self.dialog._sequence._status.text())
        sound = self.dialog._quizzes[practice.Direction.SOUND]
        with mock.patch.object(sound, 'activate'), mock.patch.object(sound, 'enter_sequence'):
            self.dialog.show_page(sequence=True)
            self.app.processEvents()
        self.assertEqual(self.dialog._tabs.currentIndex(), library_practice.Page.SOUND)
        self.assertIn('3/15', self.dialog._sequence._status.text())
        self.assertEqual(practice_stats.snapshot(self.db)['totals']['attempts'], 2)

    def test_full_practice_survives_navigation_and_visits_every_mode_in_order(self) -> None:
        """Drive every handoff, including skipping an unavailable mode and pausing to see Activity."""

        tracks = list(practice_tracks.Track)
        bar = self.dialog._sequence
        with ExitStack() as stack:
            for panel in self.dialog._panels.values():
                stack.enter_context(mock.patch.object(panel, 'activate'))
                stack.enter_context(mock.patch.object(panel, 'enter_sequence'))
            bar._start.click()
            for idx, track in enumerate(tracks):
                self.app.processEvents()
                self.assertEqual(bar.current, track)
                page = library_practice.Page.for_track(track)
                button = self.dialog._nav._buttons.button(page)
                self.assertEqual(self.dialog._tabs.currentIndex(), page)
                self.assertIn('Full practice resumes here', button.accessibleDescription())
                if idx == 2:
                    self.dialog.show_page(True)
                    self.app.processEvents()
                    self.assertIsNone(bar.current)
                    self.assertFalse(button.isChecked())
                    self.assertIn('Full practice resumes here', button.accessibleDescription())
                    bar._start.click()
                    self.assertEqual(bar.current, track)
                    bar._skip.click()
                else:
                    panel = self.dialog._panels[page]
                    panel.round_prepared.emit(f'round-{idx}')
                    panel.round_reviewed.emit()
            self.app.processEvents()
        self.assertIsNone(bar.current)
        self.assertIn(f'{len(tracks) - 1} completed · 1 skipped', bar._status.text())
        self.assertFalse(any('Full practice resumes here' in button.accessibleDescription()
                             for button in self.dialog._nav._buttons.buttons()))
        self.assertEqual(practice_stats.snapshot(self.db)['totals']['attempts'], 0)

    def test_full_practice_starts_full_round_and_reuses_unanswered_questions(self) -> None:
        """Replace a partial quiz, e.g. two unused prompts and one new prompt make a blank three-question round."""

        self.quiz._controls.fields["count"].setValue(3)
        self.dialog.show_page(False)
        self._wait_ready()
        previous = self.quiz.round_id
        current = self.quiz._current
        self.quiz._answers._buttons[current['correct_idx']].click()
        bar = self.dialog._sequence
        calls = len(self.engine._provider.calls)
        bar._start.click()
        self._wait_ready()
        guided = self.quiz.round_id
        self.assertNotEqual(guided, previous)
        self.assertEqual(bar.round_id, guided)
        self.assertEqual(self.quiz._current['ordinal'], 1)
        self.assertEqual(self.db.practice.summary(guided)['planned'], 3)
        with self.db._connect() as conn:
            query = 'SELECT question_id FROM practice_presentations WHERE session_id=? AND outcome IS NULL'
            old_questions = {row[0] for row in conn.execute(query, (previous,))}
            new_questions = {row[0] for row in conn.execute(query, (guided,))}
        self.assertEqual(len(new_questions), 3)
        self.assertEqual(len(old_questions), 2)
        self.assertLessEqual(old_questions, new_questions)
        self.assertEqual([len(rows) for rows, _ in self.engine._provider.calls[calls:]], [1])
        self.assertEqual(self.db.practice.summary(previous)['correct'], 1)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

        with mock.patch.object(self.dialog._quizzes[practice.Direction.TO_LEARNING], 'enter_sequence'):
            bar._skip.click()
            self.assertEqual(bar.current, practice_tracks.Track.WORD_TO_LEARNING)
            bar._restart.click()
            self._wait_ready()
        restarted = self.quiz.round_id
        self.assertNotEqual(restarted, guided)
        self.assertEqual(bar.current, practice_tracks.Track.WORD_TO_REFERENCE)
        self.assertIn('1/15', bar._status.text())
        self.assertEqual(self.db.practice.summary(restarted)['planned'], 3)

        # Closing before the first answer must still resume this exact replacement.
        self._close()
        self.dialog = self._dialog()
        self.dialog._sequence._start.click()
        self._wait_ready()
        self.assertEqual(self.quiz.round_id, restarted)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_restart_full_practice_refills_reverse_quiz_opened_from_sidebar(self) -> None:
        """Restart fifteen questions from zero with ten carried over and five newly generated for other words."""

        extra = {
            "tafel": "table", "stoel": "chair", "kast": "cupboard", "bed": "bed",
            "raam": "window", "deur": "door", "muur": "wall", "vloer": "floor",
            "kamer": "room", "tuin": "garden", "dak": "roof", "trap": "stairs",
            "plein": "square", "straat": "street", "brug": "bridge", "kerk": "church",
        }
        practice_fixtures.seed(self.db, [(word, meaning, f"Daar zie ik een {word}.") for word, meaning in extra.items()])
        direction = practice.Direction.TO_LEARNING
        page = library_practice.Page.WORD_TO_LEARNING
        self.quiz = self.dialog._quizzes[direction]
        self.quiz._controls.fields["count"].setValue(15)
        self.quiz._controls.fields["include_early"].setChecked(True)
        self.dialog._nav._buttons.button(page).click()
        self._wait_ready()
        previous = self.quiz.round_id
        answered = set()
        for _ in range(5):
            row = self.db.practice.current(previous)
            self.db.practice.answer(row["id"], row["correct_idx"], False, 120)
            answered.add(row["word_id"])
        self.quiz._advance()
        self.assertEqual(self.quiz._current["ordinal"], 6)
        old_rows = self.db.practice.refill_rows(direction.value)
        unanswered = {row["id"] for row in old_rows if not row["submitted"]}

        bar = self.dialog._sequence
        with mock.patch.object(self.dialog._quizzes[practice.Direction.TO_REFERENCE], "enter_sequence"):
            bar._start.click()
            bar._restart.click()
        calls = len(self.engine._provider.calls)
        self.dialog._nav._buttons.button(page).click()
        self._wait_ready()
        replacement = self.quiz.round_id
        self.assertNotEqual(replacement, previous)
        self.assertEqual(self.quiz._current["ordinal"], 1)
        new_rows = self.db.practice.refill_rows(direction.value)
        self.assertEqual(len(new_rows), 15)
        self.assertTrue(all(not row["submitted"] for row in new_rows))
        self.assertEqual({row["id"] for row in new_rows} & {row["id"] for row in old_rows}, unanswered)
        self.assertTrue(answered.isdisjoint(row["word_id"] for row in new_rows))
        self.assertEqual([len(rows) for rows, _ in self.engine._provider.calls[calls:]], [5])
        self.assertEqual(self.db.practice.summary(previous)["correct"], 5)
        self.assertEqual(practice_activity.read(self.db).answers, 5)

        self._close()
        self.dialog = self._dialog()
        self.quiz = self.dialog._quizzes[direction]
        self.dialog._nav._buttons.button(page).click()
        self._wait_ready()
        self.assertEqual(self.quiz.round_id, replacement)
        self.assertEqual(self.quiz._current["ordinal"], 1)

    def test_closing_during_generation_cancels_without_a_partial_round(self) -> None:
        """A delayed provider must not hold the window open or invent exposures; e.g. close during an API call."""

        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        generate = self.engine._provider.generate

        def blocked(rows, direction):
            """Simulate an uninterruptible HTTP segment; e.g. cancellation is checked at the next report."""

            entered.set()
            release.wait(20)
            return generate(rows, direction)

        self.engine._provider.generate = blocked
        self.dialog.show_page(False)
        deadline = time.monotonic() + 10
        while not entered.is_set() and time.monotonic() < deadline:
            QtTest.QTest.qWait(10)
        self.assertTrue(entered.is_set())
        cancelled = []
        self.quiz._task.signals.cancelled.connect(lambda: cancelled.append(True))
        self.dialog.close()
        release.set()
        deadline = time.monotonic() + 10
        while not cancelled and time.monotonic() < deadline:
            QtTest.QTest.qWait(10)
        self.assertTrue(cancelled)
        self.assertIsNone(self.db.practice.active())
        self.assertEqual(practice_stats.snapshot(self.db)["totals"]["shown"], 0)
        self.dialog = self._dialog()

    def test_progress_renders_multiple_days_and_both_directions(self) -> None:
        """Plot actual saved time series and an unanswered reverse card; e.g. visually inspect a realistic study history."""

        origin = time.time() - 6 * 86400
        for day in range(6):
            for direction in (practice.Direction.TO_REFERENCE, practice.Direction.TO_LEARNING):
                with mock.patch("lexifluent.practice_db.time.time", return_value=origin + day * 86400):
                    opts = practice.RoundOptions(direction=direction, count=4, include_early=True)
                    session = self.engine.start(opts, lambda _: None)
                    while row := self.db.practice.current(session):
                        choice = row["correct_idx"] if (row["ordinal"] + day) % 4 else (row["correct_idx"] + 1) % 3
                        self.db.practice.answer(row["id"], choice, False, 1800 + row["ordinal"] * 550)
                    self.db.practice.finish(session)
        data = practice_stats.snapshot(self.db)
        self.assertEqual(len(data["daily"]), 12)
        self.assertEqual(data["coverage"][-1]["words"], 4)
        self.assertEqual(data["totals"]["attempts"], 48)
        self.quiz = self.dialog._quizzes[practice.Direction.TO_LEARNING]
        self.quiz._controls.fields["include_early"].setChecked(True)
        self.dialog._tabs.setCurrentIndex(library_practice.Page.WORD_TO_LEARNING)
        self._wait_ready()
        self.assertNotIn(self.quiz._current["content"]["surface"], self.quiz._context.text())
        if folder := os.environ.get("LEXIFLUENT_PRACTICE_PREVIEW"):
            self.app.processEvents()
            self.assertTrue(self.dialog.grab().save(str(Path(folder) / "practice-round.png")))
        self.quiz._answers._buttons[self.quiz._current["correct_idx"]].click()
        self.assertIn(self.quiz._current["content"]["surface"], self.quiz._result.text())
        self.dialog._tabs.setCurrentIndex(library_practice.Page.PROGRESS)
        self.app.processEvents()
        overall = self.dialog._overall
        self.assertIn("100.0%", overall._latest.text())
        self.assertIn("8 graded answers · 2 practice types (75.0%)", overall._chart._hits[0][1])
        self.assertIn("Word quiz · Dutch → English · 75.0% · 4 graded answers", overall._chart._hits[0][1])
        scores, trend = overall._chart._series
        self.assertEqual([point[0] for point in trend["points"]], [point[0] for point in scores["points"]])
        self.assertIn("Smoothed trend\nEstimated from the surrounding practice days (", overall._chart._hits[-1][1])
        self.dialog._progress_tabs.setCurrentWidget(self.dialog._progress)
        self.app.processEvents()
        accuracy = self.dialog._progress._accuracy
        point, _ = accuracy._hits[0]
        pos = point.toPoint()
        move = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, point, accuracy.mapToGlobal(pos),
                                 QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton,
                                 QtCore.Qt.KeyboardModifier.NoModifier)
        self.app.sendEvent(accuracy, move)
        self.assertIn("3/4 correct (75.0%)", QtWidgets.QToolTip.text())
        QtWidgets.QToolTip.hideText()
        self.assertIn("4/4 current saved Dutch words (100.0%)", self.dialog._progress._coverage._hits[-1][1])
        self.assertEqual(self.dialog._progress._terms.rowCount(), 8)
        self.assertEqual(self.dialog._progress._rounds.rowCount(), 13)
        self.dialog._progress._terms.sortItems(5, QtCore.Qt.SortOrder.AscendingOrder)
        table = self.dialog._progress._terms
        keys = [table.item(idx, 5).data(QtCore.Qt.ItemDataRole.UserRole) for idx in range(table.rowCount())]
        self.assertEqual(keys, sorted(keys))
        if folder:
            self.assertTrue(self.dialog.grab().save(str(Path(folder) / "practice-progress.png")))
