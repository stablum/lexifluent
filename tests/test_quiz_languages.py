"""Replay German choices approved by Workers AI in the German–Italian catalog."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import ai_http, ai_profiles, language_pairs, library_db
from lexifluent import practice, practice_service
from tests import practice_fixtures


class QuizLanguages(unittest.TestCase):
    """Use a real isolated catalog and the Workers transport, e.g. retry a bad draft."""

    def setUp(self):
        """Start with the same dictionary gloss as the affected laptop."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pair = language_pairs.LanguagePair.parse("de-it")
        self.db = library_db.LibraryDb(pair.root(Path(tmp.name)) / "library" / "catalog.sqlite3")
        self.db.initialize()
        practice_fixtures.seed(self.db, [("kriegen", "ottenere / ricevere", "Wir kriegen Post.")])
        self.opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=1)

    def test_workers_retries_german_choices(self):
        """Even an always-approving auditor must never publish kaufen and geben."""
        profile = ai_profiles.Profile.edited("Workers AI", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-token")
        settings = ai_profiles.Settings((profile,), (profile.id,))
        attempts = []

        def respond(request, **kwargs):
            """Replay the mixed draft, then return Italian choices on repair."""
            data = json.loads(request.body)
            self.assertEqual(data["model"], profile.spec.text_model)
            doc = json.loads(data["messages"][1]["content"])
            term = doc["terms"][0]
            key = term["lookup_id"]
            if "questions" in doc:
                result = {"verdicts": [dict(lookup_id=key, valid=True, reason="")]}
            else:
                attempts.append(term["previous_rejection"])
                words = ("kaufen", "geben") if len(attempts) == 1 else ("comprare", "dare")
                choices = [dict(text=w, explanation="Altro significato.", kind="near_meaning") for w in words]
                result = {"questions": [dict(lookup_id=key, cue="", inflection=None,
                                             explanation="Ricevere.", distractors=choices)]}
            return {"choices": [{"message": {"content": json.dumps(result)}, "finish_reason": "stop"}]}

        with (
            mock.patch.object(ai_profiles, "_library_settings", settings),
            mock.patch.object(ai_profiles, "load", return_value=settings),
            mock.patch.object(ai_profiles.provider_credentials, "get", return_value="test-token"),
            mock.patch.object(ai_http.Request, "send", autospec=True, side_effect=respond),
        ):
            session = practice_service.PracticeService(self.db).start(self.opts, lambda _: None)
        current = self.db.practice.current(session)
        self.assertEqual({c["text"] for c in current["choices"]}, {"ottenere / ricevere", "comprare", "dare"})
        self.assertIn("Italian", attempts[1])

    def test_resume_skips_old_mixed_choices_without_grading(self):
        """Reopen a pre-fix presentation with the wrong languages already shuffled."""
        key = self.db.reviews.candidates("to_reference")[0]["lookup_id"]
        item = dict(lookup_id=key, direction="to_reference", body_json="{}", validation_json="{}",
                    model="old", reasoning="low", prompt_version=2)
        saved = self.db.practice.cache([item])[key]
        choices = [{"text": word} for word in ("comprare", "ottenere", "geben")]
        rows = [dict(id=saved["id"], choices=choices, correct_idx=1)]
        session = self.db.practice.create(self.opts.model_dump(mode="json"), rows, practice.ReviewPolicy().document())
        self.assertIsNone(self.db.practice.current(session))
        summary = self.db.practice.summary(session)
        self.assertEqual((summary["invalid"], summary["correct"], summary["wrong"]), (1, 0, 0))

    def test_laptop_distractors_and_shared_words(self):
        """Check individual intrusions, phrases, legitimate overlap and reverse direction."""
        pair = self.db.pair
        forward = practice.Direction.TO_REFERENCE
        shared = [dict(text=word) for word in ("radio", "auto", "hotel")]
        for word in "erleben mitmachen Maske verkleidet klingen hören kaufen geben herkommen überholen".split():
            with self.subTest(word=word), self.assertRaisesRegex(ValueError, "Italian"):
                practice.display_choices([*shared[:2], dict(text=word)], pair, forward)
        self.assertEqual(practice.display_choices(shared, pair, forward), shared)
        german = [dict(text=word) for word in ("kaufen", "geben", "hören")]
        for direction in (practice.Direction.TO_LEARNING, practice.Direction.SOUND):
            self.assertEqual(practice.display_choices(german, pair, direction), german)
        with self.assertRaisesRegex(ValueError, "Italian"):
            practice.display_choices([*shared[:2], dict(text="andare kaufen")], pair, forward)
