"""Cache normal and slow pronunciation with the shared practice voice."""

import wave
from functools import lru_cache
from itertools import batched
from pathlib import Path

from lexifluent import comprehension_audio
from lexifluent import listening_tts
from lexifluent import listening_voices


type Clip = tuple[Path, float]
_WARM_BATCH = 8
_SPEEDS = ('normal', 'slow')


@lru_cache(maxsize=2048)
def _verified_seconds(path: Path, stat_key: tuple[int, int]) -> float:
    """Validate once per file revision, e.g. a changed WAV is checked on the next scan."""

    return listening_tts.duration(path)


class Audio:
    """Reuse listening audio where possible, e.g. the same Dutch sentence needs no extra render."""

    def __init__(self, db, *, speech=None) -> None:
        """Keep optional clips beside scored practice assets in their own cache."""

        root = db.path.parent / 'practice-audio'
        self._db, self._root = db, root / 'pronunciation'
        self._speech = speech

    def prepare(self, paragraphs: list[str], report) -> list[Clip]:
        """Return verified clips in spoken order, e.g. a long article can play paragraph by paragraph."""

        texts = [part['text'] for part in comprehension_audio.segments(paragraphs)]
        return self._prepare(texts, self._engine(), report, foreground=True)

    def cached(self, paragraphs: list[str], *, slow: bool = False) -> list[Clip] | None:
        """Read a complete prepared request, e.g. feedback never starts synthesis."""

        engine = self._engine()
        clips = []
        for part in comprehension_audio.segments(paragraphs):
            key = listening_tts.Recordings.key(engine.profile, part['text'])
            if not (clip := self._cached(key, 'slow' if slow else 'normal', engine.slowdown)):
                return None
            clips.append(clip)
        return clips

    def _prepare(self, texts: list[str], engine, report, *, foreground: bool) -> list[Clip]:
        """Use one sound identity per job so switching voices cannot mix recordings."""

        keys = {text: listening_tts.Recordings.key(engine.profile, text) for text in texts}
        pace = engine.slowdown
        missing = {text: key for text, key in keys.items() if not self._ready(key, pace)}
        done = len(keys) - len(missing)
        batch_size = getattr(engine, 'batch_size', _WARM_BATCH)
        for batch in batched(missing.items(), batch_size):
            progress = listening_tts.AudioProgress(report, done, len(keys))
            with listening_tts.cache_writes(engine.profile, foreground=foreground):
                jobs = []
                for text, key in batch:
                    # Recheck under the lock so an older normal take survives a slow-only repair.
                    paths = {speed: self._path(key, speed, pace) for speed in _SPEEDS if not self._cached(key, speed, pace)}
                    if paths:
                        jobs.append((text, paths))
                if jobs:
                    if len(jobs) != len(batch):
                        # A concurrent warmer may have finished clips while we waited.
                        progress = listening_tts.AudioProgress(report, done + len(batch) - len(jobs), len(keys))
                    engine.render_many(jobs, progress)
                    for _, paths in jobs:
                        for path in paths.values():
                            listening_tts.duration(path)
            done += len(batch)
        if missing:
            listening_tts.AudioProgress(report, done, len(keys))
        clips = []
        for text in texts:
            if not (clip := self._cached(keys[text], 'normal', pace)):
                raise OSError("Missing pronunciation recording")
            clips.append(clip)
        return clips

    def warm(self, texts: list[str], report) -> bool:
        """Fill one small batch ahead of use, e.g. release the CPU between standby jobs."""

        if not texts:
            return False
        engine = self._engine()
        batch = []
        for part in comprehension_audio.segments(texts):
            text = part['text']
            key = listening_tts.Recordings.key(engine.profile, text)
            if text not in batch and not self._ready(key, engine.slowdown):
                batch.append(text)
                if len(batch) == _WARM_BATCH:
                    break
        if batch:
            self._prepare(batch, engine, report, foreground=False)
        return bool(batch)

    def _engine(self):
        """Resolve the selected preset once per job; e.g. standby respects a new voice without restarting."""

        return self._speech or listening_voices.speech(self._db, listening_voices.read(self._db).selected.config)

    def _ready(self, key: str, slowdown: float) -> bool:
        """Warm both speeds, e.g. upgrade a normal-only word from an earlier release."""

        return all(self._cached(key, speed, slowdown) for speed in _SPEEDS)

    def _path(self, key: str, speed: str, slowdown: float) -> Path:
        """Locate the shared optional recording for both prewarming and replay."""

        return self._root / (f'{key}.wav' if speed == 'normal' else f'{key}-{listening_tts.takes(slowdown)[speed]}.wav')

    def _cached(self, key: str, speed: str, slowdown: float) -> Clip | None:
        """Check cache integrity before replay, e.g. replace a truncated optional clip on demand."""

        path = self._path(key, speed, slowdown)
        try:
            stat = path.stat()
            return path, _verified_seconds(path, (stat.st_mtime_ns, stat.st_size))
        except (OSError, ValueError, EOFError, wave.Error):
            pass
        path = self._db.listening.paths(key, slowdown)[speed]
        try:
            asset = self._db.listening.asset(key)
            if asset and listening_tts.digest(path) == asset[f'{speed}_sha256']:
                return path, asset[f'{speed}_seconds']
        except OSError:
            pass
        return None
