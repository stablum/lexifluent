"""Generate every practice destination in isolated catalogs, optionally using live Workers AI."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

from lexifluent import ai_http, ai_profiles, comprehension, comprehension_service, grammar_practice, grammar_service
from lexifluent import language_pairs, library_db
from lexifluent import openai_client, practice, practice_ready, practice_round, practice_service, practice_tracks, pronunciation, resource_usage
from lexifluent import sentence_practice, sentence_service, verb_forms, verb_practice, verb_service, verb_tables
from lexifluent import word_order, word_order_service
from tests import listening_fixtures, practice_fixtures


CATALOG = os.environ.get("LEXIFLUENT_LIVE_CLOUDFLARE_DB")
Track = practice_tracks.Track
# Common targets with several audible neighbours for the pronunciation-only exercise.
SOUND_TERMS = [("kaart", "map", "Ik leg de kaart op tafel."), ("kat", "cat", "De kat zit op een stoel."),
               ("boot", "boat", "De boot ligt in de haven."), ("raam", "window", "Ik doe het raam dicht.")]


class GrammarGenerationTests(unittest.TestCase):
    """Cover mixed and focused Dutch gaps through the local syllabus."""

    def test_all_grammar_topics(self):
        """Publish full rounds for articles, adjective endings and prepositions."""
        for topic in ("", *grammar_practice.topics("nl")):
            with self.subTest(topic=topic or "mixed"), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                db = library_db.LibraryDb(root / "library" / "catalog.sqlite3")
                db.initialize()
                opts = grammar_practice.Options(topic=topic, count=2)
                with resource_usage.track(root):
                    round_id = db.grammar.start(opts, require_full=True)
                self.assertIsNotNone(round_id)
                self.assertEqual(db.grammar.summary(round_id)["planned"], opts.count)
                self.assertEqual(resource_usage.Ledger(root).entries(), ())


class ExerciseRecoveryTests(unittest.TestCase):
    """Check recovery independently of provider availability, e.g. a first round can use approved cards only."""

    def setUp(self):
        """Give the production service an isolated Workers AI profile and catalog."""
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = library_db.LibraryDb(root / "library" / "catalog.sqlite3")
        self.db.initialize()
        profile = ai_profiles.Profile.edited("Workers AI", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-token")
        self.enterContext(ai_profiles.snapshot(ai_profiles.Settings((profile,), (profile.id,))))

    def test_sound_round_can_start_with_no_workers_ai(self):
        """Supply reviewed Dutch contrasts for saved words and still prepare their audio."""
        practice_fixtures.seed(self.db, SOUND_TERMS)
        speech = listening_fixtures.Speech()
        engine = practice_service.PracticeService(self.db, audio=pronunciation.Audio(self.db, speech=speech))
        opts = practice.RoundOptions(direction=practice.Direction.SOUND, count=2)
        messages = []
        with mock.patch.object(openai_client, "responses_api_request", side_effect=AssertionError("Unexpected text request")):
            round_id = engine.start(opts, messages.append)
        self.assertTrue(any("Validated questions 2/2 · 100%" in msg and "0/2 · 0%" in msg for msg in messages))
        self.assertEqual(self.db.practice.summary(round_id)["planned"], 2)
        self.assertEqual(len(speech.calls), 2)

    def test_request_failure_does_not_publish_incomplete_sound_round(self):
        """Surface a network outage when only one of two sound questions is ready."""
        practice_fixtures.seed(self.db, [SOUND_TERMS[0], ("winkel", "shop", "De winkel is open.")])
        speech = listening_fixtures.Speech()
        engine = practice_service.PracticeService(self.db, audio=pronunciation.Audio(self.db, speech=speech))
        opts = practice.RoundOptions(direction=practice.Direction.SOUND, count=2)
        with mock.patch.object(openai_client, "responses_api_request", side_effect=ai_http.NetworkError("offline")) as send:
            with self.assertRaises(ai_http.NetworkError):
                messages = []
                engine.start(opts, messages.append)
        self.assertIn("1/2 · 50%", messages[-1])
        self.assertIn("Checking words 2/2", messages[-1])
        self.assertIsNone(self.db.practice.active())
        send.assert_called_once()

    def test_progress_across_word_batches(self):
        """Show the first six validated words while the last two are still pending."""
        practice_fixtures.seed(self.db, practice_fixtures.TERMS + SOUND_TERMS)
        provider = practice_fixtures.FakeGenerator()
        engine = practice_service.PracticeService(self.db, provider)
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=8)
        messages = []
        engine.start(opts, messages.append)
        self.assertEqual([len(batch) for batch, _ in provider.calls], [6, 2])
        self.assertTrue(any("Validated questions 6/8 · 75%" in msg for msg in messages))
        self.assertIn("8/8 · 100%", messages[-1])

    def test_one_checked_question_stays_cached_until_the_round_is_complete(self):
        """Keep a single approval for retry when the provider rejects the remaining candidates."""
        practice_fixtures.seed(self.db)
        provider = practice_fixtures.FakeGenerator()
        generate = provider.generate
        accepted = None

        def selective(rows, direction):
            """Approve only the first vocabulary item for the duration of this scenario."""
            nonlocal accepted
            accepted = accepted or rows[0]["lookup_id"]
            results = generate(rows, direction)
            for item in results:
                item["verdict"]["valid"] = item["draft"]["lookup_id"] == accepted
            return results

        engine = practice_service.PracticeService(self.db, provider)
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=2)
        messages = []
        with mock.patch.object(provider, "generate", side_effect=selective):
            with self.assertRaisesRegex(practice_round.IncompleteRound, "1 of 2"):
                engine.start(opts, messages.append, background=True)
        self.assertIsNone(self.db.practice.active())
        self.assertIn("Validated questions 1/2 · 50%", messages[-1])
        self.assertFalse(any("100%" in msg for msg in messages))
        messages.clear()
        with self.assertRaises(practice_ready.RoundNotReady):
            engine.start(opts, messages.append, cached_only=True)
        with mock.patch.object(provider, "generate", wraps=generate) as retry:
            round_id = engine.start(opts, messages.append, cached_first=True)
        self.assertEqual(self.db.practice.summary(round_id)["planned"], 2)
        self.assertTrue(any("1/2 · 50%" in msg for msg in messages))
        self.assertIn("2/2 · 100%", messages[-1])
        self.assertEqual(sum(len(call.args[0]) for call in retry.call_args_list), 1)

    def test_single_item_standby_cannot_satisfy_ten(self):
        """Reproduce a fresh catalog with one saved word and a previously staged short round."""
        practice_fixtures.seed(self.db, SOUND_TERMS[:1])
        engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        opts = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=10)
        engine.start(opts.model_copy(update={"count": 1}), lambda _: None, background=True)
        with self.assertRaises(practice_ready.RoundNotReady):
            engine.start(opts, lambda _: None, cached_only=True)
        with self.assertRaisesRegex(practice_round.NothingToPractice, "Only 1 of 10"):
            engine.start(opts, lambda _: None)
        self.assertIsNone(self.db.practice.active())
        terms = [(f"woord{i}", f"term {i}", f"Ik leer woord{i} vandaag.") for i in range(9)]
        practice_fixtures.seed(self.db, terms)
        engine.start(opts, lambda _: None, background=True)
        session = engine.start(opts, lambda _: None, cached_only=True)
        self.assertEqual(self.db.practice.summary(session)["planned"], 10)


@unittest.skipUnless(CATALOG, "Set LEXIFLUENT_LIVE_CLOUDFLARE_DB to opt in to live generation")
class WorkersAIExerciseTests(unittest.TestCase):
    """Use production generators and independent audits with synthetic vocabulary."""

    @classmethod
    def setUpClass(cls):
        """Read only the saved profile metadata and let Lexifluent use the OS credential store."""
        uri = Path(CATALOG).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as conn:
            row = conn.execute("SELECT value FROM settings WHERE key='ai_provider_profiles'").fetchone()
        saved = json.loads(row[0]) if row else {}
        provider = ai_profiles.Provider.CLOUDFLARE
        profiles = [ai_profiles.Profile(**(item | {"provider": provider}))
                    for item in saved.get("profiles", []) if item["provider"] == provider.value]
        if not profiles:
            raise RuntimeError("The selected catalog has no saved Cloudflare Workers AI profile")
        default = saved.get("text_ids") or [saved.get("text_id")]
        order = saved.get("overrides", {}).get("practice", default)
        by_id = {item.id: item for item in profiles}
        profile = next((by_id[key] for key in order if key in by_id), profiles[0])
        cls.settings = ai_profiles.Settings((profile,), (profile.id,))
        profile.api_key()  # Fail before running every track if this process cannot access the vault.

    def test_word_quizzes(self):
        """Cover both directions, typed reverse recall, the Sound alike quiz and word dictation."""
        for track in (Track.WORD_TO_REFERENCE, Track.WORD_TO_LEARNING, Track.SOUND, Track.WORD_DICTATION):
            with self.subTest(track=track.value):
                self._generate(track, practice.RoundOptions(direction=track.direction, count=2))
        with self.subTest(track=Track.WORD_TO_LEARNING.value, typed=True):
            opts = practice.RoundOptions(direction=practice.Direction.TO_LEARNING, count=2, typed=True)
            self._generate(Track.WORD_TO_LEARNING, opts, label="practice:to_learning (typed)")

    def test_sentence_translation_and_dictation(self):
        """Build both translation directions and the separately generated dictation round."""
        for track in Track:
            if track.kind == "sentence":
                with self.subTest(track=track.value):
                    self._generate(track, sentence_practice.Options(direction=track.direction, count=2))

    def test_verb_exercises(self):
        """Generate full transformations and standalone conjugations from starter verbs."""
        for track, opts_type in ((Track.VERBS, verb_practice.Options), (Track.VERB_FORMS, verb_forms.Options),
                                 (Track.VERB_TABLE, verb_tables.Options)):
            with self.subTest(track=track.value):
                self._generate(track, opts_type(source="starter", count=2))

    def test_sentence_builders(self):
        """Check both the word-block audit and the phrase/clause-block audit."""
        for track in (Track.WORD_ORDER, Track.PHRASE_ORDER):
            with self.subTest(track=track.value):
                self._generate(track, word_order.Options(variant=track.variant, count=2))

    def test_grammar_beyond_dutch(self):
        """Write and blindly solve German gaps, since only Dutch has a built-in set."""
        self._generate(Track.GRAMMAR, grammar_practice.Options(count=2), pair=language_pairs.LanguagePair("de", "it"))

    def test_passages(self):
        """Generate reading and listening passages with multiple-choice and open questions."""
        for track in (Track.READ_COMPREHENSION, Track.LISTEN_COMPREHENSION):
            with self.subTest(track=track.value):
                opts = comprehension.Options(direction=track.direction, level=comprehension.Level.B1,
                                             paragraphs=2, mc=2, open=1, words=2)
                self._generate(track, opts)

    def _generate(self, track, opts, *, label=None, pair=language_pairs.DEFAULT):
        """Require live text inference and an exact-size round, using silent WAVs for audio tracks."""
        name = label or track.value
        started = time.monotonic()
        print(f"\n{name}: generating {opts.count} exercises", flush=True)

        def report(message):
            """Keep the last generation or audit stage visible during live inference."""
            print(f"  {message}", flush=True)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = library_db.LibraryDb.at_root(pair.root(root))
            db.initialize()
            if pair == language_pairs.DEFAULT:
                practice_fixtures.seed(db, SOUND_TERMS if track == Track.SOUND else practice_fixtures.TERMS)
            speech = listening_fixtures.Speech()
            factories = {
                "practice": lambda: practice_service.PracticeService(db, audio=pronunciation.Audio(db, speech=speech)),
                "sentence": lambda: sentence_service.SentenceService(db, speech=speech),
                "verb": lambda: verb_service.VerbService(db),
                "grammar": lambda: grammar_service.Service(db),
                "word_order": lambda: word_order_service.Service(db),
                "comprehension": lambda: comprehension_service.ComprehensionService(db, speech=speech),
            }
            try:
                with ai_profiles.snapshot(self.settings), resource_usage.track(root):
                    round_id = factories[track.kind]().start(opts, report)
                summary = db.practice_op(track.kind, "summary")(round_id)
                self.assertEqual(summary["planned"], opts.count)
                report(f"Published {summary['planned']}/{opts.count} checked exercises")
                self.assertEqual(summary["invalid"], 0)
                if track in {Track.SOUND, Track.WORD_DICTATION, Track.LISTENING, Track.LISTEN_COMPREHENSION}:
                    self.assertTrue(speech.calls, "listening content should reach the audio preparation stage")
            finally:
                entries = resource_usage.Ledger(root).entries()
                workers = [entry.usage for entry in entries if entry.kind == resource_usage.Kind.TEXT
                           and entry.provider == self.settings.chain()[0].spec.label]
                attempts = sum(usage.attempts for usage in workers)
                replies = sum(usage.responses for usage in workers)
                print(f"  {name}: {replies}/{attempts} Workers AI HTTP replies in {time.monotonic() - started:.1f}s", flush=True)
            if track not in {Track.SOUND, Track.WORD_DICTATION}:
                self.assertGreaterEqual(replies, 2, "generation and independent review both use Workers AI")
