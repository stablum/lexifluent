"""Bring a library saved before `dutch_spelling` up to date: subtitle files, and the vocabulary that quotes them.

Both change in one catalog migration, because a saved underline is found by the exact text of its sentence.
Example: `subtitle_respelling.upgrade(conn, out_dir, "en")` corrects s'avonds everywhere in a Dutch library.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from lexifluent import catalog_backup
from lexifluent import dutch_spelling
from lexifluent import transcription_review
from lexifluent import vocabulary as words
from lexifluent import vocabulary_translate
from lexifluent import yield_files


def _saved_files(root: Path, reference: str) -> list[Path]:
    """List the transcripts that need a correction, e.g. a sidecar, its archive copy and both uncompacted backups."""

    found = []
    for path in sorted(path for folder in ("videos", "subtitles") for path in (root / folder).glob("*.srt")):
        video = path.stem.removesuffix(".uncompact")
        # An unfinished review compares its files with the text it started from.
        pending = transcription_review.pending_path(root / "subtitles" / f"{video}.srt")
        if video.endswith(f".{reference}") or pending.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue  # A damaged subtitle already shows up as an issue in the library.
        if dutch_spelling.corrected(text) != text:
            found.append(path)
    return found


def _correct_files(root: Path, reference: str) -> None:
    """Keep the originals in one archive before touching any of them, e.g. subtitles-before-spelling-….zip."""

    if not (paths := _saved_files(root, reference)):
        return
    target = root / "library" / "backups" / f"subtitles-before-spelling-{catalog_backup.timestamp()}.zip"
    with yield_files.staged_path(target) as stage:
        with zipfile.ZipFile(stage, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in paths:
                archive.write(path, path.relative_to(root))
        stage.replace(target)
    for path in paths:
        try:
            dutch_spelling.correct_file(path)
        except OSError as exc:  # One locked or read-only file must not keep the whole library from opening.
            print(f"Kept the old spelling in {path}: {exc}", flush=True)


def _quoted(doc: dict, *keys: str) -> dict:
    """Correct only the fields that quote subtitles, e.g. `before`, and never the taught word or its explanation."""

    return doc | {key: dutch_spelling.corrected(doc[key]) for key in keys if isinstance(doc.get(key), str)}


def _correct_lookup(conn, row) -> None:
    """Correct one saved context with its click positions, e.g. rolluiken later in a sentence with s'avonds."""

    old = json.loads(row["context_json"])
    new = _quoted(old, "sentence", "before", "after", "learning_text")
    if new == old:
        return
    sentence, spelled = old.get("sentence", ""), new.get("sentence", "")

    def follow(start: int, end: int, text: str) -> tuple[list[int], str]:
        """Move a span and take the word along when the word itself was misspelled."""

        span = [dutch_spelling.moved(sentence, pos) for pos in (start, end)]
        return span, spelled[slice(*span)] if sentence[start:end] == text else text

    if old.get("span"):
        new["span"], new["word"] = follow(*old["span"], old["word"])
    # One misspelled token became two, which renumbers the later ones.
    tokens = words.tokenize(sentence)
    spans = [follow(tokens[idx - 1].start, tokens[idx - 1].end, "")[0] for idx in json.loads(row["term_tokens"])]
    numbers = [n for n, token in enumerate(words.tokenize(spelled), 1) if any(lo <= token.start < hi for lo, hi in spans)]
    conn.execute("UPDATE vocab_lookups SET context_json=?,term_tokens=? WHERE id=?",
                 (json.dumps(new, ensure_ascii=False), json.dumps(numbers), row["id"]))
    policy = row["model"], row["prompt_version"], row["reasoning"]
    if vocabulary_translate.cache_digest(old, *policy) == row["cache_key"]:
        # A new click on the same word must still find its translation.
        conn.execute("UPDATE OR IGNORE vocab_lookups SET cache_key=? WHERE id=?",
                     (vocabulary_translate.cache_digest(new, *policy), row["id"]))
    for click in conn.execute("SELECT id,surface,token_start,token_end FROM vocab_clicks WHERE lookup_id=?", (row["id"],)).fetchall():
        span, surface = follow(click["token_start"], click["token_end"], click["surface"])
        conn.execute("UPDATE vocab_clicks SET surface=?,token_start=?,token_end=? WHERE id=?", (surface, *span, click["id"]))


def upgrade(conn, root: Path, reference: str) -> None:
    """Correct files first: a failed upgrade rolls the catalog back, and the next start finds the files already done."""

    _correct_files(root, reference)
    for row in conn.execute("SELECT * FROM vocab_lookups").fetchall():
        _correct_lookup(conn, row)
    # These quote the sentence only as text. An answer check that still has to be applied is compared with its exact input.
    quotes = (("practice_questions", "body_json", "1", ("context", "source_sentence")),
              ("vocab_audits", "document_json", "state='done' AND id NOT IN (SELECT audit_id FROM vocab_audit_sources WHERE applied=0)",
               ("learning_text",)))
    for table, column, scope, keys in quotes:
        for row in conn.execute(f"SELECT id,{column} FROM {table} WHERE {scope}").fetchall():
            old = json.loads(row[column])
            if (new := _quoted(old, *keys)) != old:
                conn.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (json.dumps(new, ensure_ascii=False), row["id"]))
