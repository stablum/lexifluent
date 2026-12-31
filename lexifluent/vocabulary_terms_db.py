"""File every lookup under its complete dictionary term instead of the piece that was clicked.

Example: clicks on voorop and stellen share vooropstellen, while deden teaches doen as well as pijn doen.
"""

from __future__ import annotations

import json
import time

from lexifluent import vocabulary as words
from lexifluent import vocabulary_cleanup
from lexifluent import vocabulary_maintenance


# Lookups from before complete terms that belong to a larger unit: their expression never became vocabulary, or only
# the clicked piece was translated, e.g. voorop as `clear`. Bound to l = vocab_lookups.
_OUTDATED = """l.state='ready' AND l.prompt_version<? AND TRIM(l.expression)<>'' AND EXISTS(SELECT 1 FROM vocab_clicks c WHERE c.lookup_id=l.id)"""
_LEASE_SECONDS = 120
_RETRY_SECONDS = 86400  # Outdated entries still work, so a failed refresh can wait a day.


class TermDbMixin:
    """Own what counts as one vocabulary entry; e.g. geeft and aangegeven are both aangeven with one review schedule."""

    @staticmethod
    def word_id(conn, language: str, term: str) -> int:
        """Find or add the entry for a term; e.g. a corrected veilig reuses the word saved from a click on veiliger."""

        key = language, words.normalized(term)
        conn.execute("INSERT OR IGNORE INTO vocab_words(language,normalized) VALUES(?,?)", key)
        return conn.execute("SELECT id FROM vocab_words WHERE language=? AND normalized=?", key).fetchone()[0]

    def file_term(self, conn, lookup_id: int) -> None:
        """Move a resolved lookup and its reviews to its own term; e.g. voorop becomes part of vooropstellen."""

        row = conn.execute("SELECT l.word_id,l.lemma_norm,w.language,w.normalized FROM vocab_lookups l "
                           "JOIN vocab_words w ON w.id=l.word_id WHERE l.id=?", (lookup_id,)).fetchone()
        term = row["lemma_norm"]
        if not term or term == row["normalized"]:
            return
        taken = conn.execute("SELECT 1 FROM vocab_words WHERE language=? AND normalized=?", (row["language"], term)).fetchone()
        shared = conn.execute("SELECT 1 FROM vocab_lookups WHERE word_id=? AND lemma_norm IS NOT ?", (row["word_id"], term)).fetchone()
        if not taken and not shared:
            # Renaming keeps the word ids inside saved exercises valid.
            conn.execute("UPDATE vocab_words SET normalized=? WHERE id=?", (term, row["word_id"]))
        else:
            self.reviews.move(conn, lookup_id, self.word_id(conn, row["language"], term))

    def store_meaning(self, conn, lookup_id: int, owner: str, result: words.Meaning) -> None:
        """Save a translation under the caller's lease and file its terms; e.g. a timed-out worker changes nothing."""

        cursor = conn.execute("UPDATE vocab_lookups SET state='ready',meaning=?,lemma=?,lemma_norm=?,"
                              "lemma_meaning=?,part_of_speech=?,note=?,expression=?,ambiguous=?,reference_tokens=?,term_tokens=?,"
                              "error=NULL,lease_until=NULL,lease_owner=NULL,updated_at=? WHERE id=? AND lease_owner=?",
                              (result.meaning, result.lemma, words.normalized(result.lemma), result.lemma_meaning,
                               result.part_of_speech, result.note, result.expression, int(result.ambiguous),
                               json.dumps(result.reference_tokens), json.dumps(result.term_tokens), time.time(), lookup_id, owner))
        if cursor.rowcount:
            self.file_term(conn, lookup_id)
            self._save_phrase(conn, lookup_id, result)
            self.audit_compound(conn, lookup_id)

    def _save_phrase(self, conn, lookup_id: int, result: words.Meaning) -> None:
        """Give a fixed expression its own entry beside the clicked word; e.g. pijn doen appears next to doen."""

        row = conn.execute("SELECT l.*,w.language FROM vocab_lookups l JOIN vocab_words w ON w.id=l.word_id WHERE l.id=?",
                           (lookup_id,)).fetchone()
        phrase_id = None
        if result.expression and self.allowed(conn, row["language"], result.expression):
            context = {**json.loads(row["context_json"]), "word": result.expression, "span": None}
            values = dict(
                cache_key=f"phrase:{lookup_id}", word_id=self.word_id(conn, row["language"], result.expression),
                context_json=json.dumps(context, ensure_ascii=False), model=row["model"], reasoning=row["reasoning"],
                prompt_version=row["prompt_version"], state="ready", meaning=result.meaning, lemma=result.expression,
                lemma_norm=words.normalized(result.expression), lemma_meaning=result.expression_meaning, part_of_speech="expression",
                note=result.note, expression="", ambiguous=int(result.ambiguous), reference_tokens=row["reference_tokens"],
                term_tokens=row["term_tokens"], updated_at=row["updated_at"])
            changes = ",".join(f"{key}=excluded.{key}" for key in values if key not in {"cache_key", "word_id"})
            slots = ",".join(f":{key}" for key in values)
            phrase_id = conn.execute(f"INSERT INTO vocab_lookups({','.join(values)}) VALUES({slots}) "
                                     f"ON CONFLICT(cache_key) DO UPDATE SET {changes} RETURNING id", values).fetchone()[0]
            self.file_term(conn, phrase_id)
        conn.execute("UPDATE vocab_lookups SET phrase_id=? WHERE id=?", (phrase_id, lookup_id))

    def claim_outdated(self, owner: str, version: int) -> dict | None:
        """Lease one older entry while it stays usable; e.g. a saved `pijn doen` still lacks its own meaning."""

        now = time.time()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(f"SELECT l.* FROM vocab_lookups l WHERE {_OUTDATED} AND COALESCE(l.lease_until,0)<? ORDER BY l.id LIMIT 1",
                               (version, now)).fetchone()
            if row is None:
                return None
            conn.execute("UPDATE vocab_lookups SET lease_until=?,lease_owner=? WHERE id=?", (now + _LEASE_SECONDS, owner, row["id"]))
            return dict(row)

    def refresh_lookup(self, lookup_id: int, owner: str, result: words.Meaning, identity: words.LookupIdentity) -> None:
        """Replace an older result under its lease; e.g. deden keeps teaching doen and gains pijn doen."""

        result = result.completed()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            old = conn.execute("SELECT lemma_norm,ambiguous FROM vocab_lookups WHERE id=? AND lease_owner=?", (lookup_id, owner)).fetchone()
            if old is None:
                return
            conn.execute("UPDATE vocab_lookups SET prompt_version=? WHERE id=?", (identity.version, lookup_id))
            if result.ambiguous and not old["ambiguous"]:
                # An uncertain answer must not take a working entry out of practice.
                conn.execute("UPDATE vocab_lookups SET lease_until=NULL,lease_owner=NULL WHERE id=?", (lookup_id,))
                return
            conn.execute("UPDATE vocab_lookups SET model=?,reasoning=? WHERE id=?", (identity.model, identity.reasoning, lookup_id))
            # A newer click may already hold this key for the same occurrence.
            conn.execute("UPDATE OR IGNORE vocab_lookups SET cache_key=? WHERE id=?", (identity.key, lookup_id))
            self.store_meaning(conn, lookup_id, owner, result)
            if old["lemma_norm"] != words.normalized(result.lemma):
                vocabulary_maintenance.retire_questions(conn, old["lemma_norm"], [lookup_id])

    def postpone_outdated(self, lookup_id: int, owner: str) -> None:
        """Keep the old entry after a failed refresh; e.g. try again tomorrow when the provider was offline."""

        with self._connect() as conn:
            conn.execute("UPDATE vocab_lookups SET lease_until=?,lease_owner=NULL WHERE id=? AND lease_owner=?",
                         (time.time() + _RETRY_SECONDS, lookup_id, owner))

    def adopt_terms(self, conn) -> None:
        """Refile vocabulary that was grouped by clicked spelling; e.g. move voorop's click and reviews to vooropstellen."""

        columns = {row["name"] for row in conn.execute("PRAGMA table_info(vocab_lookups)")}
        if "phrase_id" not in columns:
            conn.execute("ALTER TABLE vocab_lookups ADD COLUMN phrase_id INTEGER REFERENCES vocab_lookups(id)")
            conn.execute("ALTER TABLE vocab_lookups ADD COLUMN term_tokens TEXT NOT NULL DEFAULT '[]'")
        rows = conn.execute("SELECT l.id FROM vocab_lookups l JOIN vocab_words w ON w.id=l.word_id "
                            "WHERE l.lemma_norm<>'' AND l.lemma_norm<>w.normalized ORDER BY l.id").fetchall()
        for row in rows:
            self.file_term(conn, row["id"])
        # Sound questions used to play the clicked piece, e.g. voorop for `clear`.
        conn.execute("UPDATE practice_questions SET flagged_at=? WHERE direction='sound_alike' AND flagged_at IS NULL AND EXISTS("
                     "SELECT 1 FROM vocab_lookups l WHERE l.id=lookup_id AND l.lemma_meaning<>'' "
                     "AND LOWER(l.lemma)<>LOWER(json_extract(body_json,'$.surface')))", (time.time(),))

    def tidy_terms(self, conn) -> None:
        """Clean terms saved with punctuation or curly apostrophes; e.g. toch waar? joins toch waar with its reviews."""

        rows = conn.execute("SELECT l.id,l.lemma,l.lemma_norm,COALESCE(l.expression,'') AS expression FROM vocab_lookups l "
                            f"JOIN vocab_words w ON w.id=l.word_id WHERE l.lemma<>'' AND {vocabulary_cleanup.ELIGIBLE} ORDER BY l.id")
        changed = []
        for row in rows.fetchall():
            lemma, expression = words.headword(row["lemma"]), words.headword(row["expression"])
            if lemma and (lemma, expression) != (row["lemma"], row["expression"]):
                conn.execute("UPDATE vocab_lookups SET lemma=?,lemma_norm=?,expression=? WHERE id=?",
                             (lemma, words.normalized(lemma), expression, row["id"]))
                changed.append((row, lemma))
        # File them after all share the new spelling, so the word itself can be renamed.
        for row, lemma in changed:
            self.file_term(conn, row["id"])
            if words.normalized(row["lemma"]) != words.normalized(lemma):
                vocabulary_maintenance.retire_questions(conn, row["lemma_norm"], [row["id"]])
