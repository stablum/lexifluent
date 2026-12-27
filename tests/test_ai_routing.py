"""Exercise ordered quota recovery and dynamic catalogs without spending inference credits."""

import argparse
import io
import json
import os
import unittest
from unittest import mock
from urllib import error

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtWidgets

import lexifluent
from lexifluent import ai_health, ai_http, ai_models, ai_profiles, ai_quota, ai_thinking, cfg
from lexifluent import library_ai_settings, openai_client, resource_usage, whisper_cloud
from lexifluent import language_pairs, sentence_generate, verb_generate, vocabulary_learning


def _settings():
    """Use three different API dialects, e.g. a Workers AI request falling through to OpenRouter."""
    providers = ai_profiles.Provider
    roles = (providers.CLOUDFLARE, providers.OPENROUTER, providers.OPENAI)
    profiles = tuple(ai_profiles.Profile.edited(p.value, p, "a" * 32, "fake") for p in roles)
    return ai_profiles.Settings(profiles, tuple(p.id for p in profiles))


class RoutingTests(unittest.TestCase):
    """Send fake wire responses through the production HTTP stack, including real error parsing."""

    def setUp(self):
        """Keep account keys and cooldowns isolated across tests."""
        self.settings = _settings()
        self.args = argparse.Namespace(_ai_settings=self.settings, openai_max_retries=3)
        self.enterContext(mock.patch.object(ai_profiles.provider_credentials, "get", return_value="token"))
        self.enterContext(mock.patch.object(ai_health, "current", ai_health.Router()))
        self.read = self.enterContext(mock.patch.object(ai_http, "_read"))

    def _send(self):
        """Ask for a structured response so each dialect must rebuild the schema."""
        fmt = {"type": "json_schema", "name": "example", "schema": {"type": "object"}}
        payload = {"input": "Hallo", "text": {"format": fmt}, "model": "unselected"}
        return openai_client.responses_api_request(self.args, payload)

    def test_written_exercises_follow_practice_override(self):
        """Separate live grading from later enrichment, e.g. Practice on OpenRouter and Vocabulary on Workers AI."""
        vocab, practice, _ = self.settings.chain()
        routes = ((ai_profiles.Purpose.PRACTICE, (practice.id,)), (ai_profiles.Purpose.VOCABULARY, (vocab.id,)))
        with ai_profiles.snapshot(self.settings._replace(overrides=routes)):
            for generator in (sentence_generate.SentenceGenerator, verb_generate.VerbGenerator):
                self.assertEqual(generator(pair=language_pairs.DEFAULT).model, practice.text_label)
            self.assertEqual(vocabulary_learning.LearningGenerator(pair=language_pairs.DEFAULT).model, vocab.text_label)

    def test_groq_client_identity(self):
        """Check both Groq POST paths at the wire boundary, e.g. a hosted Whisper probe."""
        profile = ai_profiles.Profile.edited("Groq", ai_profiles.Provider.GROQ, "", "fake")
        self.args._ai_settings = ai_profiles.Settings((profile,), (profile.id,))
        self.read.side_effect = [b'{"choices":[{"message":{"content":"{}"}}]}', b'{"segments":[]}']
        self._send()
        work = ai_http.Work(resource_usage.Kind.TRANSCRIPTION, profile.spec.speech_model)
        whisper_cloud.transcribe_clip(profile, "en", b"RIFF", work)
        chat, audio = (call.args[0] for call in self.read.call_args_list)
        self.assertTrue(audio.get_header("Content-type").startswith("multipart/form-data;"))
        for req in (chat, audio):
            self.assertEqual(req.get_header("Authorization"), "Bearer token")
            self.assertEqual(req.get_header("User-agent"), ai_http.USER_AGENT)
            self.assertTrue(req.get_header("User-agent").startswith(f"Lexifluent/{lexifluent.__version__} "))

    def test_fallback_efforts(self):
        """A rate limit must rebuild the effort override for the selected backup."""
        primary, backup, _ = self.settings.chain()
        profiles = (primary._replace(effort="on"), backup._replace(effort="max"))
        self.args._ai_settings = ai_profiles.Settings(profiles, (primary.id, backup.id))
        self.read.side_effect = [ai_http.RequestError("quota", status=429), b'{"choices":[{"message":{"content":"{}"}}]}']
        self._send()
        first, second = [json.loads(c.args[0].data) for c in self.read.call_args_list]
        self.assertTrue(first["chat_template_kwargs"]["enable_thinking"])
        self.assertNotIn("chat_template_kwargs", second)
        self.assertEqual(second["reasoning"], {"effort": "max"})

    def test_sambanova_backup(self):
        """A limited OpenRouter profile must not pass its routing or effort settings to SambaNova."""
        primary = self.settings.chain()[1]._replace(effort="max")
        backup = ai_profiles.Profile.edited("Backup", ai_profiles.Provider.SAMBANOVA, "", "fake")
        profiles = (primary, backup._replace(effort="low"))
        self.args._ai_settings = ai_profiles.Settings(profiles, (primary.id, backup.id))
        self.read.side_effect = [ai_http.RequestError("quota", status=429), b'{"choices":[{"message":{"content":"{}"}}]}']
        self._send()
        first, second = [json.loads(c.args[0].data) for c in self.read.call_args_list]
        self.assertEqual(first["reasoning"], {"effort": "max"})
        self.assertEqual(second["reasoning_effort"], "low")
        self.assertNotIn("reasoning", second)
        self.assertNotIn("provider", second)
        self.assertEqual(first["response_format"], second["response_format"])

    def test_quota_switch_and_reset(self):
        """A rate-limited key is skipped by subsequent jobs until Retry-After expires."""
        limit = error.HTTPError("url", 429, "limit", {"Retry-After": "30"}, io.BytesIO(b"limited"))
        reply = b'{"choices":[{"message":{"content":"{}"}}]}'
        self.read.side_effect = [limit, reply, reply, ai_http.RequestError("busy", status=429), reply]
        with mock.patch.object(ai_quota.time, "time", return_value=1000) as clock:
            self._send()
            self._send()
            clock.return_value += 31
            self._send()
        bodies = [json.loads(c.args[0].data) for c in self.read.call_args_list]
        primary, backup, _ = self.settings.chain()
        # A reset restores eligibility. The healthy backup still ranks first until it too hits a limit.
        expected = (primary, backup, backup, backup, primary)
        self.assertEqual([body["model"] for body in bodies], [p.spec.text_model for p in expected])
        self.assertEqual(bodies[1]["provider"]["max_price"], {"prompt": 0, "completion": 0, "request": 0})
        self.assertEqual(bodies[0]["messages"], bodies[1]["messages"])
        self.assertEqual(bodies[0]["response_format"], bodies[1]["response_format"])

    def test_exhaustion_and_probe(self):
        """Stop after the selected accounts and permit a single isolated probe while cooling down."""
        self.read.side_effect = ai_http.RequestError("credits", status=402)
        with self.assertRaises(ai_http.RequestError):
            self._send()
        self.assertEqual(self.read.call_count, 3)
        with self.assertRaises(ai_http.RequestError):
            self._send()
        self.assertEqual(self.read.call_count, 3)
        self.args._ai_settings = self.settings._replace(text_ids=self.settings.text_ids[:1])
        with self.assertRaises(ai_http.RequestError):
            self._send()
        self.assertEqual(self.read.call_count, 4)

    def test_slow_correction_uses_free_backup_only(self):
        """A stalled free model may switch once, without reaching paid OpenAI."""
        chain = ai_profiles.text_chain(self.args)
        calls = []

        def send(profile):
            """Record the time available to each model before simulating a stall."""
            calls.append((profile, round(ai_http.remaining())))
            raise ai_http.DeadlineExceeded()

        with ai_http.budget(90), self.assertRaises(ai_http.DeadlineExceeded):
            ai_quota.route(chain, send)
        self.assertEqual(calls, [(chain[0], 25), (chain[1], 90)])
        ordinary = mock.Mock(side_effect=ai_http.DeadlineExceeded())
        with self.assertRaises(ai_http.DeadlineExceeded):
            ai_quota.route(chain, ordinary)
        ordinary.assert_called_once_with(chain[0])

    def test_auth_failure_does_not_send_text_elsewhere(self):
        """Even a configured paid backup stays idle for a rejected key."""
        self.read.side_effect = ai_http.RequestError("auth", status=401)
        with self.assertRaisesRegex(ai_http.RequestError, "auth"):
            self._send()
        self.read.assert_called_once()

    def test_daily_workers_limit_and_malformed_fallback(self):
        """A daily block ends at UTC midnight, and a bad reply never spills into a paid third profile."""
        limit = ai_http.RequestError("used up your daily free allocation", status=429)
        self.read.side_effect = [limit, b'{"choices":[]}', b'{"choices":[{"message":{"content":"{}"}}]}']
        with mock.patch.object(ai_quota.time, "time", return_value=86398) as clock:
            with self.assertRaises(openai_client.StructuredOutputError):
                self._send()
            self.assertEqual(self.read.call_count, 2)
            clock.return_value = 86401
            self._send()
        self.assertIn("api.cloudflare.com", self.read.call_args.args[0].full_url)

    def test_environment_is_an_explicit_step(self):
        """Use .env only when listed, including after a named account runs out of quota."""
        env = ai_profiles.ENV.id
        a, b, _ = self.settings.text_ids
        orders = ((ai_profiles.Purpose.PRACTICE, (b, env)), (ai_profiles.Purpose.VOCABULARY, ()))
        self.args._ai_settings = self.settings._replace(text_ids=(a,), overrides=orders)
        original = self.args
        self.read.side_effect = [ai_http.RequestError("busy", status=429), b'{"output_text":"OK"}']
        with mock.patch.object(ai_profiles, "environment_key", return_value="example") as key:
            self.args = ai_profiles.for_purpose(original, ai_profiles.Purpose.PRACTICE)
            self._send()
            self.assertEqual(self.read.call_count, 2)
            requests = [call.args[0] for call in self.read.call_args_list]
            self.assertIn("openrouter.ai", requests[0].full_url)
            self.assertEqual(requests[1].get_header("Authorization"), "Bearer example")
            self.args = ai_profiles.for_purpose(original, ai_profiles.Purpose.VOCABULARY)
            with self.assertRaisesRegex(RuntimeError, "No AI text provider"):
                self._send()
            key.assert_called_once()
            self.assertEqual(ai_profiles.text_profile(original).id, a)

    def test_purpose_routing(self):
        """Verify generators select independent models even when created before a settings change."""
        from lexifluent import language_pairs, practice_ai, vocabulary_translate
        a, b, c = self.settings.text_ids
        tasks = ai_profiles.Purpose
        generator = practice_ai.StructuredGenerator(pair=language_pairs.DEFAULT)
        lookup = vocabulary_translate.WordTranslator()
        settings = self.settings._replace(text_ids=(a,), overrides=((tasks.PRACTICE, (b,)), (tasks.VOCABULARY, (c,))))
        with ai_profiles.snapshot(settings):
            self.assertEqual(generator.model, self.settings.profiles[1].spec.text_model)
            self.assertEqual(lookup.model, self.settings.profiles[2].spec.text_model)
            self.assertEqual(ai_profiles.text_profile().id, a)
            self.assertFalse(ai_profiles.using_workers_ai())

    def test_upgrade_and_empty_order(self):
        """Round-trip the former first-plus-backups document with explicit empty overrides."""
        store = mock.Mock()
        ids = self.settings.text_ids
        store.setting.return_value = json.dumps({"profiles": [p._asdict() for p in self.settings.profiles],
                                                 "text_id": ids[0], "fallback_ids": ids[1:]})
        self.assertEqual(ai_profiles.load(store), self.settings)
        custom = ((ai_profiles.Purpose.CHAPTERS, (ai_profiles.ENV.id,)), (ai_profiles.Purpose.PRACTICE, ()))
        settings = self.settings._replace(text_ids=(), overrides=custom)
        ai_profiles.save(store, settings, {})
        store.setting.return_value = store.set_setting.call_args.args[1]
        self.assertEqual(ai_profiles.load(store), settings)
        self.args._ai_settings = settings
        with mock.patch.object(ai_profiles, "environment_key", return_value="example") as key:
            with self.assertRaisesRegex(RuntimeError, "No AI text provider"):
                self._send()
            key.assert_not_called()
            self.read.assert_not_called()

    def test_unusable_saved_choices_do_not_block_loading(self):
        """Keep healthy choices without enabling an unselected account, e.g. after a downgrade or a removed model."""
        a, b, _ = self.settings.profiles
        data = {
            "profiles": [a._asdict() | {"future": 1}, b._asdict(), a._asdict() | {"id": "new", "provider": "future"}],
            "text_ids": ["gone", b.id, b.id, "new"], "speech_ids": ["gone", b.id, ai_profiles.ENV.id, b.id],
            "local_model": "retired", "local_device": "npu",
            "overrides": {"practice": ["gone"], "chapters": [a.id], "future": [a.id]}, "future": True,
        }
        store = mock.Mock()
        store.setting.return_value = json.dumps(data)
        with self.assertLogs(ai_profiles.__name__, "WARNING") as logs:
            settings = ai_profiles.load(store)
        settings.validate()
        self.assertNotIn(a.credential, logs.output[0])
        self.assertEqual(settings.profiles, (a, b))
        self.assertEqual(settings.text_ids, (b.id,))
        self.assertEqual(settings.speech_ids, (b.id,))
        self.assertEqual(settings.local_model, cfg.DEFAULT_WHISPER_MODEL)
        self.assertEqual(settings.local_device, cfg.whisper_device())
        self.assertEqual(settings.order(ai_profiles.Purpose.CHAPTERS), (a.id,))
        args = argparse.Namespace(_ai_settings=settings, _ai_purpose=ai_profiles.Purpose.PRACTICE)
        self.assertTrue(ai_profiles.text_disabled(args))
        store.set_setting.assert_not_called()
        # Saving a correction must work while the broken record is still the stored one.
        with self.assertLogs(ai_profiles.__name__, "WARNING"):
            ai_profiles.save(store, settings._replace(local_model="small"), {})
        store.setting.return_value = store.set_setting.call_args.args[1]
        with self.assertNoLogs(ai_profiles.__name__, "WARNING"):
            self.assertEqual(ai_profiles.load(store).local_model, "small")

    def test_retry_after_formats(self):
        """Agree on every documented form, e.g. fractional seconds and an HTTP date in both retry layers."""
        profile = self.settings.profiles[1]
        with mock.patch.object(ai_http.time, "time", return_value=1000):
            for value, seconds in (("1.5", 1.5), ("120", 120), ("Thu, 01 Jan 1970 00:18:40 GMT", 120)):
                self.assertEqual(ai_http.retry_seconds(value), seconds)
                self.assertEqual(ai_http._delay(0, value), seconds)
                limit = ai_http.RequestError("busy", status=429, retry_after=value)
                self.assertEqual(ai_quota._deadline(profile, limit), 1000 + seconds)
            for value in (None, "", "soon", "nan", "inf"):
                self.assertIsNone(ai_http.retry_seconds(value))
            self.assertEqual(ai_http.retry_seconds("Thu, 01 Jan 1970 00:00:00 GMT"), 0)

    def test_prompt_only_model(self):
        """Validate locally when a free endpoint cannot enforce the requested schema."""
        model = self.settings.chain()[1]._replace(model="test/chat:free", prompt_schema=True)
        self.args._ai_settings = ai_profiles.Settings((model,), (model.id,))
        self.read.return_value = b'{"choices":[{"message":{"content":"[]"}}]}'
        with self.assertRaises(openai_client.StructuredOutputError):
            self._send()
        body = json.loads(self.read.call_args.args[0].data)
        self.assertNotIn("response_format", body)
        self.assertIn("schema", body["messages"][0]["content"])
        self.assertEqual(body["model"], model.model)

    def test_legacy_and_persistence(self):
        """Preserve paid Luna on upgrade, then store a new free choice and order without credentials."""
        store = mock.Mock()
        profile = self.settings.profiles[1]
        old = {key: value for key, value in profile._asdict().items() if key not in {"model", "funding", "prompt_schema"}}
        store.setting.return_value = json.dumps({"profiles": [old], "text_id": profile.id, "speech_id": profile.id})
        loaded = ai_profiles.load(store)
        self.assertEqual(loaded.chain()[0].spec.text_model, "~openai/gpt-luna-latest")
        # The single transcription account of older versions becomes the first of an order.
        self.assertEqual(loaded.speech_chain(), loaded.chain())
        self.settings = self.settings._replace(speech_ids=self.settings.text_ids[:2])
        with mock.patch.object(ai_profiles.provider_credentials, "put"):
            ai_profiles.save(store, self.settings, {p.credential: "secret" for p in self.settings.profiles})
        store.setting.return_value = store.set_setting.call_args.args[1]
        self.assertNotIn("secret", store.setting.return_value)
        self.assertEqual(ai_profiles.load(store), self.settings)
        with self.assertRaises(ValueError):
            ai_profiles.save(store, self.settings._replace(text_ids=self.settings.text_ids * 2), {})
        with self.assertRaisesRegex(ValueError, "transcription"):
            ai_profiles.save(store, self.settings._replace(speech_ids=self.settings.text_ids), {})


class ModelTests(unittest.TestCase):
    """Keep billing labels and opt-in order consistent from the feed to the native settings page."""

    @classmethod
    def setUpClass(cls):
        """Use real widget state without displaying windows."""
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_account_choices(self):
        """Reopen each alternate choice, e.g. Groq GPT-OSS instead of Qwen."""
        for provider in ai_models.OPTIONS:
            dialog = library_ai_settings._ProfileDialog(None, None)
            self.addCleanup(dialog.deleteLater)
            dialog._provider.setCurrentIndex(dialog._provider.findData(provider))
            dialog._name.setText("Example")
            dialog._key.setText("example")
            picker = dialog._picker
            self.assertGreater(picker._combo.count(), 1)
            picker._combo.setCurrentIndex(1)
            profile, _ = dialog.values()
            self.assertNotEqual(profile.model, ai_profiles.SPECS[provider].text_model)
            reopened = library_ai_settings._ProfileDialog(profile, None)
            self.addCleanup(reopened.deleteLater)
            self.assertEqual(reopened.values()[0].model, profile.model)

    def test_zai_free_models(self):
        """Offer only the free Flash models, e.g. never suggest a paid GLM to a card-free account."""
        provider = ai_profiles.Provider.ZAI
        self.assertNotIn(provider, ai_models.ACCOUNT_CATALOGS)
        dialog = library_ai_settings._ProfileDialog(None, None)
        self.addCleanup(dialog.deleteLater)
        dialog._name.setText("Example")
        dialog._provider.setCurrentIndex(dialog._provider.findData(provider))
        dialog._key.setText("example")
        picker = dialog._picker
        self.assertTrue(picker._refresh.isHidden())
        names = []
        for idx in range(picker._combo.count()):
            picker._combo.setCurrentIndex(idx)
            self.assertIn("[Free]", picker._combo.currentText())
            profile, _ = dialog.values()
            self.assertTrue(ai_health.allowance(profile))
            names.append(profile.spec.text_model)
        self.assertEqual(names, ["glm-4.7-flash", "glm-4.5-flash"])
        paid = ai_models.Model("glm-5.3-flash")
        self.assertEqual(ai_models.label(paid, provider), "[Paid]  glm-5.3-flash")
        self.assertFalse(ai_health.allowance(profile._replace(model=paid.id)))

    def test_sambanova_catalog_and_efforts(self):
        """Keep profile effort through refresh and reopening, e.g. GLM max after Gemma off."""
        provider = ai_profiles.Provider.SAMBANOVA
        levels = {
            "gpt-oss-120b": ["", "low", "medium", "high"],
            "gemma-4-31B-it": ["", "off", "on"],
            "GLM-5.3": ["", "low", "high", "max"],
            "MiniMax-M3.1-Flash": ["", "low", "medium", "high", "xhigh", "max"],
        }
        rows = [{"id": name} for name in (*levels, "unknown-embedding")]
        with mock.patch.object(ai_models, "_read", return_value=json.dumps({"data": rows})) as read:
            models = ai_models.SOURCES[provider]()
        read.assert_called_once_with("https://api.sambanova.ai/v1/models")
        self.assertNotIn(provider, ai_models.ACCOUNT_CATALOGS)
        self.assertEqual({m.id for m in models}, set(levels))
        profile = ai_profiles.Profile.edited("Samba", provider, "", "fake")
        dialog = library_ai_settings._ProfileDialog(profile, None)
        self.addCleanup(dialog.deleteLater)
        picker = dialog._picker
        picker._loaded((provider, models))
        indices = {picker._combo.itemData(i).id: i for i in range(picker._combo.count())}
        self.assertEqual(indices.keys(), levels.keys())
        for name, idx in indices.items():
            picker._combo.setCurrentIndex(idx)
            choices = [picker._effort.itemData(i) for i in range(picker._effort.count())]
            self.assertEqual(choices, levels[name])
            self.assertEqual(picker.effort(), "")
            # SambaCloud answers HTTP 402 without a payment method, so no model may join the free pool.
            self.assertFalse(ai_health.allowance(dialog.values()[0]))
            self.assertIn("[Paid]", picker._combo.currentText())
            self.assertIn("charges", picker._status.text())
            picker._effort.setCurrentIndex(1 if name == "gemma-4-31B-it" else len(choices) - 1)
        picker._combo.setCurrentIndex(indices["GLM-5.3"])
        picker._loaded((provider, models))
        saved = dialog.values()[0]
        self.assertEqual((saved.model, saved.effort), ("GLM-5.3", "max"))
        reopened = library_ai_settings._ProfileDialog(saved, None)
        self.addCleanup(reopened.deleteLater)
        self.assertEqual(reopened._picker._effort.currentData(), "max")

    def test_modelscope_catalog(self):
        """Filter image and embedding routes even when the feed omits modality metadata."""
        provider = ai_profiles.Provider.MODELSCOPE
        ids = ["Qwen/Qwen3.5-27B", "Qwen/Qwen-Image-Edit", "Qwen/Qwen3-Embedding-8B"]
        feed = json.dumps({"data": [{"id": name} for name in ids]})
        with mock.patch.object(ai_models, "_read", return_value=feed) as read:
            models = ai_models.SOURCES[provider]()
        read.assert_called_once_with("https://api-inference.modelscope.cn/v1/models")
        self.assertEqual(models, [ai_models.Model(ids[0], prompt_schema=True)])
        self.assertEqual(ai_models.label(models[0], provider), f"[Free quota]  {ids[0]}")
        external = ai_models.Model(ids[0] + ":DashScope")
        self.assertEqual(ai_models.label(external, provider), f"[Paid]  {external.id}")

    def test_picker_effort(self):
        """Keep overrides across refresh and reopening, without leaking into other models."""
        provider = ai_profiles.Provider.OPENROUTER
        profile = ai_profiles.Profile.edited("Test", provider, "", "fake")
        dialog = library_ai_settings._ProfileDialog(profile, None)
        self.addCleanup(dialog.deleteLater)
        picker = dialog._picker
        info = {"mandatory": True, "supported_efforts": ["high", "low", "none"]}
        models = (ai_models.Model(profile.spec.text_model, efforts=ai_thinking.router_levels({"reasoning": info})),
                  ai_models.Model("openrouter/free"))
        picker._loaded((provider, models))
        self.assertEqual([picker._effort.itemData(i) for i in range(3)], ["", "low", "high"])
        self.assertEqual(picker._effort.count(), 3)
        picker._effort.setCurrentIndex(2)
        picker._combo.setCurrentIndex(1)
        self.assertTrue(picker._effort.isHidden())
        self.assertEqual(dialog.values()[0].effort, "")
        picker._combo.setCurrentIndex(0)
        picker._loaded((provider, models))
        saved = dialog.values()[0]
        self.assertEqual(saved.effort, "high")
        reopened = library_ai_settings._ProfileDialog(saved, None)
        self.addCleanup(reopened.deleteLater)
        self.assertEqual(reopened._picker._effort.currentData(), "high")

    def test_international_qwen_profile(self):
        """Show the quota and Qwen4 options in the same profile the user tests."""
        provider = ai_profiles.Provider.MODELSCOPE_AI
        model = ai_models.Model("Qwen/Qwen4-35B-A3B", prompt_schema=True)
        profile = ai_profiles.Profile.edited("Demo", provider, "", "fake")._replace(model=model.id)
        dialog = library_ai_settings._ProfileDialog(profile, None)
        self.addCleanup(dialog.deleteLater)
        picker = dialog._picker
        picker._loaded((provider, (model,)))
        self.assertIn("[Free quota]", picker._combo.currentText())
        self.assertIn("credits", picker._status.text())
        options = [picker._effort.itemData(i) for i in range(picker._effort.count())]
        self.assertEqual(options, ["", "off", "low", "high", "xhigh"])
        picker._effort.setCurrentIndex(1)
        selected, _ = dialog._probe_source()
        self.assertEqual(ai_thinking.chat_options(selected), {"reasoning_effort": "off"})
        self.assertIn("[Free quota]", ai_models.model_label(selected))
        self.assertEqual(selected.model, model.id)

    def test_groq_catalog(self):
        """Only offer active text models, e.g. exclude Whisper and retired routes."""
        ids = ["openai/gpt-oss-20b", "whisper-large-v3", "openai/gpt-oss-safeguard-20b"]
        rows = [{"id": name} for name in ids] + [{"id": "qwen/qwen3", "active": False}]
        body = io.BytesIO(json.dumps({"data": rows}).encode())
        with mock.patch.object(ai_models.request, "urlopen", return_value=body) as read:
            models = ai_models.account_models(ai_profiles.Provider.GROQ, "example")
        self.assertEqual(models, (ai_models.Model(ids[0]),))
        req = read.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.groq.com/openai/v1/models")
        self.assertEqual(req.get_header("Authorization"), "Bearer example")
        self.assertNotIn("Authorization", req.headers)
        self.assertEqual(req.get_header("User-agent"), ai_http.USER_AGENT)

    def test_tiers_and_model_selection(self):
        """Distinguish a free variant from a zero-price funded route and a paid model."""
        router = ai_profiles.Provider.OPENROUTER
        default = ai_profiles.SPECS[router].text_model
        arch = {"input_modalities": ["text"], "output_modalities": ["text"]}
        data = [{"id": name, "architecture": arch, "pricing": {"prompt": price, "completion": "0"}}
                for name, price in [(default, "0"), ("a/b", "0"), ("c/d", "0.001"), ("bad/id:free", "1")]]
        with mock.patch.object(ai_models, "_read", return_value=json.dumps({"data": data})):
            models = ai_models.SOURCES[router]()
        dialog = library_ai_settings._ProfileDialog(None, None)
        self.addCleanup(dialog.deleteLater)
        dialog._name.setText("Router")
        dialog._provider.setCurrentIndex(dialog._provider.findData(router))
        dialog._key.setText("key")
        picker = dialog._picker
        picker._loaded((router, models))
        self.assertEqual(picker._combo.count(), 1)
        self.assertEqual(dialog.values()[0].model, default)
        picker._all.setChecked(True)
        self.assertEqual(picker._combo.count(), 3)
        self.assertTrue(picker._combo.itemData(1).funding)
        picker._combo.setCurrentIndex(2)
        self.assertEqual(dialog.values()[0].model, "c/d")
        self.assertIn("Paid", picker._combo.currentText())
        picker._loaded((router, ()))
        self.assertEqual(dialog.values()[0].model, "c/d")
        picker._all.setChecked(False)
        self.assertEqual(dialog.values()[0].model, default)
        picker._combo.setEditText("paid/manual")
        with self.assertRaises(ValueError):
            dialog.values()

    def test_workers_restrictions(self):
        """Exclude removed models and those that require billing, even with published Neuron costs."""
        pricing = "Some models require a paid billing method. This applies to `@cf/a/paid`.\n## LLM model pricing\n"
        pricing += "".join(f"| @cf/a/{key} | 10 neurons per M input tokens |\n" for key in ("paid", "old", "new"))
        active = "<h3>paid</h3>Text Generation\n<h3>new</h3>Text Generation"
        with mock.patch.object(ai_models, "_read", side_effect=[pricing, active, "unknown billing rules"]):
            load = ai_models.SOURCES[ai_profiles.Provider.CLOUDFLARE]
            self.assertEqual(load(), [ai_models.Model("@cf/a/new")])
            with self.assertRaises(ValueError):
                load()

    def test_order_and_removal(self):
        """Reorder the entire list, edit practice separately and prune a deleted profile everywhere."""
        settings = _settings()
        with mock.patch.object(ai_profiles, "load", return_value=settings):
            page = library_ai_settings.ProfilesPage(mock.Mock())
        self.addCleanup(page.deleteLater)
        self.assertEqual(page.values()[0], settings)
        order = page._orders
        a, b, c = settings.text_ids
        order._down.click()
        self.assertEqual(page.values()[0].text_ids, (b, a, c))
        task = ai_profiles.Purpose.PRACTICE
        order._purpose.setCurrentIndex(order._purpose.findData(task))
        self.assertTrue(order._inherit.isChecked())
        order._inherit.click()
        order._remove.click()
        self.assertEqual(page.values()[0].order(task), (a, c))
        page._remove_profile()
        self.assertEqual(page.values()[0].order(task), (c,))
        self.assertEqual(page.values()[0].text_ids, (b, c))
        order._inherit.click()
        self.assertEqual(page.values()[0].overrides, ())
        self.assertEqual(page.values()[0].order(task), (b, c))

    def test_environment_profile(self):
        """The inherited key can be tested, removed from the order and restored without a vault entry."""
        settings = ai_profiles.Settings()
        with mock.patch.object(ai_profiles, "load", return_value=settings), \
                mock.patch.object(ai_profiles, "environment_key", return_value="secret"):
            page = library_ai_settings.ProfilesPage(mock.Mock())
        self.addCleanup(page.deleteLater)
        self.assertEqual(page._selected(), ai_profiles.ENV)
        self.assertTrue(page._probe._choice.isHidden())
        self.assertIn(".env", page._probe._run.text())
        self.assertEqual(page.values(), (settings, {}))
        self.assertEqual(page._orders._list.count(), 1)
        page._remove_profile()
        self.assertEqual(page._selected(), ai_profiles.ENV)
        page._orders._remove.click()
        self.assertEqual(page.values()[0].text_ids, ())
        page._orders._menu.actions()[0].trigger()
        self.assertEqual(page.values()[0].chain(), (ai_profiles.ENV,))
        self.assertFalse(page.values()[0].profiles)
