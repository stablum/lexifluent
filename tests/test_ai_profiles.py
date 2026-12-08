"""Verify settings persistence, provider routing, and resumable hosted Whisper."""

import argparse
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import ai_http
from lexifluent import ai_profiles as profiles
from lexifluent import cli
from lexifluent import i18n
from lexifluent import library_ai_settings
from lexifluent import library_db
from lexifluent import openai_client
from lexifluent import pipeline
from lexifluent import runlog
from lexifluent import srt
from lexifluent import whisper_cloud


def _profile(provider, name="Test", key="fake-test-key"):
    """Create a profile for a request without using a live account."""

    return profiles.Profile.edited(name, provider, "a" * 32, key)


class ProfileStorageTests(unittest.TestCase):
    """Use a real SQLite catalog and stub the system vault."""

    def test_roundtrip_replaces_key_and_never_serializes_it(self):
        """A renamed profile retains selection while its key can be rotated."""

        with tempfile.TemporaryDirectory() as tmp:
            db = library_db.LibraryDb(Path(tmp) / "catalog.sqlite3")
            db.initialize()
            provider = profiles.Provider.GROQ
            first = _profile(provider)
            settings = profiles.Settings((first,), first.id, first.id, "small", "cpu")
            keys = {}
            with mock.patch.multiple(profiles.provider_credentials, put=keys.__setitem__,
                                     get=keys.__getitem__, discard=keys.pop):
                profiles.save(db, settings, {first.credential: "initial-secret"})
                edited = profiles.Profile.edited("Renamed", provider, "", "replacement-secret", previous=first)
                replacement = settings._replace(profiles=(edited,))
                profiles.save(db, replacement, {edited.credential: "replacement-secret"})
                loaded = profiles.load(db)
                self.assertEqual(loaded, replacement)
                self.assertEqual(loaded.speech.api_key(), "replacement-secret")
                self.assertNotIn(first.credential, keys)
                stored = db.setting("ai_provider_profiles", "")
                self.assertNotIn("replacement-secret", stored)
                self.assertNotIn("initial-secret", stored)
                self.assertEqual(runlog.redacted_args(argparse.Namespace(_ai_settings=loaded, source="test")),
                                 {"source": "test"})


class ProviderRequestTests(unittest.TestCase):
    """Check that the same structured prompt reaches each provider's API dialect."""

    def test_text_profile_routes_responses_and_chat(self):
        """Every text backend uses its fixed model and preserves the JSON schema."""

        schema = {"type": "object", "additionalProperties": False, "properties": {}, "required": []}
        payload = {"model": "default", "instructions": "Translate", "input": "Hallo.",
                   "text": {"format": {"type": "json_schema", "name": "cue", "schema": schema, "strict": True}}}
        for provider in (key for key, spec in profiles.SPECS.items() if spec.text_model):
            with self.subTest(provider=provider):
                profile = _profile(provider)
                settings = profiles.Settings((profile,), profile.id)
                args = argparse.Namespace(_ai_settings=settings)
                chat = provider in {profiles.Provider.GROQ, profiles.Provider.CLOUDFLARE}
                answer = '{"ok":true}'
                response = ({"choices": [{"message": {"content": answer}, "finish_reason": "stop"}],
                             "usage": {"prompt_tokens": 10}} if chat else {"output_text": answer})
                with mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"), \
                        mock.patch.object(ai_http.Request, "send", autospec=True, return_value=response) as send:
                    result = openai_client.responses_api_request(args, payload)
                req = send.call_args.args[0]
                actual = json.loads(req.body)
                self.assertEqual(actual["model"], profile.spec.text_model)
                self.assertEqual(openai_client.response_output_text(result), answer)
                if chat:
                    self.assertTrue(req.url.endswith("/v1/chat/completions"))
                    self.assertEqual(actual["messages"][-1]["content"], payload["input"])
                    if provider == profiles.Provider.CLOUDFLARE:
                        self.assertEqual(actual["response_format"], {"type": "json_object"})
                        self.assertEqual(actual["chat_template_kwargs"], {"enable_thinking": False})
                        self.assertEqual(actual["max_completion_tokens"], 4096)
                        self.assertEqual(json.loads(actual["messages"][0]["content"].rsplit("\n", 1)[1]), schema)
                        self.assertEqual(send.call_args.kwargs, {"timeout": 60, "retries": 1})
                    else:
                        self.assertEqual(actual["response_format"]["json_schema"]["schema"], schema)
                    self.assertEqual(result["usage"]["input_tokens"], 10)
                else:
                    self.assertTrue(req.url.endswith("/v1/responses"))
                    self.assertEqual(actual["text"]["format"]["schema"], schema)

    def test_cloud_pipeline_resumes_without_local_whisper(self):
        """A failed second upload preserves the first clip and never needs CUDA."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "example.mkv"
            video.touch()
            argv = ["lexifluent_cli.py", "--video-file", str(video), "--no-play",
                    "--no-transcription-review", "--no-english-for-dutch"]
            with mock.patch.object(sys, "argv", argv):
                args = cli.parse_args()
            profile = _profile(profiles.Provider.GROQ)
            args._ai_settings = profiles.Settings((profile,), speech_id=profile.id)

            def extract(_video, path, *_args):
                """Write one stable audio source revision for both attempts."""
                if not path.exists():
                    path.write_bytes(b"synthetic extracted audio")

            def clip(command):
                """Materialize a fake ffmpeg clip for the multipart body."""
                command[-1].write_bytes(b"synthetic upload")

            first = {"segments": [{"start": 2, "end": 4, "text": "Een."}]}
            second = {"segments": [{"start": 5, "end": 7, "text": "Twee."}]}
            with mock.patch.object(pipeline.media, "extract_audio", side_effect=extract), \
                    mock.patch.object(pipeline.media, "probe_duration_ms", return_value=300_000), \
                    mock.patch.object(pipeline.proc, "run", side_effect=clip), \
                    mock.patch.object(pipeline.PipelineRunner, "_ensure_whisper_ready") as local, \
                    mock.patch.object(pipeline.proc, "check_cuda") as cuda, \
                    mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"), \
                    mock.patch.object(ai_http.Request, "send", autospec=True,
                                      side_effect=[first, RuntimeError("quota"), second]) as send:
                with self.assertRaisesRegex(RuntimeError, "quota"):
                    pipeline.run_pipeline(args, {}, root, root / "ignored.log")
                self.assertEqual(len(list((root / "subtitles").glob("*.cloud-asr.json"))), 1)
                self.assertEqual(pipeline.run_pipeline(args, {}, root, root / "ignored.log"), 0)
                local.assert_not_called()
                cuda.assert_not_called()
            self.assertEqual(send.call_count, 3)
            self.assertIn(b"synthetic upload", send.call_args.args[0].body)
            self.assertFalse(list((root / "subtitles").glob("*.cloud-asr.json")))
            cues = srt.parse_srt(video.with_suffix(".srt").read_text(encoding="utf-8"))
            self.assertEqual([cue.start_ms for cue in cues], [2_000, 242_500])

    def test_cloudflare_whisper_uses_timed_native_response(self):
        """Workers AI receives base64 audio and returns seconds under result."""

        profile = _profile(profiles.Provider.CLOUDFLARE)
        document = {"success": True, "result": {"segments": [{"start": .4, "end": 1.2, "text": " Hallo. "}]}}
        with mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"):
            request = whisper_cloud._cloudflare_request(profile, "nl", b"sample audio")
        self.assertIn(f"/accounts/{profile.account_id}/ai/run/", request.url)
        payload = json.loads(request.body)
        self.assertEqual(base64.b64decode(payload["audio"]), b"sample audio")
        self.assertEqual(payload["language"], "nl")
        entries = whisper_cloud._segments(document, profile.provider)
        self.assertEqual(whisper_cloud._cues(entries, 2_000, 2_000, 5_000), [srt.SubtitleCue(2_400, 3_200, "Hallo.")])


class ProfileEditorTests(unittest.TestCase):
    """Keep the text and transcription choices independent in the native editor."""

    def test_selects_two_profiles_and_returns_to_local(self):
        """Only speech-capable profiles appear alongside Local Whisper."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        luna = _profile(profiles.Provider.FREEMODEL, "Luna access")
        groq = _profile(profiles.Provider.GROQ, "Whisper access")
        cloudflare = _profile(profiles.Provider.CLOUDFLARE, "Workers AI access")
        settings = profiles.Settings((luna, groq, cloudflare), speech_id=cloudflare.id,
                                     local_model="small", local_device="cpu")
        with mock.patch.object(profiles, "load", return_value=settings):
            dialog = library_ai_settings.ProfilesPage(mock.Mock())
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog._speech.findData(luna.id), -1)
        self.assertTrue(dialog._form.isRowVisible(dialog._speech_model))
        self.assertEqual(dialog._speech_model.text(), cloudflare.spec.speech_model)
        self.assertFalse(dialog._form.isRowVisible(dialog._model))
        self.assertFalse(dialog._form.isRowVisible(dialog._device))
        dialog._speech.setCurrentIndex(dialog._speech.findData(groq.id))
        dialog._text.setCurrentIndex(dialog._text.findData(luna.id))
        app.processEvents()
        selected, keys = dialog.values()
        self.assertEqual((selected.text, selected.speech, keys), (luna, groq, {}))
        self.assertEqual(dialog._speech_model.text(), groq.spec.speech_model)
        self.assertEqual(dialog._text_model.text(), luna.spec.text_model)
        dialog._speech.setCurrentIndex(0)
        local, _ = dialog.values()
        self.assertIsNone(local.speech)
        self.assertFalse(dialog._form.isRowVisible(dialog._speech_model))
        self.assertTrue(dialog._form.isRowVisible(dialog._model))
        self.assertTrue(dialog._form.isRowVisible(dialog._device))
        self.assertEqual((local.local_model, local.local_device), ("small", "cpu"))

    def test_compare_providers_opens_help_without_editing_profile(self):
        """Browse all available plans while preserving a name and a draft key."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        dialog = library_ai_settings._ProfileDialog(None, None)
        self.addCleanup(dialog.deleteLater)
        dialog._name.setText("My profile")
        dialog._key.setText("unsaved-test-key")
        button = next(item for item in dialog.findChildren(QtWidgets.QPushButton)
                      if item.text() == i18n.tr("Compare providers…"))
        guide = dialog.findChild(library_ai_settings._ProviderGuide)
        observed = []

        def check_guide():
            """Record the open comparison and close it without accepting the profile."""

            if guide.isVisible():
                browser = guide.findChild(QtWidgets.QTextBrowser)
                observed.append((browser.toPlainText(), browser.toHtml()))
            guide.reject()

        timer = QtCore.QTimer(dialog)
        timer.setSingleShot(True)
        timer.timeout.connect(check_guide)
        timer.start(0)
        button.click()
        timer.stop()
        app.processEvents()
        self.assertEqual(len(observed), 1)
        text, document = observed[0]
        for spec in profiles.SPECS.values():
            for value in (spec.label, spec.text_model, spec.speech_model, spec.tts_model):
                if value:
                    self.assertIn(value, text)
        self.assertEqual(document.count('href="https://'), len(profiles.SPECS))
        self.assertEqual(dialog._name.text(), "My profile")
        self.assertEqual(dialog._key.text(), "unsaved-test-key")
