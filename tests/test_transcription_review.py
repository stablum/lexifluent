"""Exercise conservative source edits and recovery without paid requests.

Example: `python -m unittest tests.test_transcription_review`.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import ai_profiles
from lexifluent import cfg
from lexifluent import cli
from lexifluent import i18n
from lexifluent import library_artifacts
from lexifluent import library_types as types
from lexifluent import openai_client
from lexifluent import pipeline_progress as progress
from lexifluent import srt
from lexifluent import subtitle_files
from lexifluent import transcription_audio
from lexifluent import transcription_review as review
from lexifluent import transcription_review_api as review_api
from lexifluent import transcription_rules as rules
from lexifluent import yield_files
from tests import test_library as fixtures
from tests import test_yield_recovery as recovery


def edit(**changes) -> dict:
    """Supply a close Dutch ASR confusion; e.g. pain makes 'lijden' unambiguous."""

    return {"cue": 1, "word": 4, "original": "leiden", "replacement": "lijden",
            "confidence": "very_high", "context_reason": "Pain requires suffering, not leading.",
            "sound_reason": "Dutch ei and ij have the same pronunciation.", **changes}


def verdict(approve: bool = True) -> dict:
    """Build complete independent verification; e.g. reject a merely plausible alternative."""

    return {"decisions": [{"index": 1, "approve": approve, "reason": "Checked sound and context."}]}


def local_probe(heard: dict[int, list[str]] | None = None) -> mock.Mock:
    """Stand in for local Whisper, which hears nothing new unless a test says so."""

    probe = mock.Mock(spec=transcription_audio.Probe)
    probe.hear.return_value = heard or {}
    return probe


class TranscriptionReviewTests(unittest.TestCase):
    """Test real file publication around mocked model output; e.g. no broad rewrite can reach disk."""

    def setUp(self) -> None:
        """Create an original containing punctuation and a line break; e.g. exact formatting must survive."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self._pair = subtitle_files.SubtitlePair(root / "video.srt", root / "archive.srt")
        self._source = "1\n00:00:01,123 --> 00:00:02,456\nZe bleef erg leiden\nonder de pijn.\n\n"
        self._pair.sidecar.write_text(self._source, encoding="utf-8")
        self._pair.sync_archive()
        self._args = argparse.Namespace(language="nl")
        self._review = review.TranscriptionReview(self._pair, self._args)
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def _run(self, *outputs: dict | Exception) -> mock.Mock:
        """Wrap structured replies in the normal transport; e.g. a second request can fail."""

        pending = iter(outputs)

        def request(_args, payload) -> dict:
            """Fill realistic audit coverage by default; e.g. explicit bad coverage still reaches validation."""

            out = next(pending)
            if isinstance(out, Exception):
                raise out
            if isinstance(out, dict) and "edits" in out:
                cues = json.loads(payload["input"])["cues"]
                indexes = [cue["cue"] for cue in cues if cue["editable"]]
                out = {"formatting": [], "reviewed_cues": indexes, **out}
            return {"output_text": json.dumps(out)}

        api = mock.Mock(side_effect=request)
        with mock.patch.object(openai_client, "responses_api_request", api):
            self._review.run()
        self.assertEqual(api.call_count, len(outputs))
        return api

    def test_verified_word_changes_only_exact_token_and_preserves_original(self) -> None:
        """Keep timings, punctuation, and wrapping byte-for-byte; e.g. leiden → lijden only."""

        self._review.begin()
        api = self._run({"edits": [edit()]}, verdict())
        expected = self._source.replace("leiden", "lijden")
        self.assertEqual(self._pair.sidecar.read_text(), expected)
        self.assertEqual(self._pair.archive.read_text(), expected)
        self.assertTrue(self._pair.ready())
        self.assertFalse(review.pending_path(self._pair.archive).exists())
        report = self._pair.archive.with_name("archive.srt.transcription-review.json")
        state = json.loads(report.read_text())
        self.assertEqual(state["source"], self._source)
        self.assertEqual(state["edits"][0]["replacement"], "lijden")
        for call in api.call_args_list:
            payload = call.args[1]
            self.assertEqual(payload["model"], cfg.DEFAULT_OPENAI_TRANSLATION_MODEL)
            self.assertEqual(payload["reasoning"], {"effort": "medium"})
            self.assertFalse(payload["store"])
            self.assertTrue(payload["text"]["format"]["strict"])
            self.assertNotIn("previous_response_id", payload)

    def test_cloudflare_retries_incomplete_batch_as_two_validated_groups(self) -> None:
        """Cover both cues after a bad Gemma reply, then publish the unchanged transcript."""

        source = self._source + "2\n00:00:03,000 --> 00:00:04,000\nAnother sentence.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        args = argparse.Namespace(language="en", _ai_settings=ai_profiles.Settings((profile,), (profile.id,)))
        self._review = review.TranscriptionReview(self._pair, args)
        self._review.begin()
        api = self._run({"edits": [], "reviewed_cues": [1]}, {"edits": []}, {"edits": []})
        requested = [json.loads(call.args[1]["input"])["editable_cues"] for call in api.call_args_list]
        self.assertEqual(requested, [[1, 2], [1], [2]])
        for call, indexes in zip(api.call_args_list, requested, strict=True):
            coverage = call.args[1]["text"]["format"]["schema"]["properties"]["reviewed_cues"]
            self.assertEqual(coverage["items"]["enum"], indexes)
            self.assertEqual((coverage["minItems"], coverage["maxItems"]), (len(indexes), len(indexes)))
        self.assertTrue(self._pair.ready())
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source)

    def test_cloudflare_prefetch_keeps_checkpoints_in_cue_order(self) -> None:
        """Finish the second proposal first while the first batch still owns the checkpoint."""

        cues = [srt.SubtitleCue(i * 2000, i * 2000 + 1000, f"This is cue {i + 1}.") for i in range(13)]
        source = srt.render_srt(cues, argparse.Namespace(compact_line_width=50))
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        custom = ((ai_profiles.Purpose.TRANSCRIPT_REVIEW, (profile.id,)),)
        settings = ai_profiles.Settings((profile,), (), overrides=custom)
        second = threading.Event()
        path = review.pending_path(self._pair.archive)

        def request(_args, payload):
            """Hold cues 1–6 until 7–12 are already reviewed, then fail the second batch."""

            indexes = json.loads(payload["input"])["editable_cues"]
            self.assertEqual(ai_profiles.text_profile(_args), profile)
            self.assertIsNone(ai_profiles.text_profile())
            if indexes[0] == 1:
                self.assertTrue(second.wait(5), "the next proposal should start while cue 1 is waiting")
            elif indexes[0] == 7:
                self.assertEqual(json.loads(path.read_text())["next_cue"], 1)
                second.set()
                raise RuntimeError("second batch unavailable")
            return {"output_text": json.dumps({"edits": [], "formatting": [], "reviewed_cues": indexes})}

        with ai_profiles.snapshot(settings), mock.patch.object(openai_client, "responses_api_request", side_effect=request):
            reviewer = review.TranscriptionReview(self._pair, argparse.Namespace(language="en"))
            reviewer.begin()
            with self.assertRaisesRegex(RuntimeError, "second batch unavailable"):
                reviewer.run()
            self.assertEqual(json.loads(path.read_text())["next_cue"], 7)
            self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source)

    def test_cloudflare_discards_bad_suggestion_after_confirming_coverage(self) -> None:
        """Keep reviewed cue text when a Gemma proposal is malformed."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        args = argparse.Namespace(language="en", _ai_settings=ai_profiles.Settings((profile,), (profile.id,)))
        self._review = review.TranscriptionReview(self._pair, args)
        self._review.begin()
        self._run({"edits": [], "formatting": [
            {"cue": 1, "original": self._source, "replacement": [self._source], "reason": "Punctuation."}
        ]})
        self.assertTrue(self._pair.ready())
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), self._source)

    def test_cloudflare_keeps_original_when_verification_has_no_decisions(self) -> None:
        """A covered batch can finish when Gemma fails to verify its own suggestion."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        args = argparse.Namespace(language="en", _ai_settings=ai_profiles.Settings((profile,), (profile.id,)))
        self._review = review.TranscriptionReview(self._pair, args)
        self._review.begin()
        formatting = {"cue": 1, "original": "Ze bleef erg leiden onder de pijn.",
                      "replacement": "Ze bleef erg leiden, onder de pijn.", "reason": "Add a comma."}
        api = self._run({"edits": [], "formatting": [formatting]}, {"decisions": []})
        verify = api.call_args.args[1]
        self.assertIn("one verdict per candidate", verify["instructions"])
        self.assertNotIn("reviewed_cues", verify["instructions"])
        self.assertTrue(verify["text"]["format"]["prefer_function"])
        self.assertTrue(self._pair.ready())
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), self._source)

    def test_review_progress_uses_interface_language(self) -> None:
        """Check both counters before display, e.g. Italian while reviewing Dutch audio."""

        self.addCleanup(i18n.configure, i18n.language())
        captions = {
            "it": "Verifica della trascrizione",
            "nl": "Transcriptie controleren",
            "fr": "Vérification de la transcription",
            "de": "Transkription wird geprüft",
            "es": "Verificando la transcripción",
        }
        for code, caption in captions.items():
            with self.subTest(code=code), mock.patch.object(progress, "emit") as emit:
                i18n.configure(code)
                self._review.begin()
                self._run({"edits": []})
                labels = [call.args[2] for call in emit.call_args_list]
                self.assertEqual(len(labels), 2)
                self.assertTrue(all(label.startswith(caption) for label in labels), labels)
                self.assertIn("1-1/1", labels[0])
                self.assertIn("1/1", labels[1])

    def test_clean_or_uncertain_batch_stays_identical_without_verification(self) -> None:
        """Do not manufacture corrections; e.g. uncertainty costs only the initial request."""

        for proposal in ([], [edit(confidence="uncertain")]):
            with self.subTest(proposal=proposal):
                self._review.begin()
                self._run({"edits": proposal})
                self.assertEqual(self._pair.sidecar.read_text(), self._source)

    def test_local_guard_rejects_rewrites_names_negation_and_invalid_targets(self) -> None:
        """Enforce the edit boundary independently of model instructions; e.g. no phrase substitutions."""

        bad = [edit(replacement="verdriet hebben"), edit(replacement="veranderen"),
               edit(replacement="Lijden"), edit(replacement="leiden."), edit(original="wrong"),
               edit(cue=2), edit(word=3), edit(context_reason=""), edit(sound_reason=""),
               edit(original="erg", word=3, replacement="er"),
               edit(original="leiden", replacement="leiden")]
        for proposal in bad:
            with self.subTest(proposal=proposal):
                self._review.begin()
                self._run({"edits": [proposal]})
                self.assertEqual(self._pair.sidecar.read_text(), self._source)
        for original, replacement in (("niet", "niets"), ("kan", "kon"), ("hen", "hun"),
                                      ("zeven", "geven"), ("Piet", "Pien"), ("haar", "daar"),
                                      ("hem", "hen"), ("mij", "bij"), ("nee", "neef"),
                                      ("wil", "wit"), ("their", "there")):
            cues = [srt.SubtitleCue(0, 1000, original)]
            candidate = review_api.Edit(**edit(word=1, original=original, replacement=replacement))
            self.assertIsNotNone(rules.Rules(cues).rejection(candidate, range(1, 2)))

    def test_duplicate_cue_edits_are_all_rejected(self) -> None:
        """Reject duplicate proposals for the same word index, e.g. two copies of leiden → lijden."""

        self._review.begin()
        self._run({"edits": [edit(), edit()]})
        self.assertEqual(self._pair.sidecar.read_text(), self._source)

    def test_repeated_regional_word_repair_survives_verification_and_resume(self) -> None:
        """Repair both AT5 occurrences under one cue allowance, including after a failed publish."""

        source = "1\n00:04:17,140 --> 00:04:19,440\nAls jij gaat binaren,\nga ik ook binaren klaar.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review.begin()
        first = edit(word=4, original="binaren", replacement="pinaren",
                     context_reason="Pinaren means to go without in Surinamese Dutch.",
                     sound_reason="The initial consonants differ only in voicing.")
        second = {**first, "word": 8}
        decisions = verdict()["decisions"]
        decisions.append({**decisions[0], "index": 2})
        with mock.patch.object(self._review, "_publish", side_effect=OSError("File locked")):
            with self.assertRaisesRegex(OSError, "File locked"):
                self._run({"edits": [first, second]}, {"decisions": decisions})
        self.assertEqual(self._pair.sidecar.read_text(), source)
        with mock.patch.object(openai_client, "responses_api_request") as api:
            self._review.run()
        api.assert_not_called()
        expected = source.replace("binaren", "pinaren")
        self.assertEqual(self._pair.sidecar.read_text(), expected)
        self.assertEqual(self._pair.archive.read_text(), expected)

    def test_reported_compound_error_is_fixed_without_rewriting_speech(self) -> None:
        """Cover the screenshot's real failure; e.g. keep disfluency but repair middelig gebruik."""

        text = ("Iemand kan ook op een gegeven moment, ziet hij helemaal geen uitweg, "
                "en beginnen aan middelig\ngebruik.")
        source = "1\n00:03:26,860 --> 00:03:33,160\n" + text + "\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review.begin()
        proposal = edit(word=16, original="middelig gebruik", replacement="middelengebruik",
                        context_reason="Substance use is meant, confirmed by the neighboring alcohol/drugs cue.",
                        sound_reason="A close sound-alike recognition also split the Dutch compound.")
        self._run({"edits": [proposal]}, verdict())
        self.assertEqual(self._pair.sidecar.read_text(), source.replace("middelig\ngebruik", "middelengebruik"))
        self.assertEqual(self._pair.archive.read_text(), self._pair.sidecar.read_text())

    def test_misspelled_informal_compound_is_pointed_out_and_fixed(self) -> None:
        """Cover the AT5 screenshot: depriehouding was heard correctly, so only its spelling is wrong."""

        source = ("1\n00:00:48,980 --> 00:00:53,600\nEn toen dacht Geurtse, holy shit, ik zit al zo in de\n"
                  "depriehouding.\n\n")
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review.begin()
        proposal = edit(word=13, original="depriehouding", replacement="deprihouding",
                        context_reason="Depriehouding is not an existing form; the clipped word is depri.",
                        sound_reason="Both spellings have the same pronunciation.")
        api = self._run({"edits": [proposal]}, verdict())
        cue = json.loads(api.call_args_list[0].args[1]["input"])["cues"][0]
        self.assertEqual(cue["rare_words"], ["depriehouding"])  # Not the name, nor ordinary words.
        self.assertEqual(self._pair.sidecar.read_text(), source.replace("depriehouding", "deprihouding"))
        self.assertEqual(self._pair.archive.read_text(), self._pair.sidecar.read_text())

    def test_unknown_word_beyond_the_letter_limit_needs_audio_and_verification(self) -> None:
        """Cover the PowNed screenshot: someone was expelled (geroyeerd), five letter edits from gerouilleer."""

        source = "1\n00:01:00,420 --> 00:01:04,080\nBamboehek vernieuwd, er is iemand gerouilleer.\n\n"
        wording = "Bamboehek vernieuwd, er is iemand geroyeerd."
        for confidence, heard, approve in (("very_high", {}, False), ("very_high", {1: wording}, False),
                                           ("very_high", {1: wording}, True), ("uncertain", {1: wording}, True)):
            with self.subTest(confidence=confidence, heard=heard, approve=approve):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                probe = local_probe()
                probe.prefer.return_value = heard
                self._review = review.TranscriptionReview(self._pair, self._args, probe)
                self._review.begin()
                proposal = edit(word=6, original="gerouilleer", replacement="geroyeerd", confidence=confidence)
                api = self._run({"edits": [proposal]}, *([verdict(approve)] if heard else []), {"broken": []})  # Bamboehek is rare too.
                self.assertEqual(probe.prefer.call_args.args[0][1].text, wording)
                probe.confirm.assert_not_called()
                if heard:
                    candidate = json.loads(api.call_args_list[1].args[1]["input"])["candidates"][0]
                    self.assertEqual((candidate["confidence"], candidate["audio_match"]), ("needs_audio", wording))
                expected = source.replace("gerouilleer", "geroyeerd") if approve else source
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def test_existing_words_keep_the_letter_limit(self) -> None:
        """Never let audio replace a real word, e.g. the speaker did say 'overlast verzorgen'."""

        cues = [srt.SubtitleCue(0, 3000, "dat mensen overlast verzorgen")]
        for replacement, confidence in (("veroorzaken", "very_high"), ("veroorzaken", "uncertain"),
                                        ("bezorgen", "uncertain")):
            proposal = review_api.Edit(**edit(word=4, original="verzorgen", replacement=replacement, confidence=confidence))
            self.assertEqual(rules.Rules(cues).refer_to_audio(proposal, range(1, 2)), proposal)
            self.assertIsNotNone(rules.Rules(cues).rejection(proposal, range(1, 2)))

    def test_unknown_word_checkpoint_requires_its_audio_evidence(self) -> None:
        """Do not trust a saved edit whose comparison is missing, e.g. after a damaged checkpoint."""

        source = "1\n00:01:00,420 --> 00:01:04,080\nEr is iemand gerouilleer.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        probe = local_probe()
        probe.prefer.return_value = {1: "Er is iemand geroyeerd."}
        self._review = review.TranscriptionReview(self._pair, self._args, probe)
        self._review.begin()
        proposal = edit(word=4, original="gerouilleer", replacement="geroyeerd")
        with mock.patch.object(self._review, "_publish", side_effect=OSError("File locked")):
            with self.assertRaisesRegex(OSError, "File locked"):
                self._run({"edits": [proposal]}, verdict())
        path = review.pending_path(self._pair.archive)
        state = json.loads(path.read_text(encoding="utf-8"))
        yield_files.atomic_write(path, json.dumps({**state, "audio_checks": {}}))
        with self.assertRaisesRegex(RuntimeError, "Missing audio evidence"):
            self._review.run()
        yield_files.atomic_write(path, json.dumps(state))
        self._review.run()
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source.replace("gerouilleer", "geroyeerd"))
        probe.prefer.assert_called_once()

    def test_rare_words_come_from_the_list_of_the_language(self) -> None:
        """Ask the English list about English words, and list nothing for Yoruba, which has none."""

        source = "1\n00:00:01,000 --> 00:00:04,000\nWe searched throughoutly for the house.\n\n"
        for language, listed in (("en", ["throughoutly"]), ("yo", [])):
            with self.subTest(language=language):
                self._args.language = language
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                self._review.begin()
                api = self._run({"edits": []})
                self.assertEqual(json.loads(api.call_args.args[1]["input"])["cues"][0]["rare_words"], listed)

    def test_hyphenated_sound_alike_reaches_verifier(self) -> None:
        """Allow three letter changes inside the reported compound; e.g. ex-fro → ex-vrouw."""

        source = "1\n00:00:57,860 --> 00:01:00,020\nIk draag het huis over aan mijn ex-fro.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        proposal = edit(word=8, original="ex-fro", replacement="ex-vrouw")
        for approve in (False, True):
            with self.subTest(approve=approve):
                self._review.begin()
                self._run({"edits": [proposal]}, verdict(approve))
                expected = source.replace("ex-fro", "ex-vrouw") if approve else source
                self.assertEqual(self._pair.sidecar.read_text(), expected)
                self.assertEqual(self._pair.archive.read_text(), expected)

    def test_capitalized_title_repairs_reach_verifier(self) -> None:
        """Cover both recognitions of the reported law title, including a compound split across lines."""

        for typo in ("warewet", "ware\nwet"):
            with self.subTest(typo=typo):
                source = f"1\n00:16:33,900 --> 00:16:40,680\ndie onder de {typo} vallen.\n\n"
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                proposal = edit(word=4, original=typo.replace("\n", " "), replacement="Warenwet",
                                context_reason="The regulator is referring to the named law governing product sales.",
                                sound_reason="Whisper omitted the weak linking n.")
                for approve in (False, True):
                    self._review.begin()
                    self._run({"edits": [proposal]}, verdict(approve))
                    expected = source.replace(typo, "Warenwet") if approve else source
                    self.assertEqual(self._pair.sidecar.read_text(), expected)
                    self.assertEqual(self._pair.archive.read_text(), expected)

    def test_title_allowance_still_rejects_broader_edits(self) -> None:
        """Keep the capitalization exception narrow; e.g. no new acronym or substitution of another law."""

        for original, replacement in (
            ("warenwet", "Warenwet"),  # Pure casing goes through formatting.
            ("warewet", "WARENWET"),
            ("warewet", "WarenWet"),
            ("warewet", "Waren wet"),
            ("warewet", "Opiumwet"),
            ("Warewet", "Warenwet"),
        ):
            with self.subTest(original=original, replacement=replacement):
                proposal = review_api.Edit(**edit(word=1, original=original, replacement=replacement))
                cues = [srt.SubtitleCue(0, 1000, original)]
                self.assertIsNotNone(rules.Rules(cues).rejection(proposal, range(1, 2)))

    def test_bounded_word_and_hyphen_changes(self) -> None:
        """Admit close compound repairs while retaining structural guards; e.g. do not alter names or numbers."""

        for original, replacement, allowed in (
            ("asverstrooi", "asverstrooiing", True),
            ("koerswindverhouding", "koers-winstverhouding", True),
            ("koers-winstverhouding", "koerswinstverhouding", True),
            ("haar-vro", "haar-vrouw", False),
            ("ex-Fro", "ex-vrouw", False),
            ("ex-fro", "ex-vrouw!", False),
            ("ex-fro", "ex-vrouw-kind", False),
            ("ex-fro", "ex-vrouw2", False),
            ("ex-fro", "ex-baas", False),
            ("woord", "baard", False),
        ):
            with self.subTest(original=original, replacement=replacement):
                candidate = review_api.Edit(**edit(word=1, original=original, replacement=replacement))
                cues = [srt.SubtitleCue(0, 1000, original)]
                self.assertEqual(rules.Rules(cues).rejection(candidate, range(1, 2)) is None, allowed)

    def test_ineligible_edit_does_not_block_another_edit_in_same_cue(self) -> None:
        """Keep one valid candidate when a second fails locally; e.g. a short-word change is excluded."""

        self._review.begin()
        other = edit(word=3, original="erg", replacement="er")
        api = self._run({"edits": [other, edit()]}, verdict())
        doc = json.loads(api.call_args.args[1]["input"])
        self.assertEqual([item["original"] for item in doc["candidates"]], ["leiden"])
        self.assertEqual(self._pair.sidecar.read_text(), self._source.replace("leiden", "lijden"))

    def test_two_different_errors_in_one_cue_are_both_fixed(self) -> None:
        """Repair kast and oosten together, although the first repair changes the number of words before the second."""

        source = "1\n00:12:00,000 --> 00:12:03,000\nin de broei kast en daar\nkunnen we oosten.\n\n"
        first = edit(word=3, original="broei kast", replacement="broeikas")
        second = edit(word=9, original="oosten", replacement="oogsten")
        approved = {"decisions": [{"index": i, "approve": True, "reason": "Greenhouse."} for i in (1, 2)]}
        for edits, expected in (([first, second], "in de broeikas en daar\nkunnen we oogsten."),
                                ([second, first], "in de broeikas en daar\nkunnen we oogsten.")):
            with self.subTest(first=edits[0]["original"]):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                self._review.begin()
                self._run({"edits": edits}, approved)
                self.assertIn(expected, self._pair.sidecar.read_text(encoding="utf-8"))

    def test_only_two_separate_repairs_fit_in_one_cue(self) -> None:
        """Treat overlapping versions or a third error as a rewrite, e.g. two readings of the same word."""

        def candidate(word: int, original: str, replacement: str, confidence: str = "very_high") -> review_api.Edit:
            """Build a repair at one position."""

            return review_api.Edit(**edit(word=word, original=original, replacement=replacement, confidence=confidence))

        judge = rules.Rules([], ["Burik"])
        kas, oogsten, nat = candidate(1, "kast", "kas"), candidate(5, "oosten", "oogsten"), candidate(8, "nap", "nat")
        for group, allowed in (([kas, oogsten], True), ([kas, oogsten, nat], False), ([kas, oogsten, candidate(9, "Buurik", "Burik")], True), ([kas, candidate(1, "kast", "kast")], False),
                               ([kas, candidate(1, "kast en", "kasten")], False), ([kas, candidate(5, "oosten", "oogsten", "needs_audio")], False)):
            with self.subTest(group=[item.replacement for item in group]):
                self.assertEqual(judge.compatible(group), allowed)

    def test_capital_at_a_sentence_start_does_not_make_a_name(self) -> None:
        """Correct Guldes with a lowercase replacement and keep its capital, but never a word used as a name."""

        source = "1\n00:00:01,000 --> 00:00:04,000\nHeeft u die nog? Guldes en centen.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review.begin()
        api = self._run({"edits": [edit(word=5, original="Guldes", replacement="guldens")]}, verdict())
        self.assertEqual(json.loads(api.call_args_list[0].args[1]["input"])["cues"][0]["rare_words"], ["Guldes"])
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source.replace("Guldes", "Guldens"))
        for texts, names, word, replacement in (
            (["Guldes en centen."], ["Guldes"], 1, "guldens"), (["Guldes en centen.", "Met Guldes erbij."], [], 1, "guldens"),
            (["Geef Guldes en centen."], [], 2, "guldens"), (["Guldes en centen."], [], 1, "Guldens"),
        ):
            with self.subTest(texts=texts, names=names, replacement=replacement):
                judge = rules.Rules([srt.SubtitleCue(0, 1000, text) for text in texts], names)
                proposal = review_api.Edit(**edit(word=word, original="Guldes", replacement=replacement))
                self.assertIsNotNone(judge.rejection(proposal, range(1, 2)))

    def test_names_need_written_evidence(self) -> None:
        """Accept Fairphone from the video's page or from repeated use, and never a guess or somebody else's name."""

        page, often = ["Fairphone", "PowNed", "Piet", "ASN"], ["Wij kiezen OpenAI nu.", "Dat is OpenAI weer."]
        for text, original, replacement, others, allowed in (
            ("Een Verphone kopen", "Verphone", "Fairphone", [], True), ("Een fair phone kopen", "fair phone", "Fairphone", [], True),
            ("Van Pound hier", "Pound", "PowNed", ["Bij Pound en Pound."], True), ("Naar Azen toe", "Azen", "ASN", [], True),
            ("Met openair werken", "openair", "OpenAI", often, True), ("Met openair werken", "openair", "OpenAI", often[:1], False),
            ("Met Openair werken", "Openair", "OpenAI", [*often, "Bij Openair is Openair."], False),
            ("Naar Koekel toe", "Koekel", "Google", [], False), ("Met Piet mee", "Piet", "PowNed", [], False),
            ("Een Samsung kopen", "Samsung", "Fairphone", [], False), ("Met mij mee", "mij", "Piet", [], False),
            ("Dat is niet goed", "niet", "Piet", [], False), ("Een biet eten", "biet", "Piet", [], True), ("Dat ziet er goed uit", "ziet", "Piet", [], False),
        ):
            with self.subTest(original=original, replacement=replacement, others=others):
                judge = rules.Rules([srt.SubtitleCue(0, 1000, line) for line in (text, *others)], page)
                word = text.split().index(original.split()[0]) + 1
                proposal = review_api.Edit(**edit(word=word, original=original, replacement=replacement))
                self.assertEqual(judge.rejection(proposal, range(1, 2)) is None, allowed)
        waarom = rules.Rules([srt.SubtitleCue(0, 1000, "En waarom dan?")], ["Waarom", "Murena"])
        self.assertEqual(waarom.names, ("Murena",))

    def test_video_page_reaches_both_requests_and_survives_a_resume(self) -> None:
        """Snapshot the page once, so a changed or deleted file cannot invalidate saved corrections."""

        info = self._pair.archive.with_name("video.info.json")
        info.write_text(json.dumps({"title": "Leven met een Fairphone", "channel": "BNR Tech", "tags": ["murena", "PowNed"],
                                    "description": "Bekijk de Nextcloud-app op https://Example.nl/Shop of mail Redactie@Example.nl.\nABONNEER NU",
                                    "webpage_url": "https://youtu.be/private"}), encoding="utf-8")
        source = "1\n00:00:01,000 --> 00:00:04,000\nIk heb een Verphone gekocht.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review = review.TranscriptionReview(self._pair, self._args, info=info)
        self._review.begin()
        info.unlink()
        proposal = {"edits": [edit(word=4, original="Verphone", replacement="Fairphone")], "formatting": [], "reviewed_cues": [1]}
        replies = [{"output_text": json.dumps(reply)} for reply in (proposal, verdict())]
        with (mock.patch.object(openai_client, "responses_api_request", side_effect=replies) as api,
              mock.patch.object(self._review, "_publish", side_effect=OSError("File locked")),
              self.assertRaisesRegex(OSError, "File locked")):
            self._review.run()
        page = json.loads(review.pending_path(self._pair.archive).read_text(encoding="utf-8"))["video"]
        self.assertEqual(page, {"title": "Leven met een Fairphone", "channel": "BNR Tech",
                                "names": ["Fairphone", "BNR", "Tech", "PowNed", "Nextcloud-app", "Nextcloud"]})
        sent = [json.loads(call.args[1]["input"]) for call in api.call_args_list]
        self.assertEqual([document["video"] for document in sent], [page, page])
        self.assertNotIn("youtu.be/private", json.dumps(sent))
        with mock.patch.object(openai_client, "responses_api_request") as request:
            self._review.run()
        request.assert_not_called()
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source.replace("Verphone", "Fairphone"))
        self._review.begin()
        api = self._run({"edits": []})
        self.assertNotIn("video", json.loads(api.call_args.args[1]["input"]))  # The file is gone, as for a local recording.

    def test_an_approved_name_is_carried_to_cues_that_other_batches_missed(self) -> None:
        """Ask once about every remaining Sovereign, keep the one that is an English word, and resume only that request."""

        info = self._pair.archive.with_name("video.info.json")
        info.write_text(json.dumps({"title": "De nieuwe Soverin Suite", "channel": "BNR"}), encoding="utf-8")
        texts = ("Straks alles over Sovereign.", "In Londen betekent Sovereign vorst.", "Dit is Sovereign Mail.")
        source = "".join(f"{idx}\n00:00:0{idx},000 --> 00:00:0{idx},900\n{text}\n\n" for idx, text in enumerate(texts, 1))
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review = review.TranscriptionReview(self._pair, self._args, info=info)
        found = {"edits": [edit(cue=3, word=3, original="Sovereign", replacement="Soverin")]}
        with mock.patch.object(review, "BATCH_CUES", 2):
            self._review.begin()
            with self.assertRaisesRegex(RuntimeError, "offline"):
                self._run({"edits": []}, found, verdict(), RuntimeError("offline"))
            self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source)
            decisions = [{"index": idx, "approve": idx == 1, "reason": "Checked."} for idx in (1, 2)]
            api = self._run({"decisions": decisions})
        sent = json.loads(api.call_args.args[1]["input"])
        self.assertEqual((sent["editable_cues"], [cue["cue"] for cue in sent["cues"]]), ([1, 2], [1, 2, 3]))
        self.assertEqual([(item["cue"], item["word"]) for item in sent["candidates"]], [(1, 4), (2, 4)])
        self.assertIn("corrected in cue 3, for example: Dit is Soverin Mail.", sent["candidates"][0]["context_reason"])
        corrected = source.replace("over Sovereign", "over Soverin").replace("is Sovereign", "is Soverin")
        for path in self._pair:
            self.assertEqual(path.read_text(encoding="utf-8"), corrected)

    def test_a_carried_name_survives_a_failed_publication(self) -> None:
        """Save the extra corrections first, so half a publication is recognized and nothing is asked twice."""

        texts = ("Dat is OpenAI.", "Weer bij OpenAI dus.", "Ook bij Openair dan.", "Een betaald Openair dus.")
        source = "".join(f"{idx}\n00:00:0{idx},000 --> 00:00:0{idx},900\n{text}\n\n" for idx, text in enumerate(texts, 1))
        info = self._pair.archive.with_name("video.info.json")
        info.write_text(json.dumps({"title": "Weg bij OpenAI", "channel": "BNR"}), encoding="utf-8")
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review = review.TranscriptionReview(self._pair, self._args, info=info)
        self._review.begin()
        with (mock.patch.object(subtitle_files.SubtitlePair, "sync_archive", side_effect=OSError("File locked")),
              self.assertRaisesRegex(OSError, "File locked")):
            self._run({"edits": [edit(cue=3, word=3, original="Openair", replacement="OpenAI")]}, verdict(), verdict())
        self._run()
        for path in self._pair:
            self.assertEqual(path.read_text(encoding="utf-8"), source.replace("Openair", "OpenAI"))

    def test_only_an_unambiguous_name_is_looked_up_elsewhere(self) -> None:
        """Skip corrected places, other spellings, ordinary words and a spelling that stood for two names."""

        cues = [srt.SubtitleCue(0, 1000, text) for text in (
            "Met Sovereign en Sovereign erbij.", "Een sovereign munt met Suverance.", "Dat is Sovereign, zei men lijden.", "Met leiden verder.")]
        judge = rules.Rules(cues, ["Soverin", "Severin"])
        name = review_api.Edit(**edit(cue=1, word=2, original="Sovereign", replacement="Soverin"))
        word = review_api.Edit(**edit(cue=3, word=6, original="leiden", replacement="lijden"))
        self.assertEqual([(item.cue, item.word) for item in judge.missed_names([name, word])], [(1, 4), (3, 3)])
        self.assertEqual(judge.missed_names([name, name._replace(cue=3, word=3, replacement="Severin")]), [])
        self.assertEqual(judge.missed_names([word]), [])
        for original, texts, carried in (("soeverein", ["Met soeverein werken", "Een soeverein land"], []),
                                         ("soverijn", ["Met soverijn werken", "Ook soverijn proberen"], [2])):
            with self.subTest(original=original):
                judge = rules.Rules([srt.SubtitleCue(0, 1000, text) for text in texts], ["Soverin"])
                name = review_api.Edit(**edit(word=2, original=original, replacement="Soverin"))
                self.assertIsNone(judge.rejection(name, range(1, 2)))
                self.assertEqual([item.cue for item in judge.missed_names([name])], carried)

    def test_other_languages_get_word_corrections_judged_by_the_model(self) -> None:
        """Repair a German noun, but overrule approvals of a negation and of a name without evidence."""

        source = "1\n00:00:01,000 --> 00:00:04,000\nDie Regirung hat kein Geld für Piet.\n\n"
        proposals = [edit(word=2, original="Regirung", replacement="Regierung"), edit(word=4, original="kein", replacement="ein"),
                     edit(word=7, original="Piet", replacement="Pien")]
        for idx, (proposal, word_class, fixed) in enumerate(zip(proposals, ("ordinary", "protected", "name"), (True, False, False), strict=True)):
            with self.subTest(replacement=proposal["replacement"]):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                self._review = review.TranscriptionReview(self._pair, argparse.Namespace(language="de"))
                self._review.begin()
                reply = {"index": 1, "word_class": word_class, "approve": True, "reason": "Checked."}
                propose, verify = (call.args[1] for call in self._run({"edits": [proposal]}, {"decisions": [reply]}).call_args_list)
                self.assertIn("in language de", propose["instructions"])
                self.assertEqual(json.loads(propose["input"])["cues"][0]["rare_words"], ["Regirung"])
                self.assertIs(json.loads(verify["input"])["candidates"][0]["proven_name"], False)
                expected = source.replace(proposal["original"], proposal["replacement"]) if fixed else source
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def test_a_name_with_evidence_is_corrected_in_other_languages(self) -> None:
        """Take Fairphone from an English page, whose ordinary first words such as Subscribe are no names."""

        info = self._pair.archive.with_name("video.info.json")
        info.write_text(json.dumps({"title": "Living with a Fairphone", "channel": "Tech", "description": "Subscribe now"}), encoding="utf-8")
        source = "1\n00:00:01,000 --> 00:00:04,000\nI bought a Verphone.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review = review.TranscriptionReview(self._pair, argparse.Namespace(language="en"), info=info)
        self._review.begin()
        reply = {"index": 1, "word_class": "name", "approve": True, "reason": "In the title."}
        api = self._run({"edits": [edit(word=4, original="Verphone", replacement="Fairphone")]}, {"decisions": [reply]})
        sent = [json.loads(call.args[1]["input"]) for call in api.call_args_list]
        self.assertEqual(sent[0]["video"]["names"], ["Fairphone"])
        self.assertIs(sent[1]["candidates"][0]["proven_name"], True)
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source.replace("Verphone", "Fairphone"))

    def test_a_word_that_resembles_a_name_on_the_page_reaches_the_verifier(self) -> None:
        """Ask about Burkhardt although the reviewer read past it, and let the verifier keep a different person."""

        info = self._pair.archive.with_name("video.info.json")
        info.write_text(json.dumps({"title": "Die Technik im Stall", "channel": "Hof", "tags": ["Burghardt"]}), encoding="utf-8")
        texts = ("Hier spricht Herr Burkhardt.", "Die Techniker loben Burghardt.", "Mein Nachbar Burkhardt melkt.")
        source = "".join(f"{idx}\n00:00:0{idx},000 --> 00:00:0{idx},900\n{text}\n\n" for idx, text in enumerate(texts, 1))
        for language, asked in (("de", [(1, 4), (3, 3)]), ("nl", [])):
            with self.subTest(language=language):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                self._review = review.TranscriptionReview(self._pair, argparse.Namespace(language=language), info=info)
                self._review.begin()
                decisions = [{"index": idx, "word_class": "name", "approve": idx == 1, "reason": "Checked."} for idx in (1, 2)]
                api = self._run({"edits": []}, *[{"decisions": decisions}][:len(asked)])
                sent = json.loads(api.call_args.args[1]["input"]).get("candidates", [])
                self.assertEqual([(item["cue"], item["word"]) for item in sent], asked)
                self.assertTrue(all(item["proven_name"] for item in sent))
                expected = source.replace("Herr Burkhardt", "Herr Burghardt") if asked else source
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def test_lookalikes_leave_inflections_common_words_and_own_proposals_alone(self) -> None:
        """Skip Landwirt beside Landwirts and a place that the reviewer already corrects."""

        cues = [srt.SubtitleCue(0, 1000, "Ein Landwirt und Kiri in der Schweiz.")]
        judge = rules.Rules(cues, ["Landwirts", "Kire", "Schweitz"], "de")
        found = judge.lookalikes(range(1, 2), [])
        self.assertEqual([(item.original, item.replacement) for item in found], [("Kiri", "Kire")])
        self.assertEqual(judge.lookalikes(range(1, 2), found), [])

    def test_languages_without_spaces_keep_their_words(self) -> None:
        """Review only punctuation in Japanese, where a word has no position in its line."""

        source = "1\n00:00:01,000 --> 00:00:04,000\n私は学生です\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review = review.TranscriptionReview(self._pair, argparse.Namespace(language="ja"))
        self._review.begin()
        api = self._run({"edits": [edit(word=1, original="私は学生です", replacement="私は学生でし")]})
        self.assertIn("Return edits=[]", api.call_args.args[1]["instructions"])
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), source)

    def test_local_limits_fit_the_spelling_of_each_language(self) -> None:
        """Allow close repairs with capitals, elisions, vowel signs and syllable blocks, but no distant ones."""

        for language, text, original, replacement, allowed in (
            ("de", "Die Regirung sagt", "Regirung", "Regierung", True), ("nl", "Die Regirung sagt", "Regirung", "Regierung", False),
            ("de", "Die Kranken Kasse zahlt", "Kranken Kasse", "Krankenkasse", True), ("de", "Wie Chat-Rollette halt", "Chat-Rollette", "Chat-Roulette", True),
            ("de", "Der Dienst YPF sagt", "YPF", "ÜPF", True), ("nl", "De dienst YPF zegt", "YPF", "ÜPF", False),
            ("de", "Die Kasse zahlt", "Kasse", "Regierung", False), ("en", "He did not go", "not", "now", False),
            ("it", "Ecco l'amicco mio", "l'amicco", "l'amico", True), ("fr", "Mais aujourdhui il pleut", "aujourdhui", "aujourd'hui", True),
            ("es", "¿Cuendo vienes?", "Cuendo", "Cuando", True), ("ru", "Это правительсво", "правительсво", "правительство", True),
            ("ko", "그 사랑은 학생입니다", "사랑은", "사람은", True), ("ko", "그 사랑은 학생입니다", "사랑은", "학교가", False),
            ("hi", "यह सरकर अच्छी है", "सरकर", "सरकार", True), ("he", "הממשלא החליטה", "הממשלא", "הממשלה", True),
        ):
            with self.subTest(language=language, replacement=replacement):
                judge = rules.Rules([srt.SubtitleCue(0, 1000, text)], (), language)
                word = rules.WORD.findall(text).index(original.split()[0]) + 1
                proposal = review_api.Edit(**edit(word=word, original=original, replacement=replacement))
                self.assertEqual(judge.rejection(proposal, range(1, 2)) is None, allowed)

    def test_a_script_without_capitals_shows_names_through_the_page(self) -> None:
        """Offer a Hebrew word from the title as evidence, although nothing marks it as a name."""

        judge = rules.Rules([srt.SubtitleCue(0, 1000, "ראינו את מורנא")], ["מורנה"], "he")
        proposal = review_api.Edit(**edit(word=3, original="מורנא", replacement="מורנה"))
        self.assertTrue(judge.proven(proposal))
        self.assertFalse(judge.proven(proposal._replace(replacement="מורני")))

    def test_audio_can_overturn_a_refusal_of_an_unknown_word(self) -> None:
        """Ask again with the local sound as evidence, but only for a form that Dutch hardly has."""

        source = "1\n00:00:01,000 --> 00:00:04,000\nHij heeft veel knalverwerkt gekocht.\n\n"
        wording = "Hij heeft veel knalvuurwerk gekocht."
        for original, heard, extra, fixed in (("knalverwerkt", {1: wording}, [verdict()], True), ("knalverwerkt", {}, [], False),
                                              ("knalverwerkt", {1: wording}, [verdict(False)], False), ("gekocht", {}, [{"broken": []}], False)):
            with self.subTest(original=original, heard=heard, fixed=fixed):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                probe = local_probe()
                probe.prefer.return_value = heard
                self._review = review.TranscriptionReview(self._pair, self._args, probe)
                self._review.begin()
                word, replacement = (4, "knalvuurwerk") if original == "knalverwerkt" else (5, "gezocht")
                self._run({"edits": [edit(word=word, original=original, replacement=replacement)]}, verdict(False), *extra)
                self.assertEqual(probe.prefer.called, original == "knalverwerkt")
                expected = source.replace("knalverwerkt", "knalvuurwerk") if fixed else source
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def _police_warning(self, heard: dict[int, list[str]]) -> mock.Mock:
        """Prepare the AT5 screenshot: 'dan zal er geweld' became 'zand en geruif', and gruis does not fit the sound."""

        self._warning = ("1\n00:00:21,160 --> 00:00:24,440\nEen terrein en een bank te verlaten.\n\n"
                         "2\n00:00:24,440 --> 00:00:33,080\nDoet u dit niet zand en\ngeruif worden gebruikt.\n\n")
        self._pair.sidecar.write_text(self._warning, encoding="utf-8")
        self._pair.sync_archive()
        probe = local_probe(heard)
        probe.prefer.return_value = {}
        self._review = review.TranscriptionReview(self._pair, self._args, probe)
        self._review.begin()
        return probe

    _WARNING_HEARD = {2: ["Doet u dit niet zon en geluid worden gebruikt?", "Doet u dit niet, dan er genoeg worden gebruikt."]}
    _GRUIS = edit(cue=2, word=7, original="geruif", replacement="gruis", confidence="needs_audio")
    _GEWELD = {"cue": 2, "original": "niet zand en geruif", "replacement": "niet, dan zal er geweld",
               "context_reason": "The police announce force.", "sound_reason": "The hearings share these sounds."}

    def test_a_line_is_heard_again_when_one_word_cannot_fix_it(self) -> None:
        """Repair a whole phrase from several hearings, but only when the independent check agrees."""

        for approve in (True, False):
            with self.subTest(approve=approve):
                probe = self._police_warning(self._WARNING_HEARD)
                api = self._run({"edits": [self._GRUIS]}, {"repairs": [self._GEWELD]}, verdict(approve))
                self.assertEqual(probe.hear.call_args.args[0][2].start_ms, 24440)
                asked, checked = (json.loads(call.args[1]["input"]) for call in api.call_args_list[1:])
                self.assertEqual(asked["unsettled"], [{
                    "cue": 2, "text": "Doet u dit niet zand en geruif worden gebruikt.", "word": "geruif", "elsewhere": [],
                    "hearings": self._WARNING_HEARD[2]}])
                self.assertNotIn("gruis", json.dumps(asked))
                self.assertEqual(checked["candidates"][0]["rivals"], [{"word": "gruis"}])
                self.assertEqual(asked["cues"][0]["text"], "Een terrein en een bank te verlaten.")
                self.assertEqual(checked["candidates"][0]["repaired"], "Doet u dit niet, dan zal er geweld worden gebruikt.")
                self.assertNotIn("unsettled", checked)
                expected = self._warning.replace("niet zand en\ngeruif", "niet, dan zal er geweld") if approve else self._warning
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)
                self.assertEqual(self._pair.archive.read_text(encoding="utf-8"), expected)
                audit = json.loads(self._pair.archive.with_name("archive.srt.transcription-review.json").read_text(encoding="utf-8"))
                self.assertEqual(audit["rehearing"]["hearings"], {"2": self._WARNING_HEARD[2]})
                self.assertEqual(len(audit["rehearing"]["repairs"]), approve)

    def test_a_broken_word_that_the_reviewer_passed_over_is_still_found(self) -> None:
        """Ask once about the rare words that are left, as the reviewer proposed nothing for geruif in three of four live runs."""

        for broken, more in (([1], [{"repairs": [self._GEWELD]}, verdict()]), ([], []), ([7, True], [])):
            with self.subTest(broken=broken):
                probe = self._police_warning(self._WARNING_HEARD)
                api = self._run({"edits": []}, {"broken": broken}, *more)
                asked = json.loads(api.call_args_list[1].args[1]["input"])
                self.assertEqual(asked["candidates"], [
                    {"index": 1, "word": "geruif", "line": "Doet u dit niet zand en geruif worden gebruikt."}])
                self.assertEqual(probe.hear.called, bool(more))
                if more:
                    self.assertEqual(json.loads(api.call_args_list[3].args[1]["input"])["candidates"][0]["rivals"], [])
                self.assertEqual("geweld" in self._pair.sidecar.read_text(encoding="utf-8"), bool(more))

    def test_the_speakers_own_words_explain_a_broken_one(self) -> None:
        """Quote techproducten from beyond the neighboring cues, and let the check compare it with a worse reading."""

        broken = "Maar wat nou als we kijken naar techbedrukte die niet uit Azië komen."
        lines = ["Techproducten van Europese bodem.", "Wij hebben techproducten getest.", *["Ja."] * 5, broken]
        source = "".join(f"{n}\n00:00:{2 * n:02},000 --> 00:00:{2 * n + 1:02},900\n{line}\n\n" for n, line in enumerate(lines, 1))
        quoted = {"word": "techproducten", "line": lines[1]}
        proposal = edit(cue=8, word=8, original="techbedrukte", replacement="techproducten", confidence="needs_audio")
        for reading, rivals, approve in (("techproducten", [], True), ("techbedrijven", [{"word": "techproducten"}, quoted], False)):
            with self.subTest(reading=reading):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                probe = local_probe({8: [broken]})
                probe.prefer.return_value = {}
                self._review = review.TranscriptionReview(self._pair, self._args, probe)
                self._review.begin()
                repair = {**self._GEWELD, "cue": 8, "original": "techbedrukte", "replacement": reading}
                api = self._run({"edits": [proposal]}, {"broken": []}, {"repairs": [repair]}, verdict(approve))
                asked, checked = (json.loads(call.args[1]["input"]) for call in api.call_args_list[2:])
                self.assertEqual(asked["unsettled"][0]["elsewhere"], [quoted])
                self.assertNotIn(2, [cue["cue"] for cue in asked["cues"]])
                self.assertEqual(checked["candidates"][0]["rivals"], rivals)
                expected = source.replace("techbedrukte", reading) if approve else source
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def test_only_repeated_topic_words_count_as_resembling(self) -> None:
        """Offer what is typical of the video, e.g. Mistral inside a compound, but no everyday word or single use."""

        lines = ["Mistral is Frans.", "Ik gebruik Mistral.", "De winstgevendheid stijgt.", "Die winstgevendheid valt mee.",
                 "Mensen willen dat.", "Veel mensen.", "Een proefballonnetje.", "Dat gebruikmistrol.", "Ja, gebruikmistrol."]
        judge = rules.Rules([srt.SubtitleCue(idx * 1000, idx * 1000 + 900, line) for idx, line in enumerate(lines)])
        for word, cue, expected in (("gebruikmistrol", 8, [(2, "Mistral")]), ("misgevendheid", 1, [(3, "winstgevendheid")]),
                                    ("misgevendheid", 9, [(4, "winstgevendheid")]), ("mentsen", 5, []), ("proefblondje", 7, [])):
            with self.subTest(word=word, cue=cue):
                self.assertEqual(judge.resembling(rules.Unsettled(cue, word)), expected)

    def test_workers_ai_keeps_the_line_when_it_answers_badly(self) -> None:
        """Finish the review either way, because an unusable answer leaves the line no worse than it was."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        self._args._ai_settings = ai_profiles.Settings((profile,), (profile.id,))
        found, fixed = {"broken": [1]}, {"repairs": [self._GEWELD]}
        for replies, repaired in (([found, fixed, verdict()], True), ([found, fixed, {"decisions": []}], False),
                                  ([found, {"oops": []}], False), ([{"oops": []}], False)):
            with self.subTest(replies=replies):
                self._police_warning(self._WARNING_HEARD)
                self._run({"edits": []}, *replies)
                self.assertTrue(self._pair.ready())
                self.assertEqual("geweld" in self._pair.sidecar.read_text(encoding="utf-8"), repaired)

    def test_only_lines_with_a_remaining_broken_word_are_heard_again(self) -> None:
        """Spend no listening on a corrected word or an existing one, nor a request on a line without hearings."""

        probe = self._police_warning({})
        self._run({"edits": [self._GRUIS]})
        probe.hear.assert_called_once()
        probe = self._police_warning(self._WARNING_HEARD)
        probe.prefer.return_value = {2: "Doet u dit niet zand en gruis worden gebruikt."}
        self._run({"edits": [self._GRUIS]}, verdict())
        probe.hear.assert_not_called()
        probe = self._police_warning(self._WARNING_HEARD)
        self._run({"edits": [edit(cue=2, word=5, original="zand", replacement="zang")]}, verdict(False), {"broken": []})
        probe.hear.assert_not_called()

    def test_repairs_stay_short_and_keep_what_was_denied_or_counted(self) -> None:
        """Bound what the model may do with a line, e.g. no added geen and no name that nobody wrote."""

        cues = [srt.SubtitleCue(0, 4000, "Doet u dit niet zand en geruif worden gebruikt.")]
        judge = rules.Rules(cues, ("Bleekemolen",))
        for original, replacement, allowed in (
            ("zand en geruif", "dan zal er geweld", True), ("niet zand en geruif", "niet, dan zal er geweld", True),
            ("niet zand en geruif", "dan zal er geweld", False), ("zand en geruif", "dan zal er geen geweld", False),
            ("zand en geruif", "dan zal traangas", False), ("zand en geruif", "dan er Geweld", False),
            ("zand en", "dan zal er", False), ("geruif", "geruif", False), ("zand en geruif", "dan 3 geweld", False),
            ("u dit niet zand en geruif", "u dit niet dan zal er geweld", False), ("geruif worden", "en dan er geweld worden", False),
        ):
            with self.subTest(original=original, replacement=replacement):
                found = judge.phrase(review_api.Repair(1, original, replacement, "Context.", "Sound."))
                self.assertEqual(judge.phrase_rejection(found, self._WARNING_HEARD[2]) is None, allowed)
        for original in ("zand of geruif", "", "worden gebruikt geruif"):
            self.assertIsNone(judge.phrase(review_api.Repair(1, original, "geweld", "Context.", "Sound.")))

    def test_a_repair_survives_a_failed_publication_with_its_evidence(self) -> None:
        """Resume without listening or paying again, and refuse a checkpoint whose hearings are gone."""

        probe = self._police_warning(self._WARNING_HEARD)
        with mock.patch.object(self._pair.__class__, "sync_archive", side_effect=OSError("File locked")):
            with self.assertRaisesRegex(OSError, "File locked"):
                self._run({"edits": [self._GRUIS]}, {"repairs": [self._GEWELD]}, verdict())
        path = review.pending_path(self._pair.archive)
        state = json.loads(path.read_text(encoding="utf-8"))
        unproven = {**state["rehearing"], "hearings": {}}
        yield_files.atomic_write(path, json.dumps({**state, "rehearing": unproven}))
        with self.assertRaisesRegex(RuntimeError, "Unsafe transcription checkpoint repairs"):
            self._review.run()
        yield_files.atomic_write(path, json.dumps(state))
        self._run()
        probe.hear.assert_called_once()
        expected = self._warning.replace("niet zand en\ngeruif", "niet, dan zal er geweld")
        self.assertEqual(self._pair.archive.read_text(encoding="utf-8"), expected)

    def test_two_broken_words_in_one_line_are_repaired_apart(self) -> None:
        """Accept separate repairs and drop one that overlaps, e.g. aangevondigd and media-optreders."""

        source = "1\n00:00:01,000 --> 00:00:05,000\nZo werd ik aangevondigd bij de media-optreders van deze week.\n\n"
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        probe = local_probe({1: ["Zo werd ik aangekondigd bij de media-optredens van deze week."]})
        probe.prefer.return_value = {}
        self._review = review.TranscriptionReview(self._pair, self._args, probe)
        self._review.begin()
        words = [edit(word=4, original="aangevondigd", replacement="aangekondigd", confidence="uncertain"),
                 edit(word=7, original="media-optreders", replacement="media-optredens")]
        repairs = [{**self._GEWELD, "cue": 1, "original": old, "replacement": new} for old, new in (
            ("aangevondigd", "aangekondigd"), ("media-optreders", "media-optredens"), ("de media-optreders", "de media-optredens"))]
        both = {"decisions": [{**verdict()["decisions"][0], "index": idx} for idx in (1, 2)]}
        self._run({"edits": words}, verdict(False), {"repairs": repairs}, both)
        expected = source.replace("aangevondigd", "aangekondigd").replace("optreders", "optredens")
        self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def test_separable_particle_joins_only_with_the_same_letters(self) -> None:
        """Allow op gevraagd → opgevraagd, but no other change around such a short word."""

        for original, replacement, allowed in (("op gevraagd", "opgevraagd", True), ("op gevraagd", "opgejaagd", False),
                                               ("te veel", "teveel", False), ("op", "of", False)):
            with self.subTest(original=original, replacement=replacement):
                proposal = review_api.Edit(**edit(word=1, original=original, replacement=replacement))
                judge = rules.Rules([srt.SubtitleCue(0, 1000, original)])
                self.assertEqual(judge.rejection(proposal, range(1, 2)) is None, allowed)

    def test_compound_boundaries_do_not_allow_phrase_rewrites_or_punctuation_removal(self) -> None:
        """Keep the exception within one lexical span; e.g. no crossing commas, names or negation."""

        cases = [("middelig, gebruik", "middelig gebruik", "middelengebruik"),
                 ("heel goed", "heel goed", "zeer goed"),
                 ("Middelen gebruik", "middelen gebruik", "middelengebruik"),
                 ("niet goed", "niet goed", "nietgoed"),
                 ("te veel", "te veel", "teveel"),
                 ("middelen gebruik", "middelen gebruik", "drugsgebruik"),
                 ("middelig", "middelig gebruik", "middelengebruik")]
        for text, original, replacement in cases:
            with self.subTest(text=text, replacement=replacement):
                candidate = review_api.Edit(**edit(word=1, original=original, replacement=replacement))
                cues = [srt.SubtitleCue(0, 1000, text)]
                self.assertIsNotNone(rules.Rules(cues).rejection(candidate, range(1, 2)))

    def test_compound_split_and_join_preserve_surrounding_cue_text(self) -> None:
        """Permit only close boundary repairs; e.g. word positions still refer to the unedited cue."""

        for old, new in (("middelen gebruik", "middelengebruik"), ("misschienmorgen", "misschien morgen")):
            with self.subTest(old=old, new=new):
                source = self._source.replace("leiden", old)
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                self._review.begin()
                self._run({"edits": [edit(original=old, replacement=new)]}, verdict())
                self.assertEqual(self._pair.sidecar.read_text(), source.replace(old, new))

    def test_review_coverage_must_include_all_and_only_editable_cues(self) -> None:
        """Reject skimmed or malformed audits before checkpointing; e.g. missing or repeated cue indexes."""

        for coverage in ([], [1, 1], [2], [True], "1"):
            with self.subTest(coverage=coverage):
                self._review.begin()
                with self.assertRaises(RuntimeError):
                    self._run({"edits": [], "reviewed_cues": coverage})
                state = json.loads(review.pending_path(self._pair.archive).read_text())
                self.assertEqual(state["next_cue"], 1)

    def test_older_pending_policy_restarts_all_cues_without_changing_the_source(self) -> None:
        """Apply the revised audit to unfinished old work; e.g. a previous clean result cannot skip the new checks."""

        self._review.begin()
        path = review.pending_path(self._pair.archive)
        state = json.loads(path.read_text())
        state["policy"].update(version=1, batch_cues=80)
        state["next_cue"] = 2
        yield_files.atomic_write(path, json.dumps(state))
        api = self._run({"edits": []})
        document = json.loads(api.call_args.args[1]["input"])
        self.assertEqual([cue["cue"] for cue in document["cues"] if cue["editable"]], [1])

    def test_independent_verifier_can_reject_candidate(self) -> None:
        """Keep the original if the second judgment doubts the edit; e.g. both words could be spoken."""

        self._review.begin()
        self._run({"edits": [edit()]}, verdict(False))
        self.assertEqual(self._pair.sidecar.read_text(), self._source)

    def test_two_to_one_requires_both_audio_and_independent_verification(self) -> None:
        """Never publish an audio hypothesis on either check alone, e.g. een hamper → amper."""

        source = "1\n00:02:54,380 --> 00:02:58,180\nWe hebben eigenlijk een hamper kunnen spelen.\n\n"
        expected_audio = "hebben eigenlijk amper kunnen spelen"
        candidate = edit(word=4, original="een hamper", replacement="amper", confidence="needs_audio")
        for audio, approve in (({}, False), ({1: expected_audio}, False), ({1: expected_audio}, True)):
            with self.subTest(audio=audio, approve=approve):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                probe = local_probe()
                probe.confirm.return_value = audio
                self._review = review.TranscriptionReview(self._pair, self._args, probe)
                self._review.begin()
                responses = ({"edits": [candidate]}, verdict(approve)) if audio else ({"edits": [candidate]},)
                api = self._run(*responses)
                requested = probe.confirm.call_args.args[0][1]
                self.assertEqual(" ".join(requested.words), expected_audio)
                self.assertEqual(requested.cue.start_ms, 174380)
                if audio:
                    payload = json.loads(api.call_args.args[1]["input"])
                    self.assertEqual(payload["candidates"][0]["audio_match"], expected_audio)
                expected = source.replace("een hamper", "amper") if approve else source
                self.assertEqual(self._pair.sidecar.read_text(), expected)
                self.assertEqual(self._pair.archive.read_text(), expected)
                audit = json.loads(self._pair.archive.with_name("archive.srt.transcription-review.json").read_text())
                self.assertEqual(audit["audio_checks"], {"1": audio.get(1)})

    def test_audio_check_cannot_drop_protected_words_or_make_bare_deletions(self) -> None:
        """Keep negation, pronouns and actual numbers protected, even for audio proposals."""

        candidates = (
            ("geen hamper", "amper", "needs_audio"),
            ("haar hamper", "amper", "needs_audio"),
            ("twee hamper", "amper", "needs_audio"),
            ("een hamer", "hamer", "needs_audio"),
            ("een hamper", "amper", "very_high"),
            ("een hamper kunnen", "amper", "needs_audio"),
            ("hamer", "amper", "needs_audio"),
            ("stoïs zijn", "stoïs", "needs_audio"),
            ("stoïs zijn", "stoïcijns", "very_high"),
            ("stoïs geen", "stoïcijns", "needs_audio"),
        )
        for original, replacement, confidence in candidates:
            with self.subTest(original=original, confidence=confidence):
                cues = [srt.SubtitleCue(0, 1000, f"We hebben {original} gespeeld.")]
                candidate = review_api.Edit(**edit(word=3, original=original, replacement=replacement, confidence=confidence))
                self.assertIsNotNone(rules.Rules(cues).rejection(candidate, range(1, 2)))

    def test_audio_completes_partial_split_and_prioritizes_verified_span(self) -> None:
        """Finish an incomplete proposal using raw timing, while a text-only rival waits."""

        source = ("1\n00:04:12,440 --> 00:04:18,780\n"
                  "eigenlijk niks zei en vooral heel stoïs zijn\nurenlang voor schuit kon staren.\n\n")
        raw = "1\n00:04:12,440 --> 00:04:14,400\neigenlijk niks zei en vooral heel stoïs zijn\n\n"
        partial = edit(word=7, original="stoïs", replacement="stoïcijns")
        whole = {**partial, "original": "stoïs zijn", "confidence": "needs_audio"}
        other = edit(word=11, original="schuit", replacement="zich uit")
        exact = "vooral heel stoïcijns urenlang"
        for confirmed in (False, True):
            with self.subTest(confirmed=confirmed):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                raw_path = subtitle_files.uncompacted_backup_path(self._pair.archive)
                raw_path.write_text(raw, encoding="utf-8")
                probe = local_probe()
                probe.confirm.return_value = {1: exact} if confirmed else {}
                self._review = review.TranscriptionReview(self._pair, self._args, probe)
                self._review.begin()
                api = self._run({"edits": [partial, whole, other]}, verdict(confirmed))
                match = probe.confirm.call_args.args[0][1]
                self.assertEqual(match.focus, (252440, 254400))
                self.assertEqual(" ".join(match.words), exact)
                candidate = json.loads(api.call_args.args[1]["input"])["candidates"][0]
                self.assertEqual(candidate["original"], "stoïs zijn" if confirmed else "schuit")
                expected = source.replace("stoïs zijn", "stoïcijns") if confirmed else source
                self.assertEqual(self._pair.sidecar.read_text(encoding="utf-8"), expected)

    def test_partial_proposal_does_not_cross_punctuation(self) -> None:
        """Scope expansion stays within a single exact split phrase."""

        cues = [srt.SubtitleCue(0, 3000, "vooral heel stoïs, zijn urenlang op pad")]
        proposal = review_api.Edit(**edit(word=3, original="stoïs", replacement="stoïcijns"))
        self.assertEqual(rules.Rules(cues).complete_split(proposal, range(1, 2)), proposal)

    def test_focused_repair_cannot_pick_between_identical_anchors(self) -> None:
        """Abstain if the audio window could point to another instance of the same split."""

        phrase = "vooral heel stoïs zijn urenlang"
        cue = srt.SubtitleCue(0, 6000, f"{phrase}, {phrase}")
        proposal = review_api.Edit(**edit(word=3, original="stoïs zijn", replacement="stoïcijns", confidence="needs_audio"))
        self.assertIsNone(rules.Rules([cue]).audio_match(proposal))

    def test_resume_preserves_audio_evidence_and_budget(self) -> None:
        """Resume after a verified batch without decoding its audio twice."""

        source = ("1\n00:00:01,000 --> 00:00:03,000\nWe hebben eigenlijk een hamper kunnen spelen.\n\n"
                  "2\n00:00:03,000 --> 00:00:04,000\nWe hebben een hapart geleerd.\n\n")
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        probe = local_probe()
        probe.confirm.return_value = {1: "hebben eigenlijk amper kunnen spelen"}
        self._review = review.TranscriptionReview(self._pair, self._args, probe)
        first = edit(word=4, original="een hamper", replacement="amper", confidence="needs_audio")
        second = edit(cue=2, word=3, original="een hapart", replacement="apart", confidence="needs_audio")
        with mock.patch.object(review, "BATCH_CUES", 1), mock.patch.object(transcription_audio, "MAX_CHECKS", 1):
            self._review.begin()
            with self.assertRaisesRegex(RuntimeError, "offline"):
                self._run({"edits": [first]}, verdict(), RuntimeError("offline"))
            state_path = review.pending_path(self._pair.archive)
            state = json.loads(state_path.read_text())
            self.assertEqual(state["audio_checks"], {"1": "hebben eigenlijk amper kunnen spelen"})
            yield_files.atomic_write(state_path, json.dumps({**state, "audio_checks": {}}))
            with self.assertRaisesRegex(RuntimeError, "Missing audio evidence"):
                self._review.run()
            yield_files.atomic_write(state_path, json.dumps(state))
            self._run({"edits": [second]})
        probe.confirm.assert_called_once()
        self.assertEqual(self._pair.sidecar.read_text(), source.replace("een hamper", "amper"))

    def test_invalid_or_failed_reviews_leave_pending_original(self) -> None:
        """Refuse malformed coverage or truncated requests; e.g. a verifier cannot silently omit candidates."""

        responses = [({"oops": []},), ({"edits": [{"cue": True}]},),
                     ({"edits": [edit()]}, {"decisions": []}),
                     ({"edits": [edit()]}, RuntimeError("network failed"))]
        for outputs in responses:
            with self.subTest(outputs=outputs):
                self._review.begin()
                with self.assertRaises(RuntimeError):
                    self._run(*outputs)
                self.assertEqual(self._pair.sidecar.read_text(), self._source)
                self.assertTrue(review.pending_path(self._pair.archive).exists())
                self.assertFalse(self._pair.ready())

    def test_resume_reuses_only_completed_batches_and_original_context(self) -> None:
        """Avoid repeat charges and chained corrections; e.g. fail the second two-cue batch then resume."""

        content = self._source + "2\n00:00:03,000 --> 00:00:04,000\nNog een zin.\n\n"
        self._pair.sidecar.write_text(content, encoding="utf-8")
        self._pair.sync_archive()
        with mock.patch.object(review, "BATCH_CUES", 1):
            self._review.begin()
            with self.assertRaisesRegex(RuntimeError, "offline"):
                self._run({"edits": [edit()]}, verdict(), RuntimeError("offline"))
            self.assertEqual(self._pair.sidecar.read_text(), content)
            api = self._run({"edits": []})
        document = json.loads(api.call_args.args[1]["input"])
        self.assertEqual([cue["cue"] for cue in document["cues"] if cue["editable"]], [2])
        self.assertIn("leiden", document["cues"][0]["text"])
        self.assertEqual(self._pair.sidecar.read_text(), content.replace("leiden", "lijden"))

    def test_excessive_edits_reject_whole_batch(self) -> None:
        """Count only verified edits toward the density cap; e.g. one of two proposals can survive."""

        source = self._source + self._source.replace("1\n00:", "2\n00:")
        for approve_both in (False, True):
            with self.subTest(approve_both=approve_both):
                self._pair.sidecar.write_text(source, encoding="utf-8")
                self._pair.sync_archive()
                self._review.begin()
                decisions = verdict()
                decisions["decisions"].append({"index": 2, "approve": approve_both, "reason": "Checked context."})
                self._run({"edits": [edit(), edit(cue=2)]}, decisions)
                expected = source if approve_both else source.replace("leiden", "lijden", 1)
                self.assertEqual(self._pair.sidecar.read_text(), expected)

    def test_edit_allowance_rounds_up_for_partial_groups(self) -> None:
        """Avoid a gap in proportionate allowances; e.g. 101 words can contain two verified errors."""

        for words, limit in ((0, 1), (100, 1), (101, 2), (200, 2), (201, 3)):
            with self.subTest(words=words):
                cues = [srt.SubtitleCue(0, 1000, "tekst " * words)]
                self.assertEqual(rules.edit_limit(cues), limit)

    def test_external_edits_and_corrupt_progress_are_preserved(self) -> None:
        """Do not overwrite manual work or silently skip cues; e.g. malformed checkpoint bounds."""

        self._review.begin()
        self._pair.sidecar.write_text(self._source.replace("erg", "heel"), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "changed during review"):
            self._review.run()
        self.assertIn("heel", self._pair.sidecar.read_text())
        self._pair.sidecar.write_text(self._source, encoding="utf-8")
        path = review.pending_path(self._pair.archive)
        state = json.loads(path.read_text())
        state["next_cue"] = 99
        yield_files.atomic_write(path, json.dumps(state))
        with self.assertRaisesRegex(RuntimeError, "checkpoint progress"):
            self._review.run()

    def test_punctuation_and_capitalization_preserve_words_and_line_breaks(self) -> None:
        """Allow the requested cleanup without rephrasing; e.g. lowercase start plus a missing period."""

        source = self._source.replace("Ze bleef erg leiden\nonder de pijn.", "ze bleef erg leiden\nonder de pijn")
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review.begin()
        fmt = {"cue": 1, "original": "ze bleef erg leiden onder de pijn",
               "replacement": "Ze bleef erg leiden onder de pijn.", "reason": "Sentence start and end."}
        decisions = {"decisions": [{"index": i, "approve": True, "reason": "Clear correction."} for i in (1, 2)]}
        self._run({"edits": [edit()], "formatting": [fmt]}, decisions)
        self.assertEqual(self._pair.sidecar.read_text(), self._source.replace("leiden", "lijden"))

    def test_formatting_cannot_smuggle_word_quantity_or_spacing_changes(self) -> None:
        """Keep cleanup lexically neutral; e.g. no synonyms, deleted negation or altered decimal numbers."""

        cases = [("het doet pijn", "Het doet zeer."), ("dit is niet goed", "Dit is goed."),
                 ("we hebben 1,5 liter", "We hebben 15 liter."), ("we hebben 1.000 euro", "We hebben 1,000 euro."),
                 ("het is goed", "HET IS GOED!"), ("het is goed", "Het is goed!!!!!"),
                 ("het is goed", "Het  is goed."), ("dat kan niet", "Dat kan-niet."),
                 ("a, b c, d e, f", "a b, c d, e f,"),
                 ("het doet pijn", "Het doet lijden")]
        for original, replacement in cases:
            with self.subTest(original=original, replacement=replacement):
                fmt = review_api.FormatEdit(1, original, replacement, "Claimed cleanup.")
                self.assertIsNotNone(rules.Rules([srt.SubtitleCue(0, 1000, original)]).format_rejection(fmt, range(1, 2)))

    def test_formatting_alone_is_independently_verified(self) -> None:
        """Do not charge formatting against the rare word budget; e.g. a clear missing comma."""

        self._review.begin()
        fmt = {"cue": 1, "original": "Ze bleef erg leiden onder de pijn.",
               "replacement": "Ze bleef erg leiden, onder de pijn.", "reason": "Comma separates a phrase."}
        self._run({"edits": [], "formatting": [fmt]}, verdict(False))
        self.assertEqual(self._pair.sidecar.read_text(), self._source)

    def test_long_cue_can_pass_more_than_four_punctuation_edits(self) -> None:
        """Permit several boundaries in long speech; e.g. a recap with four commas and a period."""

        original = ("Na afloop zag ik Emma bij de ingang daarna sprak ik Noor bij de uitgang "
                    "toen kwam ik thuis aten we samen en gingen we naar bed")
        replacement = ("Na afloop zag ik Emma bij de ingang, daarna sprak ik Noor bij de uitgang, "
                       "toen kwam ik thuis, aten we samen, en gingen we naar bed.")
        source = self._source.replace("Ze bleef erg leiden\nonder de pijn.", original)
        self._pair.sidecar.write_text(source, encoding="utf-8")
        self._pair.sync_archive()
        self._review.begin()
        fmt = {"cue": 1, "original": original, "replacement": replacement, "reason": "Clear pauses."}
        self._run({"edits": [], "formatting": [fmt]}, verdict())
        self.assertEqual(self._pair.sidecar.read_text(), source.replace(original, replacement))

    def test_publish_failure_and_policy_change_do_not_retain_unreported_edits(self) -> None:
        """Resume a partially published pair safely; e.g. the new model rejects the old suggestion."""

        self._review.begin()
        with mock.patch.object(subtitle_files.SubtitlePair, "sync_archive", side_effect=OSError("disk failed")):
            with self.assertRaisesRegex(OSError, "disk failed"):
                self._run({"edits": [edit()]}, verdict())
        self.assertIn("lijden", self._pair.sidecar.read_text())
        self.assertIn("leiden", self._pair.archive.read_text())
        self._args.openai_translation_model = "different-model"
        with self.assertRaisesRegex(RuntimeError, "offline"):
            self._run(RuntimeError("offline"))
        self._run({"edits": []})
        self.assertEqual(self._pair.sidecar.read_text(), self._source)
        self.assertEqual(self._pair.archive.read_text(), self._source)

    def test_explicit_fresh_review_retains_a_differing_archive_for_audit(self) -> None:
        """Make the suggested recovery actionable; e.g. review a manually edited sidecar without losing the old archive."""

        changed = self._source.replace("erg", "heel")
        self._pair.sidecar.write_text(changed, encoding="utf-8")
        self._review.begin()
        self._run({"edits": []})
        self.assertEqual(self._pair.archive.read_text(), changed)
        report = self._pair.archive.with_name("archive.srt.transcription-review.json")
        self.assertEqual(json.loads(report.read_text())["previous_archive"], self._source)


class PipelineReviewTests(recovery.YieldRecoveryFixture, unittest.TestCase):
    """Exercise shared CLI/library routing; e.g. failed review must precede translation and chapters."""

    def test_review_failure_resumes_without_whisper_or_downstream_publication(self) -> None:
        """Keep primary pending and resume its audit; e.g. no repeat transcription after an API outage."""

        with mock.patch.object(openai_client, "responses_api_request", side_effect=RuntimeError("review failed")), \
                mock.patch.object(self.runner, "_generate_reference_subs") as translate:
            with self.assertRaisesRegex(RuntimeError, "review failed"):
                self.runner.run()
        self.whisper.assert_called_once()
        translate.assert_not_called()
        self.assertFalse(self.yields.all_ready())
        self.assertTrue(review.pending_path(self.yields.primary.archive).exists())
        with mock.patch.object(self.runner.__class__, "_generate_openai_reference_subs",
                               side_effect=self._finish_english), \
                mock.patch.object(self.runner.__class__, "_generate_chapters", side_effect=self._finish_chapters):
            self.assertEqual(self._runner().run(), 0)
        self.whisper.assert_called_once()
        self.assertTrue(self.yields.all_ready())

    def _finish_english(self, *_args, **_kwargs) -> None:
        """Finalize a local English fixture; e.g. isolate source audit from translation transport."""

        self._translate(None, self.yields.reference.sidecar, None)
        self.yields.reference.sync_archive()
        self.yields.reference.complete()

    def _finish_chapters(self, *_args, **_kwargs) -> None:
        """Finalize a chapter fixture; e.g. confirm pending state no longer blocks the run."""

        self.yields.chapters.write(self._plan("New chapter"))

    def test_existing_subtitles_stay_cheap_unless_explicitly_requested(self) -> None:
        """Review cached primary only on demand; e.g. --force-transcription-review skips Whisper."""

        self.yields.primary.sidecar.write_text(recovery.cue("Dutch"), encoding="utf-8")
        self.yields.primary.sync_archive()
        self.args.reference_subs = False
        self.args.chapters = False
        with mock.patch.object(openai_client, "responses_api_request", return_value={"output_text": '{"edits":[],"formatting":[],"reviewed_cues":[1]}'}) as api:
            self.assertEqual(self.runner.run(), 0)
            api.assert_not_called()
            self.args.force_transcription_review = True
            self.assertEqual(self._runner().run(), 0)
            api.assert_called_once()
        self.whisper.assert_not_called()
        self.assertFalse(self.yields.reference.ready())
        self.assertFalse(self.yields.chapters.ready())

    def test_local_only_opt_out_skips_api(self) -> None:
        """Retain a fully local transcription path; e.g. --no-transcription-review --no-reference-subs."""

        self.args.transcription_review = False
        self.args.reference_subs = False
        self.args.chapters = False
        with mock.patch.object(openai_client, "responses_api_request") as api:
            self.assertEqual(self.runner.run(), 0)
        api.assert_not_called()
        self.assertTrue(self.yields.primary.ready())

    def test_incompatible_cli_flags_fail_early(self) -> None:
        """Reject contradictory requests before any tool runs; e.g. review of translated audio."""

        for flags in (("--no-transcription-review",), ("--task", "translate")):
            argv = ["test", "video.mkv", "--force-transcription-review", *flags]
            with self.subTest(flags=flags), mock.patch.object(sys, "argv", argv), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.parse_args()

    def test_pending_review_updates_gui_health_without_retranscription(self) -> None:
        """Expose unfinished audit as a repairable issue; e.g. its marker invalidates a cached healthy row."""

        self.yields.primary.sidecar.write_text(recovery.cue("Dutch"), encoding="utf-8")
        self.yields.primary.sync_archive()
        record = types.VideoRecord(fixtures.make_meta("aaaaaaaaaaa", "Example"), None, 1,
            types.LocalMedia(self.video, 1, 5), None, None)
        cache = library_artifacts.ArtifactCache(self.root)
        self.assertIsNone(cache.issue(record))
        review.TranscriptionReview(self.yields.primary, self.args).begin()
        self.assertEqual(cache.issue(record), "transcription review needs completion")

    def test_corrected_primary_feeds_translation_and_chapters(self) -> None:
        """Publish audio-supported text and formatting before translation and chapters."""

        source = "we hebben eigenlijk een hamper kunnen spelen"
        expected = "We hebben eigenlijk amper kunnen spelen."
        self.whisper.side_effect = lambda _audio, target, *_args: target.write_text(recovery.cue(source), encoding="utf-8")
        fmt = {"cue": 1, "original": source, "replacement": source.capitalize() + ".", "reason": "Sentence casing/end."}
        decisions = {"decisions": [{"index": i, "approve": True, "reason": "Clear correction."} for i in (1, 2)]}
        candidate = edit(word=4, original="een hamper", replacement="amper", confidence="needs_audio")
        proposals = {"edits": [candidate], "formatting": [fmt], "reviewed_cues": [1]}
        replies = [{"output_text": json.dumps(out)} for out in (proposals, decisions)]
        (self.root / "metadata" / "aaaaaaaaaaa.info.json").write_text('{"title": "Werken met Nextcloud"}', encoding="utf-8")

        def translate(primary, target, args) -> None:
            """Assert the real translation boundary sees final text; e.g. no raw ASR mistake escapes."""

            self.assertEqual(srt.parse_srt(primary.read_text())[0].text, expected)
            self._translate(primary, target, args)

        def chapter(source, files, args):
            """Assert chapters follow both successful subtitle stages; e.g. ready state is not premature."""

            self.assertEqual(srt.parse_srt(self.yields.primary.archive.read_text())[0].text, expected)
            self.assertTrue(self.yields.reference.ready())
            return self._chapter(source, files, args)

        with mock.patch.object(openai_client, "responses_api_request", side_effect=replies) as request, \
                mock.patch.object(transcription_audio.Probe, "confirm", autospec=True,
                                  return_value={1: "hebben eigenlijk amper kunnen spelen"}) as probe, \
                mock.patch("lexifluent.openai_translate.translate_srt_with_openai", side_effect=translate), \
                mock.patch("lexifluent.openai_chapters.generate_chapters", side_effect=chapter):
            self.assertEqual(self.runner.run(), 0)
        self.assertEqual(probe.call_args.args[0]._media, self.video)
        self.assertEqual(json.loads(request.call_args_list[0].args[1]["input"])["video"]["names"], ["Nextcloud"])
        self.assertTrue(self.yields.all_ready())
