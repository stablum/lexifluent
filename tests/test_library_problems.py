"""Check that failures reach the user in plain words and keep their original text in the trace.

Example: `python -m unittest tests.test_library_problems`.
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

from lexifluent import i18n  # noqa: E402
from lexifluent import library_channels  # noqa: E402
from lexifluent import library_pipeline_text as pipeline_text  # noqa: E402
from lexifluent import library_problem_view as view  # noqa: E402
from lexifluent import library_problems as problems  # noqa: E402
from lexifluent import library_types as types  # noqa: E402
from lexifluent import library_widgets  # noqa: E402
from lexifluent import pipeline_progress as progress  # noqa: E402


_OFFLINE = (
    "ERROR: [youtube] aaaaaaaaaaa: Unable to download API page: HTTPSConnection(host='www.youtube.com', port=443): "
    "Failed to resolve 'www.youtube.com' ([Errno 11001] getaddrinfo failed)"
)

# Wordings seen in run logs or raised by Lexifluent, with the title each must get.
_WORDINGS = {
    "No internet connection": (_OFFLINE, "Groq request failed: [Errno 11001] getaddrinfo failed"),
    "YouTube did not cooperate": (
        "ERROR: unable to download video data: HTTP Error 403: Forbidden; ERROR: [youtube] x: Video unavailable",
        "ERROR: [youtube] x: Requested format is not available. Use --list-formats for a list",
        "yt-dlp failed with exit code 1",
    ),
    "Video not available on YouTube": ("ERROR: [youtube] x: Video unavailable. This video is not available",),
    "Video is not public": ("ERROR: [youtube] x: Private video. Sign in if you've been granted access",),
    "Browser sign-in could not be read": ("ERROR: Failed to decrypt with DPAPI",),
    "Only for signed-in viewers": (
        "ERROR: [youtube] x: Sign in to confirm your age. This video may be inappropriate for some users.",
    ),
    "YouTube suspects a robot": (
        "ERROR: [youtube] x: Sign in to confirm you\u2019re not a bot. Use --cookies-from-browser or --cookies for the "
        "authentication. See  https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp  for how to "
        "manually pass cookies",
    ),
    "Broadcast is not ready yet": ("Video is live now; wait for the broadcast to end", "ERROR: Premieres in 3 hours"),
    "Address not found on YouTube": ("ERROR: [youtube:tab] @x: Unable to download API page: HTTP Error 404: Not Found",),
    "Channel only partly checked": ("Partial refresh: Streams could not be checked; history preserved",),
    "Connection was interrupted": ("<urlopen error [WinError 10060] Een verbindingspoging is mislukt>",),
    "No AI text provider configured": ("Translation failed: OPENAI_API_KEY is not set.",),
    "AI service refused access": (
        "OpenAI request failed with HTTP 401: Incorrect API key", "AI providers temporarily unavailable after HTTP 403.",
    ),
    "AI credit has run out": ("OpenAI request failed with HTTP 429: insufficient_quota",),
    "AI service has reached its limit": (
        "Groq request failed with HTTP 429: Rate limit reached. Upgrade at https://groq.example/settings/billing",
        "All selected AI providers are waiting for quota or rate limits to reset.",
    ),
    "AI service rejected the request": ("OpenRouter request failed with HTTP 400: invalid JSON schema",),
    "AI service did not answer": ("Groq request failed with HTTP 503: down", "Groq request failed: timed out"),
    "AI answer was not good enough": ("Subtitle semantic review still failed for chunk 1/3, after 2 corrections.",),
    "Whisper not installed": ("Local Whisper for CUDA is not installed. Run install-whisper.cmd",),
    "Speech was not recognized": ("Whisper finished, but its subtitles are missing: C:/x.srt",),
    "Subtitles are incomplete": (
        "Dutch subtitles contain a repeated speech-recognition loop", "chapter plan needs regeneration",
        "transcription review needs completion", "English subtitles need regeneration",
    ),
    "Video file is missing": ("video file is missing",),
    "Disk is full": ("ERROR: unable to write data: [Errno 28] No space left on device",),
    "A file could not be used": ("[Errno 13] Permission denied: 'C:\\Windows\\system32\\tmp.tmp'",),
    "A helper program is missing": ("required command not found: ffmpeg", "required command not found: mpv"),
    "Video player stopped": ("command failed with exit code 2: C:\\mpv\\mpv.exe",),
    "Graphics card not available": ("CUDA is not visible to PyTorch. Check the NVIDIA driver",),
    "Library is in use": ("Another process is already using this output root",),
    "Something went wrong": ("name 'srt' is not defined", ""),
}

# The same for pages without videos, such as Vocabulary, Practice and AI providers.
_PAGE_WORDINGS = {
    "No internet connection": ("Groq request failed: [Errno 11001] getaddrinfo failed",),
    "Connection was interrupted": ("The read operation timed out",),
    "AI service refused access": ("OpenAI request failed with HTTP 401: Incorrect API key",),
    "AI service did not answer": (
        "Groq request failed with HTTP 503: down", "Exercise preparation timed out. Approved questions are saved.",
        "Correction timed out. Your answer is saved.",
    ),
    "AI answer was not good enough": (
        "OpenAI returned invalid structured JSON.", "2 validation errors for Grade\nscore\n  Field required",
        "The grader quoted text absent from your answer. The reviewer did not confirm it",
        "word translation needs a meaning, lemma, and ambiguity flag",
    ),
    "AI providers were changed elsewhere": ("AI providers changed in another language pair.",),
    "AI key could not be read or saved": ("Could not read the API key. Unlock your system credential store.",),
    "Voice is not available": (
        "No available voice is selected.", "The selected cloud API profile is missing. Update the voice in Configure voices.",
    ),
    "Voice does not speak this language": ("No bundled Piper voice for 'xx'. Choose another engine in Configure voices.",),
    "Voice is not set up yet": ("Choose an API profile and enter a voice ID.",),
    "No voice is switched on": ("Enable at least one voice",),
    "Zonos could not be installed": ("Zonos installation failed (exit 1)",),
    "Voice is not installed": ("Piper is an optional engine. Install the Piper extra or choose a cloud voice.",),
    "Reading aloud did not work": ("Speech synthesis failed", "file does not start with RIFF id"),
    "Sound could not be played": ("Failed to play sound",),
    "Not ready yet": ("Missing pronunciation recording", "No cached recording is ready for this text."),
    "Question is no longer open": ("This practice round has ended", "This question has been reported"),
    "Answer is not complete yet": ("Type a sentence of at most 2,000 characters", "Choose one answer."),
    "Disk is full": ("[Errno 28] No space left on device", "database or disk is full"),
    "Library is in use": ("database is locked",),
    "A file could not be used": ("attempt to write a readonly database", "unable to open database file"),
    "Lexifluent needs an update": ("This catalog requires a newer lexifluent version",),
    "Library could not be read": ("database disk image is malformed", "file is not a database"),
    "Something went wrong": ("HTTP Error 404: Not Found", "'NoneType' object has no attribute 'id'", ""),
}


class _Window(view.ProblemActionsMixin, QtWidgets.QMainWindow):
    """Stand in for the main window around a page, recording what its buttons open."""

    def __init__(self) -> None:
        """Replace the tabs and the trace by mocks, e.g. to read what was logged."""

        super().__init__()
        self._ui = mock.Mock()
        self._busy = False
        self.show_trace = mock.Mock()
        self._show_settings = mock.Mock()
        self._show_ai_providers = mock.Mock()
        self._download_selected = mock.Mock()
        self._selected_record = mock.Mock(return_value=None)

    def logged(self) -> str:
        """Join the trace lines, e.g. to find an original error in them."""

        return "\n".join(call.args[0] for call in self._ui.trace.append_message.call_args_list)


class ProblemTests(unittest.TestCase):
    """Verify the wording table without a window, e.g. for errors saved by an older version."""

    def test_known_wordings(self) -> None:
        """Give each real error its own explanation, e.g. a full disk is not blamed on YouTube."""

        for video, wordings in ((True, _WORDINGS), (False, _PAGE_WORDINGS)):
            for title, errors in wordings.items():
                for error in errors:
                    with self.subTest(video=video, error=error):
                        self.assertEqual(problems.explain(error, video=video).title, title)

    def test_title_of_the_video_is_ignored(self) -> None:
        """Explain the failure instead of the subject, e.g. of a video about private videos."""

        title = "Private video: Sign in to YouTube"
        problem = problems.explain(f"Download failed for {title}: {_OFFLINE}", title)
        self.assertEqual(problem.title, "No internet connection")
        self.assertEqual(problems.explain(f"Download failed for {title}: odd", title).title, "Something went wrong")

    def test_remedies_stay_inside_the_app(self) -> None:
        """Never send learners to a browser, YouTube's website or a sign-in, e.g. for an age limit."""

        for kind in problems._KINDS:
            with self.subTest(title=kind.title):
                self.assertNotRegex(" ".join(kind.remedy), "(?i)browser|firefox|sign in|on YouTube")
        remedy = problems.explain("ERROR: [youtube] x: Sign in to confirm your age").remedy
        self.assertIn("“Cancel selected queued pipeline” in the “Video” menu", remedy)
        remedy = problems.explain("ERROR: [youtube:tab] @x: HTTP Error 404: Not Found").remedy
        self.assertIn("“Add” on the YouTube Library tab", remedy)

    def test_every_language_is_complete(self) -> None:
        """Translate each kind with real tab names and without technical text, e.g. in Dutch."""

        self.addCleanup(i18n.configure, i18n.language())
        for code in i18n.LANGUAGES:
            i18n.configure(code)
            for video, wordings in ((True, _WORDINGS), (False, _PAGE_WORDINGS)):
                for errors in wordings.values():
                    with self.subTest(code=code, error=errors[0]):
                        text = problems.explain(errors[0], video=video).tooltip()
                        self.assertNotRegex(text, r"[{}]|Errno|HTTP|ERROR|yt-dlp|JSON|database")
        i18n.configure("nl")
        self.assertIn("AI-providers", problems.explain("Groq request failed with HTTP 401: no").remedy)
        self.assertIn("“Stemmen instellen” op het tabblad Oefenen",
                      problems.explain("Speech synthesis failed", video=False).brief())

    def test_row_keeps_the_retry_clock_only_if_waiting_can_help(self) -> None:
        """Name the problem in a failed row or when the user must act, e.g. sign in first."""

        retry = progress.make("aaaaaaaaaaa", progress.Stage.INTERRUPTED, 0.03, "Retry at Mon 15:42")
        failed = progress.make("aaaaaaaaaaa", progress.Stage.FAILED, 0.0, f"Failed · {_OFFLINE}")
        offline = problems.explain(_OFFLINE)
        self.assertEqual(pipeline_text.status(retry, offline).label, "Retry at Mon 15:42")
        self.assertEqual(pipeline_text.status(retry).label, "Retry at Mon 15:42")
        self.assertEqual(pipeline_text.status(failed).label, "No internet connection")
        sign_in = problems.explain("Sign in to confirm your age")
        self.assertEqual(pipeline_text.status(retry, sign_in).label, "Only for signed-in viewers")
        robot = problems.explain("Sign in to confirm you're not a bot")
        self.assertEqual(pipeline_text.status(retry, robot).label, "Retry at Mon 15:42")
        self.assertNotRegex(robot.text(), "(?i)sign in|cookies|browser")
        tip = pipeline_text.tooltip(retry, offline, retry)
        self.assertIn("Mon 15:42", tip)
        self.assertIn("Wi-Fi", tip)
        self.assertNotIn("getaddrinfo", tip)


class ProblemViewTests(unittest.TestCase):
    """Verify the native card and trace link without showing a window."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the single QApplication required by widget construction."""

        cls._app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_card_offers_the_remedy_and_the_original_error(self) -> None:
        """Follow one video from a failure through a new attempt, e.g. after Wi-Fi returned."""

        window = _Window()
        card = view.ProblemCard()
        window.setCentralWidget(card)
        self.assertTrue(card.isHidden())
        card.set_error(_OFFLINE, "Example")
        card.set_job(False, 1_800_000_000)
        self.assertFalse(card.isHidden())
        self.assertEqual(card.title.text(), "No internet connection")
        self.assertIn("by itself", card.advice.text())
        self.assertNotIn("getaddrinfo", card.advice.text())
        card.fix.click()
        card.details.click()
        window._download_selected.assert_called_once_with(force_live_check=False)
        window.show_trace.assert_called_once_with(_OFFLINE, "Example")
        card.set_job(True)
        self.assertTrue(card.isHidden())
        card.set_job(False)
        self.assertNotIn("by itself", card.advice.text())
        card.set_error("required command not found: ffmpeg")
        self.assertTrue(card.fix.isHidden())
        card.set_error(None)
        self.assertTrue(card.isHidden())
        self.assertEqual(card.advice.text(), "")

    def test_card_on_a_page_without_videos(self) -> None:
        """Leave trying again to the page and offer only tabs, e.g. AI providers for a refused key."""

        window = _Window()
        card = view.ProblemCard(video=False)
        window.setCentralWidget(card)
        card.report("Could not prepare this round", _PAGE_WORDINGS["No internet connection"][0], "Traceback: example")
        self.assertEqual(card.title.text(), "No internet connection")
        self.assertTrue(card.fix.isHidden())
        self.assertFalse(card.details.isHidden())
        self.assertIn("✗ Could not prepare this round · Groq request failed", window.logged())
        self.assertIn("Traceback: example", window.logged())
        card.set_error("Groq request failed with HTTP 401: no")
        self.assertFalse(card.fix.isHidden())
        card.fix.click()
        window._show_ai_providers.assert_called_once_with()

    def test_line_and_box_find_the_window(self) -> None:
        """Log a page's failure, and keep the original text reachable from a page, a dialog and at startup."""

        window = _Window()
        page = QtWidgets.QWidget()
        window.setCentralWidget(page)
        error = "Groq request failed with HTTP 401: no"
        line = view.line(page, "Could not save the settings.", "[Errno 28] No space left on device")
        self.assertTrue(line.startswith("Could not save the settings. Disk is full. Make room"))
        self.assertIn("Errno 28", window.logged())

        with mock.patch.object(QtWidgets.QMessageBox, "open") as opened:
            problem = view.warn(page, "Could not save", error)
        opened.assert_called_once_with()
        self.assertEqual(problem.title, "AI service refused access")
        self.assertIn("HTTP 401", window.logged())

        box = view.box(page, "Could not save", error, problem)
        buttons = {button.text(): button for button in box.buttons()}
        self.assertNotIn("HTTP", box.text() + box.informativeText())
        self.assertEqual(box.detailedText(), "")
        buttons["Technical details"].click()
        window.show_trace.assert_called_once_with(error, "Could not save")
        buttons["Configure AI providers…"].click()
        window._show_ai_providers.assert_called_once_with()
        for owner in (QtWidgets.QDialog(window), None):
            with self.subTest(owner=owner):
                self.assertEqual(view.box(owner, "Could not save", error, problem).detailedText(), error)

    def test_trace_reveals_new_and_saved_errors(self) -> None:
        """Select the logged line, or log an error again whose trace was lost in a restart."""

        window = QtWidgets.QMainWindow()
        trace = library_widgets.ActivityTrace(window)
        trace.append_message("✗ Starting download… · Download failed for Example: first\nsecond line")
        trace.append_message("Traceback\nRuntimeError: Download failed for Example: first")
        trace.reveal("Download failed for Example: first\nsecond line", "Example")
        selected = trace.page.output.textCursor().selectedText()
        self.assertIn("✗ Starting download…", selected)
        self.assertNotIn("Traceback", selected)
        before = trace.page.output.document().blockCount()
        for _ in range(2):
            trace.reveal("Saved yesterday\n\nwith detail\n", "Other video")
            self.assertIn("✗ Other video · Error saved earlier · Saved yesterday",
                          trace.page.output.textCursor().selectedText())
        self.assertEqual(trace.page.output.document().blockCount(), before + 2)

    def test_channel_tooltip(self) -> None:
        """Explain a failed check beside the channel, e.g. after its address changed."""

        channels = library_channels.ChannelList()
        channel = mock.Mock(spec=types.Channel, channel_id=1, title="Example", url="https://youtube.com/@x",
                            pinned=False, auto_download=False, last_error=_OFFLINE)
        channels.add_channel(channel)
        tip = channels.item(0).data(QtCore.Qt.ItemDataRole.ToolTipRole)
        self.assertIn("No internet connection", tip)
        self.assertNotIn("getaddrinfo", tip)


if __name__ == "__main__":
    unittest.main()
