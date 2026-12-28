"""Opt-in end-to-end tests against the installed mpv, with a fake translation provider.

Example: set LEXIFLUENT_TEST_MPV=1, then run `python -m unittest tests.test_vocabulary_mpv`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from tests import practice_fixtures

from lexifluent import library_db
from lexifluent import mpv_ipc
from lexifluent import playback
from lexifluent import vocabulary as words
from lexifluent import vocabulary_playback
from lexifluent import vocabulary_translate
from lexifluent import vocabulary_worker


class FakeTranslator(vocabulary_translate.WordTranslator):
    """Return deterministic meanings without network; e.g. validate the player and database together."""

    def __init__(self, gate: threading.Event) -> None:
        """Hold translation until mpv checks pending feedback; e.g. two clicks during one lookup."""

        super().__init__()
        self._gate = gate

    def translate(self, document: dict) -> words.Meaning:
        """Keep the gloss and explanation distinct; e.g. visually inspect accented subtitle clicks."""

        if not self._gate.wait(5):
            raise TimeoutError("mpv did not release the test translation")
        word = document["word"]
        if word in {"sta", "op"}:
            return words.Meaning("get up", "opstaan", "to get up", "verb", "", "", False, (2, 3), term_tokens=(2, 4))
        gloss, links = {"geïnteresseerd": ("interested", (2, 3)), "in": ("in", (4,)), "ben": ("am", (2,)), "get": ("get", ())}[word]
        note = "Adjective describing interest." if gloss == "interested" else ""
        return words.Meaning(gloss, word, "test gloss", "test", note, "", False, links)


class ProbeClient:
    """Capture test outcomes while using the real application message client."""

    def __init__(self, capture: vocabulary_playback.WordCapture, gate: threading.Event) -> None:
        """Coordinate actual player events with the delayed provider; e.g. inspect pending feedback."""

        self.capture = capture
        self._gate = gate
        self.results = []
        self.clicks = []

    def connected(self, send) -> None:
        """Forward the actual handshake; e.g. configure track data after pipe connection."""

        self.capture.connected(send)

    def disconnected(self) -> None:
        """Release the player callback; e.g. accepted saves still drain after Quit."""

        self.capture.disconnected()

    def receive(self, args: list[str]) -> None:
        """Observe real mouse-generated messages; e.g. no direct mock of capture submission."""

        if args and args[0] == "vocab-test-result":
            self.results.append(json.loads(args[1]))
        elif args == ["vocab-test-release"]:
            self._gate.set()
        else:
            if args and args[0] == "vocab-click":
                self.clicks.append(json.loads(args[1]))
            self.capture.receive(args)


@unittest.skipUnless(os.environ.get("LEXIFLUENT_TEST_MPV") == "1" and shutil.which("mpv") and shutil.which("ffmpeg"),
                     "set LEXIFLUENT_TEST_MPV=1 with mpv and ffmpeg installed")
class MpvVocabularyTests(unittest.TestCase):
    """Validate actual Lua rendering, native input, IPC, and SQLite at multiple cue times."""

    def test_click_resize_seek_and_restore_native_subtitles(self) -> None:
        """Persist repeated Unicode words through the real player; e.g. click then seek."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "sample.mkv"
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=0x1c2430:s=960x540:r=5:d=12", "-c:v", "libx264",
                            "-preset", "ultrafast", str(video)], check=True, creationflags=flags, timeout=15)
            nl, en = root / "sample.srt", root / "sample.en.srt"
            nl.write_text("1\n00:00:01,006 --> 00:00:06,009\n<i>Ik ben geïnteresseerd</i> in de Nederlandse taal.\n\n"
                          "2\n00:00:07,000 --> 00:00:11,000\nIk sta vroeg op.\n", encoding="utf-8")
            en.write_text("1\n00:00:01,000 --> 00:00:06,000\nI am interested in the Dutch language "
                          "and want to learn how to speak it with my friends and family.\n\n"
                          "2\n00:00:07,000 --> 00:00:11,000\nI get up early.\n", encoding="utf-8")
            prefs = playback.PlaybackPrefs.defaults()
            loaded = playback.dual_subtitle_playback_paths([en, nl], prefs, root)
            db = library_db.LibraryDb(root / "catalog.sqlite3")
            db.initialize()
            gate = threading.Event()
            service = vocabulary_worker.VocabularyService(db, FakeTranslator(gate), auditor=practice_fixtures.EmptyAuditor())
            capture = vocabulary_playback.WordCapture(service, words.Source.local(video), "nl", reference="en")
            script = capture.prepare([en, nl], loaded, prefs)
            client = ProbeClient(capture, gate)
            log = root / "mpv.log"
            driver = Path(__file__).parent / "fixtures" / "vocabulary_driver.lua"
            try:
                with mpv_ipc.MpvMonitor(client=client) as monitor:
                    cmd = ["mpv", "--no-config", "--load-scripts=no", "--osc=yes", "--audio=no",
                           "--pause=yes", "--start=2", "--keep-open=yes", "--window-minimized=yes",
                           "--hidpi-window-scale=no", "--sub-auto=no", "--sid=1", "--secondary-sid=2",
                           f"--sub-file={en}", f"--sub-file={loaded[1]}", f"--script={script}",
                           f"--script={driver}", f"--log-file={log}", monitor.mpv_option, str(video)]
                    # Xvfb can select SDL, which accepts window-scale without resizing the video.
                    if os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY") and os.name == "posix":
                        cmd.insert(1, "--vo=x11")
                    result = subprocess.run(cmd, capture_output=True, timeout=30, creationflags=flags)
                debug = "\n".join(line for line in log.read_text(encoding="utf-8").splitlines()
                                  if "[vocabulary]" in line or "vocab-click" in line or "script-binding" in line)
                self.assertEqual(result.returncode, 0, f"{client.results}\nclicks={client.clicks}\n{debug[-7000:]}")
                self.assertTrue(client.results[-1]["passed"])
                self.assertEqual(len(client.clicks), 7)
                self.assertEqual(len(db.vocab.history("en", "get")), 1)
                service.close()
                rows = {row["surface"]: row for row in db.vocab.summary()}
                self.assertEqual(rows["geïnteresseerd"]["clicks"], 2)
                self.assertEqual(rows["geïnteresseerd"]["videos"], 1)
                history = db.vocab.history("nl", "opstaan")
                self.assertEqual([event["surface"] for event in history], ["op", "sta"])
                self.assertEqual(len(history), 2)
                # The fullscreen transition may advance frames. Persist the click, not the seek target.
                self.assertAlmostEqual(client.clicks[4]["position"], 8, delta=0.25)
                for event, click in zip(reversed(history), client.clicks[4:6], strict=True):
                    self.assertEqual(event["cue_start_ms"], 7000)
                    self.assertTrue(7 <= click["position"] < 11)
                    self.assertEqual(event["position_seconds"], click["position"])
            finally:
                gate.set()
                service.close()
                if service._threads:
                    service._threads[1].join(3)
