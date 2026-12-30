"""Replay the German–Italian Groq error and inspect the resulting task totals."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib import error

from lexifluent import ai_health, ai_http, ai_performance, ai_profiles, ai_quota
from lexifluent import language_pairs, library_db, practice_round, resource_usage
from lexifluent import word_order, word_order_generate, word_order_service
from tests import practice_fixtures


def _failure(code="json_validate_failed"):
    """Reproduce a body cut off by the HTTP reader, e.g. a batch with 13 tiles."""
    data = {"message": "Generated JSON does not match the expected schema. maxItems: got 13, want 10",
            "code": code, "failed_generation": "private draft" * 1000}
    body = io.BytesIO(json.dumps({"error": data}).encode())
    return error.HTTPError("url", 400, "Bad request", {}, body)


def _confirm(questions):
    """Supply a complete bilingual alignment after the separate blind reconstruction."""
    key, = questions
    pair = questions[key]
    link = dict(learning_text=[pair["learning_text"]], reference_text=[pair["reference_text"]])
    return {key: dict(valid=True, reason="", links=[link], situation_issue="", target_issue="", reference_issue="")}


class PerformanceTests(unittest.TestCase):
    """Exercise the real request and caching path with deterministic provider replies."""

    def setUp(self):
        """Pin a Groq profile and isolate both ledgers, e.g. on a fresh laptop."""
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pair = language_pairs.LanguagePair.parse("de-it")
        self.db = library_db.LibraryDb(self.pair.root(root) / "library/catalog.sqlite3")
        self.db.initialize()
        self.profile = ai_profiles.Profile.edited("private account", ai_profiles.Provider.GROQ, "", "fake")
        settings = ai_profiles.Settings((self.profile,), (self.profile.id,))
        self.enterContext(ai_profiles.snapshot(settings, draft_keys={self.profile.credential: "secret-key"}))
        self.enterContext(resource_usage.track(root))
        self.enterContext(ai_health.track(root))
        self.ledger = resource_usage.Ledger(root)
        self.engine = word_order_service.Service(self.db)
        self.opts = word_order.Options(count=1, extras=2)  # The replies below supply two extra blocks.

    def test_bad_completion_then_approved_replacement(self):
        """One malformed generation consumes a draft slot and never reaches the independent solver."""
        practice_fixtures.seed(self.db, [("Stil", "stile", "Ihr Stil ist klar.")])
        tiles = ["sie", "liest", "das Buch,", "weil", "ihr", "der Stil", "gefällt"]
        calls = []

        def respond(req, timeout):
            """Choose the canonical solution from the shuffled text, e.g. keep 'der Stil' intact."""
            data = json.loads(req.data)
            doc = json.loads(data["messages"][1]["content"])
            calls.append(doc)
            if len(calls) == 1:
                raise _failure()
            if "targets" in doc:
                target, = doc["targets"]
                self.assertNotIn("private draft", str(target))
                extras = [dict(text=t, why="Cambia il significato.") for t in ("er", "obwohl")]
                result = {"questions": [dict(word_id=target["word_id"], target_form="Stil",
                         pattern=target["pattern"], reference_text="Legge il libro perché le piace lo stile.",
                         tiles=tiles, extras=extras, explanation="Il verbo va alla fine della subordinata.")]}
            elif "blocks" in (q := next(iter(doc["questions"].values()))):
                words = [t.lower().strip(",") for t in tiles]
                self.assertCountEqual(q["blocks"], words + ["er", "obwohl"])
                self.assertEqual((q["use"], q["leave_out"]), (len(tiles), 2))
                result = {next(iter(doc["questions"])): dict(rejection="", orders=[words])}
            else:
                result = _confirm(doc["questions"])
            return json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()

        with mock.patch.object(ai_http, "_read", side_effect=respond):
            session = self.engine.start(self.opts, lambda msg: None)
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(self.db.prep.session_questions("word_order", session)), 1)
        rows = {r.task: r.stats for r in self.ledger.results()}
        gen = rows["word_order/de-it/generate"]
        self.assertEqual((gen.attempts, gen.usable, gen.invalid, gen.checked, gen.approved), (2, 1, 1, 1, 1))
        self.assertEqual(rows["word_order/de-it/review"].usable, 2)
        for value in ("private draft", "private account", "secret-key", "Stil", self.profile.credential):
            self.assertNotIn(value.encode(), self.ledger.path.read_bytes())

    def test_german_review_cannot_move_ist_into_the_weil_clause(self):
        """Replay the HP correction through a rejected review, replacement, cache and local grading."""
        practice_fixtures.seed(self.db, [("hart", "duro", "Der Stein ist hart.")])
        correct = "Der Stein ist hart, weil er lange im Wasser lag."
        wrong = "Der Stein hart, weil er ist im Wasser lange lag."
        # The solver gets the words without their commas.
        replies = iter([text.lower().replace(",", "").split() for text in (wrong, correct)])
        reviews = []

        def respond(req, timeout):
            """Keep the writer consistent and vary just the independent German reconstruction."""
            data = json.loads(req.data)
            doc = json.loads(data["messages"][1]["content"])
            if "targets" in doc:
                target, = doc["targets"]
                extras = [dict(text=t, why="Cambia il significato.") for t in ("weich", "obwohl")]
                result = {"questions": [dict(word_id=target["word_id"], target_form="hart",
                          pattern=target["pattern"], reference_text="La pietra è dura, perché è rimasta a lungo nell'acqua.",
                          tiles=correct.split(), extras=extras, explanation="Il verbo ist segue il soggetto Der Stein.")]}
            elif "blocks" in (q := next(iter(doc["questions"].values()))):
                reviews.append(q)
                self.assertCountEqual(q["blocks"], correct.lower().replace(",", "").split() + ["weich", "obwohl"])
                result = {next(iter(doc["questions"])): dict(rejection="", orders=[next(replies)])}
            else:
                result = _confirm(doc["questions"])
            return json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()

        with mock.patch.object(ai_http, "_read", side_effect=respond):
            session = self.engine.start(self.opts, lambda _: None)
        self.assertEqual(len(reviews), 2)
        row = self.db.word_order.current(session)
        self.assertEqual(json.loads(row["body_json"])["learning_text"], correct)
        answer = self.db.word_order.answer(row["id"], list(range(11)), 800)
        self.assertEqual(answer["outcome"], "correct")
        self.assertEqual(json.loads(answer["grade_json"])["partial"], 1.0)

    def test_failure_boundaries(self):
        """Exhaust exactly two draft attempts, but surface a real request error immediately."""
        practice_fixtures.seed(self.db, [("Stil", "stile", "Ihr Stil ist klar.")])
        with mock.patch.object(ai_http, "_read", side_effect=[_failure(), _failure()]) as read:
            with self.assertRaises(practice_round.IncompleteRound):
                self.engine.start(self.opts, lambda msg: None)
            self.assertEqual(read.call_count, 2)
        with mock.patch.object(ai_http, "_read", side_effect=_failure("invalid_schema")) as read:
            with self.assertRaises(ai_http.RequestError):
                self.engine.start(self.opts, lambda msg: None)
            self.assertEqual(read.call_count, 1)

    def test_variant_schema(self):
        """Constrain both solution and extra sizes, including a zero-distractor request."""
        generator = word_order_generate.Generator(pair=self.pair)
        for variant, bounds, count in (("words", (5, 10), 0), ("phrases", (4, 7), 3)):
            opts = word_order.Options(variant=variant, extras=count)
            with mock.patch.object(ai_http, "_read", side_effect=_failure("invalid_schema")) as read:
                with self.assertRaises(ai_http.RequestError):
                    generator.generate([{"word_id": 13}], opts)
            request = json.loads(read.call_args.args[0].data)
            schema = request["response_format"]["json_schema"]["schema"]
            fields = schema["$defs"]["Proposal"]["properties"]
            self.assertIn("reference_text", fields)
            if variant == "phrases":
                extra = schema["$defs"]["PhraseExtra"]["properties"]["text"]
                for phrase in (fields["tiles"]["items"], extra):
                    self.assertEqual(phrase["minItems"], 2)
                    self.assertEqual(phrase["items"]["type"], "string")
            else:
                self.assertEqual(fields["tiles"]["items"]["type"], "string")
            for name, limits in (("tiles", bounds), ("extras", (count, count + 1 if count else 0))):
                self.assertEqual((fields[name]["minItems"], fields[name]["maxItems"]), limits)

    def test_phrase_arrays_become_whole_blocks_before_review(self):
        """A German phrase and distractor stay intact through the provider boundary, e.g. am Morgen."""
        generator = word_order_generate.Generator(pair=self.pair)
        opts = word_order.Options(variant="phrases", extras=1)
        tiles = ["nach dem langen Gespräch", "ging die Lehrerin", "in den Garten,", "weil die Sonne schien"]
        draft = dict(word_id=13, pattern="fronting", target_form="Garten",
                     tiles=[tile.split() for tile in tiles],
                     extras=[dict(text=["am", "Morgen"], why="Cambia il momento.")],
                     reference_text="Dopo il lungo colloquio la maestra andò in giardino perché splendeva il sole.",
                     explanation="Il verbo segue il primo gruppo di parole.")
        with mock.patch("lexifluent.openai_client.responses_api_request") as call:
            call.return_value = {"output_text": json.dumps({"questions": [draft]})}
            result, = generator.generate([{"word_id": 13}], opts)
        result.check(13, opts, language="de")
        self.assertEqual(result.bank, [*tiles[:2], "in den Garten", ",", tiles[3], "am Morgen"])
        self.assertEqual(result.learning_text, "Nach dem langen Gespräch ging die Lehrerin in den Garten, weil die Sonne schien.")

    def test_fallback_writer_and_reviewer(self):
        """Only the replacement writer receives draft credit, even when the original model reviews."""
        backup = self.profile._replace(model="openai/gpt-oss-120b", effort="low")
        chain = (self.profile, backup)
        send = mock.Mock(side_effect=[ai_http.RequestError("busy", status=429), "draft"])
        with ai_performance.exercise("word_order", self.pair) as job:
            ai_quota.route(chain, send)
            ai_quota.route((self.profile,), lambda _: "audit")
            job.checked(1, 2)
        rows = {(r.task, r.model): r.stats for r in self.ledger.results()}
        task = "word_order/de-it/generate"
        self.assertEqual(rows[task, self.profile.spec.text_model].limited, 1)
        writer = rows[task, "openai/gpt-oss-120b [low]"]
        self.assertEqual((writer.approved, writer.checked), (1, 2))
        self.assertEqual(rows["word_order/de-it/review", self.profile.spec.text_model].checked, 0)

    def test_passage_question_batches_stay_on_generation_route(self):
        """Count a passage once for approval, e.g. its question writer does not act as the reviewer."""
        chain = (self.profile,)
        with ai_performance.exercise("passage", self.pair) as job:
            with job.writing():
                for part in ("text", "questions", "questions"):
                    ai_quota.route(chain, lambda _: part)
            ai_quota.route(chain, lambda _: "audit")
            job.checked(1, 1)
        rows = {r.task: r.stats for r in self.ledger.results()}
        draft = rows["passage/de-it/generate"]
        self.assertEqual((draft.attempts, draft.approved, draft.checked), (3, 1, 1))
        self.assertEqual(rows["passage/de-it/review"].attempts, 1)

    def test_routing_learns_by_exercise_and_stage(self):
        """A failed Word order draft leaves the same model eligible for review and phrase writing."""
        backup = self.profile._replace(model="openai/gpt-oss-120b")
        chain = (self.profile, backup)
        calls = []
        with ai_performance.exercise("word_order", self.pair):
            with self.assertRaises(ai_http.InvalidOutput):
                ai_quota.route(chain, mock.Mock(side_effect=ai_http.InvalidOutput("bad draft")))
        with ai_performance.exercise("word_order", self.pair):
            ai_quota.route(chain, calls.append)
            ai_quota.route(chain, calls.append)
        with ai_performance.exercise("word_order:phrases", self.pair):
            ai_quota.route(chain, calls.append)
        self.assertEqual(calls, [backup, self.profile, self.profile])
