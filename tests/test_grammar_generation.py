"""Practise grammar in languages without built-in gaps, from the checked draft to the native page."""

import itertools
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtTest, QtWidgets

from lexifluent import grammar_generate
from lexifluent import grammar_practice as grammar
from lexifluent import grammar_service
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import library_practice
from lexifluent import library_practice_ready
from lexifluent import openai_client
from lexifluent import practice_ready
from lexifluent import practice_round
from lexifluent import practice_tracks

GERMAN = language_pairs.LanguagePair("de", "it")


class Provider:
    """Write numbered German gaps, e.g. to refuse a batch or see which topics were requested."""

    model, reasoning = "fixture-grammar", "low"

    def __init__(self) -> None:
        """Approve everything until a test limits it."""

        self.calls = []
        self.approve = None  # Gaps approved per batch, or None for all.
        self._number = itertools.count(1)

    def generate(self, topics: list[str], context: dict) -> tuple[list, list[str]]:
        """Return the approved part of a batch, e.g. two of six."""

        self.calls.append((topics, context))
        gaps = [(topic, grammar.Gap(f"Satz {next(self._number)} mit ____ Wort.", "dem", "Mit regge il dativo.",
                                    translation="Frase con la parola.")) for topic in topics]
        return gaps[:self.approve], [f"refused {len(topics)}"]


def catalog(test: unittest.TestCase, pair: language_pairs.LanguagePair = GERMAN) -> library_db.LibraryDb:
    """Open an empty catalog for a pair, e.g. a new German learner."""

    base = Path(test.enterContext(tempfile.TemporaryDirectory()))
    db = library_db.LibraryDb.at_root(pair.root(base))
    db.initialize()
    return db


class TopicTests(unittest.TestCase):
    """Check what each course offers without a catalog."""

    def test_every_language_can_practise_grammar(self) -> None:
        """Offer a choice of topics in all languages, with instructions for the writer."""

        for code in language_pairs.SPEECH_CODES:
            pair = language_pairs.LanguagePair(code, "eo")
            with self.subTest(language=code):
                self.assertIn(practice_tracks.Track.GRAMMAR, practice_tracks.for_pair(pair))
                offered = grammar.topics(code)
                self.assertGreaterEqual(len(offered), 2)
                if code not in grammar.BUILT_IN:
                    self.assertTrue(all(grammar.TOPICS[topic].brief for topic in offered))
        self.assertEqual(grammar.topics("nl"), ("article", "adjective_ending", "preposition"))
        self.assertNotIn("case", grammar.topics("es"))
        self.assertIn("counter", grammar.topics("ja"))

    def test_only_dutch_with_english_has_the_verb_curricula(self) -> None:
        """Keep verb transformations where their material exists."""

        verbs = {track for track in practice_tracks.Track if track.kind == "verb"}
        self.assertEqual(len(verbs), 3)
        self.assertTrue(verbs.issubset(practice_tracks.for_pair(language_pairs.DEFAULT)))
        for pair in (GERMAN, language_pairs.LanguagePair("nl", "it")):
            self.assertFalse(verbs.intersection(practice_tracks.for_pair(pair)))

    def test_mistakes_lead_to_topics_of_their_language(self) -> None:
        """Send a preposition error to particles in Japanese and to prepositions in German."""

        error = {"kind": "preposition", "evidence": "für", "correction": "auf"}
        grade = {"errors": [error, dict(error, kind="spelling")], "words": [], "corrected": ""}
        self.assertEqual(grammar.targets(grade, "de"), {grammar.Target("preposition")})
        self.assertEqual(grammar.targets(grade, "ja"), {grammar.Target("particle")})
        self.assertEqual(grammar.corrections(grade, "de"), [{"topic": "preposition", "wrong": "für", "right": "auf"}])
        form = {"feature": "adjective_ending", "correct": False}
        grade = {"errors": [], "words": [{"forms": [form]}], "corrected": ""}
        self.assertEqual(grammar.targets(grade, "de"), {grammar.Target("adjective_ending")})
        self.assertEqual(grammar.targets(grade, "en"), set())


class CheckerTests(unittest.TestCase):
    """Drive the real writer and solver contracts with canned replies."""

    def _generate(self, drafts: list[dict], solutions: list[dict]) -> tuple[list, list[str], list]:
        """Answer both requests of one batch and keep what was sent."""

        generator, sent = grammar_generate.Generator(pair=GERMAN), []

        def request(schema, prompt, document):
            """Validate like the transport does, e.g. unknown fields are refused."""

            sent.append(document)
            if len(sent) == 1:
                return schema.model_validate({"questions": [dict(draft, gap_id=idx, notes="") for idx, draft in enumerate(drafts, 1)]})
            return schema.model_validate(dict(zip(schema.model_fields, solutions, strict=True)))

        topics = ["preposition", "case", "adjective_ending", "case"][:len(drafts)]
        with mock.patch.object(generator, "_request", side_effect=request):
            gaps, problems = generator.generate(topics, {"recent_sentences": []})
        return gaps, problems, sent

    def test_only_uniquely_solved_gaps_are_kept(self) -> None:
        """Keep one answer, and refuse an ambiguous sentence, a missing clue and a reported fault."""

        drafts = [dict(prompt="Ich warte ___ den Bus.", answer="auf", clue="", reference_text="Aspetto l'autobus."),
                  dict(prompt="Ich helfe ____ (der Mann).", answer="dem Mann", clue="der Mann", reference_text="Aiuto l'uomo."),
                  dict(prompt="Ein ____ Hund bellt.", answer="großer", clue="", reference_text="Un cane grande abbaia."),
                  dict(prompt="Wir gehen in ____.", answer="den Park", clue="der Park", reference_text="Andiamo nel parco.")]
        solved = dict(explanation="Warten regge auf e l'accusativo.", answers=["Auf"], issue="")
        solutions = [solved, dict(solved, answers=["dem Mann"]), dict(solved, answers=["den Park", "dem Park"])]
        gaps, problems, sent = self._generate(drafts, solutions)
        self.assertEqual([(topic, gap.text, gap.answer) for topic, gap in gaps],
                         [("preposition", "Ich warte ____ den Bus.", "auf"),
                          ("case", "Ich helfe ____ (der Mann).", "dem Mann")])
        self.assertEqual(gaps[0][1].explanation, "Warten regge auf e l'accusativo.")
        self.assertEqual(gaps[0][1].translation, "Aspetto l'autobus.")
        self.assertEqual(len(problems), 2)
        self.assertIn("dictionary form", problems[0])
        self.assertIn("den Park, dem Park", problems[1])
        self.assertEqual(sent[1]["exercises"]["gap_1"],
                         {"topic": grammar.TOPICS["preposition"].brief, "prompt": "Ich warte ____ den Bus.", "reference_text": "Aspetto l'autobus."})
        self.assertNotIn("answer", str(sent[1]))

    def test_unusable_batch_needs_no_second_request(self) -> None:
        """Skip the solver when no draft has exactly one gap."""

        draft = dict(prompt="____ warte ____ den Bus.", answer="Ich", clue="", reference_text="Aspetto l'autobus.")
        gaps, problems, sent = self._generate([draft], [])
        self.assertEqual((gaps, len(problems), len(sent)), ([], 1, 1))

    def test_translation_with_notes_is_refused(self) -> None:
        """Never show the answer above the gap, as a live model did with 'Correzione: ...'."""

        base = dict(prompt="Ich warte ____ den Bus.", answer="auf", clue="")
        for text in ("Aspetto l'autobus. Correzione: warten regge 'auf'.", "Aspetto l'autobus (auf).",
                     "Aspetto l'autobus. Warten regge l'accusativo.", "Aspetto l'autobus" + " molto" * 40):
            with self.subTest(text=text):
                gaps, problems, sent = self._generate([dict(base, reference_text=text)], [])
                self.assertEqual((gaps, len(sent)), ([], 1))
                self.assertIn("without notes", problems[0])

    def test_abbreviations_and_times_are_no_notes(self) -> None:
        """Accept ordinary translations, e.g. 'Mr. Weber', which looks like two sentences."""

        draft = dict(gap_id=1, notes="", prompt="Herr Weber wartet ____ den Bus.", answer="auf", clue="")
        for text in ("Mr. Weber is waiting for the bus.", "Il sig. Weber aspetta l'autobus delle 10:30."):
            with self.subTest(text=text):
                draft["reference_text"] = text
                self.assertEqual(grammar_generate.Draft(**draft).question("preposition"), draft["prompt"])

    def test_clue_names_only_the_missing_words(self) -> None:
        """Avoid 'Ich helfe ____ (die Frau) Frau.', where only the article is missing."""

        draft = dict(gap_id=1, notes="", prompt="Ich helfe ____ Frau.", answer="der", reference_text="Aiuto la donna.")
        for clue in ("die Frau", "(die)"):
            self.assertEqual(grammar_generate.Draft(**draft, clue=clue).question("case"), "Ich helfe ____ (die) Frau.")
        with self.assertRaisesRegex(ValueError, "dictionary form"):
            grammar_generate.Draft(**draft, clue="Frau").question("case")


class StockTests(unittest.TestCase):
    """Fill and consume a German catalog through the service."""

    def setUp(self) -> None:
        """Start without vocabulary, which grammar does not need."""

        self.db = catalog(self)
        self.provider = Provider()
        self.engine = grammar_service.Service(self.db, self.provider)

    def _answer_all(self, session: str) -> None:
        """Finish a round correctly, which moves its gaps into the future."""

        while row := self.db.grammar.current(session):
            self.db.grammar.submit(row["id"], row["answer"], 900)

    def test_background_stock_opens_a_round_without_another_request(self) -> None:
        """Write once in the background, practise at once, and ask for more only after answers use it up."""

        opts = grammar.Options(count=5)
        self.assertTrue(self.engine.needs(opts))
        with self.assertRaises(practice_ready.RoundNotReady):
            self.engine.start(opts, lambda _: None, cached_only=True)
        self.engine.start(opts, lambda _: None, background=True)
        self.assertIsNone(self.db.grammar.active())
        self.assertFalse(self.engine.needs(opts))
        session = self.engine.start(opts, lambda _: None, cached_only=True, cached_first=True, fresh=True)
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(self.db.grammar.summary(session)["planned"], 5)
        self.assertFalse(self.engine.needs(opts), "an unanswered round needs no spare")
        self._answer_all(session)
        self.assertTrue(self.engine.needs(opts))
        self.assertFalse(self.engine.needs(opts.model_copy(update={"include_early": True})))
        self.engine.start(opts, lambda _: None, background=True)
        recent = self.provider.calls[1][1]["recent_sentences"]
        self.assertIn("Satz 1 mit ____ Wort.", recent)

    def test_topics_are_spread_and_a_focus_writes_only_its_own(self) -> None:
        """Cover all six German topics at first, then fill just the chosen one."""

        self.engine.start(grammar.Options(count=5), lambda _: None, background=True)
        self.assertEqual(set(self.provider.calls[0][0]), set(grammar.topics("de")))
        mixed = self.engine.start(grammar.Options(count=5), lambda _: None)
        focused = self.engine.start(grammar.Options(topic="case", count=3), lambda _: None)
        self.assertEqual(set(self.provider.calls[-1][0]), {"case"})
        self.assertEqual({self.db.grammar.current(focused)["topic"]}, {"case"})
        self.assertEqual(self.db.grammar.active(), mixed)

    def test_partial_batches_are_saved_and_the_budget_is_bounded(self) -> None:
        """Pass refusals on, keep approved gaps after a shortfall and finish from them later."""

        self.provider.approve = 1
        with self.assertRaisesRegex(practice_round.IncompleteRound, "2 of 5"):
            self.engine.start(grammar.Options(count=5), lambda _: None)
        self.assertEqual(len(self.provider.calls), 2)
        self.assertEqual(self.provider.calls[1][1]["previous_problems"], ["refused 6"])
        self.assertEqual(self.db.prep.status("grammar")["reason"], "incomplete")
        self.provider.approve = None
        session = self.engine.start(grammar.Options(count=5), lambda _: None)
        self.assertEqual(len(self.provider.calls), 3)
        self.assertEqual(self.db.grammar.summary(session)["planned"], 5)

    def test_malformed_reply_is_retried_once_and_then_reported(self) -> None:
        """Recover from one broken reply, but name the cause when none is usable."""

        broken = openai_client.StructuredOutputError("bad JSON")
        good = self.provider.generate
        with mock.patch.object(self.provider, "generate", side_effect=[broken, good(["case"] * 6, {})]):
            self.engine.start(grammar.Options(topic="case", count=5), lambda _: None)
        with mock.patch.object(self.provider, "generate", side_effect=broken) as send:
            with self.assertRaises(openai_client.StructuredOutputError):
                self.engine.start(grammar.Options(topic="preposition", count=5), lambda _: None)
        self.assertEqual(send.call_count, 2)

    def test_reported_gap_does_not_return(self) -> None:
        """Replace a disputed gap instead of offering it again."""

        opts = grammar.Options(count=5)
        session = self.engine.start(opts, lambda _: None)
        row = self.db.grammar.current(session)
        self.db.grammar.flag(row["id"])
        fresh = self.engine.start(opts, lambda _: None)
        with self.db._connect() as conn:
            ids = {item[0] for item in conn.execute("SELECT question_id FROM grammar_presentations WHERE session_id=?", (fresh,))}
        self.assertNotIn(row["question_id"], ids)

    def test_dutch_stays_local(self) -> None:
        """Keep the built-in Dutch gaps for every reference language, without a provider."""

        dutch = catalog(self, language_pairs.LanguagePair("nl", "it"))
        self.assertIsNone(grammar_service.Service.for_db(dutch))
        self.assertIsNotNone(dutch.grammar.start(grammar.Options(count=5), require_full=True))
        self.assertIsInstance(grammar_service.Service.for_db(self.db), grammar_service.Service)
        self.assertEqual(self.db.grammar.ready(grammar.Options()), 0)


class PageTests(unittest.TestCase):
    """Use the native practice page of a German–Italian profile."""

    def setUp(self) -> None:
        """Replace only the network provider."""

        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.db = catalog(self)
        self.provider = Provider()
        self.enterContext(mock.patch.object(grammar_service.grammar_generate, "Generator", return_value=self.provider))

    def _open(self, preparation=None) -> library_practice.PracticeView:
        """Show Practice on the grammar page."""

        self.db.set_setting("practice_last_track", practice_tracks.Track.GRAMMAR.value)
        view = library_practice.PracticeView(SimpleNamespace(db=self.db), preparation=preparation)
        self.addCleanup(view.close)
        view.resize(900, 700)
        view.show()
        view.show_page()
        return view

    def _wait(self, ready) -> None:
        """Run the event loop until background work arrives."""

        end = time.monotonic() + 10
        while not ready() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(ready())

    def test_page_prepares_a_round_and_shows_the_translation(self) -> None:
        """Open grammar in an empty profile, answer a gap and read its feedback."""

        view = self._open()
        self.assertTrue(view._tabs.isTabVisible(library_practice.Page.GRAMMAR))
        panel = view._grammar
        self._wait(lambda: panel._run.row is not None)
        card = panel._view.card
        self.assertIn("Frase con la parola.", card._target.text())
        card.editor.setPlainText("dem")
        QtTest.QTest.keyClick(card.editor, QtCore.Qt.Key.Key_Return)
        self.assertEqual(panel._run.row["outcome"], "correct")
        self.assertIn("mit dem Wort", card._correction.text())
        self.assertIn("Mit regge il dativo.", card._details.text())
        self.assertIn("Frase con la parola.", card._target.text())
        self.assertFalse(card._translation.isVisible(), "the question already shows it")
        topics = panel._view.options.fields["topic"]
        self.assertEqual([topics.itemData(idx) for idx in range(topics.count())], ["", *grammar.topics("de")])
        self.assertEqual(self.db.practice.day_states(0, time.time()), {"grammar": 0})

    def test_correction_opens_its_topic(self) -> None:
        """Follow a translation mistake to new gaps on that topic."""

        view = self._open()
        self._wait(lambda: view._grammar._run.row is not None)
        mixed = view._grammar.round_id
        view._sentences["to_learning"].grammar_requested.emit(grammar.Target("preposition"))
        self._wait(lambda: view._grammar._run.row and view._grammar.round_id != mixed)
        self.assertEqual(view._grammar._run.row["topic"], "preposition")
        self.assertEqual(self.db.grammar.active(), mixed)

    def test_background_preparation_fills_grammar_without_vocabulary(self) -> None:
        """Include grammar among the standby modes and let the page wait for that job."""

        ready = library_practice_ready.PracticeReady(self.db)
        self.addCleanup(ready.stop)
        ready._timer.stop()
        request = next(item for item in ready._requests() if item[0] == practice_tracks.Track.GRAMMAR)
        self.assertTrue(ready._needed(*request))
        pending = [item for item in ready._pending() if item[0] == practice_tracks.Track.GRAMMAR]
        self.assertEqual(len(pending), 1)
        ready._prepare_track(*pending[0], lambda _: None)
        self.assertFalse(ready._needed(*request))
        written = len(self.provider.calls)
        view = self._open(ready)
        self._wait(lambda: view._grammar._run.row is not None)
        self.assertEqual(len(self.provider.calls), written, "the page uses the prepared gaps")
