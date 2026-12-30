"""Explain technical failures in everyday words, e.g. a failed name lookup as "No internet connection".

Errors stay stored in their original wording. They are explained when shown, so an old saved
error benefits too and follows the interface language.
"""

import enum
import os
import re
import textwrap
from collections.abc import Callable
from typing import NamedTuple

from lexifluent import ai_profiles
from lexifluent import i18n
from lexifluent import whisper_local
from lexifluent import youtube_schedule


class Fix(enum.Enum):
    """Name the button that starts a remedy, e.g. `Fix.SETTINGS` opens the Settings tab."""

    RETRY = i18n.mark("Try again now")
    REPAIR = i18n.mark("↻  Repair")
    SETTINGS = i18n.mark("Open Settings")
    PROVIDERS = i18n.mark("Configure AI providers…")


class Problem(NamedTuple):
    """Hold a translated explanation, e.g. for a message box or a table row."""

    title: str
    cause: str
    remedy: str
    fix: Fix | None
    stuck: bool  # Waiting cannot help, e.g. a missing program.

    def text(self) -> str:
        """Put the cause and the way out on separate lines, e.g. below the title."""

        return f"{self.cause}\n{i18n.tr('What you can do: {remedy}', remedy=self.remedy)}"

    def brief(self) -> str:
        """Leave out the cause where space is short, e.g. in the status line under a Listen button."""

        return f"{self.title}. {self.remedy}"

    def tooltip(self) -> str:
        """Wrap the lines, because Qt shows plain tooltips as wide as their text, e.g. over a table row."""

        lines = (self.title, *self.text().splitlines())
        return "\n".join(textwrap.fill(line, 90, break_on_hyphens=False) for line in lines)


class _Kind(NamedTuple):
    """Pair the wording of an error with its explanation, e.g. every kind of refused download."""

    matches: Callable[[str], object]
    title: str  # Short enough for a video's Pipeline cell.
    cause: str
    remedy: tuple[str, ...]  # Whole sentences, so that kinds can share one.
    fix: Fix | None = Fix.RETRY
    stuck: bool = False
    command: str = ""
    video: bool | None = None  # Limit wordings to videos or to other pages, e.g. "HTTP Error 404" from YouTube.


def _has(*patterns: str) -> Callable[[str], object]:
    """Recognize any of these wordings, e.g. one failure as reported by Windows and by yt-dlp."""

    return re.compile("|".join(patterns), re.IGNORECASE).search


_TOOLS = "install-tools.cmd" if os.name == "nt" else "./install.sh --install-tools"
_INSTALL = (
    i18n.mark("Close Lexifluent, double-click {command} in the project folder, then reopen the app.")
    if os.name == "nt" else
    i18n.mark("Close Lexifluent, run {command} in the project folder, then reopen the app.")
)
_UPDATER = "update.cmd" if os.name == "nt" else "./install.sh --update"
_UPDATE = (
    i18n.mark("Double-click {command} in the project folder, then open Lexifluent again.")
    if os.name == "nt" else
    i18n.mark("Run {command} in the project folder, then open Lexifluent again.")
)
_HOSTED = i18n.mark("Or select a hosted transcription service in {providers}.")
# Lexifluent works without a browser and without a Google login, so no remedy sends learners to either.
_OTHER_VIDEO = i18n.mark(
    "Choose another video. If Lexifluent keeps trying this one, stop that with “{cancel}” in the “{menu}” menu."
)
_OTHER_VOICE = i18n.mark("Choose another voice with “{voices}” on the {practice} tab.")

_YOUTUBE = _Kind(
    _has(r"HTTP Error 4(03|16|29)", "requested format is not available", "only images are available",
         "rate-limited", "too many requests"),
    i18n.mark("YouTube did not cooperate"),
    i18n.mark("YouTube did not hand over what Lexifluent asked for. This happens now and then and is not your fault."),
    (i18n.mark("Wait a while and try again. If it keeps happening, close Lexifluent and open it again, "
               "so that it can renew its download program."),), video=True,
)
_REJECTED = _Kind(
    _has("semantic review", "structured JSON", "invalid (translation |chapter )?JSON", "invalid response",
         "schema validation", "generated JSON", "did not return", "did not include output",
         r"chapter (item|segment|JSON)", r"returned \d+ (chapters|usable)", "first chapter must",
         r"translation (JSON|repair|checkpoint)", "review response"),
    i18n.mark("AI answer was not good enough"),
    i18n.mark("The answer from the AI service did not pass the quality check, so it was not used. "
              "Finished parts are saved."),
    (i18n.mark("Try again; that often helps. If it keeps failing, choose another service in {providers}."),),
)

# The first match wins. AI services come before YouTube, because both report HTTP errors, and
# specific wordings come before general ones, e.g. a missing Whisper before other Whisper failures.
_KINDS = (
    _Kind(
        _has("cloud API profile is missing", "no available voice"),
        i18n.mark("Voice is not available"),
        i18n.mark("No voice is switched on, or the account that it uses has been removed."),
        (_OTHER_VOICE,), stuck=True, video=False,
    ),
    _Kind(
        _has("voice locale must", "does not support this learning language", "no bundled Piper voice"),
        i18n.mark("Voice does not speak this language"),
        i18n.mark("This voice cannot read the language that you are learning."),
        (_OTHER_VOICE,), stuck=True, video=False,
    ),
    _Kind(
        _has("enter a voice ID"),
        i18n.mark("Voice is not set up yet"),
        i18n.mark("A voice from the internet needs an account and the code of the voice."),
        (i18n.mark("Choose an account under “{account}” and fill in “{voice}”, then try again."),),
        stuck=True, video=False,
    ),
    _Kind(
        _has("enable at least one voice"),
        i18n.mark("No voice is switched on"),
        i18n.mark("The exercises need at least one voice to read aloud."),
        (i18n.mark("Tick a voice in the list, then save again."),), stuck=True, video=False,
    ),
    _Kind(
        _has("building Zonos", "Zonos installation failed"),
        i18n.mark("Zonos could not be installed"),
        i18n.mark("Installing Zonos takes extra programs for software developers, and that did not work here."),
        (i18n.mark("Use another voice; the exercises work just as well with it. To get Zonos anyway, show the technical "
                   "details in the {trace} to someone who can help you."),), stuck=True, video=False,
    ),
    _Kind(
        _has("Piper is an optional", "ZONOS3-Mini", "(voice|Zonos file) integrity check"),
        i18n.mark("Voice is not installed"),
        i18n.mark("Files that this voice needs are missing or damaged on this computer."),
        (_OTHER_VOICE, i18n.mark("“{zonos}” in the same window adds the Zonos voices.")), stuck=True, video=False,
    ),
    _Kind(
        _has("speech synthesis", "Zonos could not finish", "listening audio", "invalid WAV", "RIFF"),
        i18n.mark("Reading aloud did not work"),
        i18n.mark("The voice could not make a recording of this text."),
        (i18n.mark("Try again. If it keeps failing, choose another voice with “{voices}” on the {practice} tab."),),
        video=False,
    ),
    _Kind(
        _has("play sound"),
        i18n.mark("Sound could not be played"),
        i18n.mark("The recording is ready, but this computer did not play it."),
        (i18n.mark("Check that a speaker or headphones are connected and that the sound is on, then try again."),),
        video=False,
    ),
    _Kind(
        _has("still being prepared", "newer preparation", "missing pronunciation recording",
             "no cached recording"),
        i18n.mark("Not ready yet"),
        i18n.mark("Lexifluent is still preparing this in the background."),
        (i18n.mark("Wait a moment, then try again."),), video=False,
    ),
    _Kind(
        _has("round has ended", "no longer available", "not been (shown|presented|opened)",
             "(question|exercise) is unavailable", "(been|was) reported", "already been opened", "no submitted answer",
             "another worker owns"),
        i18n.mark("Question is no longer open"),
        i18n.mark("This round was ended or replaced in the meantime, for example in another window. "
                  "The answers that you already gave are saved."),
        (i18n.mark("Start a new round."),), video=False,
    ),
    _Kind(
        _has("type an? (sentence|answer) of", "write an answer of", "choose one answer",
             "submit your .{0,20}(answer|sentence)"),
        i18n.mark("Answer is not complete yet"),
        i18n.mark("The answer is still empty, or it is too long."),
        (i18n.mark("Change your answer, then submit it again."),), video=False,
    ),
    _Kind(
        _has("AI providers changed in another"),
        i18n.mark("AI providers were changed elsewhere"),
        i18n.mark("Another Lexifluent window saved different AI providers in the meantime."),
        (i18n.mark("Choose Cancel to load the latest settings, then make your changes again."),), None,
        stuck=True, video=False,
    ),
    _Kind(
        _has("credential store"),
        i18n.mark("AI key could not be read or saved"),
        i18n.mark("Lexifluent keeps the keys of AI services in the password store of this computer, "
                  "but the store did not open or the key is no longer in it."),
        (i18n.mark("Restart the computer and enter the key again in {providers}."),), Fix.PROVIDERS, stuck=True,
    ),
    _Kind(
        ai_profiles.missing_text, ai_profiles.NO_TEXT_PROVIDER,
        i18n.mark("An AI service makes the translations and chapters, and none has been chosen yet."),
        (ai_profiles.SETUP,), Fix.PROVIDERS, stuck=True,
    ),
    _Kind(
        whisper_local.missing, i18n.mark("Whisper not installed"),
        i18n.mark("Whisper is the program that turns speech into subtitles, and it is not on this computer yet."),
        (_INSTALL, _HOSTED), Fix.PROVIDERS, stuck=True, command=whisper_local.INSTALL,
    ),
    _Kind(
        _has("getaddrinfo", "failed to resolve", "name resolution", "name or service not known",
             "network is unreachable", "no route to host", r"WinError 100(50|51|65)\b", r"Errno 1100[1-4]\b"),
        i18n.mark("No internet connection"),
        i18n.mark("This computer could not reach the internet."),
        (i18n.mark("Check that Wi-Fi is on or the network cable is plugged in, then try again."),),
    ),
    _Kind(
        _has("failed with HTTP 402", r"insufficient.{0,12}(quota|credit|balance|funds)",
             "exceeded your current quota"),
        i18n.mark("AI credit has run out"),
        i18n.mark("Your account at the AI service has no credit left."),
        (i18n.mark("Add credit on the website of that service, or choose another service in {providers}."),),
        Fix.PROVIDERS, stuck=True,
    ),
    _Kind(
        _has("failed with HTTP 429", "HTTP 429:", "usage limit", "rate limit", "waiting for quota"),
        i18n.mark("AI service has reached its limit"),
        i18n.mark("The AI service accepts no more work for now. Free services often have a limit per minute or per day."),
        (i18n.mark("Wait a while; a daily limit is usually gone the next day. "
                   "To continue sooner, add another service in {providers}."),),
        Fix.PROVIDERS,
    ),
    _Kind(
        _has("failed with HTTP 40[13]", "after HTTP 40[13]", "authentication failed", "API key",
             "profile is missing", "profile in the AI providers", "native Claude Code", "paid Claude login",
             "could not start Claude Code"),
        i18n.mark("AI service refused access"),
        i18n.mark("The AI service did not accept the key or account that Lexifluent uses."),
        (i18n.mark("Test the service in {providers}. If the test fails, enter a new key or choose another service."),),
        Fix.PROVIDERS, stuck=True,
    ),
    _Kind(
        _has("failed with HTTP 4(00|04|05|13|15|22)"),
        i18n.mark("AI service rejected the request"),
        i18n.mark("The chosen AI model could not handle this request, or it no longer exists."),
        (i18n.mark("Choose another model or service in {providers}, then try again."),),
        Fix.PROVIDERS, stuck=True,
    ),
    _Kind(
        _has("request failed with HTTP", "request failed after retries", "request failed:",
             "Claude Code (timed out|could not complete)", "(preparation|correction) timed out"),
        i18n.mark("AI service did not answer"),
        i18n.mark("The AI service is very busy or has a malfunction."),
        (i18n.mark("This usually passes by itself. If it takes long, choose another service in {providers}."),),
    ),
    _REJECTED,
    _REJECTED._replace(
        matches=_has("validation errors? for", "word translation", "omitted", "substituted", "contradict", "inconsistent", "uncertain",
                     "incomplete", "unverified", "evidence", "returned (missing|an? )", "generation (ID|identit)",
                     r"\b(grader|reviewer|provider|passage|correction|assessments?|review|exercise)\b.{0,60}"
                     r"\b(did not|could not|was|has|have|needs)\b"),
        video=False,
    ),
    _Kind(
        _has("cookies? database", "failed to decrypt", "unsupported (browser|keyring)"),
        i18n.mark("Browser sign-in could not be read"),
        i18n.mark("Lexifluent could not read your YouTube sign-in from the browser chosen in {settings}."),
        (i18n.mark("Leave “{cookies}” empty in {settings} and save. Lexifluent works without an account."),),
        Fix.SETTINGS, stuck=True, video=True,
    ),
    _Kind(
        _has("private video", "video is private", "members[- ]only", "join this channel",
             "available to this channel.{0,3} members", "requires (payment|purchase)", "music premium"),
        i18n.mark("Video is not public"),
        i18n.mark("Only people with permission, such as members of the channel, may watch this video."),
        (_OTHER_VIDEO,), None, stuck=True, video=True,
    ),
    # YouTube calls this "Sign in to confirm you're not a bot", but waiting can help too.
    _Kind(
        youtube_schedule.robot_check,
        i18n.mark("YouTube suspects a robot"),
        i18n.mark("YouTube suspects that a robot is using this internet connection, "
                  "so it does not hand over this video for now."),
        (i18n.mark("Wait a while and try again. If you use a VPN, switch it off first."),), video=True,
    ),
    _Kind(
        _has("sign in to", "confirm your age", "age[- ]restricted", "inappropriate for some users",
             "login required"),
        i18n.mark("Only for signed-in viewers"),
        i18n.mark("YouTube shows this only to someone who is signed in, for example because of an age limit. "
                  "Lexifluent works without an account, so this is not available here."),
        (_OTHER_VIDEO,), None, stuck=True, video=True,
    ),
    _Kind(
        _has("video is live now", "video is upcoming", "availability is unconfirmed", "replay (is still|duration)",
             "live status was checked", "shorter than expected", "live event will begin", "premieres? "),
        i18n.mark("Broadcast is not ready yet"),
        i18n.mark("This is a live broadcast or premiere. YouTube has to finish it and save the recording first."),
        (i18n.mark("Try again some time after the broadcast has ended."),), video=True,
    ),
    _YOUTUBE,
    _Kind(
        _has("video (is )?(unavailable|not available|no longer available)", "has been (removed|terminated)",
             "in your (country|location)", "account .{0,40}(terminated|closed)"),
        i18n.mark("Video not available on YouTube"),
        i18n.mark("The owner may have removed or hidden this video, or it may not be shown in your country."),
        (_OTHER_VIDEO,), None, stuck=True, video=True,
    ),
    _Kind(
        _has("HTTP Error 404", "channel .{0,40}(not exist|no longer exists)", "returned a different video",
             "YouTube (channel|video) URL", "YouTube @handle", "not a valid URL", "without an ID or title"),
        i18n.mark("Address not found on YouTube"),
        i18n.mark("YouTube found nothing at this address. It may contain a typing mistake, "
                  "or the channel or video may be gone."),
        (i18n.mark("Check the address for typing mistakes, then add it again with “{add}” on the {library} tab. "
                   "For a channel, its @name is enough."),), None, stuck=True, video=True,
    ),
    _Kind(
        _has("partial refresh"),
        i18n.mark("Channel only partly checked"),
        i18n.mark("The live broadcasts of this channel could not be checked. "
                  "Everything already in your library is still there."),
        (i18n.mark("You do not have to do anything. The next check tries again."),), None, video=True,
    ),
    _Kind(
        _has("no space left", r"Errno 28\b", r"WinError (39|112)\b", "not enough space", "disk (is )?full", "disk quota"),
        i18n.mark("Disk is full"),
        i18n.mark("There is not enough room on this computer to save the files."),
        (i18n.mark("Make room, for example by removing videos you have finished watching, then try again."),),
        stuck=True,
    ),
    _Kind(
        _has("video file (not found|is missing|was removed)", "download this video before"),
        i18n.mark("Video file is missing"),
        i18n.mark("The video is not on this computer, or no longer in the place where Lexifluent saved it."),
        (i18n.mark("Download the video again."),), stuck=True, video=True,
    ),
    _Kind(
        _has("required command not found", "(ffmpeg|ffprobe).{0,40}not (found|installed)", "psutil is required"),
        i18n.mark("A helper program is missing"),
        i18n.mark("Lexifluent needs the programs ffmpeg and mpv to prepare and play videos, and one was not found."),
        (_INSTALL,), None, stuck=True, command=_TOOLS,
    ),
    _Kind(
        _has(r"\bmpv\b"),
        i18n.mark("Video player stopped"),
        i18n.mark("The video player, mpv, could not start or closed with an error."),
        (i18n.mark("Play the video again. Does it still fail?"), _INSTALL), None, command=_TOOLS, video=True,
    ),
    _Kind(
        _has("CUDA", "out of memory"),
        i18n.mark("Graphics card not available"),
        i18n.mark("Speech recognition could not use the graphics card."),
        (i18n.mark("Restart the computer and try again."), _HOSTED),
    ),
    _Kind(
        _has("already using this output", "database is locked"),
        i18n.mark("Library is in use"),
        i18n.mark("Another Lexifluent window or task is working with this library."),
        (i18n.mark("Wait until it has finished, or close the other window, then try again."),),
    ),
    _Kind(
        _has(r"Errno 13\b", "permission denied", "access is denied", r"WinError (5|32|33)\b",
             "read-?only (file system|database)", "unable to open database", "disk I/O error"),
        i18n.mark("A file could not be used"),
        i18n.mark("Another program is using a file that Lexifluent needs, or Lexifluent may not save there."),
        (i18n.mark("Close programs that may be using it, such as a video player, then try again. "
                   "Restarting the computer can help too."),),
    ),
    _Kind(
        _has("timed? ?out", "connection.{0,30}(reset|refused|aborted|closed|interrupted)",
             r"WinError 100(5[34]|6[01])\b", "remote end closed", "incomplete ?read", r"HTTP Error 5\d\d", r"\bSSL\b"),
        i18n.mark("Connection was interrupted"),
        i18n.mark("The internet connection dropped, or the website took too long to answer."),
        (i18n.mark("This usually passes by itself. If it keeps happening, check your internet connection."),),
    ),
    _Kind(
        _has("whisper", "gap recovery"),
        i18n.mark("Speech was not recognized"),
        i18n.mark("The speech could not be turned into good subtitles, for example because of music, silence or noise."),
        (i18n.mark("Try again."), _HOSTED), video=True,
    ),
    _Kind(
        _has("subtitles (are|cannot|contain|need)", "review needs completion", "chapter plan", "empty transcript",
             "no subtitle cues", "without all requested"),
        i18n.mark("Subtitles are incomplete"),
        i18n.mark("Subtitles or chapters of this video are missing or damaged. The video itself is still there."),
        (i18n.mark("Let Lexifluent repair it. Only the missing parts are made again."),), Fix.REPAIR, video=True,
    ),
    _YOUTUBE._replace(matches=_has("yt-dlp", r"\[youtube")),
    _Kind(
        _has("requires a newer lexifluent"),
        i18n.mark("Lexifluent needs an update"),
        i18n.mark("This library was last used with a newer version of Lexifluent."),
        (_UPDATE,), None, stuck=True, command=_UPDATER, video=False,
    ),
    _Kind(
        _has("malformed", "not a database", "catalog upgrade failed"),
        i18n.mark("Library could not be read"),
        i18n.mark("The file with your words and progress may be damaged. Your videos are still there."),
        (i18n.mark("Restart the computer and try again. If it keeps failing, ask someone who can help you to put back "
                   "a backup. Lexifluent keeps recent ones in the folder “backups” of your library."),),
        stuck=True, video=False,
    ),
    _Kind(
        _has(""),
        i18n.mark("Something went wrong"),
        i18n.mark("Lexifluent ran into an unexpected problem and could not finish this."),
        (i18n.mark("Try again. If it keeps failing, show the technical details in the {trace} "
                   "to someone who can help you."),),
    ),
)


def explain(error: str, subject: str = "", *, video: bool = True) -> Problem:
    """Find the first matching kind, ignoring the video's title, e.g. one that mentions a private video.

    `video=False` is for pages without videos: there, "HTTP Error 404" says nothing about YouTube.
    """

    detail = error.replace(f" failed for {subject}: ", " failed: ", 1)
    kind = next(kind for kind in _KINDS if kind.video in (None, video) and kind.matches(detail))
    # Advice points to tabs, buttons and fields by the names that are on screen.
    names = {
        "providers": i18n.tr("AI providers"), "tab": i18n.tr("AI providers"), "role": i18n.tr("Text provider order"),
        "settings": i18n.tr("Settings"), "cookies": i18n.tr("Cookies from browser"), "trace": i18n.tr("Activity trace"),
        "practice": i18n.tr("Practice"), "voices": i18n.tr("Configure voices…").rstrip(" …"),
        "zonos": i18n.tr("Install / repair Zonos"), "account": i18n.tr("API profile"), "voice": i18n.tr("Voice ID"),
        "add": i18n.tr("Add"), "library": i18n.tr("YouTube Library"), "menu": i18n.tr("Video"),
        "cancel": i18n.tr("Cancel selected queued pipeline"), "command": kind.command,
    }
    cause, *remedy = (i18n.tr(sentence, **names) for sentence in (kind.cause, *kind.remedy))
    return Problem(i18n.tr(kind.title), cause, " ".join(remedy), kind.fix, kind.stuck)
