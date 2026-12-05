"""Verify catalog isolation and switching with a non-English reference language."""

import argparse
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtWidgets

from tests import practice_fixtures
from yt_whisper_subs import app, language_pairs, library_artifacts, library_db, library_language_pairs
from yt_whisper_subs import library_pipeline, library_practice, library_practice_ready, library_types
from yt_whisper_subs import openai_translate, pipeline, playback, practice, practice_service, practice_stats
from yt_whisper_subs import vocabulary, vocabulary_playback, vocabulary_translate, vocabulary_worker


_PAIR = language_pairs.LanguagePair.parse("en-fr")
_SRT = "1\n00:00:00,000 --> 00:00:02,000\n{line}\n\n"


class LanguagePairTests(unittest.TestCase):
    """Run isolated catalogs without real downloads or model calls."""

    def test_existing_catalog_and_new_pair_keep_independent_history(self) -> None:
        """Use the same channel and term in two pairs without sharing either schedule."""

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            url = "https://www.youtube.com/@example"
            original = library_db.LibraryDb(base / "library" / "catalog.sqlite3")
            original.initialize()
            original.add_channel(url, "Dutch channel", True)
            practice_fixtures.seed(original, [("slim", "clever", "Dat is een slim plan.")])

            registry = language_pairs.Registry(base)
            registry.select(_PAIR)
            other = library_db.LibraryDb(_PAIR.root(base) / "library" / "catalog.sqlite3")
            other.initialize()
            self.assertEqual(other.channels(), [])
            other.add_channel(url, "English channel", False)
            translator = vocabulary_translate.WordTranslator()
            cue = vocabulary.Cue(0, 2000, "A slim volume.", [vocabulary.Token("slim", 2, 6)])
            context = vocabulary.Context("en", cue, cue.tokens[0], "", "", "Un mince volume.", "fr")
            source = vocabulary.Source("video", "video", "Example", "", "video.mkv")
            click = vocabulary.Selection(source, context, 1, time.time(), "english-click")
            lookup = other.save_word(click, translator.cache_identity(context))
            other.claim_word_lookup("fixture")
            meaning = vocabulary.Meaning("mince", "slim", "mince", "adjective", "", "", False)
            other.finish_word_lookup(lookup["id"], "fixture", meaning)
            self.assertEqual(other.word_candidates("nl_en")[0]["meaning"], "mince")
            self.assertEqual(original.word_candidates("nl_en")[0]["meaning"], "clever")

            def response(_args, payload):
                """Return reviewed French choices after checking the role-aware prompts."""

                self.assertIn("Reference language: French", payload["instructions"])
                if payload["text"]["format"]["name"] == "drafts":
                    body = {"questions": [{"lookup_id": lookup["id"], "explanation": "Mince désigne une faible épaisseur.",
                                           "distractors": [
                                               {"text": "lourd", "explanation": "Il s’agit du poids.", "kind": "near_meaning"},
                                               {"text": "large", "explanation": "Il s’agit de la largeur.", "kind": "near_meaning"},
                                           ]}]}
                else:
                    body = {"verdicts": [{"lookup_id": lookup["id"], "valid": True, "reason": "Correct."}]}
                return {"output_text": json.dumps(body)}

            options = practice.RoundOptions(direction=practice.Direction.NL_EN, count=1)
            with mock.patch("yt_whisper_subs.openai_client.responses_api_request", side_effect=response):
                round_id = practice_service.PracticeService(other).start(options, lambda _: None)
            row = other.practice_current(round_id)
            other.practice_answer(row["id"], row["correct_idx"], False, 1200)
            self.assertEqual(other.practice_summary(round_id)["correct"], 1)
            self.assertEqual(practice_stats.snapshot(original)["totals"]["attempts"], 0)
            self.assertEqual(original.channels()[0].title, "Dutch channel")
            self.assertEqual(other.channels()[0].title, "English channel")
            self.assertEqual(language_pairs.Registry(base).active, _PAIR)

    def test_pipeline_and_mpv_use_the_selected_reference_language(self) -> None:
        """Give an English video French sidecars, chapters, and capture metadata."""

        with tempfile.TemporaryDirectory() as tmp:
            root = _PAIR.root(Path(tmp))
            video = root / "videos" / "aaaaaaaaaaa.mkv"
            video.parent.mkdir(parents=True)
            video.touch()
            args = argparse.Namespace(language="en", reference_language="fr", audio_format="opus",
                                      english_for_dutch=True, task="transcribe", chapters=True)
            runner = pipeline.PipelineRunner(args, {}, root, root / "log")
            yields = runner._build_yields(video, video.stem)
            self.assertTrue(yields.make_english)
            self.assertEqual(yields.english.sidecar.suffixes, [".fr", ".srt"])
            yields.primary.sidecar.write_text(_SRT.format(line="A slim volume."), encoding="utf-8")
            yields.english.sidecar.write_text(_SRT.format(line="Un mince volume."), encoding="utf-8")
            meta = library_types.VideoMeta(library_types.VideoIdentity(video.stem, "https://youtu.be/aaaaaaaaaaa", "Example"),
                                           library_types.VideoOrigin("Channel", None, None),
                                           library_types.VideoDetails(None, None, "", None, None))
            record = library_types.VideoRecord(meta, None, 0, library_types.LocalMedia(video, 0, 0), None, None)
            self.assertIsNone(library_artifacts.ArtifactCache(root).issue(record))
            downloader = library_pipeline.PipelineDownloader(Path(sys.executable), root)
            with (
                mock.patch("yt_whisper_subs.library_pipeline.proc.isolated_process_kwargs",
                           side_effect=RuntimeError("stop before process spawn")),
                mock.patch.object(downloader, "_run", wraps=downloader._run) as launch,
            ):
                with self.assertRaisesRegex(RuntimeError, "stop before process spawn"):
                    downloader.download(record, lambda _: None)
            self.assertEqual(launch.call_args.args[1][-4:], ["--language", "en", "--reference-language", "fr"])
            srts = playback.sidecar_subtitles(video, "fr")
            worker = mock.Mock()
            worker.marks.return_value = set()
            capture = vocabulary_playback.WordCapture(worker, vocabulary.Source.local(video), "en", reference="fr")
            capture.prepare(srts, srts, playback.PlaybackPrefs.defaults())
            request = dict(request=1, track=2, cue=1, token=2, position=1.0)
            capture.receive(["vocab-click", json.dumps(request)])
            saved = worker.submit.call_args.args[0].context.document()
            self.assertEqual((saved["language"], saved["target_language"], saved["word"]), ("en", "fr", "slim"))
            self.assertEqual(saved["english"], "Un mince volume.")
            prompt = openai_translate.openai_translation_prompt("[]", 1, pair=_PAIR)
            self.assertIn("language en into natural, concise language fr", prompt)

    def test_cli_validates_the_pair_before_accessing_its_output_root(self) -> None:
        """Stop the CLI from routing another language into a managed pair's yields."""

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = _PAIR.root(base)
            argv = ["yt_whisper_subs.py", "sample.mkv", "--out-dir", str(root)]
            with (
                mock.patch.object(app.proc, "configure_stdio"),
                mock.patch.object(app.pipeline, "run_pipeline") as run,
                mock.patch.object(sys, "stderr"),
                mock.patch.object(sys, "argv", argv),
            ):
                self.assertEqual(app.main(), 1)
                argv.extend(["--language", "es", "--reference-language", "fr"])
                self.assertEqual(app.main(), 1)
            run.assert_not_called()
            self.assertFalse(root.exists())

    def test_native_pair_menu_retains_windows_and_restores_selection(self) -> None:
        """Switch via a native action while keeping the existing window's search state."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(vocabulary_worker.VocabularyService, "resume"),
            mock.patch.object(library_practice_ready.PracticeReady, "check"),
        ):
            base = Path(tmp)
            registry = language_pairs.Registry(base)
            sessions = library_language_pairs.Sessions(registry, {"python": Path(sys.executable)}, app)
            original = sessions.window(registry.active)
            self.addCleanup(original._prepare_to_quit)
            original._ui.header.search.setText("Dutch search")
            original.pair_menu.aboutToShow.emit()
            dialog = library_language_pairs.PairDialog
            with (
                mock.patch.object(dialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted),
                mock.patch.object(dialog, "pair", return_value=_PAIR),
            ):
                original.pair_menu.actions()[-1].trigger()
            other = sessions.window(_PAIR)
            self.addCleanup(other._prepare_to_quit)
            self.assertTrue(other.isVisible())
            self.assertFalse(original.isVisible())
            self.assertEqual(language_pairs.Registry(base).active, _PAIR)
            with mock.patch.object(library_practice.PracticeView, "showEvent"):
                other._show_practice()
            tabs = other._practice._tabs
            self.assertIn("English → French", tabs.tabText(library_practice.Page.WORD_NL_EN))
            self.assertFalse(tabs.isTabVisible(library_practice.Page.SOUND))
            other.pair_menu.aboutToShow.emit()
            other.pair_menu.actions()[0].trigger()
            self.assertEqual(original._ui.header.search.text(), "Dutch search")
            self.assertTrue(original.isVisible())
            self.assertEqual(language_pairs.Registry(base).active, language_pairs.DEFAULT)
            original._prepare_to_quit()
            other._prepare_to_quit()
            original.hide()
            other.hide()
