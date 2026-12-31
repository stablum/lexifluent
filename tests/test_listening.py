"""Verify durable listening preparation, exact dictation and shared vocabulary review.

Example: tests use actual SQLite and scheduling, with offline sentence and speech providers.
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import listening_fixtures as audio
from tests import sentence_fixtures as fixtures
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_schema
from lexifluent import listening_tts
from lexifluent import listening_grade
from lexifluent import listening_voices
from lexifluent import practice_activity
from lexifluent import practice_tracks
from lexifluent import pronunciation
from lexifluent import sentence_practice as sentences
from lexifluent import sentence_service
from lexifluent import sentence_stats


class ListeningTests(unittest.TestCase):
    """Check actual learning and failure boundaries; e.g. one misheard word does not fail unrelated targets."""

    def setUp(self) -> None:
        """Seed only synthetic source clicks; e.g. no private vocabulary or paid service is involved."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        fixtures.seed(self.db)
        self.speech, self.provider = audio.Speech(), fixtures.FakeSentenceProvider()
        self.engine = sentence_service.SentenceService(self.db, self.provider, speech=self.speech)
        self.opts = fixtures.options(direction=sentences.Direction.DICTATION)

    def _row(self, *, background=False) -> dict:
        """Prepare and open an audio-backed question; e.g. a session starts only after its recordings exist."""

        session = self.engine.start(self.opts, lambda _: None, background=background)
        return self.db.sentence.current(session)

    def test_audio_stock_survives_restart_without_regeneration_or_exposure(self) -> None:
        """Consume checked text and both speech speeds exactly once; e.g. background work never counts as practice."""

        self.engine.start(self.opts, lambda _: None, background=True)
        self.assertIsNone(self.db.sentence.active("dictation"))
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        self.provider.available = self.speech.available = False
        reopened = sentence_service.SentenceService(self.db, self.provider, speech=self.speech)
        messages = []
        session = reopened.start(self.opts, messages.append)
        self.assertIn("Validated questions 1/1 · 100%", messages[-1])
        row = self.db.sentence.current(session)
        recording = self.db.listening.audio(row["question_id"])
        self.assertTrue(self.db.listening.audio_valid(recording))
        self.assertGreater(recording["slow_seconds"], recording["normal_seconds"])
        self.assertEqual((len(self.provider.calls), len(self.speech.calls)), (1, 1))

    def test_optional_pronunciation_reuses_speech_and_never_counts_as_an_answer(self) -> None:
        """Reuse a validated dictation take and cache both speeds for optional replay."""

        report = lambda _: None
        stock = listening_tts.Recordings(self.db).prepare(self.speech, ['Ik lees.'], report)
        normal = self.db.listening.paths(stock['Ik lees.'])['normal']
        reader = pronunciation.Audio(self.db, speech=self.speech)
        texts = ['Ik lees. Ik schrijf.', 'Ik lees.']
        messages = []
        clips = reader.prepare(texts, messages.append)
        self.assertTrue(messages[0].endswith('1/2 · 50%'))
        self.assertTrue(messages[-1].endswith('2/2 · 100%'))
        self.assertEqual([path for path, _ in clips[::2]], [normal, normal])
        self.assertEqual([text for text, _ in self.speech.calls], ['Ik lees.', 'Ik schrijf.'])
        self.assertEqual(set(self.speech.calls[-1][1]), {'normal', 'slow'})
        self.assertEqual(reader.prepare(texts, report), clips)
        self.assertEqual(reader.cached(texts), clips)
        self.assertEqual([duration for _, duration in reader.cached(texts, slow=True)], [0.2] * 3)
        self.assertIsNone(reader.cached(['Dit is nog niet opgenomen.']))
        self.assertEqual(len(self.speech.calls), 2)
        self.speech.calls[-1][1]['slow'].unlink()
        self.assertIsNone(reader.cached(texts, slow=True))
        self.assertTrue(reader.warm(texts, report))
        self.assertEqual(set(self.speech.calls[-1][1]), {'slow'})
        self.assertEqual(reader.cached(texts), clips)
        self.assertFalse(reader.warm(texts, report))
        self.assertEqual(practice_activity.read(self.db).answers, 0)

    def _slow_down(self, factor: float) -> None:
        """Save a factor and give the fake engine the same one, as `listening_voices.speech` does."""

        self.db.set_setting(listening_voices.SLOWDOWN_KEY, factor)
        self.speech.slowdown = listening_voices.slowdown(self.db)

    def test_new_slowdown_records_only_slow_takes_again(self) -> None:
        """Keep normal takes and earlier factors, e.g. so trying 2.0 and returning does not buy cloud speech twice."""

        report = lambda _: None
        stock, reader = listening_tts.Recordings(self.db), pronunciation.Audio(self.db, speech=self.speech)
        key = stock.prepare(self.speech, ['Ik lees.'], report)['Ik lees.']
        reader.prepare(['Ik schrijf.'], report)
        self._slow_down(2.0)
        self.assertFalse(self.db.listening.audio_valid(self.db.listening.asset(key)))
        self.assertIsNone(reader.cached(['Ik schrijf.'], slow=True))
        self.assertIsNotNone(reader.cached(['Ik schrijf.']))
        self.speech.calls.clear()
        stock.prepare(self.speech, ['Ik lees.'], report)
        self.assertTrue(reader.warm(['Ik schrijf.'], report))
        self.assertEqual([(text, set(paths)) for text, paths in self.speech.calls],
                         [('Ik lees.', {'slow'}), ('Ik schrijf.', {'slow'})])
        self.assertTrue(self.db.listening.audio_valid(self.db.listening.asset(key)))
        self._slow_down(listening_voices.SLOWDOWN)
        stock.prepare(self.speech, ['Ik lees.'], report)
        self.assertFalse(reader.warm(['Ik schrijf.'], report))
        self.assertEqual(len(self.speech.calls), 2)
        self.assertTrue(self.db.listening.audio_valid(self.db.listening.asset(key)))

    def test_render_finishing_after_a_new_slowdown_keeps_its_own_filename(self) -> None:
        """Never file a clip under another pace, e.g. when Settings changes during a cloud request."""

        stock = listening_tts.Recordings(self.db)
        self.db.set_setting(listening_voices.SLOWDOWN_KEY, 2.0)
        key = stock.prepare(self.speech, ['Ik lees.'], lambda _: None)['Ik lees.']
        self.assertTrue(self.db.listening.paths(key, listening_voices.SLOWDOWN)['slow'].is_file())
        self.assertFalse(self.db.listening.paths(key)['slow'].exists())
        self.assertFalse(self.db.listening.audio_valid(self.db.listening.asset(key)))

    def test_slowdown_setting_reaches_every_engine_and_ignores_damaged_values(self) -> None:
        """Share one factor between local and cloud voices, e.g. 2.1 for Piper, Zonos, Speechify and Cartesia."""

        cloud = dict(cloud_profile="account", cloud_voice="voice")
        configs = [listening_voices.Config(engine=name, **(cloud if name in {"speechify", "cartesia"} else {}))
                   for name in ("piper", "zonos", "speechify", "cartesia")]
        self.db.set_setting(listening_voices.SLOWDOWN_KEY, 2.1)
        self.assertEqual([listening_voices.speech(self.db, row).slowdown for row in configs], [2.1] * 4)
        for value in ("bad", "nan", "0", "1", "2.6", ""):
            self.db.set_setting(listening_voices.SLOWDOWN_KEY, value)
            self.assertEqual(listening_voices.slowdown(self.db), listening_voices.SLOWDOWN)

    def test_transcription_is_local_reveals_english_and_counts_only_submitted_effort(self) -> None:
        """Ignore case and punctuation while retaining the spoken words; e.g. replays add assistance, not extra practice answers."""

        row = self._row()
        self.db.listening.play(row["id"], "normal")
        self.db.listening.play(row["id"], "slow")
        self.assertEqual(practice_activity.read(self.db).answers, 0)
        answer = fixtures.DUTCH.upper().replace(".", "!")
        self.db.sentence.submit(row["id"], answer, 2300)
        self.provider.available = False
        result = self.engine.check(row["id"], lambda _: None)
        self.assertEqual(result["outcome"], "correct")
        self.assertEqual(result["grade"]["corrected_meaning"], fixtures.ENGLISH)
        self.assertEqual(self.provider.graded, [])
        day = practice_activity.read(self.db).week[-1]
        self.assertEqual((day.answers, day.listening, day.sentences), (1, 1, 0))
        data = sentence_stats.snapshot(self.db, listening=True)
        self.assertEqual((data["graded"], data["partial_score"], data["listens"], data["slow_listens"]), (1, 1, 2, 1))
        self.assertEqual(sentence_stats.snapshot(self.db)["graded"], 0)
        self.engine.check(row["id"], lambda _: None)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM word_transfers").fetchone()[0], 0)
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
        self.assertEqual(sum(word["attempts"] for word in self.db.reviews.candidates("dictation")), 3)
        self.assertTrue(all(word["card_json"] is None for word in self.db.reviews.candidates("to_reference")))

    def test_misheard_word_updates_dictation_recognition_only(self) -> None:
        """Retain partial listening credit without failing meanings, e.g. intelligentste differs from spoken slimste."""

        row = self._row()
        answer = fixtures.DUTCH.replace("slimste", "intelligentste")
        self.db.sentence.submit(row["id"], answer, 2100)
        result = self.engine.check(row["id"], lambda _: None)
        failed = [word for word in result["grade"]["words"] if not word["meaning_correct"]]
        self.assertEqual(len(failed), 1)
        candidates = {row["word_id"]: row for row in self.db.reviews.candidates("dictation")}
        self.assertEqual(candidates[failed[0]["word_id"]]["failures"], 1)
        self.assertTrue(all(row["failures"] == 0 for key, row in candidates.items() if key != failed[0]["word_id"]))
        score = sentence_stats.snapshot(self.db, listening=True)["partial_score"]
        self.assertGreater(score, 0.8)
        self.assertLess(score, 1)
        for direction in ("to_reference", "to_learning", "sound_alike"):
            self.assertTrue(all(word["attempts"] == 0 for word in self.db.reviews.candidates(direction)))
        self.db.sentence.flag(row["id"])
        self.assertTrue(all(word["card_json"] is None for word in self.db.reviews.candidates("dictation")))

    def test_alignment_handles_omissions_additions_and_supporting_word_changes(self) -> None:
        """Retain precise target evidence across different transcription errors; e.g. mishearing buurman does not fail slimste."""

        content = self._row()["content"]
        for answer in (fixtures.DUTCH.replace("slimste ", ""), fixtures.DUTCH + " Echt waar.",
                       fixtures.DUTCH.replace("buurman", "vriend"), "Ik hoorde iets anders."):
            with self.subTest(answer=answer):
                grade = listening_grade.grade(answer, content, pair=self.db.pair)
                self.assertFalse(grade.correct)
                self.assertEqual(grade.corrected, fixtures.DUTCH)
                self.assertTrue(grade.errors)
        grade = listening_grade.grade(fixtures.DUTCH.replace("buurman", "vriend"), content, pair=self.db.pair)
        self.assertTrue(all(word.correct for word in grade.words))

    def test_dictation_feedback_follows_the_reference_language(self) -> None:
        """Use Italian feedback and meaning when checking English dictation locally."""

        pair = language_pairs.LanguagePair.parse('en-it')
        content = {'learning_text': 'The train arrived early.', 'reference_text': 'Il treno è arrivato in anticipo.',
                   'words': [{'word_id': 1, 'learning_forms': ['train'], 'features': ['singular']}]}
        grade = listening_grade.grade('The train arrived early yesterday.', content, pair=pair)
        self.assertEqual(grade.corrected_meaning, 'Il treno è arrivato in anticipo.')
        self.assertIn('La trascrizione mostra', grade.explanation)
        self.assertEqual(grade.errors[0].correction, 'Rimuovi questo testo in più.')

    def test_dictation_ignores_quotes_and_apostrophe_style(self) -> None:
        """Accept what a keyboard types for a typographic script, but still require the apostrophe itself."""

        content = {'learning_text': '‘Oma’s foto’s… staan hier ’s avonds!’', 'reference_text': "‘Grandma's photos are here in the evening!’",
                   'words': [{'word_id': 1, 'learning_forms': ['foto’s'], 'features': ['plural']}]}
        for answer, correct in (("Oma's foto's staan hier 's avonds", True), ("Oma's fotos staan hier 's avonds", False)):
            grade = listening_grade.grade(answer, content, pair=self.db.pair)
            self.assertEqual((grade.correct, grade.words[0].correct), (correct, correct))

    def test_startup_removes_legacy_dictation_reviews_from_meaning_cards(self) -> None:
        """Upgrade recorded answers, e.g. preserve the dictation lapse while removing it from English meaning review."""

        row = self._row()
        self.db.sentence.submit(row["id"], fixtures.DUTCH.replace("slimste", "slimmere"), 1100)
        self.engine.check(row["id"], lambda _: None)
        with self.db._connect() as conn:
            conn.execute("PRAGMA user_version = 0")
            conn.execute("DELETE FROM settings WHERE key='practice_skill_reviews_rebuilt'")
            conn.execute("""
                INSERT INTO word_transfers(word_id,lookup_id,direction,sentence_id,correct,answered_at,elapsed_ms,
                                           scheduler_json,include_early,scheduled)
                SELECT l.word_id,l.id,'to_reference',p.id,a.meaning_correct,p.answered_at,p.elapsed_ms,s.scheduler_json,0,1
                FROM sentence_assessments a JOIN vocab_lookups l ON l.id=a.lookup_id
                JOIN sentence_presentations p ON p.id=a.presentation_id JOIN sentence_sessions s ON s.id=p.session_id
            """)
            conn.execute("INSERT INTO practice_states SELECT word_id,'to_reference',card_json,due_at FROM sentence_states")
        self.assertTrue(any(word["card_json"] for word in self.db.reviews.candidates("to_reference")))
        self.db.initialize()
        self.db.initialize()
        candidates = self.db.reviews.candidates("dictation")
        self.assertEqual(sum(row["failures"] for row in candidates), 1)
        self.assertEqual(sum(row["attempts"] for row in candidates), 3)
        self.assertTrue(all(word["card_json"] is None for word in self.db.reviews.candidates("to_reference")))
        self.assertEqual(self.db.sentence.get(row["id"])["outcome"], "wrong")

    def test_speech_failure_and_deleted_cache_reuse_approved_question_text(self) -> None:
        """Repair audio without purchasing a replacement question; e.g. a failed download cannot strand its unused approvals."""

        self.speech.available = False
        with self.assertRaises(OSError):
            self.engine.start(self.opts, lambda _: None, background=True)
        self.assertIsNone(self.db.sentence.active())
        self.speech.available = True
        row = self._row()
        self.assertEqual(len(self.provider.calls), 1)
        recording = self.db.listening.audio(row["question_id"])
        paths = self.db.listening.paths(recording["cache_key"])
        paths["slow"].unlink()
        # An unexposed foreground round follows the same materialization path on reuse.
        with self.db._connect() as conn:
            conn.execute("UPDATE sentence_presentations SET shown_at=NULL WHERE id=?", (row["id"],))
        self.engine.start(self.opts, lambda _: None)
        self.assertTrue(paths["slow"].is_file())
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(set(self.speech.calls[-1][1]), {"slow"})

    def test_migration_preserves_pending_answer_draft_and_foreign_keys(self) -> None:
        """Upgrade a genuine pre-listening schema without changing learner history; e.g. queued translations remain correctable."""

        path = self.db.path.with_name("old.sqlite3")
        old = library_db.LibraryDb(path)
        schema = library_schema._SCHEMA.replace("'to_reference','to_learning','dictation'", "'to_reference','to_learning'")
        with mock.patch.object(library_schema, "_SCHEMA", schema):
            old.initialize()
        with old._connect() as conn:
            conn.execute("PRAGMA user_version = 0")
        fixtures.seed(old)
        engine = sentence_service.SentenceService(old, self.provider, speech=self.speech)
        row = old.sentence.current(engine.start(fixtures.options(), lambda _: None))
        old.sentence.submit(row["id"], "Mijn bestaande antwoord", 1200)
        before = old.sentence.get(row["id"])
        old.initialize()
        self.assertEqual(old.sentence.get(row["id"]), before)
        engine.start(self.opts, lambda _: None)
        with old._connect() as conn:
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(conn.execute("SELECT state FROM sentence_checks WHERE presentation_id=?", (row["id"],)).fetchone()[0], "queued")

    def test_corrupt_speech_is_rebuilt_and_duplicate_text_is_synthesized_once(self) -> None:
        """Check recording identity as well as playable headers; e.g. altered speech cannot be taught from a stale metadata row."""

        self.opts = self.opts.model_copy(update={"count": 2})
        self.engine.start(self.opts, lambda _: None, background=True)
        self.assertEqual(len(self.speech.calls), 1)
        policy = {"model": self.provider.model, "reasoning": self.provider.reasoning, "prompt_version": self.engine.start.prompt_version}
        rows = self.db.stock.questions(practice_tracks.Track.LISTENING, self.opts, policy)
        cached = self.db.listening.audio(rows[0]["id"])
        path = self.db.listening.paths(cached["cache_key"])["normal"]
        raw = path.read_bytes()
        path.write_bytes(raw[:-2] + b"\x01\x01")
        self.assertFalse(self.db.listening.audio_valid(cached))
        self.engine.start(self.opts, lambda _: None)
        self.assertTrue(self.db.listening.audio_valid(self.db.listening.audio(rows[0]["id"])))
        self.assertEqual(len(self.provider.calls), 1)

    def test_piper_reports_each_recording_across_batches(self):
        """Show job nine of ten at 80% while both speeds of that job are pending."""
        speech = listening_tts.PiperSpeech(self.db.path.parent, language=self.db.pair.learning)
        speech._model = self.db.path.parent / "test.onnx"
        messages = []
        progress = listening_tts.AudioProgress(messages.append, 8, 10)

        def worker(cmd, *, output_filter, **kwargs):
            """Replay the actual line boundaries emitted by the isolated Piper worker."""
            for idx in (1, 2):
                line = f"Preparing Piper speech {idx}/2"
                self.assertEqual(output_filter(line), line)
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(listening_tts.proc, "run", side_effect=worker):
            speech.render_many([("secret", {}), ("answer", {})], progress)
        self.assertIn("Recording 9/10 · 80% complete", messages[-2])
        self.assertIn("Recording 10/10 · 90% complete", messages[-1])
        self.assertFalse(any("secret" in msg or "100%" in msg for msg in messages))

    def test_native_speech_failure_is_reported_and_manifest_is_cleaned(self) -> None:
        """Contain native runtime exits in the child process; e.g. a failed espeak initialization cannot terminate the GUI host."""

        speech = listening_tts.PiperSpeech(self.db.path.parent, language=self.db.pair.learning)
        speech._model = self.db.path.parent / "verified-test-voice.onnx"
        paths = {"normal": self.db.path.parent / "normal.wav"}
        failed = subprocess.CompletedProcess([], 1, stdout="Native phonemizer failed")
        with mock.patch.object(listening_tts.proc, "run", return_value=failed):
            with self.assertRaisesRegex(RuntimeError, "phonemizer failed"):
                speech.render(fixtures.DUTCH, paths, lambda _: None)
        self.assertFalse(list(self.db.path.parent.glob("synthesis-*.json")))
        self.assertFalse(paths["normal"].exists())

    def test_one_audio_repair_updates_every_question_sharing_the_asset(self) -> None:
        """Normalize shared speech provenance instead of copying hashes onto questions; e.g. stochastic re-synthesis cannot invalidate a sibling question."""

        self.opts = self.opts.model_copy(update={"count": 2})
        self.engine.start(self.opts, lambda _: None, background=True)
        policy = {"model": self.provider.model, "reasoning": self.provider.reasoning, "prompt_version": self.engine.start.prompt_version}
        rows = self.db.stock.questions(practice_tracks.Track.LISTENING, self.opts, policy)
        first = self.db.listening.audio(rows[0]["id"])
        paths = self.db.listening.paths(first["cache_key"])
        # Real neural synthesis may produce different valid PCM bytes on a later render.
        paths["normal"].write_bytes(paths["normal"].read_bytes()[:-2] + b"\x01\x01")
        self.db.listening.store(rows[0]["id"], first["cache_key"], first["voice_profile"], paths)
        other = self.db.listening.audio(rows[1]["id"])
        self.assertTrue(self.db.listening.audio_valid(other))
        self.assertNotEqual(first["normal_sha256"], other["normal_sha256"])
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM listening_assets").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM listening_audio").fetchone()[0], 2)
