"""Verify settings persistence, provider routing, and resumable hosted Whisper."""

import argparse
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore
from PySide6 import QtWidgets

from lexifluent import ai_http
from lexifluent import ai_profiles as profiles
from lexifluent import claude_code
from lexifluent import cli
from lexifluent import i18n
from lexifluent import library_ai_settings
from lexifluent import library_db
from lexifluent import openai_client
from lexifluent import pipeline
from lexifluent import provider_credentials
from lexifluent import runlog
from lexifluent import srt
from lexifluent import translation_review
from lexifluent import whisper_cloud


def _profile(provider, name="Test", key="fake-test-key"):
    """Create a profile for a request without using a live account."""

    return profiles.Profile.edited(name, provider, "a" * 32, key)


class ProfileStorageTests(unittest.TestCase):
    """Use a real SQLite catalog and stub the system vault."""

    def test_vault_names_across_upgrades(self):
        """Read an older profile without moving it, then replace its key under the current name."""
        old, current = "yt-whisper-subs AI profiles", "lexifluent AI profiles"
        vault = mock.Mock()
        self.enterContext(mock.patch.dict(sys.modules, keyring=vault))
        vault.get_password.side_effect = [None, "existing", "replacement"]
        self.assertEqual(provider_credentials.get("original"), "existing")
        vault.set_password.assert_not_called()
        vault.delete_password.assert_not_called()
        provider_credentials.put("new", "replacement")
        vault.set_password.assert_called_once_with(current, "new", "replacement")
        self.assertEqual(provider_credentials.get("new"), "replacement")
        self.assertEqual(vault.get_password.call_args_list, [
            mock.call(current, "original"), mock.call(old, "original"), mock.call(current, "new"),
        ])
        vault.delete_password.side_effect = [RuntimeError("missing"), None]
        provider_credentials.discard("original")
        self.assertEqual(vault.delete_password.call_args_list, [
            mock.call(current, "original"), mock.call(old, "original"),
        ])

    def test_locked_vault_is_not_a_missing_key(self):
        """A locked vault should fail immediately instead of trying an older credential."""
        vault = mock.Mock()
        self.enterContext(mock.patch.dict(sys.modules, keyring=vault))
        vault.get_password.side_effect = RuntimeError("locked")
        with self.assertRaisesRegex(RuntimeError, "Unlock"):
            provider_credentials.get("reference")
        vault.get_password.assert_called_once_with("lexifluent AI profiles", "reference")

    def test_text_setup_and_env_fallback(self):
        """A missing fallback points to the text role while a configured key still works."""

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ):
            os.environ.pop("OPENAI_API_KEY", None)
            path = Path(tmp) / ".env"
            args = argparse.Namespace(openai_env_file=path, library_ai=True)
            with self.assertRaises(RuntimeError) as caught:
                openai_client.api_key(args)
            message = str(caught.exception)
            self.assertIn("AI providers", message)
            self.assertIn("Text provider order", message)
            self.assertNotIn("OPENAI_API_KEY", message)
            self.assertFalse(profiles.missing_text("OpenAI authentication failed (HTTP 401)"))
            path.write_text('# example\nexport OPENAI_API_KEY="test-value"\n', encoding="utf-8-sig")
            self.assertEqual(openai_client.api_key(args), "test-value")
            self.assertNotIn("OPENAI_API_KEY", os.environ)
            os.environ["OPENAI_API_KEY"] = "override"
            self.assertEqual(openai_client.api_key(args), "override")

    def test_roundtrip_replaces_key_and_never_serializes_it(self):
        """A renamed profile retains selection while its key can be rotated."""

        with tempfile.TemporaryDirectory() as tmp:
            db = library_db.LibraryDb(Path(tmp) / "catalog.sqlite3")
            db.initialize()
            provider = profiles.Provider.GROQ
            first = _profile(provider)
            settings = profiles.Settings((first,), (first.id,), first.id, "small", "cpu")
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

        schema = {"type": "object", "additionalProperties": False,
                  "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
        payload = {"model": "default", "instructions": "Translate", "input": "Hallo.",
                   "text": {"format": {"type": "json_schema", "name": "cue", "schema": schema, "strict": True}}}
        for provider in (key for key, spec in profiles.SPECS.items() if spec.text_model and spec.requires_key):
            with self.subTest(provider=provider):
                profile = _profile(provider)
                settings = profiles.Settings((profile,), (profile.id,))
                args = argparse.Namespace(_ai_settings=settings)
                chat = provider not in {profiles.Provider.OPENAI, profiles.Provider.FREEMODEL}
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
                if provider == profiles.Provider.SAMBANOVA:
                    self.assertEqual(req.url, "https://api.sambanova.ai/v1/chat/completions")
                    self.assertEqual(actual["model"], "gpt-oss-120b")
                    self.assertNotIn("reasoning_effort", actual)
                if provider == profiles.Provider.OPENROUTER:
                    self.assertEqual(req.url, "https://openrouter.ai/api/v1/chat/completions")
                    self.assertEqual(actual["model"], "z-ai/glm-5.3:free")
                    self.assertTrue(actual["provider"]["require_parameters"])
                if chat:
                    version = "v4" if provider == profiles.Provider.ZAI else "v1"
                    self.assertTrue(req.url.endswith(f"/{version}/chat/completions"))
                    self.assertEqual(actual["messages"][-1]["content"], payload["input"])
                    if provider == profiles.Provider.CLOUDFLARE:
                        self.assertEqual(actual["response_format"], {"type": "json_schema", "json_schema": {
                            "name": "cue", "strict": True, "schema": schema,
                        }})
                        self.assertEqual(actual["chat_template_kwargs"], {"enable_thinking": False})
                        self.assertEqual(actual["max_completion_tokens"], 4096)
                        self.assertEqual(send.call_args.kwargs, {"timeout": 60, "retries": 0})
                    elif provider in profiles.PROMPT_JSON:
                        if provider == profiles.Provider.ZAI:
                            self.assertEqual(actual["thinking"], {"type": "disabled"})
                        else:
                            region = "ai" if provider == profiles.Provider.MODELSCOPE_AI else "cn"
                            self.assertEqual(req.url, f"https://api-inference.modelscope.{region}/v1/chat/completions")
                        self.assertNotIn("response_format", actual)
                        self.assertNotIn("reasoning_effort", actual)
                        self.assertIn(json.dumps(schema), actual["messages"][0]["content"])
                    else:
                        self.assertEqual(actual["response_format"]["json_schema"]["schema"], schema)
                    self.assertEqual(result["usage"]["input_tokens"], 10)
                else:
                    self.assertTrue(req.url.endswith("/v1/responses"))
                    self.assertEqual(actual["text"]["format"]["schema"], schema)

    def test_claude_subscription_routes_structured_text_without_a_key(self):
        """Drive Haiku with native CLI auth and validate the original cue schema."""

        schema = {
            "type": "object", "additionalProperties": False, "required": ["cues"],
            "properties": {"cues": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}},
        }
        payload = {"model": "default", "instructions": "Translate", "input": "Hallo. Dag.",
                   "text": {"format": {"type": "json_schema", "schema": schema}}}
        profile = _profile(profiles.Provider.CLAUDE, key="")._replace(effort="high")
        settings = profiles.Settings((profile,), (profile.id,))
        args = argparse.Namespace(_ai_settings=settings)
        auth = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "pro"}
        response = {"subtype": "success", "structured_output": {"cues": ["Hello.", "Bye."]},
                    "usage": {"input_tokens": 10, "cache_read_input_tokens": 3, "output_tokens": 5}}
        with tempfile.TemporaryDirectory() as tmp:
            db = library_db.LibraryDb(Path(tmp) / "catalog.sqlite3")
            db.initialize()
            with mock.patch.object(profiles.provider_credentials, "put") as put:
                profiles.save(db, settings, {})
                self.assertEqual(profiles.load(db).chain()[0], profile)
                put.assert_not_called()
            executable = Path(tmp) / "claude"
            executable.touch()
            with mock.patch.object(claude_code.shutil, "which", return_value=str(executable)), \
                    mock.patch.object(claude_code, "_run", side_effect=[(0, auth), (0, response)]) as run:
                result = openai_client.responses_api_request(args, payload)
            self.assertEqual(json.loads(result["output_text"]), response["structured_output"])
            self.assertEqual(result["usage"]["input_tokens"], 13)
            self.assertEqual(run.call_args_list[0].args[0][1:], ["auth", "status"])
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[cmd.index("--model") + 1], "claude-haiku-5-5")
            self.assertEqual(cmd[cmd.index("--effort") + 1], "high")
            self.assertEqual(cmd[cmd.index("--tools") + 1], "")
            self.assertEqual(run.call_args.kwargs["prompt"], payload["input"])
            grammar = json.loads(cmd[cmd.index("--json-schema") + 1])
            self.assertEqual(grammar["properties"]["cues"]["minItems"], 1)

            response["structured_output"] = {"cues": ["Hello."]}
            with mock.patch.object(claude_code.shutil, "which", return_value=str(executable)), \
                    mock.patch.object(claude_code, "_run", side_effect=[(0, auth), (0, response)]), \
                    self.assertRaises(openai_client.StructuredOutputError):
                openai_client.responses_api_request(args, payload)

    def test_claude_subscription_rejects_api_billing(self):
        """Reject a CLI signed in to Console before it receives any subtitle text."""

        profile = _profile(profiles.Provider.CLAUDE, key="")
        args = argparse.Namespace(_ai_settings=profiles.Settings((profile,), (profile.id,)))
        auth = {"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty"}
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / "claude"
            executable.touch()
            with mock.patch.object(claude_code.shutil, "which", return_value=str(executable)), \
                    mock.patch.object(claude_code, "_run", return_value=(0, auth)) as run, \
                    self.assertRaisesRegex(ai_http.RequestError, "claude auth login"):
                openai_client.responses_api_request(args, {"input": "Hallo."})
            run.assert_called_once()

    def test_cloudflare_retries_invalid_schema_through_one_named_result(self):
        """A syntactically valid but incomplete review must pass the same contract on retry."""

        profile = _profile(profiles.Provider.CLOUDFLARE)
        args = argparse.Namespace(_ai_settings=profiles.Settings((profile,), (profile.id,)))
        fmt = translation_review.review_format([5, 6])
        indexes = fmt["schema"]["properties"]["reviewed_indexes"]
        fmt["schema"]["$defs"] = {"CueIndex": indexes["items"]}
        indexes["items"] = {"$ref": "#/$defs/CueIndex"}
        payload = {"model": "default", "input": "Review", "text": {"format": fmt}}
        incomplete = {"choices": [{"message": {"content": '{"reviewed_indexes":[5,5],"issues":[]}'},
                                   "finish_reason": "stop"}]}
        answer = '{"reviewed_indexes":[5,6],"issues":[]}'
        tool = {"type": "function", "function": {"name": fmt["name"], "arguments": answer}}
        complete = {"choices": [{"message": {"content": None, "tool_calls": [tool]}, "finish_reason": "tool_calls"}]}
        with (
            mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"),
            mock.patch.object(ai_http.Request, "send", autospec=True, side_effect=[incomplete, complete]) as send,
        ):
            result = openai_client.responses_api_request(args, payload)

        self.assertEqual(openai_client.response_output_text(result), answer)
        self.assertEqual(send.call_count, 2)
        first, second = [json.loads(call.args[0].body) for call in send.call_args_list]
        self.assertEqual(first["model"], second["model"])
        self.assertEqual(second["tool_choice"]["function"]["name"], fmt["name"])
        remote = second["tools"][0]["function"]["parameters"]
        self.assertEqual(first["response_format"]["json_schema"]["schema"], remote)
        self.assertNotIn("$defs", remote)
        self.assertNotIn("uniqueItems", remote["properties"]["reviewed_indexes"])
        self.assertTrue(indexes["uniqueItems"])
        self.assertEqual(indexes["items"], {"$ref": "#/$defs/CueIndex"})
        self.assertEqual(remote["properties"]["reviewed_indexes"]["items"]["enum"], [5, 6])
        self.assertNotIn("response_format", second)
        self.assertEqual([call.kwargs["retries"] for call in send.call_args_list], [0, 0])

    def test_cloudflare_can_start_with_a_named_result(self):
        """Use one call for a valid function reply and one schema retry for incomplete coverage."""

        profile = _profile(profiles.Provider.CLOUDFLARE)
        args = argparse.Namespace(_ai_settings=profiles.Settings((profile,), (profile.id,)))
        fmt = translation_review.review_format([5, 6]) | {"prefer_function": True}
        payload = {"model": "default", "input": "Review", "text": {"format": fmt}}
        answer = '{"reviewed_indexes":[5,6],"issues":[]}'
        native = {"choices": [{"message": {"content": answer}, "finish_reason": "stop"}]}
        for valid in (True, False):
            output = answer if valid else '{"reviewed_indexes":[5,5],"issues":[]}'
            tool = {"type": "function", "function": {"name": fmt["name"], "arguments": output}}
            named = {"choices": [{"message": {"tool_calls": [tool]}, "finish_reason": "tool_calls"}]}
            with (
                self.subTest(valid=valid),
                mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"),
                mock.patch.object(ai_http.Request, "send", autospec=True, side_effect=[named, native]) as send,
            ):
                result = openai_client.responses_api_request(args, payload)
                self.assertEqual(openai_client.response_output_text(result), answer)
                self.assertEqual(send.call_count, 1 if valid else 2)
                first = json.loads(send.call_args_list[0].args[0].body)
                self.assertEqual(first["tool_choice"]["function"]["name"], fmt["name"])
                if not valid:
                    retry = json.loads(send.call_args_list[1].args[0].body)
                    self.assertEqual(retry["response_format"]["type"], "json_schema")

    def test_cloudflare_quiz_cue_grammar_keeps_local_bounds(self):
        """A grammar-safe cue still rejects a newline or 81 characters after a function response."""
        from lexifluent import practice

        import jsonschema

        schema = practice.WordDraft.model_json_schema()
        cue = schema["properties"]["cue"]
        wire = openai_client._cloudflare_grammar(schema)["properties"]["cue"]
        self.assertEqual(wire["pattern"], cue["pattern"])
        self.assertNotIn("maxLength", wire)
        self.assertEqual(cue["maxLength"], 80)
        for value in ("a" * 81, "two\nlines"):
            validator = jsonschema.Draft202012Validator(cue)
            with self.assertRaises(openai_client.StructuredOutputError):
                openai_client._validate_cloudflare_result({"output_text": json.dumps(value)}, validator)

    def test_cloudflare_grammar_failure_retries_in_json_object_mode(self):
        """Recover from error 8007 while rejecting invalid JSON even if Cloudflare accepts the request."""

        profile = _profile(profiles.Provider.CLOUDFLARE)
        args = argparse.Namespace(_ai_settings=profiles.Settings((profile,), (profile.id,)))
        fmt = translation_review.review_format([5, 6])
        payload = {"model": "default", "instructions": "Review both cues", "input": "Review", "text": {"format": fmt}}
        error = ai_http.RequestError("8007: Failed to compile JSON grammar: Cannot find field $defs", status=400)
        for valid, indexes in ((True, [5, 6]), (False, [5, 5])):
            answer = json.dumps({"reviewed_indexes": indexes, "issues": []})
            reply = {"choices": [{"message": {"content": answer}, "finish_reason": "stop"}]}
            with (
                self.subTest(valid=valid),
                mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"),
                mock.patch.object(ai_http.Request, "send", autospec=True, side_effect=[error, reply]) as send,
            ):
                if valid:
                    result = openai_client.responses_api_request(args, payload)
                    self.assertEqual(result["output_text"], answer)
                else:
                    with self.assertRaisesRegex(openai_client.StructuredOutputError, "uniqueItems"):
                        openai_client.responses_api_request(args, payload)
                self.assertEqual(send.call_count, 2)
                retry = json.loads(send.call_args.args[0].body)
                self.assertEqual(retry["response_format"], {"type": "json_object"})
                self.assertEqual(retry["messages"][-1]["content"], "Review")
                hint = retry["messages"][0]["content"]
                self.assertTrue(hint.startswith("Review both cues\n"))
                self.assertEqual(json.loads(hint.splitlines()[-1]), fmt["schema"])

    def test_cloudflare_quota_and_auth_failures_do_not_trigger_format_retry(self):
        """A different response envelope cannot restore quota or credentials."""

        profile = _profile(profiles.Provider.CLOUDFLARE)
        args = argparse.Namespace(_ai_settings=profiles.Settings((profile,), (profile.id,)))
        payload = {"model": "default", "input": "Review",
                   "text": {"format": translation_review.review_format([1])}}
        for status in (401, 403, 429):
            with (
                self.subTest(status=status),
                mock.patch.object(profiles.provider_credentials, "get", return_value="fake-test-key"),
                mock.patch.object(ai_http.Request, "send", autospec=True,
                                  side_effect=ai_http.RequestError("refused", status=status)) as send,
                self.assertRaisesRegex(ai_http.RequestError, "refused"),
            ):
                try:
                    openai_client.responses_api_request(args, payload)
                finally:
                    send.assert_called_once()

    def test_cloud_clip_overlap_stitches_only_matching_audio(self):
        """Keep the repeated phrase once at a seam, while preserving honest repetition."""

        first = srt.SubtitleCue(477_380, 482_480, "does make a big difference and then we get that milder")
        second = srt.SubtitleCue(477_500, 483_080, "make a big difference and then we get that milder Atlantic")
        following = srt.SubtitleCue(483_080, 488_220, "flow coming in")
        expected = srt.SubtitleCue(477_380, 483_080, "does make a big difference and then we get that milder Atlantic")
        self.assertEqual(whisper_cloud._join_clips([[first], [second, following]]), [expected, following])
        self.assertEqual(whisper_cloud._join_clips([[first, second]]), [first, second])
        separate = second._replace(start_ms=483_000, end_ms=488_000)
        self.assertEqual(whisper_cloud._join_clips([[first], [separate]]), [first, separate])
        different = second._replace(text="Different words with overlapping timing.")
        self.assertEqual(whisper_cloud._join_clips([[first], [different]]), [first, different])

    def test_cloud_pipeline_resumes_without_local_whisper(self):
        """A failed second upload preserves the first clip and never needs CUDA."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "example.mkv"
            video.touch()
            argv = ["lexifluent_cli.py", "--video-file", str(video), "--no-play",
                    "--no-transcription-review", "--no-reference-subs"]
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

            intro = " ".join((
                "It is Tuesday, the eighth of December. I'm meteorologist Brian Shields here in Europe.",
                "We are watching a change as winter begins, with some above average temperatures.",
                "We are tracking the influence from El Nino, as well as snow and rain on the move.",
                "We have a lot to cover about the temperatures as we work our way toward Christmas.",
                "We are going to cover all of that in the video. Now let's take a look at the setup.",
            ))
            first = {"segments": [{"start": 2, "end": 30.96, "text": intro}]}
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
            self.assertEqual(cues[0].start_ms, 2_000)
            self.assertEqual(cues[-1].start_ms, 242_500)
            opening = cues[:-1]
            self.assertGreater(len(opening), 1)
            self.assertEqual(" ".join(cue.text for cue in opening), intro)
            self.assertEqual(opening[-1].end_ms, 35_960)  # Includes the configured gap extension.
            for left, right in zip(opening, opening[1:]):
                self.assertEqual(left.end_ms, right.start_ms)
            for cue in opening:
                self.assertLessEqual(srt.wrap_subtitle_text(cue.text, args.compact_line_width).count("\n"), 1)
                self.assertLessEqual(min(cue.end_ms, 30_960) - cue.start_ms, 9_000)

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

    def test_claude_profile_editor_uses_subscription_login(self):
        """Switch a draft to Claude and verify the hidden API key is discarded."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        dialog = library_ai_settings._ProfileDialog(None, None)
        self.addCleanup(dialog.deleteLater)
        dialog._name.setText("My Claude plan")
        dialog._key.setText("unused-test-key")
        dialog._provider.setCurrentIndex(dialog._provider.findData(profiles.Provider.CLAUDE))
        app.processEvents()
        profile, key = dialog.values()
        self.assertEqual(profile.provider, profiles.Provider.CLAUDE)
        self.assertFalse(dialog._form.isRowVisible(dialog._key))
        self.assertTrue(dialog._form.isRowVisible(dialog._signin))
        self.assertEqual(dialog._text_model.text(), "claude-haiku-5-5")
        self.assertEqual((profile.credential, key), ("", ""))

    def test_selects_two_profiles_and_returns_to_local(self):
        """Only speech-capable profiles appear alongside Local Whisper."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        luna = _profile(profiles.Provider.FREEMODEL, "Luna access")
        groq = _profile(profiles.Provider.GROQ, "Whisper access")
        cloudflare = _profile(profiles.Provider.CLOUDFLARE, "Workers AI access")
        settings = profiles.Settings((luna, groq, cloudflare), (), speech_id=cloudflare.id,
                                     local_model="small", local_device="cpu")
        with mock.patch.object(profiles, "load", return_value=settings):
            dialog = library_ai_settings.ProfilesPage(mock.Mock())
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog._speech.findData(luna.id), -1)
        self.assertFalse(dialog._speech_model.isHidden())
        self.assertEqual(dialog._speech_model.text(), cloudflare.spec.speech_model)
        self.assertTrue(dialog._local.isHidden())
        dialog._speech.setCurrentIndex(dialog._speech.findData(groq.id))
        dialog._orders.append(luna.id)
        app.processEvents()
        selected, keys = dialog.values()
        self.assertEqual((selected.chain()[0], selected.speech, keys), (luna, groq, {}))
        self.assertEqual(dialog._speech_model.text(), groq.spec.speech_model)
        self.assertIn(luna.spec.text_model, dialog._orders._list.item(0).text())
        dialog._speech.setCurrentIndex(0)
        local, _ = dialog.values()
        self.assertIsNone(local.speech)
        self.assertTrue(dialog._speech_model.isHidden())
        self.assertFalse(dialog._local.isHidden())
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
