"""Exercise real source-linked discovery, scheduling and paid-work boundaries.

Example: a quiz distractor becomes vocabulary only after it was selected and independently verified.
"""

import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import listening_fixtures
from tests import practice_fixtures
from tests import sentence_fixtures
from tests import test_shared_learning as shared
from lexifluent import library_db
from lexifluent import practice
from lexifluent import practice_activity
from lexifluent import practice_service
from lexifluent import practice_stats
from lexifluent import sentence_practice
from lexifluent import sentence_service
from lexifluent import vocabulary_accretion as accretion
from lexifluent import vocabulary_accretion_worker
from lexifluent import vocabulary_learning as learning
from lexifluent import vocabulary_worker


def lexeme(lemma: str, meaning: str) -> learning.Lexeme:
    """Keep fixture dictionaries explicit; e.g. markt has its own meaning market."""

    return learning.Lexeme(lemma=lemma, meaning=meaning, part_of_speech="noun")


class Provider:
    """Supply bounded offline linguistic proposals; e.g. calls reveal whether negative results are reused."""

    def __init__(self) -> None:
        """Allow verification failures without discarding generation; e.g. retry must preserve one proposal call."""

        self.generated, self.verified = [], []
        self.fix = None
        self.splits = []
        self.available = True
        self.accept = True

    def analyse(self, jobs):
        """Return real-word confusions only for selected/typed mistakes; e.g. ordinary dictionary words are negative findings."""

        self.generated.append([row["id"] for row in jobs])
        results = []
        for row in jobs:
            document = row["document"]
            fixes = [self.fix] if self.fix and document["kind"] != "compound" else []
            roots = {word["lemma"] for word in document["lexemes"]}
            for fix in fixes:
                roots.update(word.lemma for word in (fix.intended, fix.confused) if word)
            splits = self.splits if self.splits and self.splits[0].lemma in roots else []
            results.append(accretion.Analysis(id=row["id"], vocabulary=fixes, splits=splits))
        return results

    def verify(self, jobs):
        """Observe separate checking and controlled rejection; e.g. verifier downtime publishes no vocabulary."""

        self.verified.append([row["id"] for row in jobs])
        if not self.available:
            raise ConnectionError("verifier offline")
        return {row["id"]: self.accept for row in jobs}


class AccretionTests(unittest.TestCase):
    """Keep vocabulary eligibility, provenance and reviews consistent across every discovery path."""

    def setUp(self) -> None:
        """Use an empty real catalog and fake provider; e.g. no user vocabulary or API key is read."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        self.provider = Provider()
        self.worker = vocabulary_accretion_worker.Worker(self.db, "test-owner", self.provider)

    def _drain(self) -> None:
        """Bound recovery so accidental requeue loops fail visibly; e.g. component creation cannot recursively grow paid work."""

        for _ in range(20):
            if not self.worker.step():
                return
        self.fail("Enrichment did not settle")

    def _quiz(self, direction=practice.Direction.TO_LEARNING) -> dict:
        """Choose one genuinely wrong real-word option; e.g. markt versus winkel in either direction."""

        if not self.db.vocab.summary():
            practice_fixtures.seed(self.db, [("winkel", "shop", "De winkel is open.")])
        engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        opts = practice.RoundOptions(direction=direction, count=1, include_early=True)
        session = engine.start(opts, lambda _: None, cached_first=True)
        row = self.db.practice_current(session)
        text = "markt" if direction == practice.Direction.TO_LEARNING else "market"
        selected = next(idx for idx, item in enumerate(row["choices"]) if item["text"] == text)
        self.provider.fix = learning.Correction(typed=text, learning_text=["winkel"], reference_text=["shop"],
                                               intended=lexeme("winkel", "shop"), confused=lexeme("markt", "market"),
                                               note="A market and a shop are different places.")
        return self.db.practice_answer(row["id"], selected, False, 1700)

    def _listening(self, old: str, new: str) -> dict:
        """Grade dictation locally before any dictionary inference; e.g. supporting words are not original targets."""

        sentence_fixtures.seed(self.db)
        engine = sentence_service.SentenceService(self.db, sentence_fixtures.FakeSentenceProvider(),
                                                  speech=listening_fixtures.Speech())
        opts = sentence_fixtures.options(direction=sentence_practice.Direction.DICTATION)
        session = engine.start(opts, lambda _: None)
        row = self.db.sentence_current(session)
        self.db.sentence_submit(row["id"], row["content"]["learning_text"].replace(old, new), 1400)
        return engine.check(row["id"], lambda _: None)

    def test_diminutive_keeps_click_and_adds_only_independently_verified_base(self) -> None:
        """Keep hamertje and hamer independently playable even if a translator reduced the lemma."""

        practice_fixtures.seed(self.db, [("hamertje", "little hammer", "Dit hamertje is klein.")])
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET lemma='hamer',lemma_norm='hamer',lemma_meaning='hammer'")
        self.provider.splits = [accretion.Split(lemma="hamertje", parts=[
            accretion.Part(text="hamer", word=lexeme("hamer", "hammer")),
            accretion.Part(text="tje", word=None)])]
        self.db.vocab.seed_audits()
        self.worker.step()
        self.assertEqual(len(self.db.reviews.candidates("to_reference")), 1)
        self._drain()
        self.db.vocab.seed_audits()
        self._drain()
        words = {word["lemma"]: word for word in self.db.reviews.candidates("to_reference")}
        self.assertEqual(set(words), {"hamertje", "hamer"})
        self.assertEqual(practice.lexeme(words["hamertje"])["meaning"], "little hammer")
        self.assertEqual(words["hamer"]["clicks"], 0)
        self.assertIsNone(words["hamer"]["card_json"])
        self.assertEqual(len(self.db.vocab.history("nl", "hamer")), 1)
        self.assertTrue(self.db.vocab.compounds(words["hamertje"]["lookup_id"])[0].diminutive)
        self.assertEqual((len(self.provider.generated), len(self.provider.verified)), (1, 1))

    def test_rejected_diminutive_never_adds_a_guessed_stem(self) -> None:
        """Keep a lookalike intact when independent review vetoes a proposed split."""

        practice_fixtures.seed(self.db, [("meisje", "girl", "Een meisje.")])
        self.provider.splits = [accretion.Split(lemma="meisje", parts=[
            accretion.Part(text="meis", word=lexeme("meis", "girl")),
            accretion.Part(text="je", word=None)])]
        self.provider.accept = False
        self._drain()
        self.assertEqual([word["lemma"] for word in self.db.reviews.candidates("to_reference")], ["meisje"])
        self.assertEqual(len(self.provider.verified), 1)

    def test_clicked_nested_compound_adds_unassessed_components_with_real_parent_history(self) -> None:
        """Discover reusable words without fake mistakes; e.g. fietsbandventiel adds fietsband, fiets, band and ventiel."""

        practice_fixtures.seed(self.db, [("fietsbandventiel", "bicycle tyre valve", "Het fietsbandventiel lekt.")])
        self.provider.splits = [
            accretion.Split(lemma="fietsbandventiel", parts=[
                accretion.Part(text="fietsband", word=lexeme("fietsband", "bicycle tyre")),
                accretion.Part(text="ventiel", word=lexeme("ventiel", "valve"))]),
            accretion.Split(lemma="fietsband", parts=[
                accretion.Part(text="fiets", word=lexeme("fiets", "bicycle")),
                accretion.Part(text="band", word=lexeme("band", "tyre"))])]
        self._drain()
        words = {word["lemma"]: word for word in self.db.reviews.candidates("to_learning")}
        self.assertEqual(set(words), {"fietsbandventiel", "fietsband", "fiets", "band", "ventiel"})
        for name in ("fiets", "band", "ventiel", "fietsband"):
            word = words[name]
            self.assertEqual((word["clicks"], word["mistakes"], word["videos"], word["failures"]), (0, 0, 0, 0))
            self.assertIsNone(word["card_json"])
            self.assertEqual(self.db.vocab.history("nl", name)[0]["origin"], "component")
        self.assertEqual((len(self.provider.generated), len(self.provider.verified)), (1, 1))
        self.assertEqual([split.lemma for split in self.db.vocab.compounds(words["fietsband"]["lookup_id"])], ["fietsband"])
        self.db.vocab.seed_audits()
        self._drain()
        self.assertEqual(len(self.provider.generated), 1)
        with self.db._connect() as conn:
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_selected_quiz_confusion_is_imported_once_per_answer_in_both_directions(self) -> None:
        """Keep original quiz failures single and import only the selected distractor; e.g. kantoor is never selected."""

        for direction in (practice.Direction.TO_REFERENCE, practice.Direction.TO_LEARNING):
            with self.subTest(direction=direction):
                self.setUp()
                first = self._quiz(direction)
                self._drain()
                terms = {word["lemma"]: word for word in self.db.reviews.candidates(direction.value)}
                self.assertEqual(set(terms), {"winkel", "markt"})
                self.assertEqual((terms["winkel"]["failures"], terms["markt"]["failures"]), (1, 1))
                self.assertEqual(terms["markt"]["meaning"], "market")
                calls = len(self.provider.generated), len(self.provider.verified)
                # Limit the next round to the original target while retaining the new actual dictionary word.
                original = [terms["winkel"]]
                with mock.patch.object(self.db.reviews, "candidates", return_value=original):
                    second = self._quiz(direction)
                self._drain()
                self.assertEqual((len(self.provider.generated), len(self.provider.verified)), calls)
                terms = {word["lemma"]: word for word in self.db.reviews.candidates(direction.value)}
                self.assertEqual((terms["winkel"]["failures"], terms["markt"]["failures"]), (2, 2))
                self.assertEqual(practice_activity.read(self.db).answers, 2)
                self.assertEqual(practice_stats.snapshot(self.db)["totals"]["attempts"], 4)
                self.db.practice_flag(first["id"])
                if first["question_id"] != second["question_id"]:
                    self.assertEqual(next(row for row in self.db.reviews.candidates(direction.value) if row["lemma"] == "markt")["failures"], 1)
                    self.db.practice_flag(second["id"])
                self.assertNotIn("markt", {row["lemma"] for row in self.db.reviews.candidates(direction.value)})
                self.assertTrue(all(row["failures"] == 0 for row in self.db.reviews.candidates(direction.value)))

    def test_existing_component_keeps_its_dictionary_identity_and_review_progress(self) -> None:
        """Reuse learned constituents without resetting their schedules; e.g. winkel remains the same word inside winkelcentrum."""

        self._quiz()
        self._drain()
        before = next(word for word in self.db.reviews.candidates("to_learning") if word["lemma"] == "winkel")
        practice_fixtures.seed(self.db, [("winkel", "shop", "De winkel is open."),
                                       ("winkelcentrum", "shopping centre", "Het winkelcentrum is open.")])
        self.provider.splits = [accretion.Split(lemma="winkelcentrum", parts=[
            accretion.Part(text="winkel", word=lexeme("winkel", "shop")),
            accretion.Part(text="centrum", word=lexeme("centrum", "centre"))])]
        self._drain()
        after = next(word for word in self.db.reviews.candidates("to_learning") if word["lemma"] == "winkel")
        self.assertEqual([before[key] for key in ("word_id", "card_json", "due_at", "attempts", "failures")],
                         [after[key] for key in ("word_id", "card_json", "due_at", "attempts", "failures")])
        self.assertEqual(after["components"], 1)

    def test_listening_imports_legitimate_supporting_word_confusion_after_local_feedback(self) -> None:
        """Add both heard and genuinely written dictionary words; e.g. buurman versus vriend leaves original targets correct."""

        row = self._listening("buurman", "vriend")
        self.assertEqual(row["outcome"], "wrong")
        self.assertNotIn("vriend", {word["lemma"] for word in self.db.reviews.candidates("to_reference")})
        self.provider.fix = learning.Correction(typed="vriend", learning_text=["buurman"], reference_text=["neighbour"],
                                               intended=lexeme("buurman", "neighbour"), confused=lexeme("vriend", "friend"),
                                               note="The script says neighbour; the written word means friend.")
        self._drain()
        terms = {word["lemma"]: word for word in self.db.reviews.candidates("to_reference")}
        self.assertIn("buurman", terms)
        self.assertIn("vriend", terms)
        self.assertTrue(all(word["attempts"] == word["mistakes"] == 0 for word in terms.values()))
        self.assertEqual(self.db.vocab.history("nl", "vriend")[0]["origin"], "listening")
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        self.db.sentence_flag(row["id"])
        self.assertNotIn("vriend", {word["lemma"] for word in self.db.reviews.candidates("to_reference")})
        with self.db._connect() as conn:
            self.assertIsNone(conn.execute("SELECT * FROM practice_states WHERE word_id=?", (terms["vriend"]["word_id"],)).fetchone())

    def test_listening_target_synonym_fails_only_the_spoken_target(self) -> None:
        """Distinguish synonyms from the spoken wording, e.g. quarantine the meaning schedule from a slimste lapse."""

        self._listening("slimste", "intelligentste")
        self.provider.fix = learning.Correction(typed="intelligentste", learning_text=["slimste"], reference_text=["cleverest"],
                                               intended=lexeme("slim", "clever"), confused=lexeme("intelligent", "intelligent"),
                                               note="Both are real words; only slimste was spoken.")
        self._drain()
        terms = {word["lemma"]: word for word in self.db.reviews.candidates("dictation")}
        self.assertEqual((terms["slim"]["failures"], terms["intelligent"]["failures"]), (1, 0))
        self.assertTrue(all(word["card_json"] is None for word in self.db.reviews.candidates("to_reference")))

    def test_listening_discovery_preserves_direct_target_evidence(self) -> None:
        """Keep word discoveries distinct from direct target evidence, e.g. preserve a correctly heard occurrence of fiets."""

        self._listening("buurman", "fiets")
        self.provider.fix = learning.Correction(typed="fiets", learning_text=["buurman"], reference_text=["neighbour"],
                                               intended=lexeme("buurman", "neighbour"), confused=lexeme("fiets", "bicycle"),
                                               note="Fiets was substituted for neighbour, despite another correct bicycles occurrence.")
        self._drain()
        word = next(word for word in self.db.reviews.candidates("dictation") if word["lemma"] == "fiets")
        self.assertEqual((word["attempts"], word["failures"]), (1, 0))

    def test_imported_compound_reuses_embedded_splits_without_duplicate_component_events(self) -> None:
        """Use one combined request for new words and their components; e.g. buurman adds buur/man once each."""

        row = self._listening("buurman", "vriend")
        self.provider.fix = learning.Correction(typed="vriend", learning_text=["buurman"], reference_text=["neighbour"],
                                               intended=lexeme("buurman", "neighbour"), confused=lexeme("vriend", "friend"),
                                               note="The script says neighbour; the written word means friend.")
        self.provider.splits = [accretion.Split(lemma="buurman", parts=[
            accretion.Part(text="buur", word=lexeme("buur", "neighbour")),
            accretion.Part(text="man", word=lexeme("man", "man"))])]
        self._drain()
        self.assertEqual((len(self.provider.generated), len(self.provider.verified)), (1, 1))
        history = self.db.vocab.history("nl", "buur")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["title"], "Component of buurman")
        self.db.sentence_flag(row["id"])
        self.assertNotIn("buur", {word["lemma"] for word in self.db.reviews.candidates("to_reference")})

    def test_background_service_backfills_old_failures_without_another_click(self) -> None:
        """Resume after an upgrade without opening practice; e.g. previously saved quiz mistakes enrich in the library."""

        from tests import test_vocabulary

        self._quiz()
        with self.db._connect() as conn:
            conn.execute("DELETE FROM vocab_audit_sources")
            conn.execute("DELETE FROM vocab_audits")
        service = vocabulary_worker.VocabularyService(self.db, auditor=self.provider)
        try:
            service.start()
            test_vocabulary.wait_for(lambda: "markt" in {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
        finally:
            service.close()
            service._threads[2].join(3)
        self.assertEqual(practice_activity.read(self.db).answers, 1)

    def test_background_service_survives_a_busy_catalog(self) -> None:
        """Retry both startup and later steps; e.g. another process holds the SQLite write lock."""

        from tests import test_vocabulary

        self._quiz()
        locked = sqlite3.OperationalError("database is locked")
        seed = mock.Mock(side_effect=[locked, None])
        claim = mock.Mock(side_effect=[locked, *([mock.DEFAULT] * 1000)], wraps=self.db.vocab.claim_audits)
        service = vocabulary_worker.VocabularyService(self.db, auditor=self.provider)
        with (mock.patch.object(self.db.vocab, "seed_audits", seed), mock.patch.object(self.db.vocab, "claim_audits", claim),
              mock.patch.object(vocabulary_worker, "_ACCRETION_RETRY_SECONDS", 0.01)):
            try:
                service.start()
                test_vocabulary.wait_for(lambda: "markt" in {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
            finally:
                service.close()
                service._threads[2].join(3)
        self.assertEqual(seed.call_count, 2)
        self.assertEqual((len(self.provider.generated), len(self.provider.verified)), (1, 1))

    def test_source_reported_during_verification_cannot_publish_or_starve_other_work(self) -> None:
        """Check source validity again on publication; e.g. a saved paid result remains reusable but inactive after reporting."""

        row = self._quiz()
        self.worker.step()
        jobs = self.db.vocab.claim_audits("verifier")
        self.db.practice_flag(row["id"])
        self.db.vocab.save_verdicts("verifier", self.provider.verify(jobs))
        self._drain()
        self.assertNotIn("markt", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
        practice_fixtures.seed(self.db, [("winkel", "shop", "De winkel is open."), ("anders", "different", "Het is anders.")])
        self.assertGreater(self.worker.step(), 0)

    def test_rejected_and_empty_findings_are_cached_without_publishing_words(self) -> None:
        """Avoid repeated paid attempts after a conservative rejection; e.g. a verifier veto remains a negative finding."""

        self._quiz()
        self.provider.accept = False
        self._drain()
        self.assertNotIn("markt", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
        calls = len(self.provider.generated), len(self.provider.verified)
        self.db.vocab.seed_audits()
        self._drain()
        self.assertEqual((len(self.provider.generated), len(self.provider.verified)), calls)

    def test_verification_retry_reuses_proposal_and_reporting_during_http_prevents_import(self) -> None:
        """Preserve work across outage and source invalidation; e.g. reported market confusion cannot publish later."""

        row = self._quiz()
        self.worker.step()
        self.provider.available = False
        self.worker.step()
        self.assertIn("failed", self.db.vocab.audit_status())
        self.assertNotIn("markt", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
        generated = len(self.provider.generated)
        self.db.vocab.retry_audits()
        self.provider.available = True
        self._drain()
        self.assertEqual(len(self.provider.generated), generated)
        self.assertIn("markt", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
        self.db.practice_flag(row["id"])
        self.db.vocab.seed_audits()
        self._drain()
        self.assertNotIn("markt", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})

    def test_stale_lease_is_recovered_but_old_completion_cannot_publish(self) -> None:
        """Exclude simultaneous workers and protect lease replacement; e.g. an old negative finding cannot erase a valid proposal."""

        self._quiz()
        jobs = self.db.vocab.claim_audits("old")
        self.assertTrue(jobs)
        self.assertFalse(self.db.vocab.claim_audits("new"))
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_audits SET lease_until=0")
        reclaimed = self.db.vocab.claim_audits("new")
        self.db.vocab.save_proposals("old", self.provider.analyse(jobs))
        self.assertEqual(self.db.vocab.audit_status(), {"working": len(jobs)})
        self.db.vocab.save_proposals("new", self.provider.analyse(reclaimed))
        self._drain()
        self.assertIn("markt", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})

    def test_sentence_imports_share_compound_queue_and_cached_backfill(self) -> None:
        """Cover the existing intended/confused importer too; e.g. veilig and zeker each receive one reusable morphology audit."""

        case = shared.SharedLearningTests(methodName="runTest")
        case.setUp()
        self.addCleanup(case.doCleanups)
        case._wrong()
        worker = vocabulary_accretion_worker.Worker(case.db, "shared", self.provider)
        while worker.step():
            pass
        with case.db._connect() as conn:
            lemmas = {json.loads(row[0])["lexemes"][0]["lemma"] for row in conn.execute("SELECT document_json FROM vocab_audits")}
        self.assertTrue({"veilig", "zeker"} <= lemmas)
        calls = len(self.provider.generated)
        case.db.vocab.seed_audits()
        self.assertEqual(worker.step(), 0)
        self.assertEqual(len(self.provider.generated), calls)

    def test_invalid_decompositions_and_ungrounded_confusions_are_rejected(self) -> None:
        """Enforce structural evidence independently of LLM approval; e.g. no orphan split or unexplained letters."""

        document = dict(kind="compound", lexemes=[lexeme("kinderwagen", "pram").model_dump()])
        parts = [accretion.Part(text="kind", word=lexeme("kind", "child")), accretion.Part(text="wagen", word=lexeme("wagen", "cart"))]
        bad = accretion.Analysis(id=1, vocabulary=[], splits=[accretion.Split(lemma="kinderwagen", parts=parts)])
        with self.assertRaisesRegex(ValueError, "reconstruct"):
            bad.check(document)
        good = bad.model_copy(deep=True)
        good.splits[0].parts.insert(1, accretion.Part(text="er", word=None))
        good.check(document)
        good.splits[0].lemma = "anders"
        with self.assertRaisesRegex(ValueError, "disconnected"):
            good.check(document)

    def test_one_invalid_proposal_preserves_other_batch_results_and_focused_repair(self) -> None:
        """Checkpoint per item before repair; e.g. one broken winkel split does not purchase anders twice."""

        practice_fixtures.seed(self.db, [("winkel", "shop", "De winkel is open."), ("anders", "different", "Het is anders.")])
        jobs = self.db.vocab.claim_audits("batch")
        proposals = self.provider.analyse(jobs)
        bad = next(item for item in proposals if item.id == jobs[0]["id"])
        bad.splits = [accretion.Split(lemma="winkel", parts=[
            accretion.Part(text="win", word=lexeme("win", "profit")),
            accretion.Part(text="kl", word=lexeme("kl", "invalid"))])]
        self.db.vocab.save_proposals("batch", proposals)
        self.assertEqual(self.db.vocab.audit_status(), {"done": 1, "failed": 1})
        self.db.vocab.retry_audits()
        repairs = self.db.vocab.claim_audits("repair")
        self.assertEqual([row["id"] for row in repairs], [bad.id])
        self.assertIn("previous_proposal", repairs[0]["repair"])
        self.db.vocab.save_proposals("repair", [accretion.Analysis(id=bad.id, vocabulary=[], splits=[])])
        self._drain()
        self.assertEqual(self.db.vocab.audit_status(), {"done": 2})

    def test_cleanup_archives_sources_and_preserves_answers_without_reimport(self) -> None:
        """Remove reviewed errors from active vocabulary only; e.g. a saved quiz answer remains in activity history."""

        row = self._quiz()
        removed = self.db.remove_vocabulary([dict(language="nl", lemma="winkel", reason="Reviewed synthetic incorrect source word.",
                                                   evidence=dict(context="Synthetic cleanup fixture"))])
        self.assertEqual(removed, ["winkel"])
        self._drain()
        self.assertNotIn("winkel", {word["lemma"] for word in self.db.reviews.candidates("to_learning")})
        self.assertEqual(practice_activity.read(self.db).answers, 1)
        with self.db._connect() as conn:
            archive = conn.execute("SELECT archived_json FROM vocab_exclusions WHERE lemma_norm='winkel'").fetchone()[0]
            self.assertTrue(json.loads(archive)["vocab_clicks"])
            self.assertEqual(conn.execute("SELECT outcome FROM practice_presentations WHERE id=?", (row["id"],)).fetchone()[0], "wrong")
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_cleanup_retires_exercises_for_the_same_spelling_in_two_languages(self) -> None:
        """Keep equal spellings apart within one sweep; e.g. an English winkel cannot shield the Dutch exercise."""

        lookup_id = self._quiz()["lookup_id"]
        with self.db._connect() as conn:
            word_id = conn.execute("INSERT INTO vocab_words(language,normalized) VALUES('en','winkel')").lastrowid
            conn.execute("INSERT INTO vocab_lookups(cache_key,word_id,context_json,model,reasoning,prompt_version,updated_at) "
                         "VALUES('en:winkel',?,'{}','fixture','low',1,0)", (word_id,))
        removed = self.db.remove_vocabulary([dict(language=language, lemma="winkel", reason="Synthetic misread word.", evidence=["fixture"])
                                             for language in ("nl", "en")])
        self.assertEqual(removed, ["winkel", "winkel"])
        with self.db._connect() as conn:
            flags = [row[0] for row in conn.execute("SELECT flagged_at FROM practice_questions WHERE lookup_id=?", (lookup_id,))]
        self.assertTrue(flags and all(flags))

    def test_cleanup_can_independently_retain_valid_constituents(self) -> None:
        """Avoid losing good vocabulary when its parent was bogus; e.g. verified fiets and band remain unassessed."""

        self.test_clicked_nested_compound_adds_unassessed_components_with_real_parent_history()
        self.db.remove_vocabulary([dict(language="nl", lemma="fietsbandventiel", reason="Synthetic invalid parent for cleanup verification.",
                                       evidence=dict(context="Synthetic fixture"), keep_components=["fietsband", "fiets", "band", "ventiel"])])
        words = {word["lemma"]: word for word in self.db.reviews.candidates("to_learning")}
        self.assertEqual(set(words), {"fietsband", "fiets", "band", "ventiel"})
        self.assertTrue(all(word["failures"] == 0 for word in words.values()))

    def test_spelling_correction_restores_quarantine_and_preserves_progress(self) -> None:
        """Correct a clear typo instead of losing its history; e.g. eindordeel becomes eindoordeel with an exact updated span."""

        practice_fixtures.seed(self.db, [("eindordeel", "final judgment", "Dat is het eindordeel.")])
        word = self.db.reviews.candidates("to_reference")[0]
        policy = practice.ReviewPolicy()
        result = policy.answer(None, correct=False, unsure=False, now=time.time(), elapsed_ms=1000)
        with self.db._connect() as conn:
            self.db.reviews.save_state(conn, dict(word_id=word["word_id"], direction="to_reference"), result)
        self.db.remove_vocabulary([dict(language="nl", lemma="eindordeel", reason="Clearly misspelled final-judgment compound.",
                                       evidence=dict(sentence="Dat is het eindordeel."))])
        fixed = self.db.vocab.repair([dict(language="nl", old="eindordeel", new="eindoordeel", reason="Established compound spelling.",
                                                surfaces={"eindordeel": "eindoordeel"})])
        after = self.db.reviews.candidates("to_reference")[0]
        self.assertEqual((after["word_id"], after["surface"], after["lemma"], after["clicks"]),
                         (word["word_id"], "eindoordeel", "eindoordeel", 1))
        self.assertEqual(after["card_json"], result["after_json"])
        context = json.loads(after["context_json"])
        start, end = context["span"]
        self.assertEqual(context["sentence"][start:end], "eindoordeel")
        self.assertEqual(fixed[0]["new"], "eindoordeel")
        with self.db._connect() as conn:
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
