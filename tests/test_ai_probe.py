"""Verify provider checks using synthetic replies, without billing a real account."""

import base64
import io
import json
import os
import unittest
from unittest import mock
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets

from lexifluent import ai_http, ai_probe, ai_profiles, library_ai_routes, library_ai_settings, resource_usage


class ProbeTests(unittest.TestCase):
    """Exercise the production provider adapters with a mocked HTTP boundary."""

    def setUp(self):
        """Block actual network and keyring calls even when the user's machine has credentials."""

        self.send = self.enterContext(mock.patch.object(ai_http.Request, "_transmit", autospec=True))
        self.vault = self.enterContext(mock.patch.object(ai_profiles.provider_credentials, "get", return_value="stored"))

    def _profile(self, provider):
        """Create a named test account, e.g. with a Cloudflare account ID."""

        return ai_profiles.Profile.edited("Demo", provider, "a" * 32, "dummy")

    def test_text_models_and_draft_key_isolation(self):
        """Use the temporary key for just the selected provider and ignore unrelated active accounts."""

        for provider, spec in ai_profiles.SPECS.items():
            if not spec.text_model or not spec.requires_key:
                continue
            profile = self._profile(provider)
            target = ai_probe.Target(profile, resource_usage.Kind.TEXT)
            self.assertEqual(target.profile, profile)
            responses = provider in {ai_profiles.Provider.OPENAI, ai_profiles.Provider.FREEMODEL}
            reply = {"output_text": "OK"} if responses else {"choices": [{"message": {"content": "OK"}}]}
            self.send.return_value = json.dumps(reply).encode()
            self.assertIn("successfully", target.run({profile.credential: "draft-secret"}))
            request, timeout, retries = self.send.call_args.args
            self.assertEqual((request.token, timeout, retries), ("draft-secret", 30, 0))
            self.assertEqual(json.loads(request.body)["model"], profile.spec.text_model)
            self.assertNotIn(b"draft-secret", request.body)
            self.assertEqual(profile.api_key(), "stored")

    def test_modelscope_access(self):
        """Distinguish a region mismatch from account linking without leaking server text."""
        profile = self._profile(ai_profiles.Provider.MODELSCOPE_AI)
        target = ai_probe.Target(profile, resource_usage.Kind.TEXT)
        for status, hint in ((401, ".ai or .cn"), (403, "modelscope.ai/my/settings/account")):
            self.send.side_effect = ai_http.RequestError("Please bind your Alibaba Cloud account. secret", status=status)
            with self.assertRaises(RuntimeError) as failure:
                target.run({})
            self.assertIn(hint, str(failure.exception))
            self.assertNotIn("secret", str(failure.exception))

    def test_effort_overrides(self):
        """Inspect the actual probe payload for each HTTP dialect."""
        providers = ai_profiles.Provider
        cases = [
            (providers.MODELSCOPE_AI, "xhigh", "reasoning_effort", "xhigh"),
            (providers.MODELSCOPE, "off", "chat_template_kwargs", {"enable_thinking": False}),
            (providers.GROQ, "none", "reasoning_effort", "none"),
            (providers.ZAI, "on", "thinking", {"type": "enabled"}),
            (providers.CLOUDFLARE, "on", "chat_template_kwargs", {"enable_thinking": True}),
            (providers.OPENROUTER, "high", "reasoning", {"effort": "high"}),
            (providers.OPENAI, "max", "reasoning", {"effort": "max"}),
            (providers.FREEMODEL, "low", "reasoning", {"effort": "low"}),
        ]
        for provider, effort, key, expected in cases:
            with self.subTest(provider=provider):
                profile = self._profile(provider)._replace(effort=effort)
                self.send.return_value = b'{"output_text":"OK","choices":[{"message":{"content":"OK"}}]}'
                ai_probe.Target(profile, resource_usage.Kind.TEXT).run({})
                self.assertEqual(json.loads(self.send.call_args.args[0].body)[key], expected)

    def test_sambanova_efforts(self):
        """Check each SambaCloud probe on the wire, e.g. Gemma takes a boolean switch."""
        base = self._profile(ai_profiles.Provider.SAMBANOVA)
        self.send.return_value = b'{"choices":[{"message":{"content":"OK"}}]}'
        for model, effort in (("gpt-oss-120b", "medium"), ("GLM-5.3", "max"), ("MiniMax-M3.1-Flash", "xhigh"),
                              ("gemma-4-31B-it", "off"), ("gemma-4-31B-it", "on"), ("GLM-5.3", "")):
            with self.subTest(model=model, effort=effort):
                profile = base._replace(model=model, effort=effort)
                ai_probe.Target(profile, resource_usage.Kind.TEXT).run({})
                body = json.loads(self.send.call_args.args[0].body)
                self.assertEqual(body["model"], model)
                self.assertEqual(body["max_completion_tokens"], 128 if effort == "off" else 2048)
                if effort in ("on", "off"):
                    self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": effort == "on"})
                    self.assertNotIn("reasoning_effort", body)
                else:
                    self.assertEqual(body.get("reasoning_effort"), effort or None)
                    self.assertNotIn("chat_template_kwargs", body)

    def test_silent_transcription(self):
        """Send a valid in-memory WAV through both hosted Whisper adapters."""

        for provider in (ai_profiles.Provider.GROQ, ai_profiles.Provider.CLOUDFLARE):
            profile = self._profile(provider)
            target = ai_probe.Target(profile, resource_usage.Kind.TRANSCRIPTION)
            self.assertEqual(target.role, resource_usage.Kind.TRANSCRIPTION)
            if provider == ai_profiles.Provider.GROQ:
                self.send.return_value = b'{"segments":[]}'
            else:
                self.send.return_value = b'{"success":true,"result":{"text":""}}'
            self.assertIn("accepted", target.run({}))
            request = self.send.call_args.args[0]
            if provider == ai_profiles.Provider.GROQ:
                self.assertIn(b"audio/wav", request.body)
                data = request.body[request.body.index(b"RIFF"):]
            else:
                data = base64.b64decode(json.loads(request.body)["audio"])
            with wave.open(io.BytesIO(data)) as wav:
                self.assertEqual(wav.getnframes(), wav.getframerate())
                self.assertEqual(wav.readframes(wav.getnframes()), bytes(32_000))

    def test_voice_access_only(self):
        """Never synthesize speech for a voice catalog check."""

        for provider in (ai_profiles.Provider.SPEECHIFY, ai_profiles.Provider.CARTESIA):
            profile = self._profile(provider)
            target = ai_probe.Target(profile, resource_usage.Kind.SPEECH)
            self.send.return_value = b'{"voices":[]}' if provider == ai_profiles.Provider.SPEECHIFY else b'{"data":[]}'
            self.assertIn("catalog", target.run({}))
            request = self.send.call_args.args[0]
            self.assertEqual(request.method, "GET")
            self.assertTrue(request.url.endswith("/voices?limit=1"))

    def test_signed_in_text_provider(self):
        """Check the local subscription path without requesting a stored API key."""

        profile = self._profile(ai_profiles.Provider.CLAUDE)
        target = ai_probe.Target(profile, resource_usage.Kind.TEXT)
        with mock.patch("lexifluent.claude_code.infer", return_value={"result": "OK", "usage": {}}) as infer:
            self.assertIn("successfully", target.run({}))
        infer.assert_called_once()
        self.vault.assert_not_called()
        self.send.assert_not_called()

    def test_no_secrets_in_results(self):
        """Map request errors to actionable guidance without showing a provider's raw response."""

        target = ai_probe.Target(ai_profiles.ENV, resource_usage.Kind.TEXT)
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "example-secret"}):
            for status, hint in ((401, "Access denied"), (402, "payment method"), (403, "permissions"),
                                 (429, "quota"), (503, "later")):
                self.send.side_effect = ai_http.RequestError("example-secret", status=status)
                with self.assertRaisesRegex(RuntimeError, hint) as caught:
                    target.run({})
                self.assertNotRegex(str(caught.exception), "example-secret|HTTP")
                self.assertEqual(caught.exception.status, status)
            self.send.side_effect = ai_http.NetworkError("example-secret")
            with self.assertRaisesRegex(RuntimeError, "connection"):
                target.run({})
            self.send.side_effect = None
            self.send.return_value = b'{"status":"failed","output_text":"example-secret"}'
            with self.assertRaisesRegex(RuntimeError, "No usable response"):
                target.run({})
            self.send.return_value = b'{"output_text":"Error page"}'
            with self.assertRaisesRegex(RuntimeError, "No usable response"):
                target.run({})

    def test_openrouter_overload(self):
        """Report a busy GLM host and a safe retry time without echoing provider metadata."""
        profile = self._profile(ai_profiles.Provider.OPENROUTER)
        target = ai_probe.Target(profile, resource_usage.Kind.TEXT)
        metadata = {"provider_error_code": "overloaded", "raw": "example-secret"}
        self.assertTrue(ai_http.UpstreamLimit.matches(json.dumps({"error": {"metadata": metadata}})))
        self.assertFalse(ai_http.UpstreamLimit.matches('{"error":{"code":429,"message":"daily quota"}}'))
        self.assertTrue(ai_http.UpstreamLimit.matches('{"error":{"code":"1305","message":"overloaded"}}'))
        self.assertFalse(ai_http.UpstreamLimit.matches('{"error":{"code":"1302","message":"rate limit"}}'))
        self.send.side_effect = ai_http.UpstreamLimit("example-secret", status=429, retry_after="5")
        with self.assertRaisesRegex(RuntimeError, "overloaded.*openrouter/free.*5 s") as caught:
            target.run({})
        self.assertNotIn("example-secret", str(caught.exception))

    def test_dialog_runs_only_on_request_and_supports_retry(self):
        """Show progress and allow retry without persisting keys or keeping a stale result."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        profile = self._profile(ai_profiles.Provider.GROQ)
        dialog = library_ai_routes.Probe(lambda: (profile, {}))
        dialog.select(profile.provider)
        self.addCleanup(dialog.deleteLater)
        self.send.assert_not_called()
        self.send.side_effect = [ai_http.RequestError("bad", status=401), b'{"choices":[{"message":{"content":"OK"}}]}']
        report = self.enterContext(mock.patch.object(library_ai_routes.library_problem_view, "report"))
        for expected in ("Test failed", "Test passed"):
            dialog._run.click()
            self.assertFalse(dialog._run.isEnabled())
            self.assertIn("Testing", dialog._result.text())
            self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(5000))
            app.processEvents()
            self.assertTrue(dialog._run.isEnabled())
            self.assertIn(expected, dialog._result.text())
            self.assertNotIn("HTTP", dialog._result.text())
        report.assert_called_once()
        self.assertIn("HTTP 401", report.call_args.args[2])
        self.assertNotIn("bad", report.call_args.args[2])
        dialog._choice.setCurrentIndex(1)
        self.assertEqual(dialog._result.text(), "")
        self.assertIn("silence", dialog._description.text())

    def test_editor_checks_a_draft_and_discards_late_results(self):
        """Run without a name or Save, then change the key before delivery."""
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        dialog = library_ai_settings._ProfileDialog(None, None)
        self.addCleanup(dialog.deleteLater)
        dialog._key.setText("test-secret")
        self.send.return_value = b'{"output_text":"OK"}'
        probe = dialog._probe
        probe._run.click()
        dialog._key.setText("different")
        self.assertTrue(QtCore.QThreadPool.globalInstance().waitForDone(5000))
        app.processEvents()
        self.assertEqual(self.send.call_args.args[0].token, "test-secret")
        self.assertEqual(probe._result.text(), "")
        self.assertTrue(probe._run.isEnabled())
        self.vault.assert_not_called()
        dialog._provider.setCurrentIndex(dialog._provider.findData(ai_profiles.Provider.GROQ))
        self.assertFalse(dialog._key.text())
        probe._run.click()
        self.assertIn("API key", probe._result.text())
        self.send.assert_called_once()
