"""Check the fixed spelling of Dutch time words and the upgrade of libraries saved without it.

Example: `python -m unittest tests.test_dutch_spelling` touches only temporary files.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest import mock

from lexifluent import dutch_spelling
from lexifluent import library_db
from lexifluent import srt
from lexifluent import transcription_review
from lexifluent import vocabulary as words
from lexifluent import vocabulary_translate
from lexifluent import yield_files
from tests import test_yield_recovery as recovery


SENTENCE = "Ze doen niet open s'avonds, gaan s'avonds de deur niet uit, doen de rolluiken dicht."
SPELLED = SENTENCE.replace("s'avonds", "'s avonds")


class SpellingTests(unittest.TestCase):
    """Correct only forms that Dutch does not have; e.g. z'n avond is somebody's evening."""

    def test_misspelled_time_words_are_corrected_once(self) -> None:
        """Cover the forms found in real transcripts, e.g. zochtens and a capital at a sentence start."""

        for text, expected in (
            ("gewoon s'avonds buiten", "gewoon 's avonds buiten"), ("S’avonds loopt", "'s Avonds loopt"),
            ("Snachts liep het", "'s Nachts liep het"), ("vanaf vijf uur s'nacht.", "vanaf vijf uur 's nachts."),
            ("dan smiddags al", "dan 's middags al"), ("Wat wij zochtens, doen", "Wat wij 's ochtends, doen"),
            ("ook z'n avonds weer", "ook 's avonds weer"), ("fietsers ochtends vroeg", "fietsers 's ochtends vroeg"),
            ("s avonds laat", "'s avonds laat"), ("warm in s'winters", "warm in 's winters"),
        ):
            with self.subTest(text=text):
                self.assertEqual(dutch_spelling.corrected(text), expected)
                self.assertEqual(dutch_spelling.corrected(expected), expected)

    def test_correct_and_unclear_forms_stay(self) -> None:
        """Leave what context has to settle, e.g. vanmiddags can be vanmiddag or 's middags."""

        for text in ("'s avonds en ’s nachts", "'s\nochtends", "op z'n avond", "des ochtends", "foto's avond", "Piets nacht",
                     "twee zomers", "vanmiddags al", "half twaalfs morgens", "goedemorgen", "de avonden", "zaterdags avonds"):
            with self.subTest(text=text):
                self.assertEqual(dutch_spelling.corrected(text), text)

    def test_word_positions_follow_the_correction(self) -> None:
        """Keep every word findable, including the corrected one, e.g. s'avonds becomes the two words 's avonds."""

        moved = [SPELLED[slice(*(dutch_spelling.moved(SENTENCE, pos) for pos in (token.start, token.end)))]
                 for token in words.tokenize(SENTENCE)]
        expected = [SENTENCE[token.start:token.end].replace("s'avonds", "'s avonds") for token in words.tokenize(SENTENCE)]
        self.assertEqual(moved, expected)
        text = "ook z'n avonds weer"
        self.assertEqual(dutch_spelling.corrected(text)[dutch_spelling.moved(text, text.index("avonds")):], "avonds weer")

    def test_clipped_article_keeps_its_apostrophe(self) -> None:
        """Save 's for a click on it, but leave the quote around an ordinary word alone."""

        text = "Het is 's avonds, zegt 'hij', in 's-Hertogenbosch"
        found = [text[token.start:token.end] for token in words.tokenize(text)]
        self.assertEqual(found, ["Het", "is", "'s", "avonds", "zegt", "hij", "in", "'s-Hertogenbosch"])


class PipelineSpellingTests(recovery.YieldRecoveryFixture, unittest.TestCase):
    """Correct a new transcript before anything reads it; e.g. backups, review and translation agree."""

    def test_new_transcripts_are_corrected_before_backup_and_review(self) -> None:
        """Compact a Dutch transcript, whose uncompacted backup then has the right spelling too."""

        self.args.reference_subs = self.args.chapters = False
        self.args.transcription_review = False
        self.args.compact_subs = "all"
        cues = "".join(f"{i}\n00:00:0{i},000 --> 00:00:0{i},900\n{text}\n\n" for i, text in enumerate(("gewoon", "s'avonds"), 1))
        self.whisper.side_effect = lambda _audio, target, *_args: target.write_text(cues, encoding="utf-8")
        self.assertEqual(self.runner.run(), 0)
        files = [path for folder in ("videos", "subtitles") for path in (self.root / folder).glob("aaaaaaaaaaa*srt")
                 if not path.stem.endswith(".en")]
        self.assertEqual(len(files), 4)
        for path in files:
            with self.subTest(path=path.name):
                text = " ".join(cue.text for cue in srt.parse_srt(path.read_text(encoding="utf-8")))
                self.assertEqual(text, "gewoon 's avonds")

    def test_other_languages_keep_their_text(self) -> None:
        """Apply the rule to Dutch speech only, e.g. never to an English transcript."""

        self.args.reference_subs = self.args.chapters = False
        self.args.language = "en"
        self.whisper.side_effect = lambda _audio, target, *_args: target.write_text(recovery.cue("s'avonds"), encoding="utf-8")
        self.assertEqual(self.runner.run(), 0)
        self.assertIn("s'avonds", self.yields.primary.archive.read_text(encoding="utf-8"))


class SavedLibraryTests(unittest.TestCase):
    """Upgrade files and catalog together; e.g. an underlined word stays underlined."""

    def setUp(self) -> None:
        """Save one Dutch video with its translation as version 0.9.51 left them."""

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self._open(self.root)
        for folder in ("videos", "subtitles"):
            (self.root / folder).mkdir()
            for name in ("a.srt", "a.uncompact.srt", "a.en.srt", "b.srt"):
                (self.root / folder / name).write_text(recovery.cue(SENTENCE), encoding="utf-8")

    def _open(self, root: Path) -> library_db.LibraryDb:
        """Create a current catalog and mark it as one from before the upgrade."""

        db = library_db.LibraryDb.at_root(root)
        db.initialize()
        with db._connect() as conn:
            conn.execute("PRAGMA user_version=13")
        return db

    def _text(self, name: str, folder: str = "videos") -> str:
        """Read one saved subtitle, e.g. the translation that must stay as it was."""

        return srt.parse_srt((self.root / folder / name).read_text(encoding="utf-8"))[0].text

    def test_files_are_corrected_after_keeping_the_originals(self) -> None:
        """Skip translations and a video whose review is unfinished, which still needs its exact text."""

        transcription_review.pending_path(self.root / "subtitles" / "b.srt").write_text("{}", encoding="utf-8")
        self.db.initialize()
        for folder in ("videos", "subtitles"):
            self.assertEqual([self._text(name, folder) for name in ("a.srt", "a.uncompact.srt", "a.en.srt", "b.srt")],
                             [SPELLED, SPELLED, SENTENCE, SENTENCE])
        backup, = self.root.glob("library/backups/subtitles-before-spelling-*.zip")
        with closing(zipfile.ZipFile(backup)) as archive:
            self.assertEqual(sorted(archive.namelist()), ["subtitles/a.srt", "subtitles/a.uncompact.srt",
                                                          "videos/a.srt", "videos/a.uncompact.srt"])
            self.assertIn("s'avonds", archive.read("videos/a.srt").decode())
        self.db.initialize()
        self.assertEqual(len(list(self.root.glob("library/backups/subtitles-*"))), 1)

    def test_a_locked_file_does_not_stop_the_upgrade(self) -> None:
        """Open the library anyway and correct the other files, e.g. while a player holds one subtitle."""

        locked, write = self.root / "videos" / "a.srt", yield_files.atomic_write

        def atomic_write(target: Path, text: str) -> None:
            """Refuse one file as Windows does, e.g. with a PermissionError."""

            if target == locked:
                raise PermissionError("File in use")
            write(target, text)

        output = io.StringIO()
        with mock.patch.object(yield_files, "atomic_write", atomic_write), contextlib.redirect_stdout(output):
            self.db.initialize()
        self.assertEqual((self._text("a.srt"), self._text("a.srt", "subtitles"), self._text("b.srt")), (SENTENCE, SPELLED, SPELLED))
        self.assertIn(str(locked), output.getvalue())
        with self.db._connect() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 14)

    def test_only_dutch_libraries_are_corrected(self) -> None:
        """Leave another learning language alone, e.g. a French library with German translations."""

        root = self.root / "language-pairs" / "fr-de"
        db = self._open(root)
        path = root / "videos" / "a.srt"
        path.parent.mkdir()
        path.write_text(recovery.cue(SENTENCE), encoding="utf-8")
        db.initialize()
        self.assertIn("s'avonds", path.read_text(encoding="utf-8"))

    def test_saved_words_still_match_the_corrected_subtitle(self) -> None:
        """Move clicks on rolluiken and on s'avonds itself, and find the same translation at the next click."""

        db = self.db
        translator = vocabulary_translate.WordTranslator()
        source = words.Source("youtube:a", "a", "Video", "https://youtu.be/a", "a.mkv")
        cue = words.Cue(1000, 5000, SENTENCE, words.tokenize(SENTENCE))
        for idx, token in enumerate(cue.tokens):
            if SENTENCE[token.start:token.end] not in ("rolluiken", "s'avonds"):
                continue
            ctx = words.Context("nl", cue, token, "Dat is s'nachts.", "", "", "en")
            saved = db.vocab.save(words.Selection(source, ctx, 1.0, 1.0, f"click-{idx}"), translator.cache_identity(ctx.document()))
            with db._connect() as conn:
                conn.execute("UPDATE vocab_lookups SET term_tokens=? WHERE id=?", (json.dumps([idx + 1]), saved["id"]))
        with db._connect() as conn:
            lookup = conn.execute("SELECT id FROM vocab_lookups LIMIT 1").fetchone()[0]
            conn.execute("INSERT INTO practice_questions(id,lookup_id,direction,body_json,validation_json,model,reasoning,prompt_version,created_at) "
                         "VALUES(1,?,'to_reference',?,'{}','fixture','',1,1)", (lookup, json.dumps({"source_sentence": SENTENCE, "surface": "s'avonds"})))
            for idx, state in ((1, "done"), (2, "pending")):
                conn.execute("INSERT INTO vocab_audits(id,cache_key,document_json,model,reasoning,version,state) VALUES(?,?,?,'fixture','',1,?)",
                             (idx, f"audit{idx}", json.dumps({"learning_text": SENTENCE}), state))
        db.initialize()
        spelled = words.Cue(1000, 5000, SPELLED, words.tokenize(SPELLED))
        marks = {start for _, _, text, start in db.vocab.marks("youtube:a") if text == SPELLED}
        marked = [SPELLED[token.start:token.end] for token in spelled.tokens if token.start in marks]
        self.assertEqual(marked, ["'s", "avonds", "'s", "avonds", "rolluiken"])
        token = next(token for token in spelled.tokens if token.display == "rolluiken")
        again = words.Context("nl", spelled, token, "Dat is 's nachts.", "", "", "en")
        with db._connect() as conn:
            keys = [row[0] for row in conn.execute("SELECT cache_key FROM vocab_lookups")]
            surfaces = [row[0] for row in conn.execute("SELECT surface FROM vocab_clicks ORDER BY token_start")]
            body = json.loads(conn.execute("SELECT body_json FROM practice_questions").fetchone()[0])
            audits = [json.loads(row[0])["learning_text"] for row in conn.execute("SELECT document_json FROM vocab_audits ORDER BY id")]
        self.assertIn(translator.cache_identity(again.document()).key, keys)
        self.assertEqual(surfaces, ["'s avonds", "'s avonds", "rolluiken"])
        self.assertEqual(body, {"source_sentence": SPELLED, "surface": "s'avonds"})
        self.assertEqual(audits, [SPELLED, SENTENCE])


if __name__ == "__main__":
    unittest.main()
