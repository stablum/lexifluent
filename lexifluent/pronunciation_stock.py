"""Prepare optional Dutch clips from the same saved rounds practice opens."""

import itertools
import json

from lexifluent import practice_ready
from lexifluent import practice_tracks as tracks
from lexifluent import pronunciation
from lexifluent import verb_tables


# The UI reads these approved answers, so speech can be ready before grading.
_FIELDS = {
    tracks.Track.WORD_TO_REFERENCE: ('surface',),
    tracks.Track.WORD_TO_LEARNING: ('answer',),
    tracks.Track.SOUND: ('surface',),
    tracks.Track.WORD_DICTATION: ('surface',),
    tracks.Track.VERBS: ('source', 'answer'),
    tracks.Track.VERB_FORMS: ('answer',),
    tracks.Track.VERB_TABLE: (),  # Read as one text, with its subjects.
    tracks.Track.SENTENCE_TO_LEARNING: ('learning_text',),
    tracks.Track.SENTENCE_TO_REFERENCE: ('learning_text',),
    tracks.Track.WORD_ORDER: ('learning_text',),
    tracks.Track.PHRASE_ORDER: ('learning_text',),
}


def _speech_texts(track: tracks.Track, body_json: str) -> list[str]:
    """Warm visible prompt and feedback texts, including any accepted short form the card may show."""

    body = json.loads(body_json)
    texts = [body[key] for key in _FIELDS[track]]
    if track == tracks.Track.VERB_FORMS:
        texts.extend(body['alternatives'])
    elif track == tracks.Track.VERB_TABLE:
        texts.append(verb_tables.spoken(verb_tables.model_answer(body)))
    return texts


class Stock:
    """Warm resumable and standby rounds without recording any exposure."""

    def __init__(self, db, *, audio=None) -> None:
        """Share the playback cache, e.g. no work is repeated when reading a warmed prompt."""

        self._db = db
        self._audio = audio or pronunciation.Audio(db)

    def warm(self, requests, report) -> bool:
        """Advance each eligible mode in turn, starting with the last-used mode."""

        queues = []
        for track, opts, engine in requests:
            if track in _FIELDS:
                queues.append(self._questions(track, opts, engine))
            elif track == tracks.Track.READ_COMPREHENSION:
                questions, passage = self._reading(opts, engine)
                queues.extend((questions, passage))
        texts = [text for group in itertools.zip_longest(*queues) for text in group if text]
        return self._audio.warm(texts, report)

    def prepare_session(self, track: tracks.Track, session_id: str, report) -> None:
        """Finish a cold round's prompts and model answers before exposing its first question."""

        if track == tracks.Track.READ_COMPREHENSION:
            questions, passage = self._passage(session_id)
            texts = questions + passage
        else:
            texts = self._session_texts(track, (session_id, None))
        self._audio.prepare(texts, report)

    def _questions(self, track, opts, engine) -> list[str]:
        """Read bounded round content in play order, e.g. queued feedback precedes new standby."""

        kind = track.kind
        get_active = self._db.practice_op(kind, 'active')
        scope = track.session_filter
        active_id = get_active(scope[1]) if scope else get_active()
        review_id = self._db.written.unseen_session(track) if kind == 'sentence' or track == tracks.Track.VERBS else None
        if track.variant and active_id is None:
            review_id = self._db.word_order.resume(track.variant)
        texts = self._session_texts(track, (active_id, review_id))
        policy = practice_ready.question_policy(engine, track.direction)
        for row in self._db.stock.questions(track, opts, policy, allow_refills=True):
            texts.extend(_speech_texts(track, row['body_json']))
        return texts

    def _session_texts(self, track, sessions: tuple) -> list[str]:
        """Read the prompt and approved answer without consuming a saved presentation."""

        bodies = self._db.stock.saved_bodies(track.kind, sessions)
        return [text for body in bodies for text in _speech_texts(track, body)]

    def _reading(self, opts, engine) -> tuple[list[str], list[str]]:
        """Prepare visible prompts and passage text, e.g. the article is ready before Read passage aloud."""

        ready = self._db.comprehension.ready(opts, engine.policy)
        active = self._db.comprehension.resume(opts.direction.value)
        questions, paragraphs = [], []
        for ident in (active, ready['id'] if ready else None):
            if ident is None:
                continue
            prompts, passage = self._passage(ident)
            questions.extend(prompts)
            paragraphs.extend(passage)
        return questions, paragraphs

    def _passage(self, ident: str) -> tuple[list[str], list[str]]:
        """Collect the visible reading material, including the full manual narration."""

        rows = self._db.comprehension.history(ident)
        prompts = [row['content']['prompt'] for row in rows if row['outcome'] != 'invalid']
        session = self._db.comprehension.session(ident)
        passage = self._db.comprehension.passage(session['passage_id'])['content']
        return prompts, passage['paragraphs']
