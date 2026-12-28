"""Verify that one click saves the complete term it belongs to, with its reviews and exercises.

Example: `python -m unittest tests.test_vocabulary_terms` clicks voorop and practises vooropstellen, offline.
"""

from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import practice_fixtures
from tests import sentence_fixtures
from lexifluent import library_db
from lexifluent import playback
from lexifluent import practice
from lexifluent import practice_generate
from lexifluent import practice_service
from lexifluent import sentence_service
from lexifluent import verb_vocabulary
from lexifluent import vocabulary as words
from lexifluent import vocabulary_playback
from lexifluent import vocabulary_translate
from lexifluent import vocabulary_worker


PRINCIPLE = "Laten we dat voorop stellen."
PAIN = "Mijn schouders deden pijn."
STATE_FIRST = words.Meaning("make clear", "vooropstellen", "to put first", "verb", "Separable verb.", "", False, term_tokens=(4, 5))
HURT = words.Meaning("hurt", "doen", "to do", "verb", "", "pijn doen", False, expression_meaning="to hurt", term_tokens=(3, 4))


class TermTests(unittest.TestCase):
    """Use a real catalog for clicks, terms and reviews; e.g. no user's vocabulary or provider is touched."""

    def setUp(self) -> None:
        """Start with an empty Dutch–English library."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = library_db.LibraryDb(Path(tmp.name) / "catalog.sqlite3")
        self.db.initialize()
        self.translator = vocabulary_translate.WordTranslator()

    def _click(self, surface: str, sentence: str, meaning: words.Meaning) -> int:
        """Save and translate one click like the player does; e.g. the particle of a separated verb."""

        tokens = words.tokenize(sentence)
        token = next(item for item in tokens if sentence[item.start:item.end] == surface)
        ctx = words.Context("nl", words.Cue(1000, 5000, sentence, tokens), token, "", "", "", "en")
        source = words.Source("youtube:a", "a", "Video", "https://youtu.be/a", "video.mkv")
        selection = words.Selection(source, ctx, 2, time.time(), f"{surface}:{time.time_ns()}")
        lookup_id = self.db.vocab.save(selection, self.translator.cache_identity(ctx.document()))["id"]
        if self.db.vocab.claim_lookup("test"):
            self.db.vocab.finish_lookup(lookup_id, "test", meaning)
        return lookup_id

    def _terms(self, direction: str = "to_learning") -> dict[str, dict]:
        """Index what practice can use by dictionary form; e.g. `terms["vooropstellen"]`."""

        return {row["lemma"]: row for row in self.db.reviews.candidates(direction)}

    def _answer(self, lemma: str, *, correct: bool) -> None:
        """Answer a genuine quiz question about one word; e.g. a wrong choice schedules it again."""

        engine = practice_service.PracticeService(self.db, practice_fixtures.FakeGenerator())
        rows = [row for row in self.db.reviews.candidates("to_learning") if row["lemma"] == lemma]
        with mock.patch.object(self.db.reviews, "candidates", return_value=rows):
            session = engine.start(practice.RoundOptions(direction=practice.Direction.TO_LEARNING, count=1, include_early=True), lambda _: None)
        row = self.db.practice.current(session)
        selected = next(idx for idx, item in enumerate(row["choices"]) if (item["kind"] == "correct") == correct)
        self.db.practice.answer(row["id"], selected, False, 1500)

    def test_both_halves_of_a_separable_verb_are_one_entry(self) -> None:
        """Teach vooropstellen, never the loose piece voorop, whichever half was clicked."""

        first = self._click("voorop", PRINCIPLE, STATE_FIRST)
        self._click("stellen", PRINCIPLE, STATE_FIRST)
        row, = self.db.vocab.summary()
        self.assertEqual((row["normalized"], row["clicks"], row["videos"]), ("vooropstellen", 2, 1))
        self.assertEqual(set(row["forms"]), {"voorop", "stellen"})
        self.assertEqual(self.db.vocab.lookup(first)["clicks"], 2)
        self.assertEqual({event["surface"] for event in self.db.vocab.history("nl", "vooropstellen")}, {"voorop", "stellen"})
        term = practice_generate.term(self._terms()["vooropstellen"], practice.Direction.TO_LEARNING)
        self.assertEqual((term["prompt"], term["answer"]), ("to put first", "vooropstellen"))
        marks = self.db.vocab.marks("youtube:a")
        self.assertEqual({start for *_, start in marks}, {PRINCIPLE.index("voorop"), PRINCIPLE.index("stellen")})

    def test_an_expression_is_taught_beside_the_clicked_word(self) -> None:
        """Practise pijn doen as well as doen, while the click itself is counted once."""

        lookup_id = self._click("deden", PAIN, HURT)
        terms = self._terms()
        self.assertEqual({lemma: practice.lexeme(row)["meaning"] for lemma, row in terms.items()},
                         {"doen": "to do", "pijn doen": "to hurt"})
        self.assertEqual({row["normalized"]: row["clicks"] for row in self.db.vocab.summary()}, {"doen": 1, "pijn doen": 1})
        self.assertEqual(self.db.vocab.click_count(), 1)
        event, = self.db.vocab.history("nl", "doen")
        self.assertEqual((event["expression"], event["expression_meaning"]), ("pijn doen", "to hurt"))
        with self.db._connect() as conn:
            self.assertEqual(self.db.vocab.lookup(lookup_id)["phrase_id"], terms["pijn doen"]["lookup_id"])
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())

    def test_an_expression_must_add_something_to_the_lemma(self) -> None:
        """Drop a repeated lemma and prefer a complete one-word verb; e.g. plat in platliggen."""

        repeated = HURT._replace(lemma="Pijn  doen").completed()
        self.assertEqual((repeated.expression, repeated.expression_meaning), ("", ""))
        verb = HURT._replace(lemma="plat", expression="platliggen", expression_meaning="to lie flat").completed()
        self.assertEqual((verb.lemma, verb.lemma_meaning, verb.expression), ("platliggen", "to lie flat", ""))
        self.assertEqual(HURT._replace(expression_meaning="").completed().expression_meaning, "hurt")

    def test_a_removed_expression_stays_removed(self) -> None:
        """Respect the user's earlier removal; e.g. clicking deden again does not bring pijn doen back."""

        self._click("deden", PAIN, HURT)
        self.db.remove_vocabulary([{"language": "nl", "lemma": "pijn doen", "reason": "Not useful", "evidence": ["user"]}])
        self._click("deden", "Mijn voeten deden pijn.", HURT)
        self.assertEqual(set(self._terms()), {"doen"})

    def test_filing_two_forms_together_keeps_every_answer(self) -> None:
        """Merge the schedules of geeft and gaf; e.g. one right and one wrong answer both count for geven."""

        for surface, meaning in (("geeft", "gives"), ("gaf", "gave")):
            self._click(surface, f"Hij {surface} een boek.", words.Meaning(meaning, surface, meaning, "verb", "", "", False))
        self._answer("geeft", correct=True)
        self._answer("gaf", correct=False)
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET lemma='geven',lemma_norm='geven',lemma_meaning='to give'")
            for row in conn.execute("SELECT id FROM vocab_lookups ORDER BY id").fetchall():
                self.db.vocab.file_term(conn, row["id"])
        row = self._terms()["geven"]
        self.assertEqual((row["attempts"], row["failures"], row["clicks"]), (2, 1, 2))
        with self.db._connect() as conn:
            states = conn.execute("SELECT word_id,card_json FROM practice_states").fetchall()
        self.assertEqual([tuple(state) for state in states], [(row["word_id"], row["card_json"])])

    def test_open_sentence_exercise_survives_a_moved_word(self) -> None:
        """Grade an exercise prepared before its word was refiled; e.g. its saved ids still name the old entry."""

        sentence_fixtures.seed(self.db)
        engine = sentence_service.SentenceService(self.db, sentence_fixtures.FakeSentenceProvider())
        session = engine.start(sentence_fixtures.options(include_early=True), lambda _: None)
        row = self.db.sentence.current(session)
        old = {word["lemma"]: word for word in self.db.reviews.candidates("to_learning")}
        with self.db._connect() as conn:
            target = self.db.vocab.word_id(conn, "nl", "slim zijn")
            self.db.reviews.move(conn, old["slim"]["lookup_id"], target)
        self.db.sentence.submit(row["id"], sentence_fixtures.DUTCH, 2000)
        self.assertEqual(engine.check(row["id"], lambda _: None)["outcome"], "correct")
        with self.db._connect() as conn:
            states = {item[0] for item in conn.execute("SELECT word_id FROM sentence_states")}
        self.assertEqual(states, {target, old["fiets"]["word_id"], old["lopen"]["word_id"]})
        # Merging two words that one sentence assessed keeps a single result, and the failure wins.
        with self.db._connect() as conn:
            conn.execute("UPDATE word_transfers SET correct=0 WHERE word_id=?", (target,))
            self.db.reviews.move(conn, old["slim"]["lookup_id"], old["fiets"]["word_id"])
            merged = conn.execute("SELECT correct FROM word_transfers WHERE word_id=?", (old["fiets"]["word_id"],)).fetchall()
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
        self.assertEqual([item[0] for item in merged], [0])

    def _outdated(self) -> int:
        """Recreate an entry from before expressions were taught; e.g. deden only taught doen."""

        lookup_id = self._click("deden", PAIN, HURT._replace(expression="", expression_meaning=""))
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET prompt_version=3,cache_key='old',expression='pijn doen'")
        return lookup_id

    def _service(self, **translate) -> vocabulary_worker.VocabularyService:
        """Replace only the provider call; e.g. `return_value=HURT` or `side_effect=OSError()`."""

        translator = mock.Mock(wraps=self.translator, model="test", reasoning="low")
        translator.translate = mock.Mock(**translate)
        return vocabulary_worker.VocabularyService(self.db, translator, auditor=practice_fixtures.EmptyAuditor())

    def test_idle_refresh_completes_older_entries_once(self) -> None:
        """Give earlier clicks their expression without another click, then stop asking."""

        lookup_id = self._outdated()
        service = self._service(return_value=HURT)
        self.assertTrue(service._refresh())
        self.assertEqual(set(self._terms()), {"doen", "pijn doen"})
        self.assertFalse(service._refresh())
        self.assertEqual(self._click("deden", PAIN, HURT), lookup_id)

    def test_refresh_corrects_a_translated_piece(self) -> None:
        """Replace `clear` for voorop by the meaning of the whole verb and mark both halves; e.g. the entry that led to this rule."""

        self._click("voorop", PRINCIPLE, STATE_FIRST._replace(meaning="clear", term_tokens=()))
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET prompt_version=3,cache_key='old',expression='vooropstellen'")
        self.assertTrue(self._service(return_value=STATE_FIRST)._refresh())
        event, = self.db.vocab.history("nl", "vooropstellen")
        self.assertEqual((event["meaning"], event["expression"]), ("make clear", ""))
        self.assertEqual(len(self.db.vocab.marks("youtube:a")), 2)

    def test_failed_or_uncertain_refresh_keeps_the_working_entry(self) -> None:
        """Never lose a practised word to an outage or a doubtful answer; e.g. doen stays available."""

        lookup_id = self._outdated()
        offline = self._service(side_effect=OSError("offline"))
        self.assertFalse(offline._refresh())
        self.assertFalse(offline._refresh())
        self.assertEqual(offline._translator.translate.call_count, 1)
        self.assertEqual(self.db.vocab.lookup(lookup_id)["state"], "ready")
        with self.db._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET lease_until=NULL")
        self.assertTrue(self._service(return_value=HURT._replace(ambiguous=True))._refresh())
        self.assertEqual(set(self._terms()), {"doen"})
        self.assertIsNone(self.db.vocab.claim_outdated("next", vocabulary_translate.PROMPT_VERSION))

    def test_refresh_retires_exercises_about_a_replaced_term(self) -> None:
        """Stop showing questions about the old headword; answered ones keep their history."""

        self._outdated()
        self._answer("doen", correct=True)
        self._service(return_value=STATE_FIRST)._refresh()
        self.assertEqual(self._terms()["vooropstellen"]["attempts"], 1)
        with self.db._connect() as conn:
            self.assertIsNotNone(conn.execute("SELECT flagged_at FROM practice_questions").fetchone()[0])

    def test_player_names_and_marks_the_whole_term(self) -> None:
        """Send the term and all its tokens only when it is more than the clicked word."""

        path = self.db.path.parent / "sample.srt"
        path.write_text(f"1\n00:00:01,000 --> 00:00:05,000\n{PRINCIPLE}\n", encoding="utf-8")
        service = mock.Mock()
        service.marks.return_value = {("nl", 1000, PRINCIPLE, PRINCIPLE.index(part)) for part in ("voorop", "stellen")}
        capture = vocabulary_playback.WordCapture(service, words.Source.local(path), "nl", reference="en")
        capture.prepare([path], [path], playback.PlaybackPrefs.defaults())
        self.assertEqual(capture._document["tracks"][0]["cues"][0]["saved"], [4, 5])
        send = mock.Mock()
        capture.connected(send)
        capture.receive(["vocab-click", json.dumps({"request": 1, "track": 1, "cue": 1, "token": 4, "position": 2})])
        notify = service.submit.call_args.args[1]
        ready = {"saved": True, "state": "ready", "clicks": 1, "videos": 1}
        notify({**ready, **STATE_FIRST._asdict()})
        reply = send.call_args.args[2]
        self.assertEqual((reply["term"], reply["meaning"]), ("vooropstellen", "make clear"))
        self.assertEqual(reply["parts"], [{"track": 1, "cue": 1, "token": idx} for idx in (4, 5)])
        notify({**ready, **words.Meaning("let", "laten", "to let", "verb", "", "", False, term_tokens=(1,))._asdict()})
        self.assertNotIn("term", send.call_args.args[2])

    @mock.patch("lexifluent.openai_client.responses_api_request")
    def test_token_numbers_from_the_model_are_bounded(self, request) -> None:
        """Keep the clicked word when the model points outside the sentence."""

        tokens = words.tokenize(PRINCIPLE)
        document = words.Context("nl", words.Cue(0, 1, PRINCIPLE, tokens), tokens[3], "", "", "", "en").document()
        for given, kept in (((5,), (4, 5)), ((4, 9), (4,)), ((), (4,))):
            request.return_value = {"output_text": json.dumps(STATE_FIRST._replace(term_tokens=given)._asdict())}
            self.assertEqual(self.translator.translate(document).term_tokens, kept)

    def test_sound_quiz_plays_the_dictionary_word(self) -> None:
        """Play winkel for `shop`, not the clicked piece or inflection."""

        self._click("winkels", "De winkels zijn open.", words.Meaning("shops", "winkel", "shop", "noun", "", "", False))
        term = practice_generate.term(self._terms("sound_alike")["winkel"], practice.Direction.SOUND)
        self.assertEqual((term["learning_text"], term["reference_text"]), ("winkel", "shop"))

    def test_verb_exercises_skip_multiword_terms(self) -> None:
        """Conjugate single and reflexive verbs only; e.g. wachten op stays in the word quizzes."""

        self._click("op", "Wij wachten op de trein.", words.Meaning("wait for", "wachten op", "to wait for", "verb", "", "", False))
        provider = mock.Mock(model="test", reasoning="low")
        verb_vocabulary.VocabularySync(self.db, provider).sync(lambda _: None)
        provider.lexemes.assert_not_called()
        self.assertNotIn("wachten op", {row["lemma"] for row in self.db.lexicon.verbs()})


if __name__ == "__main__":
    unittest.main()
