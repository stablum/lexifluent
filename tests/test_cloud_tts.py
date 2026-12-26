"""Verify multilingual voice routing and cached replay without consuming a cloud quota."""

import base64
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock
from urllib import request

from lexifluent import ai_profiles
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import listening_grade
from lexifluent import listening_tts
from lexifluent import listening_voices


class CloudSpeechTests(unittest.TestCase):
    """Run real catalog recording and HTTP serialization against synthetic WAV responses."""

    def setUp(self) -> None:
        """Create a Spanish–French catalog and a short valid mono WAV."""

        # A nested pair and a hashed WAV name can exceed MAX_PATH in the sandbox's TEMP.
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(tmp.cleanup)
        path = language_pairs.LanguagePair.parse("es-fr").root(Path(tmp.name)) / "library" / "catalog.sqlite3"
        self.db = library_db.LibraryDb(path)
        self.db.initialize()
        audio = io.BytesIO()
        with wave.open(audio, "wb") as stream:
            stream.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            stream.writeframes(b"\0\0" * 240)
        self.wav = audio.getvalue()

    def test_selected_cloud_account_renders_both_speeds_then_replays_offline(self) -> None:
        """Persist only profile references, send the Spanish locale, and reuse both takes without credentials."""

        for provider in (ai_profiles.Provider.SPEECHIFY, ai_profiles.Provider.CARTESIA):
            with self.subTest(provider=provider):
                account = ai_profiles.Profile("primary", "Primary", provider, "", "key1")
                backup = account._replace(id="backup", name="Backup", credential="key2")
                cfg = listening_voices.Config(engine=provider.value, cloud_profile=backup.id,
                                              cloud_voice="test-voice", locale="es-MX")
                local = listening_voices.Preset(name="Piper")
                cloud = listening_voices.Preset(name="Spanish narrator", config=cfg)
                voices = listening_voices.Voices(selected_id=cloud.id, presets=[local, cloud])
                self.db.set_setting(listening_voices.SETTING, voices.model_dump_json())
                saved = listening_voices.read(self.db)
                self.assertEqual(saved.dictation_presets(), [cloud])
                engine = listening_voices.speech(self.db, saved.selected.config)
                self.assertNotEqual(engine.profile, listening_voices.speech(self.db, cfg.model_copy(
                    update={"locale": "es-ES"})).profile)
                payload = self.wav
                if provider == ai_profiles.Provider.SPEECHIFY:
                    payload = json.dumps({"audio_data": base64.b64encode(payload).decode("ascii")}).encode("utf-8")
                settings = ai_profiles.Settings((account, backup))
                text = "¿Puedo pedir café y té?"
                recordings = listening_tts.Recordings(self.db)
                with ai_profiles.snapshot(settings), \
                        mock.patch.object(ai_profiles.provider_credentials, "get", return_value="sample-key") as get, \
                        mock.patch.object(request, "urlopen", side_effect=lambda *a, **kw: io.BytesIO(payload)) as send:
                    keys = recordings.prepare(engine, [text], lambda _: None)
                    get.assert_called_once_with(backup.credential)
                    self.assertEqual(send.call_count, 2)
                    requests = [call.args[0] for call in send.call_args_list]
                    normal, slow = (json.loads(req.data) for req in requests)
                    self.assertEqual(normal["language"], "es-MX")
                    self.assertEqual(requests[0].get_header("Authorization"), "Bearer sample-key")
                    if provider == ai_profiles.Provider.CARTESIA:
                        self.assertEqual(normal["voice"], "test-voice")
                        self.assertEqual(normal["generation_config"]["speed"], 1)
                        self.assertAlmostEqual(slow["generation_config"]["speed"], 1 / listening_voices.SLOWDOWN)
                        self.assertEqual(requests[0].get_header("Cartesia-version"), "2026-08-14")
                    else:
                        self.assertEqual(normal["voice_id"], "test-voice")
                        self.assertIn('rate="-37.5%"', slow["input"])
                with mock.patch.object(request, "urlopen", side_effect=AssertionError("cache called network")):
                    self.assertEqual(keys, recordings.prepare(engine, [text], lambda _: None))

    def test_locale_validation_and_local_voice_match_the_learning_language(self) -> None:
        """A French translation cannot select a French voice for Spanish dictation."""

        cfg = listening_voices.Config(engine="cartesia", cloud_profile="account", cloud_voice="voice", locale="fr-FR")
        with self.assertRaisesRegex(ValueError, "match the learning language"):
            listening_voices.speech(self.db, cfg)
        local = listening_voices.speech(self.db, listening_voices.Config())
        self.assertIn("es_ES-davefx-medium", local.profile)
        self.assertNotIn(listening_tts.VOICE, local.profile)

    def test_unspaced_dictation_locates_the_missed_character(self) -> None:
        """A missed Chinese character does not mark its entire phrase as mistyped."""

        content = {"learning_text": "我喝茶。", "reference_text": "Je bois du thé.",
                   "words": [{"word_id": 1, "learning_forms": ["茶"], "features": ["base"]}]}
        grade = listening_grade.grade("我喝", content, pair=language_pairs.LanguagePair.parse("zh-en"))
        self.assertEqual(grade.errors[0].source_forms, ["茶"])
        self.assertEqual(grade.corrected_meaning, "Je bois du thé.")
