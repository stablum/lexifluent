"""Verify catalog isolation and switching with a non-English reference language."""

import argparse
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtTest, QtWidgets

from tests import comprehension_fixtures, practice_fixtures
from lexifluent import library_workers
from lexifluent import ai_http
from lexifluent import ai_profiles
from lexifluent import grammar_practice
from lexifluent import library_ai_settings
from lexifluent import library_app
from lexifluent import library_locale
from lexifluent import app, language_pairs, library_artifacts, library_db, library_language_pairs
from lexifluent import library_pipeline, library_practice, library_practice_ready, library_problem_view, library_types
from lexifluent import openai_translate, pipeline, playback, practice, practice_service, practice_stats
from lexifluent import opts
from lexifluent import practice_tracks
from lexifluent import vocabulary, vocabulary_playback, vocabulary_translate, vocabulary_worker
from lexifluent import yield_files


_PAIR = language_pairs.LanguagePair.parse("en-fr")
_SRT = "1\n00:00:00,000 --> 00:00:02,000\n{line}\n\n"


class LanguagePairTests(unittest.TestCase):
    """Run isolated catalogs without real downloads or model calls."""

    @staticmethod
    def _close_sessions(sessions):
        """Drain Qt work before removing temp catalogs, e.g. a Windows startup backup can still hold SQLite open."""
        qt = sessions.parent()
        for window, preparation in sessions._sessions.values():
            preparation.stop()
            window._prepare_to_quit()
            window.hide()
            window.deleteLater()
        library_app._drain_workers(qt)
        sessions.deleteLater()
        qt.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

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
            registry.select(language_pairs.Profile(_PAIR))
            other = library_db.LibraryDb(_PAIR.root(base) / "library" / "catalog.sqlite3")
            other.initialize()
            self.assertEqual(other.channels(), [])
            other.add_channel(url, "English channel", False)
            translator = vocabulary_translate.WordTranslator()
            cue = vocabulary.Cue(0, 2000, "A slim volume.", [vocabulary.Token("slim", 2, 6)])
            context = vocabulary.Context("en", cue, cue.tokens[0], "", "", "Un mince volume.", "fr")
            source = vocabulary.Source("video", "video", "Example", "", "video.mkv")
            click = vocabulary.Selection(source, context, 1, time.time(), "english-click")
            lookup = other.vocab.save(click, translator.cache_identity(context.document()))
            other.vocab.claim_lookup("fixture")
            meaning = vocabulary.Meaning("mince", "slim", "mince", "adjective", "", "", False)
            other.vocab.finish_lookup(lookup["id"], "fixture", meaning)
            self.assertEqual(other.reviews.candidates("to_reference")[0]["meaning"], "mince")
            self.assertEqual(original.reviews.candidates("to_reference")[0]["meaning"], "clever")

            def response(_args, payload):
                """Return reviewed French choices after checking the role-aware prompts."""

                self.assertIn("Reference language: French", payload["instructions"])
                if payload["text"]["format"]["name"] == "drafts":
                    body = {"questions": [{"lookup_id": lookup["id"], "cue": "", "inflection": None,
                                           "explanation": "Mince désigne une faible épaisseur.",
                                           "distractors": [
                                               {"text": "lourd", "explanation": "Il s’agit du poids.", "kind": "near_meaning"},
                                               {"text": "large", "explanation": "Il s’agit de la largeur.", "kind": "near_meaning"},
                                           ]}]}
                else:
                    body = {"verdicts": [{"lookup_id": lookup["id"], "valid": True, "reason": "Correct."}]}
                return {"output_text": json.dumps(body)}

            options = practice.RoundOptions(direction=practice.Direction.TO_REFERENCE, count=1)
            with mock.patch("lexifluent.openai_client.responses_api_request", side_effect=response):
                round_id = practice_service.PracticeService(other).start(options, lambda _: None)
            row = other.practice.current(round_id)
            other.practice.answer(row["id"], row["correct_idx"], False, 1200)
            self.assertEqual(other.practice.summary(round_id)["correct"], 1)
            stats = practice_stats.snapshot(other)
            self.assertEqual(stats["saved_total"], 1)
            self.assertEqual(stats["coverage"][-1]["saved_words"], 1)
            self.assertEqual(practice_stats.snapshot(original)["totals"]["attempts"], 0)
            self.assertEqual(original.channels()[0].title, "Dutch channel")
            self.assertEqual(other.channels()[0].title, "English channel")
            self.assertEqual(language_pairs.Registry(base).active.pair, _PAIR)

    def test_pipeline_and_mpv_use_the_selected_reference_language(self) -> None:
        """Give an English video French sidecars, chapters, and capture metadata."""

        with tempfile.TemporaryDirectory() as tmp:
            root = _PAIR.root(Path(tmp))
            video = root / "videos" / "aaaaaaaaaaa.mkv"
            video.parent.mkdir(parents=True)
            video.touch()
            args = argparse.Namespace(language="en", reference_language="fr", audio_format="opus",
                                      reference_subs=True, task="transcribe", chapters=True)
            runner = pipeline.PipelineRunner(args, {}, root, root / "log")
            yields = runner._build_yields(video, video.stem)
            self.assertTrue(yields.make_reference)
            self.assertEqual(yields.reference.sidecar.suffixes, [".fr", ".srt"])
            yields.primary.sidecar.write_text(_SRT.format(line="A slim volume."), encoding="utf-8")
            yields.reference.sidecar.write_text(_SRT.format(line="Un mince volume."), encoding="utf-8")
            meta = library_types.VideoMeta(library_types.VideoIdentity(video.stem, "https://youtu.be/aaaaaaaaaaa", "Example"),
                                           library_types.VideoOrigin("Channel", None, None),
                                           library_types.VideoDetails(None, None, "", None, None))
            record = library_types.VideoRecord(meta, None, 0, library_types.LocalMedia(video, 0, 0), None, None)
            artifacts = library_artifacts.ArtifactCache(root)
            self.assertIsNone(artifacts.issue(record))
            yields.reference.sync_archive()
            yields.reference.invalidate()
            self.assertEqual(artifacts.issue(record), 'French subtitles need regeneration')
            yields.reference.complete()
            self.assertIsNone(artifacts.issue(record))
            downloader = library_pipeline.PipelineDownloader(Path(sys.executable), root)
            with (
                mock.patch("lexifluent.library_pipeline.proc.isolated_process_kwargs",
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
            self.assertEqual(saved["reference_text"], "Un mince volume.")
            prompt = openai_translate.openai_translation_prompt("[]", 1, pair=_PAIR)
            self.assertIn("language en into natural, concise language fr", prompt)

    def test_standalone_language_roles_follow_the_subtitle_text(self) -> None:
        """Use Spanish glosses for standalone Spanish and English labels for Whisper translation output."""

        self.assertEqual(opts.language_pair(argparse.Namespace(language='es')), ('es', 'es'))
        self.assertEqual(opts.language_pair(argparse.Namespace(language='auto')), ('auto', 'auto'))
        self.assertEqual(opts.language_pair(argparse.Namespace(language='es', task='translate')), ('en', 'en'))
        self.assertEqual(opts.language_pair(argparse.Namespace(language='es', reference_language='it')), ('es', 'it'))
        self.assertEqual(opts.language_pair(argparse.Namespace(language='nl')), language_pairs.DEFAULT)

    def test_title_based_artifacts_follow_the_catalog_reference_language(self) -> None:
        """Keep French subtitles, backups, checkpoints and invalidation markers with renamed Spanish media."""

        pair = language_pairs.LanguagePair.parse('es-fr')
        with tempfile.TemporaryDirectory() as tmp:
            root = pair.root(Path(tmp)).resolve()
            video_id = 'aaaaaaaaaaa'
            stem = f'Una historia [{video_id}]'
            video = root / 'videos' / f'{stem}.mkv'
            video.parent.mkdir(parents=True)
            video.touch()
            archive = root / 'subtitles'
            archive.mkdir()
            suffixes = ('.fr.srt', '.fr.uncompact.srt', '.fr.srt.stale', '.fr.partial.json')
            for folder in (video.parent, archive):
                for suffix in (*suffixes, '.en.srt'):
                    (folder / f'{stem}{suffix}').write_text(suffix, encoding='utf-8')
            args = argparse.Namespace(url=f'https://www.youtube.com/watch?v={video_id}', force=False,
                                      language=pair.learning, reference_language=pair.reference)
            runner = pipeline.PipelineRunner(args, {}, root, root / 'run.log')

            self.assertEqual(runner._resolve_video()[1], video.with_name(f'{video_id}.mkv'))
            for folder in (video.parent, archive):
                for suffix in suffixes:
                    self.assertEqual((folder / f'{video_id}{suffix}').read_text(encoding='utf-8'), suffix)
                self.assertTrue((folder / f'{stem}.en.srt').exists())
                self.assertFalse((folder / f'{video_id}.en.srt').exists())

    def test_cli_validates_the_pair_before_accessing_its_output_root(self) -> None:
        """Reject missing flags and invalid catalog paths before creating any yields."""

        es_fr = ["--language", "es", "--reference-language", "fr"]
        cases = (
            ("language-pairs/en-fr", [], "Use --language en --reference-language fr"),
            ("language-pairs/en-fr", es_fr, "does not match the output directory"),
            ("language-pairs/en-fr", ["--language", "en"], "Use --language en --reference-language fr"),
            ("language-pairs/sp-fr", es_fr, "Invalid language pair: sp-fr"),
            ("language-pairs/nl-en", es_fr, "Dutch–English catalog uses the base output directory"),
            ("language-pairs/nl-en-2", es_fr, "does not match the output directory"),
            ("language-pairs/es-fr-1", es_fr, "Invalid language profile"),
            ("language-pairs/es-fr-02", es_fr, "Invalid language profile"),
            ("language-pairs", es_fr, "Choose the base output directory"),
            ("standalone/es-transcribe", ["--language", "en"], "do not match this standalone output directory"),
            ("standalone/es-transcribe", ["--language", "es", "--task", "translate"],
             "do not match this standalone output directory"),
        )
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(app.proc, "configure_stdio"),
            mock.patch.object(app.pipeline, "run_pipeline") as run,
        ):
            base = Path(tmp)
            for path, flags, error in cases:
                root = base / path
                argv = ["lexifluent_cli.py", "sample.mkv", "--out-dir", str(root), *flags]
                with self.subTest(path=path, flags=flags), mock.patch.object(sys, "argv", argv):
                    with redirect_stderr(io.StringIO()) as stderr:
                        self.assertEqual(app.main(), 1)
                    self.assertIn(error, stderr.getvalue())

            argv = ["lexifluent_cli.py", "sample.mkv", "--out-dir", str(base / "language-pairs/nl-fr"),
                    "--reference-language", "fr"]
            with mock.patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()) as stderr:
                with self.assertRaises(SystemExit) as exc:
                    app.main()
                self.assertEqual(exc.exception.code, 2)
            self.assertIn("requires an explicit --language", stderr.getvalue())
            run.assert_not_called()
            self.assertEqual(list(base.iterdir()), [])

    def test_cli_routes_catalog_and_standalone_runs_to_matching_roots(self) -> None:
        """Keep Dutch defaults and matching GUI jobs usable alongside separate Whisper tasks."""

        es_fr = ["--language=es", "--reference-language=fr"]
        cases = (
            (".", [], "."),
            (".", ["--language", "Dutch"], "."),
            (".", ["--language", "nl", "--reference-language", "en"], "."),
            (".", es_fr, "language-pairs/es-fr"),
            ("language-pairs/es-fr", es_fr, "language-pairs/es-fr"),
            ("language-pairs/es-fr-2", es_fr, "language-pairs/es-fr-2"),
            ("language-pairs/nl-en-2", ["--language", "nl", "--reference-language", "en"], "language-pairs/nl-en-2"),
            ("language-pairs/nl-fr", ["--language", "nl", "--reference-language", "fr"], "language-pairs/nl-fr"),
            (".", ["--language", "es"], "standalone/es-transcribe"),
            (".", ["--language", "auto"], "standalone/auto-transcribe"),
            (".", ["--task", "translate"], "standalone/nl-translate"),
            ("standalone/es-transcribe", ["--language", "es"], "standalone/es-transcribe"),
        )
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(app.proc, "configure_stdio"),
            mock.patch.object(app.pipeline, "run_pipeline", return_value=0) as run,
            redirect_stdout(io.StringIO()),
        ):
            base = Path(tmp).resolve()
            for path, flags, expected in cases:
                argv = ["lexifluent_cli.py", "sample.mkv", "--out-dir", str(base / path), *flags]
                with self.subTest(path=path, flags=flags), mock.patch.object(sys, "argv", argv):
                    self.assertEqual(app.main(), 0)
                    self.assertEqual(run.call_args.args[2], base / expected)

    def test_standalone_run_keeps_catalog_subtitles_out_of_its_cache(self) -> None:
        """Generate Spanish for the same local video and leave the Dutch archive and sidecar intact."""

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            video = base / "videos" / "sample.mkv"
            video.parent.mkdir()
            video.touch()
            dutch = _SRT.format(line="Dit is een Nederlandse zin.")
            dutch_archive = base / "subtitles" / "sample.srt"
            dutch_archive.parent.mkdir()
            dutch_archive.write_text(dutch, encoding="utf-8")
            video.with_suffix(".srt").write_text(dutch, encoding="utf-8")
            spanish = _SRT.format(line="Esta es una frase en español.")
            argv = ["lexifluent_cli.py", str(video), "--out-dir", str(base), "--language", "es",
                    "--no-play", "--no-transcription-review", "--no-compact-subs", "--subtitle-gap-extension", "0"]

            def transcribe(_audio, target, *_args):
                """Stand in for Whisper while exercising real subtitle publication."""

                yield_files.atomic_write(target, spanish)

            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(app.proc, "configure_stdio"),
                mock.patch.object(pipeline.PipelineRunner, "_ensure_whisper_ready"),
                mock.patch.object(pipeline.media, "extract_audio"),
                mock.patch.object(pipeline.whisper_local, "run_whisper", side_effect=transcribe) as whisper,
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(app.main(), 0)
                self.assertEqual(app.main(), 0)
            whisper.assert_called_once()
            sidecar = whisper.call_args.args[1]
            root = base / "standalone" / "es-transcribe"
            self.assertEqual(sidecar.parent, root / "local-subtitles")
            self.assertEqual(sidecar.read_text(encoding="utf-8"), spanish)
            self.assertEqual((root / "subtitles" / sidecar.name).read_text(encoding="utf-8"), spanish)
            self.assertEqual(list((root / 'subtitles').glob('*.srt.stale')), [])
            self.assertEqual(video.with_suffix(".srt").read_text(encoding="utf-8"), dutch)
            self.assertEqual(dutch_archive.read_text(encoding="utf-8"), dutch)

    def test_ai_provider_saved_in_one_pair_is_used_in_another(self) -> None:
        """Retry Save in the AI providers tab and refresh the same tab in another pair."""

        qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        italian = language_pairs.Profile.parse("it-en")
        profile = ai_profiles.Profile.edited("Workers AI", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-token")
        settings = ai_profiles.Settings((profile,), (profile.id,), (profile.id,))

        with (
            tempfile.TemporaryDirectory() as tmp,
            ExitStack() as cleanup,
            mock.patch.object(vocabulary_worker.VocabularyService, "start"),
            mock.patch.object(library_practice_ready.PracticeReady, "check"),
            mock.patch.object(ai_profiles, "_library_settings", ai_profiles.Settings()),
            mock.patch.object(ai_profiles, "environment_key", return_value=""),
            mock.patch.object(ai_profiles.provider_credentials, "put", side_effect=[RuntimeError("Unlock your system credential store."), None]) as put,
            mock.patch.object(library_problem_view, "box") as warn,
            mock.patch.object(library_ai_settings._ProfileDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted),
            mock.patch.object(library_ai_settings._ProfileDialog, "values", return_value=(profile, "test-token")),
        ):
            base = Path(tmp).resolve()
            registry = language_pairs.Registry(base)
            sessions = library_language_pairs.Sessions(registry, {"python": Path(sys.executable)}, qt)
            cleanup.callback(self._close_sessions, sessions)
            original = sessions.window(registry.active)
            default_pair = registry.active
            sessions._switch(italian)
            other = sessions.window(italian)
            other_tabs = other._workspace_tabs
            provider_tab = next(idx for idx in range(other_tabs.count()) if other_tabs.tabText(idx) == "AI providers")
            other_tabs.setCurrentIndex(provider_tab)
            qt.processEvents()
            other_page = other._workspaces.currentWidget()
            self.assertEqual(other_page.values()[0], ai_profiles.Settings())
            sessions._switch(default_pair)

            app_menu = original.menuBar().actions()[0].menu()
            configure = next(action for action in app_menu.actions() if action.text() == "Configure AI providers…")
            configure.trigger()
            qt.processEvents()
            page = original._workspaces.currentWidget()
            self.assertIs(page.window(), original)
            self.assertEqual(original._workspace_tabs.currentIndex(), provider_tab)
            add = next(button for button in page.findChildren(QtWidgets.QPushButton) if button.text() == "Add profile…")
            save = page._buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Save)
            save.click()
            self.assertEqual(page._feedback.text(), "No changes to save.")
            add.click()
            self.assertEqual(page._feedback.text(), "Unsaved changes")
            page._orders.append(profile.id)
            page._speech.append(profile.id)
            buttons = page._buttons
            save.click()
            self.assertFalse(save.isEnabled())
            self.assertIn("Saving", page._feedback.text())
            save.click()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            qt.processEvents()
            self.assertTrue(save.isEnabled())
            self.assertIn("AI key could not be read or saved", page._feedback.text())
            self.assertIn("credential store", original._ui.trace.page.output.toPlainText())
            self.assertNotIn("test-token", original._ui.trace.page.output.toPlainText())
            self.assertEqual(ai_profiles.load(original._app_db), ai_profiles.Settings())
            self.assertEqual(page.values(), (settings, {profile.credential: "test-token"}))
            original._workspace_tabs.setCurrentIndex(0)
            original._workspace_tabs.setCurrentIndex(provider_tab)
            self.assertIs(original._workspaces.currentWidget(), page)
            save.click()
            self.assertTrue(library_workers.Pool.UTILITY.pool().waitForDone(5000))
            qt.processEvents()
            self.assertTrue(save.isEnabled())
            self.assertEqual(page._feedback.text(), "AI settings saved.")
            self.assertEqual(page.values(), (settings, {}))
            warn.assert_called_once()
            self.assertEqual(put.call_args_list, [mock.call(profile.credential, "test-token")] * 2)
            page._speech._remove.click()
            buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).click()
            self.assertEqual(page.values()[0], settings)

            sessions._switch(italian)
            self.assertIs(other._workspaces.currentWidget(), other_page)
            self.assertEqual(other_page.values()[0], settings)
            self.assertEqual(ai_profiles.load(other._app_db), settings)
            self.assertEqual(other._service.db.setting("ai_provider_profiles", ""), "")
            self.assertEqual(ai_profiles.text_profile(argparse.Namespace()), profile)

            argv = ["lexifluent_cli.py", "sample.mkv", "--library-ai", "--out-dir", str(italian.root(base)),
                    "--language", "it", "--reference-language", "en"]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(app.proc, "configure_stdio"),
                mock.patch.object(app.pipeline, "run_pipeline", return_value=0) as run,
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(app.main(), 0)
                self.assertEqual(run.call_args.args[0]._ai_settings, settings)

    def test_italian_practice_opens_after_retry(self) -> None:
        """Click Esercizi with an empty English catalog and recover from a failed first load."""

        qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        library_locale.install(qt, "it")
        self.addCleanup(library_locale.install, qt, "en")
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(vocabulary_worker.VocabularyService, "start"),
            mock.patch.object(library_practice_ready.PracticeReady, "check"),
        ):
            registry = language_pairs.Registry(Path(tmp))
            registry.select(language_pairs.Profile.parse("en-it"))
            sessions = library_language_pairs.Sessions(registry, {"python": Path(sys.executable)}, qt)
            window = sessions.window(registry.active)
            window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.show()
            qt.processEvents()
            tabs = window._workspace_tabs
            practice_tab = next(idx for idx in range(tabs.count()) if tabs.tabText(idx) == 'Esercizi')
            try:
                tabs.setCurrentIndex(practice_tab)
                opening = window._workspaces.currentWidget()
                self.assertEqual(opening._message.text(), "Apertura degli esercizi…")
                tabs.setCurrentIndex(0)
                qt.processEvents()
                self.assertIsNone(window._practice)
                with mock.patch.object(library_practice, "PracticeView", side_effect=RuntimeError("test error")):
                    QtTest.QTest.mouseClick(tabs, QtCore.Qt.MouseButton.LeftButton, pos=tabs.tabRect(practice_tab).center())
                    qt.processEvents()
                self.assertTrue(opening._problem.isVisible())
                self.assertNotIn("test error", opening._message.text() + opening._problem.advice.text())
                self.assertIn("test error", window._ui.trace.page.output.toPlainText())
                self.assertTrue(opening._retry.isVisible())
                opening._retry.click()
                qt.processEvents()
                view = window._practice
                self.assertIsNotNone(view)
                self.assertIs(window._workspaces.currentWidget(), view)
                quiz = view._tabs.currentWidget()
                self.assertTrue(quiz.isVisible())
                deadline = time.monotonic() + 10
                while quiz._empty is None and time.monotonic() < deadline:
                    QtTest.QTest.qWait(20)
                self.assertIsNotNone(quiz._empty, quiz._prompt.text())
                self.assertEqual(quiz._empty.reason, "no_words")
            finally:
                self._close_sessions(sessions)

    def test_english_passage_prefetch_uses_workers_ai_before_italian_sidebar_entry(self) -> None:
        """Use Workers AI on a fresh English–Italian catalog, then join its existing audit from the sidebar."""
        qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        profile = ai_profiles.Profile.edited("Workers AI", ai_profiles.Provider.CLOUDFLARE, "a" * 32, "test-token")
        settings = ai_profiles.Settings((profile,), (profile.id,))
        opts = comprehension_fixtures.options()
        provider = comprehension_fixtures.Provider()
        audit_started, release = threading.Event(), threading.Event()
        patience = 60  # A busy machine can need over ten seconds to reach the audit.
        passage = None

        def respond(request, **_kwargs):
            """Mock the HTTP response while checking the actual account route, prompt and saved text model."""
            nonlocal passage
            data = json.loads(request.body)
            self.assertEqual(request.url, profile.api_root() + "/v1/chat/completions")
            self.assertEqual(data["model"], profile.spec.text_model)
            self.assertIn("Learning language: English. Reference language: Italian.", data["messages"][0]["content"])
            name = data["response_format"]["json_schema"]["name"]
            if name in {"passage", "questions"}:
                if name == "passage":
                    document = json.loads(data["messages"][1]["content"])
                    self.assertEqual(document["words"], [])
                    passage = provider.generate(document)
                props = data["response_format"]["json_schema"]["schema"]["properties"]
                result = comprehension_fixtures.writer_response(passage, props)
            else:
                self.assertEqual(name, "audit")
                audit_started.set()
                self.assertTrue(release.wait(patience))
                questions = json.loads(data["messages"][1]["content"])["questions"]
                decisions = {}
                for q in questions:
                    idx = next((i for i, text in enumerate(q["choices"]) if text.startswith("Om eerst")), None)
                    decisions |= {item["slot"]: dict(own_answer="OK", sample="fits") for item in q["criteria"]}
                    decisions[f'q_{q["key"]}'] = dict(valid=True, answer_idx=idx, unsupported_word_ids=[], explanation="OK")
                result = dict(decisions, passage_issue="")
            return {"choices": [{"message": {"content": json.dumps(result)}, "finish_reason": "stop"}]}

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(ai_profiles, "_library_settings", settings),
            mock.patch.object(ai_profiles, "load", return_value=settings),
            mock.patch.object(ai_profiles.provider_credentials, "get", return_value="test-token"),
            mock.patch("lexifluent.listening_voices.available", return_value=False),
            mock.patch.object(vocabulary_worker.VocabularyService, "start"),
            mock.patch.object(ai_http.Request, "send", autospec=True, side_effect=respond) as send,
        ):
            registry = language_pairs.Registry(Path(tmp))
            learner = language_pairs.Profile.parse("en-it")
            registry.select(learner)
            sessions = library_language_pairs.Sessions(registry, {"python": Path(sys.executable)}, qt)
            window = sessions.window(learner)
            db = window._service.db
            track = practice_tracks.Track.READ_COMPREHENSION
            db.set_setting(track.settings_key, opts.model_dump_json())
            # With a full grammar stock, only the passage needs requests.
            db.grammar.add([("pronoun", grammar_practice.Gap(f"Sentence {idx} is ____.", "mine", "Regola"))
                            for idx in range(grammar_practice.Options().count)], model="fixture", version=1)
            preparation = window._practice_preparation
            window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.show()
            try:
                deadline = time.monotonic() + patience
                while not audit_started.is_set() and time.monotonic() < deadline:
                    QtTest.QTest.qWait(20)
                self.assertTrue(audit_started.is_set(), db.prep.status(track.value))
                self.assertIsNone(window._practice)
                self.assertIsNone(db.comprehension.active("read"))

                window._show_practice()
                qt.processEvents()
                view = window._practice
                view._nav._buttons.button(library_practice.Page.READ_COMPREHENSION).click()
                qt.processEvents()
                panel = view._tabs.currentWidget()
                self.assertIsNotNone(panel._task)
                self.assertEqual(send.call_count, 3)
                release.set()
                deadline = time.monotonic() + patience
                while panel._run.row is None and time.monotonic() < deadline:
                    QtTest.QTest.qWait(20)
                self.assertIsNotNone(panel._run.row, db.prep.status(track.value))
                self.assertEqual(len(provider.generated), 1)
                self.assertEqual(send.call_count, 3)
                self.assertEqual(db.comprehension.summary(panel.round_id)["submitted"], 0)
            finally:
                release.set()
                self._close_sessions(sessions)

    def test_new_pair_requires_an_explicit_learning_language(self) -> None:
        """Keep the learner's current reference language and wait for a new learning-language choice."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        dialog = library_language_pairs.PairDialog(None, reference='fr')
        self.addCleanup(dialog.deleteLater)
        buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
        ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.assertIsNone(dialog._learning.currentData())
        self.assertFalse(ok.isEnabled())
        dialog._learning.setCurrentIndex(dialog._learning.findData('fr'))
        self.assertFalse(ok.isEnabled())
        dialog._learning.setCurrentIndex(dialog._learning.findData('es'))
        self.assertTrue(ok.isEnabled())
        self.assertEqual(dialog.pair(), language_pairs.LanguagePair.parse('es-fr'))
        self.assertEqual(dialog.name(), "")
        dialog._name.setText("  Renée  ")
        self.assertEqual(dialog.name(), "Renée")
        app.processEvents()

    def test_native_pair_menu_retains_windows_and_restores_selection(self) -> None:
        """Switch via a native action while keeping the existing window's search state."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with (
            tempfile.TemporaryDirectory() as tmp,
            ExitStack() as cleanup,
            mock.patch.object(vocabulary_worker.VocabularyService, "start"),
            mock.patch.object(library_practice_ready.PracticeReady, "check"),
        ):
            base = Path(tmp)
            registry = language_pairs.Registry(base)
            sessions = library_language_pairs.Sessions(registry, {"python": Path(sys.executable)}, app)
            cleanup.callback(self._close_sessions, sessions)
            original = sessions.window(registry.active)
            original._ui.header.search.setText("Dutch search")
            original.pair_menu.aboutToShow.emit()
            dialog = library_language_pairs.PairDialog
            with (
                mock.patch.object(dialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted),
                mock.patch.object(dialog, "pair", return_value=_PAIR),
            ):
                original.pair_menu.actions()[-1].trigger()
            other = sessions.window(language_pairs.Profile(_PAIR))
            self.assertTrue(other.isVisible())
            self.assertFalse(original.isVisible())
            self.assertEqual(language_pairs.Registry(base).active.pair, _PAIR)
            with mock.patch.object(library_practice.PracticeView, "showEvent"):
                other._show_practice()
                app.processEvents()
            tabs = other._practice._tabs
            self.assertIn("English → French", tabs.tabText(library_practice.Page.WORD_TO_REFERENCE))
            for page in (library_practice.Page.SOUND, library_practice.Page.LISTENING, library_practice.Page.LISTEN_COMPREHENSION):
                self.assertTrue(tabs.isTabVisible(page))
            self.assertFalse(tabs.isTabVisible(library_practice.Page.VERB_FORMS))
            other.pair_menu.aboutToShow.emit()
            other.pair_menu.actions()[0].trigger()
            self.assertEqual(original._ui.header.search.text(), "Dutch search")
            self.assertTrue(original.isVisible())
            self.assertEqual(language_pairs.Registry(base).active, language_pairs.ORIGINAL)

    def test_same_pair_menu_creates_renames_and_switches_independent_learners(self) -> None:
        """Create a second Dutch learner and return to the first learner's own search and catalog."""

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with (
            tempfile.TemporaryDirectory() as tmp,
            ExitStack() as cleanup,
            mock.patch.object(vocabulary_worker.VocabularyService, "start"),
            mock.patch.object(library_practice_ready.PracticeReady, "check"),
        ):
            base = Path(tmp)
            registry = language_pairs.Registry(base)
            sessions = library_language_pairs.Sessions(registry, {"python": Path(sys.executable)}, app)
            cleanup.callback(self._close_sessions, sessions)
            first = sessions.window(registry.active)
            first._ui.header.search.setText("original search")
            self.assertEqual(first._pair_button.text(), "Dutch · English")
            first.pair_menu.aboutToShow.emit()
            dialog = library_language_pairs.PairDialog
            with (
                mock.patch.object(dialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted),
                mock.patch.object(dialog, "pair", return_value=language_pairs.DEFAULT),
            ):
                first.pair_menu.actions()[-1].trigger()

            second = sessions.window(registry.active)
            self.assertIsNot(second, first)
            self.assertNotEqual(second._service.db.path, first._service.db.path)
            self.assertEqual(second._ui.header.search.text(), "")
            self.assertEqual(first._pair_button.text(), "Dutch · English (1)")
            self.assertEqual(second._pair_button.text(), "Dutch · English (2)")
            second.pair_menu.aboutToShow.emit()
            actions = second.pair_menu.actions()
            self.assertEqual([a.isChecked() for a in actions[:2]], [False, True])
            with mock.patch.object(QtWidgets.QInputDialog, "getText", return_value=("Elena", True)):
                actions[-2].trigger()
            self.assertIs(sessions.window(registry.active), second)
            self.assertEqual(second._pair_button.text(), "Dutch · English — Elena")
            restored = language_pairs.Registry(base)
            self.assertEqual(restored.name(restored.active), "Elena")
            # Windows runners can expose the same temporary folder via an 8.3 alias.
            self.assertTrue(restored.active.root(base).samefile(second._service.out_dir))

            cleanup.callback(library_locale.switch, app, "en")
            library_locale.switch(app, "it")
            self.assertEqual(second._pair_button.text(), "olandese · inglese — Elena")
            second.pair_menu.aboutToShow.emit()
            self.assertEqual(second.pair_menu.actions()[1].text(), second._pair_button.text())
            second.pair_menu.actions()[0].trigger()
            self.assertTrue(first.isVisible())
            self.assertEqual(first._ui.header.search.text(), "original search")
            self.assertEqual(first._pair_button.text(), "olandese · inglese (1)")
            self.assertEqual(language_pairs.Registry(base).active, language_pairs.ORIGINAL)
