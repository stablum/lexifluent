"""Exercise semantic correction, publication and resume boundaries without network calls.

Example: `python -m unittest tests.test_translation_review`.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lexifluent import ai_profiles
from lexifluent import cli
from lexifluent import openai_client
from lexifluent import openai_translate
from lexifluent import srt
from lexifluent import translation_response
from lexifluent import translation_review


def translations(*texts: str) -> dict:
    """Build indexed provider replies in tests; e.g. `translations('One.', 'Two.')`."""

    return {"translations": [{"index": idx, "text": text} for idx, text in enumerate(texts, 1)]}


def review(indexes: list[int], *bad: int) -> dict:
    """Give explicit review coverage and findings; e.g. flag both indexes in a swapped pair."""

    return {
        "reviewed_indexes": indexes,
        "issues": [{"index": idx, "kind": "alignment", "reason": "The meaning belongs to its neighbor."}
                   for idx in bad],
    }


def confirmation(index: int, source: str = "", translation: str = "") -> dict:
    """Simulate a clean verdict or an evidenced difference, e.g. 'Een.' rendered as 'Wrong.'."""

    wrong = bool(source and translation)
    return {"index": index, "material_error": wrong, "kind": "meaning" if wrong else "none",
            "source_span": source, "translation_span": translation,
            "reason": "Different meaning." if wrong else "Faithful."}


class ReviewFlowTests(unittest.TestCase):
    """Use the real renderer and checkpoints around a queued provider; e.g. a failed second chunk."""

    def setUp(self) -> None:
        """Create independent source/output files; e.g. the English file may already contain a usable yield."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self._src, self._dst = Path(tmp.name) / "nl.srt", Path(tmp.name) / "en.srt"
        self._args = argparse.Namespace(openai_translation_chunk_cues=120, compact_line_width=50)
        self._cues = [srt.SubtitleCue(idx * 1000, idx * 1000 + 900, text)
                      for idx, text in enumerate(("Een.", "Twee.", "Drie.", "Vier."))]
        self._src.write_text(srt.render_srt(self._cues, self._args), encoding="utf-8")

    def _run(self, *replies: dict | Exception) -> None:
        """Drive the full translation pipeline through exact replies; e.g. malformed correction JSON."""

        responses = [reply if isinstance(reply, Exception) else {"output_text": json.dumps(reply)}
                     for reply in replies]
        self._api = mock.Mock(side_effect=responses)
        with mock.patch.object(openai_client, "responses_api_request", self._api), contextlib.redirect_stdout(io.StringIO()):
            openai_translate.translate_srt_with_openai(self._src, self._dst, self._args)
        self.assertEqual(self._api.call_count, len(replies))

    def test_separate_translation_and_review_orders(self):
        """Keep both models in the checkpoint, e.g. Workers translating with a separate reviewer."""
        writer = ai_profiles.Profile.edited("Writer", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "fake")
        reviewer = ai_profiles.Profile.edited("Reviewer", ai_profiles.Provider.OPENROUTER, "", "fake")
        custom = ((ai_profiles.Purpose.TRANSLATION, (writer.id,)),
                  (ai_profiles.Purpose.TRANSLATION_REVIEW, (reviewer.id,)))
        self._args._ai_settings = ai_profiles.Settings((writer, reviewer), (), overrides=custom)
        self._run(translations("One.", "Two.", "Three.", "Four."), review([1, 2, 3, 4]))
        calls = self._api.call_args_list
        self.assertEqual([ai_profiles.text_profile(c.args[0]) for c in calls], [writer, reviewer])
        checkpoint = openai_translate.TranslationCheckpoint.for_run("", self._cues, self._dst, self._args, 120)
        self.assertEqual(checkpoint.metadata["model"], writer.spec.text_model)
        self.assertEqual(checkpoint.metadata["review_model"], reviewer.spec.text_model)
        self.assertFalse(hasattr(self._args, "openai_translation_model"))

    def test_swap_correction_preserves_other_cues_and_timings(self) -> None:
        """Repair a swapped span, then independently review again; e.g. a wrong cue index."""

        self._run(
            translations("Two.", "One.", "Three.", "Four."), review([1, 2, 3, 4], 1, 2),
            {"translations": [{"index": 2, "text": "Two."}, {"index": 1, "text": "One."},
                              {"index": 3, "text": "Three."}]},
            review([1, 2, 3, 4]),
        )
        cues = srt.parse_srt(self._dst.read_text(encoding="utf-8"))
        self.assertEqual([cue.text for cue in cues], ["One.", "Two.", "Three.", "Four."])
        self.assertEqual([(c.start_ms, c.end_ms) for c in cues], [(c.start_ms, c.end_ms) for c in self._cues])
        repair = self._api.call_args_list[2].args[1]
        targets = json.loads(repair["input"].split("\n", 1)[1])["targets"]
        self.assertEqual([target["source"] for target in targets], ["Een.", "Twee.", "Drie."])
        for call in self._api.call_args_list:
            self.assertEqual(call.args[1]["model"], "gpt-6-luna")
            self.assertEqual(call.args[1]["reasoning"], {"effort": "medium"})
            self.assertFalse(call.args[1]["store"])

    def test_unresolved_errors_do_not_replace_existing_english(self) -> None:
        """Bound repeated correction and preserve a prior yield; e.g. a reviewer keeps rejecting cue one."""

        original = b"existing English yield\n"
        self._dst.write_bytes(original)
        with self.assertRaisesRegex(RuntimeError, "after 2 corrections"):
            self._run(
                translations("Wrong.", "Two.", "Three.", "Four."), review([1, 2, 3, 4], 1),
                translations("Still wrong.", "Two."), review([1, 2, 3], 1),
                translations("Wrong again.", "Two."), review([1, 2, 3], 1),
            )
        self.assertEqual(self._api.call_count, 6)
        self.assertEqual(self._dst.read_bytes(), original)
        self.assertFalse(openai_translate.openai_translation_checkpoint_path(self._dst).exists())

    def test_cloudflare_independently_confirms_persistent_semantic_findings(self) -> None:
        """A narrow, complete recheck can clear a false finding without relaxing the publication gate."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        self._args._ai_settings = ai_profiles.Settings((profile,), (profile.id,))
        self._run(
            translations("One.", "Two.", "Three.", "Four."), review([1, 2, 3, 4], 1),
            translations("One.", "Two."), review([1, 2, 3], 1),
            translations("One.", "Two."), review([1, 2, 3], 1),
            {"decisions": [{"index": 1, "material_error": True, "kind": "omission",
                             "source_span": "A noun from another cue.", "translation_span": "",
                             "reason": "The cue lacks a noun."}]},
        )
        final = self._api.call_args.args[1]
        self.assertIn("A faithful incomplete fragment is acceptable", final["instructions"])
        self.assertEqual([pair["index"] for pair in json.loads(final["input"])["review"]], [1])
        self.assertTrue(self._dst.exists())

    def test_cloudflare_grounded_confirmation_keeps_real_error_blocking(self) -> None:
        """A last review with exact evidence still blocks an unfaithful translation."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        self._args._ai_settings = ai_profiles.Settings((profile,), (profile.id,))
        with self.assertRaisesRegex(RuntimeError, "one fresh retranslation"):
            self._run(
                translations("Wrong.", "Two.", "Three.", "Four."), review([1, 2, 3, 4], 1),
                translations("Still wrong.", "Two."), review([1, 2, 3], 1),
                translations("Wrong again.", "Two."), review([1, 2, 3], 1),
                {"decisions": [confirmation(1, "Een.", "Wrong again.")]}, translations("Wrong again."),
                translations("Wrong again.", "Two."),
            )
        self.assertFalse(self._dst.exists())
        path = openai_translate.openai_translation_checkpoint_path(self._dst)
        checkpoint = json.loads(path.read_text())
        self.assertEqual(checkpoint["translations"], [None] * 4)
        self.assertEqual(checkpoint["unreviewed"]["0"], ["Wrong again.", "Two.", "Three.", "Four."])
        self._run(
            review([1, 2, 3, 4], 1), translations("One.", "Two."), review([1, 2, 3]),
        )
        self.assertFalse(path.exists())
        self.assertEqual(srt.parse_srt(self._dst.read_text())[0].text, "One.")

    def test_cloudflare_repairs_confirmed_finding_before_publication(self) -> None:
        """Give an independently confirmed finding one targeted repair and verify the edited boundary."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        self._args._ai_settings = ai_profiles.Settings((profile,), (profile.id,))
        self._run(
            translations("Wrong.", "Two.", "Three.", "Four."), review([1, 2, 3, 4], 1),
            translations("Still wrong.", "Two."), review([1, 2, 3], 1),
            translations("Wrong again.", "Two."), review([1, 2, 3], 1),
            {"decisions": [confirmation(1, "Een.", "Wrong again.")]}, translations("One."),
            {"decisions": [confirmation(1), confirmation(2)]},
        )
        request = self._api.call_args_list[-2].args[1]
        repair = json.loads(request["input"].split("\n", 1)[1])
        self.assertEqual([row["chunk_index"] for row in repair["targets"]], [1])
        self.assertIn("source 'Een.'", repair["targets"][0]["problems_in_this_span"][0])
        guard = json.loads(self._api.call_args.args[1]["input"])["review"]
        self.assertEqual([row["index"] for row in guard], [1, 2])
        self.assertEqual([cue.text for cue in srt.parse_srt(self._dst.read_text())], ["One.", "Two.", "Three.", "Four."])

    def test_unresolved_chunk_does_not_prevent_later_checkpoint(self) -> None:
        """Resume only the rejected chunk after independently approving later subtitles."""

        self._args.openai_translation_chunk_cues = 2
        with self.assertRaisesRegex(translation_review.SemanticReviewFailed, "chunk 1/2"):
            self._run(
                translations("Wrong.", "Two."), review([1, 2], 1),
                translations("Wrong.", "Two."), review([1, 2], 1),
                translations("Wrong.", "Two."), review([1, 2], 1),
                translations("Three.", "Four."), review([1, 2]),
            )
        self.assertEqual(self._api.call_count, 8)
        path = openai_translate.openai_translation_checkpoint_path(self._dst)
        self.assertEqual(json.loads(path.read_text())["translations"], [None, None, "Three.", "Four."])
        self.assertFalse(self._dst.exists())
        self._run(translations("One.", "Two."), review([1, 2]))
        self.assertFalse(path.exists())
        self.assertEqual([cue.text for cue in srt.parse_srt(self._dst.read_text())], ["One.", "Two.", "Three.", "Four."])

    def test_cloudflare_retranslates_a_stuck_span_without_showing_old_wording(self) -> None:
        """Recover from a no-op repair, then independently check the revised cues and guards."""

        profile = ai_profiles.Profile.edited("Workers", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-key")
        self._args._ai_settings = ai_profiles.Settings((profile,), (profile.id,))
        unchanged = translations("One.", "Wrong.", "Three.")
        self._run(
            translations("One.", "Wrong.", "Three.", "Four."), review([1, 2, 3, 4], 2),
            unchanged, review([1, 2, 3, 4], 2),
            unchanged, review([1, 2, 3, 4], 2),
            {"decisions": [confirmation(2, "Twee.", "Wrong.")]}, translations("Wrong."),
            translations("One!", "Two.", "Three."),
            {"decisions": [confirmation(1), confirmation(2), confirmation(3)]},
        )
        fresh = self._api.call_args_list[-2].args[1]["input"]
        rows = json.loads(fresh.split("\n", 1)[1])["targets"]
        self.assertEqual([row["source"] for row in rows], ["Een.", "Twee.", "Drie."])
        self.assertTrue(all(set(row) == {"index", "chunk_index", "source"} for row in rows))
        checked = json.loads(self._api.call_args.args[1]["input"])["review"]
        self.assertEqual([row["index"] for row in checked], [1, 2, 3])
        self.assertEqual([cue.text for cue in srt.parse_srt(self._dst.read_text())],
                         ["One!", "Two.", "Three.", "Four."])

    def test_focused_repair_keeps_unchanged_grounded_findings(self) -> None:
        """An unrelated successful repair does not clear an untouched confirmed error."""

        texts = ["Wrong.", "Two.", "Three.", "Also wrong."]
        replies = [translations("One."), translations("Also wrong."),
                   {"decisions": [confirmation(1), confirmation(2)]}]
        api = mock.Mock(side_effect=[{"output_text": json.dumps(reply)} for reply in replies])
        reviewer = translation_review.TranslationReview(self._args)
        with mock.patch.object(openai_client, "responses_api_request", api), contextlib.redirect_stdout(io.StringIO()):
            repaired, issues = reviewer._repair_confirmed(self._cues, texts, ("", ""), {1: "meaning: wrong", 4: "meaning: wrong"}, "chunk")
        self.assertEqual(repaired, ["One.", "Two.", "Three.", "Also wrong."])
        self.assertEqual(issues, {4: "meaning: wrong"})

    def test_resume_reuses_only_reviewed_chunks(self) -> None:
        """Retain a passed chunk while a later correction fails; e.g. resume without paying for it again."""

        self._args.openai_translation_chunk_cues = 2
        with self.assertRaisesRegex(RuntimeError, "Missing cue"):
            self._run(
                translations("One.", "Two."), review([1, 2]),
                translations("Four.", "Three."), review([1, 2], 1, 2), translations(),
            )
        path = openai_translate.openai_translation_checkpoint_path(self._dst)
        checkpoint = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(checkpoint["translations"], ["One.", "Two.", None, None])
        self.assertEqual(checkpoint["metadata"]["semantic_review"], translation_review.PROMPT_VERSION)
        self.assertFalse(self._dst.exists())
        self._run(translations("Three.", "Four."), review([1, 2]))
        self.assertFalse(path.exists())
        self.assertEqual([c.text for c in srt.parse_srt(self._dst.read_text())], ["One.", "Two.", "Three.", "Four."])

    def test_incomplete_review_never_counts_as_success(self) -> None:
        """Reject an empty or partially covered approval; e.g. a provider forgets to review the last cue."""

        for reply in (review([]), review([1, 2, 3]), review([1, 2, 3, 4, 4]), {}):
            with self.subTest(reply=reply), self.assertRaisesRegex(RuntimeError, "semantic review"):
                self._run(translations("One.", "Two.", "Three.", "Four."), reply)
            self.assertFalse(self._dst.exists())

    def test_review_network_failure_preserves_completed_work(self) -> None:
        """Surface an unavailable reviewer without publishing unchecked text; e.g. a timeout after generation."""

        with self.assertRaisesRegex(RuntimeError, "review timeout"):
            self._run(translations("One.", "Two.", "Three.", "Four."), RuntimeError("review timeout"))
        self.assertFalse(self._dst.exists())

    def test_missing_translation_is_repaired_before_review(self) -> None:
        """Compose structural repair and semantic review; e.g. only the second source cue is missing."""

        self._run(
            {"translations": [{"index": 1, "text": "One."}, {"index": 3, "text": "Three."},
                              {"index": 4, "text": "Four."}]},
            translations("Two."), review([1, 2, 3, 4]),
        )
        pairs = json.loads(self._api.call_args_list[-1].args[1]["input"])["review"]
        self.assertEqual([p["translation"] for p in pairs], ["One.", "Two.", "Three.", "Four."])

    def test_checkpoint_identity_excludes_unreviewed_or_different_policy(self) -> None:
        """Invalidate old review policy, model and reasoning; e.g. a pre-review completed checkpoint."""

        checkpoint = openai_translate.TranslationCheckpoint.for_run(
            self._src.read_text(), self._cues, self._dst, self._args, 120,
        )
        for key, value in (("schema", 2), ("semantic_review", -1), ("model", "gpt-5-mini"),
                           ("reasoning_effort", "low")):
            with self.subTest(key=key):
                altered = {**checkpoint.metadata, key: value}
                data = {"metadata": altered, "translations": ["One.", "Two.", "Three.", "Four."]}
                checkpoint.path.write_text(json.dumps(data), encoding="utf-8")
                self.assertIsNone(checkpoint.load())
        checkpoint.save(["One.", "Two.", "Three.", "Four."])
        with mock.patch.object(openai_client, "responses_api_request", side_effect=AssertionError("unexpected API")):
            openai_translate.translate_srt_with_openai(self._src, self._dst, self._args)

    def test_whole_file_mode_is_reviewed_and_checkpointed(self) -> None:
        """Zero chunk size changes batching only; e.g. one whole-file request still needs review."""

        self._args.openai_translation_chunk_cues = 0
        self._run(translations("One.", "Two.", "Three.", "Four."), review([1, 2, 3, 4]))
        self.assertTrue(self._dst.exists())


class ReviewContractTests(unittest.TestCase):
    """Keep batch indexing, malformed replies and model settings explicit; e.g. forty-cue boundaries."""

    def test_repairs_receive_current_english_on_both_sides_of_the_editable_span(self) -> None:
        """Fit repaired fragments to unchanged neighbors; e.g. fixing cue 42 must see the current English auxiliary in cue 40."""

        cues = [srt.SubtitleCue(idx, idx + 1, f"Bron {idx}.") for idx in range(1, 46)]
        texts = [f"Current English {idx}." for idx in range(1, 46)]
        texts[39] = "That has"
        api = mock.Mock(return_value={"output_text": json.dumps(translations("been stated by him,", "Present tense.", "Following text."))})
        reviewer = translation_review.TranslationReview(argparse.Namespace())
        with mock.patch.object(openai_client, "responses_api_request", api), contextlib.redirect_stdout(io.StringIO()):
            result = reviewer._repair(cues, texts, {42: "meaning: Use present tense."}, ("Earlier source", "Later source"))
        prompt, document = api.call_args.args[1]["input"].split("\n", 1)
        data = json.loads(document)
        self.assertEqual([(row["index"], row["chunk_index"]) for row in data["targets"]], [(1, 41), (2, 42), (3, 43)])
        neighbors = {row["chunk_index"]: row for row in data["unchanged_neighbors"]}
        self.assertEqual(set(neighbors), {39, 40, 44, 45})
        self.assertEqual(neighbors[40], {"chunk_index": 40, "source": "Bron 40.", "translation": "That has"})
        self.assertIn("READ-ONLY", prompt)
        self.assertIn("Original chunk cue 42", data["targets"][1]["problems_in_this_span"][0])
        self.assertEqual(result[:40], texts[:40])
        self.assertEqual(result[43:], texts[43:])
        self.assertEqual(result[40:43], ["been stated by him,", "Present tense.", "Following text."])

    def test_fragment_repair_keeps_adjacent_targets_in_chronological_output_slots(self) -> None:
        """Disambiguate sparse repair slots; e.g. original cue 40 corresponds to output slot two, not forty."""

        cues = [srt.SubtitleCue(idx, idx + 1, f"Bron {idx}.") for idx in range(1, 44)]
        texts = [f"English {idx}." for idx in range(1, 44)]
        api = mock.Mock(return_value={"output_text": json.dumps(translations("Before.", "That has", "been said by him."))})
        with mock.patch.object(openai_client, "responses_api_request", api), contextlib.redirect_stdout(io.StringIO()):
            translation_review.TranslationReview(argparse.Namespace())._repair(cues, texts, {40: "alignment: Duplicated verb."}, ("", ""))
        prompt, document = api.call_args.args[1]["input"].split("\n", 1)
        targets = json.loads(document)["targets"]
        self.assertEqual([row["chunk_index"] for row in targets], [39, 40, 41])
        self.assertEqual([row["index"] for row in targets], [1, 2, 3])
        self.assertIn("That has", prompt)
        self.assertIn("Each output index refers only to the same target index", prompt)

    def test_batch_context_and_sparse_repairs_keep_original_indexes(self) -> None:
        """Check both sides of a review boundary and only replace sparse targets; e.g. cues 40 and 42."""

        cues = [srt.SubtitleCue(idx, idx + 1, f"Bron {idx}.") for idx in range(1, 44)]
        texts = [f"Text {idx}." for idx in range(1, 44)]
        replies = [
            review(list(range(1, 41)), 40), review([41, 42, 43], 42),
            translations("Text 39.", "Fixed 40.", "Text 41.", "Fixed 42.", "Text 43."),
            review([38, 39, 40]), review([41, 42, 43]),
        ]
        api = mock.Mock(side_effect=[{"output_text": json.dumps(reply)} for reply in replies])
        reviewer = translation_review.TranslationReview(argparse.Namespace())
        with mock.patch.object(openai_client, "responses_api_request", api), contextlib.redirect_stdout(io.StringIO()):
            result = reviewer.check_and_repair(cues, texts, context=("Earlier fragment", "Following fragment"))
        self.assertEqual([idx for idx, (a, b) in enumerate(zip(texts, result), 1) if a != b], [40, 42])
        second = json.loads(api.call_args_list[1].args[1]["input"])
        self.assertEqual([pair["index"] for pair in second["before"]], [38, 39, 40])
        self.assertEqual(second["outside_source_context"]["after_chunk"], "Following fragment")
        final = json.loads(api.call_args_list[-1].args[1]["input"])["review"]
        self.assertEqual(final[1]["translation"], "Fixed 42.")

    def test_malformed_review_findings_fail_closed(self) -> None:
        """Reject invalid indexes, duplicate findings and empty reasons; e.g. a boolean masquerading as one."""

        cases = [
            {"reviewed_indexes": [True], "issues": []}, {"reviewed_indexes": [1], "issues": None},
            review([1], 2), review([1], 1, 1),
            {"reviewed_indexes": [1], "issues": [{"index": 1, "kind": "style", "reason": "Cosmetic"}]},
            {"reviewed_indexes": [1], "issues": [{"index": 1, "kind": "omission", "reason": " "}]},
            {"reviewed_indexes": [1], "issues": [{"index": True, "kind": "omission", "reason": "No"}]},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(RuntimeError):
                translation_review.parse_review(json.dumps(case), [1])
        with self.assertRaisesRegex(RuntimeError, "JSON"):
            translation_review.parse_review("not JSON", [1])

    def test_ambiguous_duplicate_translation_requires_repair(self) -> None:
        """Do not pick arbitrarily between duplicate translations; e.g. two conflicting texts at index one."""

        output = json.dumps({"translations": [{"index": 1, "text": "One"}, {"index": 1, "text": "Two"}]})
        result = translation_response.collect(output, 1)
        self.assertEqual(result.missing_indexes, [1])
        with self.assertRaisesRegex(RuntimeError, "duplicate translation index"):
            translation_response.parse(output, 1)

    def test_cli_luna_defaults_and_reasoning_validation(self) -> None:
        """Accept Luna's max effort and reject its unsupported minimal effort; e.g. explicit CLI overrides."""

        for flags, effort in (([], "medium"), (["--openai-reasoning-effort", "max"], "max")):
            with mock.patch.object(sys, "argv", ["test", "video.mkv", *flags]):
                args = cli.parse_args()
            self.assertEqual((args.openai_translation_model, args.openai_reasoning_effort), ("gpt-6-luna", effort))
        with mock.patch.object(sys, "argv", ["test", "video.mkv", "--openai-reasoning-effort", "minimal"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.parse_args()
        with mock.patch.object(sys, "argv", ["test", "video.mkv", "--openai-translation-model", "gpt-5-mini",
                                            "--openai-reasoning-effort", "minimal"]):
            args = cli.parse_args()
        self.assertEqual(args.openai_translation_model, "gpt-5-mini")


if __name__ == "__main__":
    unittest.main()
