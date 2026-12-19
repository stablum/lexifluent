"""Exercise ordered quota recovery and dynamic catalogs without spending inference credits."""

import argparse
import io
import json
import os
import unittest
from unittest import mock
from urllib import error

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtWidgets

from lexifluent import ai_http, ai_models, ai_profiles, ai_quota
from lexifluent import library_ai_settings, openai_client


def _settings():
    """Use three different API dialects, e.g. a Workers AI request falling through to OpenRouter."""
    providers = ai_profiles.Provider
    roles = (providers.CLOUDFLARE, providers.OPENROUTER, providers.OPENAI)
    profiles = tuple(ai_profiles.Profile.edited(p.value, p, "a" * 32, "fake") for p in roles)
    return ai_profiles.Settings(profiles, profiles[0].id, fallback_ids=tuple(p.id for p in profiles[1:]))


class RoutingTests(unittest.TestCase):
    """Send fake wire responses through the production HTTP stack, including real error parsing."""

    def setUp(self):
        """Keep account keys and cooldowns isolated across tests."""
        self.settings = _settings()
        self.args = argparse.Namespace(_ai_settings=self.settings, openai_max_retries=3)
        self.enterContext(mock.patch.object(ai_profiles.provider_credentials, "get", return_value="token"))
        self.enterContext(mock.patch.dict(ai_quota._until, clear=True))
        self.read = self.enterContext(mock.patch.object(ai_http, "_read"))

    def _send(self):
        """Ask for a structured response so each dialect must rebuild the schema."""
        fmt = {"type": "json_schema", "name": "example", "schema": {"type": "object"}}
        payload = {"input": "Hallo", "text": {"format": fmt}, "model": "unselected"}
        return openai_client.responses_api_request(self.args, payload)

    def test_quota_switch_and_reset(self):
        """A rate-limited key is skipped by subsequent jobs until Retry-After expires."""
        limit = error.HTTPError("url", 429, "limit", {"Retry-After": "30"}, io.BytesIO(b"limited"))
        reply = b'{"choices":[{"message":{"content":"{}"}}]}'
        self.read.side_effect = [limit, reply, reply, reply]
        with mock.patch.object(ai_quota.time, "time", return_value=1000) as clock:
            self._send()
            self._send()
            clock.return_value += 31
            self._send()
        bodies = [json.loads(c.args[0].data) for c in self.read.call_args_list]
        primary, backup, _ = self.settings.chain
        self.assertEqual([body["model"] for body in bodies], [p.spec.text_model for p in (primary, backup, backup, primary)])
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
        self.args._ai_settings = self.settings._replace(fallback_ids=())
        with self.assertRaises(ai_http.RequestError):
            self._send()
        self.assertEqual(self.read.call_count, 4)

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

    def test_prompt_only_model(self):
        """Validate locally when a free endpoint cannot enforce the requested schema."""
        model = self.settings.chain[1]._replace(model="test/chat:free", prompt_schema=True)
        self.args._ai_settings = ai_profiles.Settings((model,), model.id)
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
        store.setting.return_value = json.dumps({"profiles": [old], "text_id": profile.id})
        self.assertEqual(ai_profiles.load(store).text.spec.text_model, "~openai/gpt-luna-latest")
        with mock.patch.object(ai_profiles.provider_credentials, "put"):
            ai_profiles.save(store, self.settings, {p.credential: "secret" for p in self.settings.profiles})
        store.setting.return_value = store.set_setting.call_args.args[1]
        self.assertNotIn("secret", store.setting.return_value)
        self.assertEqual(ai_profiles.load(store), self.settings)
        with self.assertRaises(ValueError):
            ai_profiles.save(store, self.settings._replace(fallback_ids=(self.settings.text_id,)), {})


class ModelTests(unittest.TestCase):
    """Keep billing labels and opt-in order consistent from the feed to the native settings page."""

    @classmethod
    def setUpClass(cls):
        """Use real widget state without displaying windows."""
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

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
        dialog._key.setText("key")
        dialog._provider.setCurrentIndex(dialog._provider.findData(router))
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
        """Move a checked backup, promote it, then disable fallback without touching speech."""
        settings = _settings()
        with mock.patch.object(ai_profiles, "load", return_value=settings):
            page = library_ai_settings.ProfilesPage(mock.Mock())
        self.addCleanup(page.deleteLater)
        self.assertEqual(page.values()[0], settings)
        page._fallbacks._move(1)
        self.assertEqual(page.values()[0].fallback_ids, settings.fallback_ids[::-1])
        page._list.setCurrentRow(0)
        page._remove_profile()
        self.assertEqual(page.values()[0].chain, settings.chain[:0:-1])
        page._fallbacks._list.item(0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        self.assertEqual(page.values()[0].fallback_ids, ())
