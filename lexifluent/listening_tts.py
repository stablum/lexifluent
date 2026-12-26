"""Render verified speech locally and reuse content-addressed WAVs.

Example: preparing a listening round writes both ordinary and slower speech before it becomes ready.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import threading
import urllib.request
import uuid
import wave
import contextlib
import functools
import importlib.util
from contextvars import ContextVar
from itertools import batched
from pathlib import Path

from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import task_cancel
from lexifluent import cfg
from lexifluent import proc
from lexifluent import listening_voices
from lexifluent import resource_usage


VOICE = "nl_NL-ronnie-medium"
REVISION = "e9ab671f2a0e50a701b34361136ba3e6a3a9eb0c"
PIPER_VERSION = "1.7.0"  # Cache namespace for recordings made by this Piper release.
_RECIPE = "1.0,1.3"  # Fixed cache tag from the first release. Changing it would discard every normal take.
PROFILE = f"piper-{PIPER_VERSION}:{VOICE}:{REVISION}:{_RECIPE}"
_BASE = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}/nl/nl_NL/ronnie/medium"
# LFS SHA-256 for the network weights, and published Git blob IDs for the small files.
_FILES = {f"{VOICE}.onnx": ("sha256", "c6b69203247c9ff9aaadf59ec51147fffb16bb2c2892eb92d5b75d2f9d096622"),
          f"{VOICE}.onnx.json": ("git", "0b7184d816827c955ec15e47f366d65effa7b1a3"),
          "MODEL_CARD": ("git", "fad44433d0cb18ae198c43ae4ba29fb960272ad4")}
_FOREGROUND = ContextVar("speech_foreground", default=False)


def _checkpoint() -> None:
    """Cooperate at download and synthesis boundaries; e.g. cancelled preparation leaves completed files reusable."""

    if control := task_cancel.current():
        control.checkpoint()


class _Lane:
    """Grant the next turn to visible speech ahead of another standby batch."""

    def __init__(self) -> None:
        """Separate busy state from the count of foreground requests waiting to speak."""

        self._changed = threading.Condition()
        self._busy = False
        self._waiting = 0

    @contextlib.contextmanager
    def turn(self):
        """Wait cooperatively and release the lane even on cancellation or synthesis failure."""

        foreground = _FOREGROUND.get()
        with self._changed:
            self._waiting += foreground
            try:
                while self._busy or (self._waiting and not foreground):
                    _checkpoint()
                    self._changed.wait(.25)
                _checkpoint()
                self._busy = True
            finally:
                self._waiting -= foreground
                self._changed.notify_all()
        try:
            yield
        finally:
            with self._changed:
                self._busy = False
                self._changed.notify_all()


_ENGINES = {name: _Lane() for name in ("piper", "zonos", "speechify", "cartesia")}
_WRITERS: dict[str, _Lane] = {}
_WRITERS_LOCK = threading.Lock()


@contextlib.contextmanager
def synthesis(engine: str):
    """Serialize each engine separately, e.g. slow Zonos work does not hold Piper's lane."""

    with _ENGINES[engine].turn():
        yield


@contextlib.contextmanager
def cache_writes(profile: str, *, foreground: bool = False):
    """Coalesce writes to the same voice cache without blocking unrelated presets."""

    with _WRITERS_LOCK:
        lane = _WRITERS.get(profile)
        if lane is None:
            lane = _WRITERS[profile] = _Lane()
    token = _FOREGROUND.set(foreground)
    try:
        with lane.turn():
            yield
    finally:
        _FOREGROUND.reset(token)


def takes(slowdown: float) -> dict[str, str]:
    """Name each speed's file so another slowdown records only slow clips again; e.g. 1.6 gives `slow1.6`."""

    return {"normal": "normal", "slow": f"slow{slowdown:g}"}


def digest(path: Path, algorithm: str = "sha256") -> str:
    """Validate a file against its published identity; e.g. Git blobs include the length header in their SHA-1."""

    value = hashlib.sha1() if algorithm == "git" else hashlib.sha256()
    if algorithm == "git":
        value.update(f"blob {path.stat().st_size}\0".encode())
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def duration(path: Path) -> float:
    """Reject empty or truncated speech before publishing it; e.g. a WAV header alone is not playable stock."""

    with wave.open(str(path), "rb") as stream:
        frames = stream.getnframes()
        if stream.getnchannels() != 1 or stream.getsampwidth() != 2 or not frames or stream.getframerate() <= 0:
            raise ValueError("Invalid listening audio format")
        expected = frames * stream.getsampwidth()
        if len(stream.readframes(frames)) != expected:
            raise ValueError("Truncated listening audio")
        return frames / stream.getframerate()


@functools.cache
def piper_catalog() -> dict:
    """Read published asset hashes, e.g. for the stock Spanish Piper voice."""

    path = Path(__file__).with_name("piper_catalog.json")
    return json.loads(path.read_text(encoding="utf-8"))


class PiperSpeech:
    """Keep one CPU voice per preparation service without competing for Whisper's GPU; e.g. no sentence is sent to a speech API."""

    profile = PROFILE
    batch_size = 8

    def __init__(self, root: Path, *, language: str, config=None, slowdown: float = listening_voices.SLOWDOWN) -> None:
        """Store assets beside the catalog; e.g. a custom output root has its own durable speech cache."""

        self._root, self.slowdown = root, slowdown
        self._model = None
        self.config = config or listening_voices.Config()
        self._voice, self._base, self._files, self.profile = VOICE, _BASE, _FILES, PROFILE
        if language != "nl":
            catalog = piper_catalog()
            if (voice := catalog["voices"].get(language)) is None:
                name = language_pairs.language_name(language, i18n.language())
                raise ValueError(i18n.tr('No bundled Piper voice for {language}. Choose another engine in Configure voices.', language=name))
            rev = catalog["revision"]
            self._voice, self._files = voice["voice"], voice["files"]
            self._base = f"https://huggingface.co/rhasspy/piper-voices/resolve/{rev}/{voice['directory']}"
            self.profile = f"piper-{PIPER_VERSION}:{self._voice}:{rev}:{_RECIPE}"
        if (self.config.pace, self.config.volume) != (1, 1):
            self.profile += ":" + self.config.identity()

    def _load(self, report) -> None:
        """Download only missing or corrupt pinned assets, then load offline; e.g. later app starts need no network for speech."""

        if self._model is not None:
            return
        if importlib.util.find_spec("piper") is None:
            raise RuntimeError(i18n.tr('Piper is an optional engine. Install the Piper extra or choose a cloud voice.'))

        directory = self._root / "voices" / self._voice
        directory.mkdir(parents=True, exist_ok=True)
        for name, (algorithm, expected) in self._files.items():
            target = directory / name
            if target.is_file() and digest(target, algorithm) == expected:
                continue
            _checkpoint()
            report(i18n.tr('Downloading verified Piper voice (first use only)…'))
            temp = target.with_name(name + f".{uuid.uuid4().hex}.part")
            received = 0
            responded = False
            try:
                with urllib.request.urlopen(f"{self._base}/{name}", timeout=60) as response, temp.open("wb") as output:
                    responded = True
                    while block := response.read(1024 * 1024):
                        received += len(block)
                        _checkpoint()
                        output.write(block)
                if digest(temp, algorithm) != expected:
                    raise ValueError(f"Piper voice integrity check failed: {name}")
                temp.replace(target)
            finally:
                resource_usage.record(
                    resource_usage.Kind.MODEL, "Hugging Face", self._voice,
                    attempts=1, responses=int(responded), received=received,
                )
                temp.unlink(missing_ok=True)
        self._model = directory / f"{self._voice}.onnx"

    def render(self, text: str, paths: dict[str, Path], report) -> None:
        """Serialize CPU synthesis and atomically publish each speed; e.g. cancelling slow speech never damages the normal recording."""

        self.render_many([(text, paths)], report)

    def render_many(self, jobs: list[tuple[str, dict[str, Path]]], report) -> None:
        """Load one voice in an isolated native worker per batch; e.g. a phonemizer exit cannot close the library application."""

        manifest = self._root / f"synthesis-{uuid.uuid4().hex}.json"
        with synthesis("piper"):
            self._render_worker(jobs, report, manifest)

    def _render_worker(self, jobs, report, manifest: Path) -> None:
        """Isolate native phonemization and always remove its manifest; e.g. a cancelled worker leaves no sentence text behind."""

        try:
            self._load(report)
            document = {"model": str(self._model.resolve()), "pace": self.config.pace, "volume": self.config.volume,
                        "slowdown": self.slowdown, "jobs": [
                {"text": text, "paths": {speed: str(path.resolve()) for speed, path in paths.items()}} for text, paths in jobs]}
            manifest.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            python = Path(sys.executable)
            if python.name.lower() == "pythonw.exe":
                python = python.with_name("python.exe")
            boot = "import sys; sys.path.insert(0,sys.argv[1]); from lexifluent.listening_synth import main; main(sys.argv[2])"
            report(i18n.tr('Preparing listening audio…'))
            def relay(line: str) -> str:
                """Use Piper's job boundary after the preceding WAVs were validated and published."""
                if isinstance(report, AudioProgress) and (match := re.fullmatch(r'Preparing Piper speech (\d+)/(\d+)', line)):
                    idx, size = map(int, match.groups())
                    if 1 <= idx <= size == len(jobs):
                        report.recording(idx)
                return line

            result = proc.run([python, "-c", boot, str(cfg.PROJECT_DIR), str(manifest.resolve())],
                              capture_stdout=True, stream_stdout=True, check=False, timeout=90, output_filter=relay)
            if result.returncode:
                raise RuntimeError("Piper speech synthesis failed: " + (result.stdout or "native worker exited")[-1400:])
        except subprocess.TimeoutExpired:
            raise TimeoutError("Piper speech synthesis timed out. Try Read aloud again.") from None
        finally:
            manifest.unlink(missing_ok=True)


class AudioCache:
    """Materialize approved sentence audio before sessions or stock are published; e.g. failed TTS leaves paid text reusable."""

    def __init__(self, db, speech=None) -> None:
        """Allow deterministic speech fixtures; e.g. tests verify readiness without a model download."""

        self._db = db
        self._speech = speech

    def prepare(self, questions: list[dict], report, *, preset=None) -> None:
        """Repair absent audio by content identity without regenerating text; e.g. two rounds reusing a sentence reuse its recordings."""

        if preset is None:
            presets = listening_voices.read(self._db).dictation_presets()
        else:
            presets = [preset]
        for row in presets:
            _checkpoint()
            report(i18n.tr('Preparing voice: ') + row.name)
            try:
                self._prepare_voice(self.engine(row.config), questions, report)
            except RuntimeError as exc:
                raise RuntimeError(f"{row.name}: {exc}") from exc

    def engine(self, config):
        """Resolve a preset through the cache's speech strategy; e.g. offline fixtures exercise the same UI and readiness paths."""

        return self._speech or listening_voices.speech(self._db, config)

    def ready(self, questions: list[dict]) -> bool:
        """Require both speeds for every enabled preset; e.g. a new character warms existing text instead of spending generation tokens."""

        try:
            profiles = {self.engine(row.config).profile for row in listening_voices.read(self._db).dictation_presets()}
            return all((audio := self._db.listening.audio(row['id'], profile)) and self._db.listening.audio_valid(audio)
                       for row in questions for profile in profiles)
        except (ValueError, OSError):
            return False

    def _prepare_voice(self, engine, questions: list[dict], report) -> None:
        """Cache each enabled sound independently; e.g. adding a conversational voice reuses Piper and already approved sentence text."""

        texts = {row['id']: json.loads(row['body_json'])['learning_text'] for row in questions}
        assets = Recordings(self._db).prepare(engine, list(texts.values()), report)
        self._db.listening.link({qid: assets[text] for qid, text in texts.items()})


class AudioProgress:
    """Separate the current recording from completed clips, e.g. recording 5 at 40%."""

    def __init__(self, report, done: int, total: int) -> None:
        """Carry verified clips across batches, e.g. Piper starts batch two at 8/10."""
        self._report, self._base, self._total = report, done, total
        self._done = done
        self(i18n.tr('Preparing listening audio…'))

    def recording(self, idx: int) -> None:
        """Count only earlier jobs, e.g. the first slow take is still part of word one."""
        self._done = self._base + idx - 1
        self._report(i18n.tr('Recording {current}/{total} · {percent}% complete',
                             current=self._done + 1, total=self._total, percent=self._percent))

    @property
    def _percent(self) -> int:
        """Floor the completion ratio so unfinished clips never round up to 100%."""
        return 100 * self._done // self._total

    def __call__(self, message: str) -> None:
        """Keep the completed count visible during other stages, e.g. loading a voice."""
        self._report(f"{message} · {self._done}/{self._total} · {self._percent}%")


class Recordings:
    """Own content-addressed speech independently from question persistence; e.g. dictation and long narration share integrity checks and synthesis ownership."""

    def __init__(self, db) -> None:
        """Bind one catalog's asset paths; e.g. changing the output root retains independent recording metadata."""

        self._db = db

    @staticmethod
    def key(profile: str, text: str) -> str:
        """Identify exact text and audible settings; e.g. renaming a narrator does not synthesize another clip."""

        return hashlib.sha256((profile + '\0' + text).encode('utf-8')).hexdigest()

    def prepare(self, engine, texts: list[str], report) -> dict[str, str]:
        """Coalesce concurrent repair and narration work; e.g. a foreground retry rechecks stock after waiting for background synthesis."""

        assets = {}
        unique = dict.fromkeys(texts)
        for group in batched(unique, getattr(engine, "batch_size", PiperSpeech.batch_size)):
            progress = AudioProgress(report, len(assets), len(unique))
            with cache_writes(engine.profile):
                assets.update(self._prepare(engine, group, progress))
        if assets:
            AudioProgress(report, len(assets), len(unique))
        return assets

    def _prepare(self, engine, texts, report) -> dict[str, str]:
        """Batch only missing files and publish after validation; e.g. one broken speed reuses its intact counterpart."""

        jobs, prepared = {}, []
        result = {text: self.key(engine.profile, text) for text in texts}
        for text, key in result.items():
            cached = self._db.listening.asset(key)
            if cached and self._db.listening.audio_valid(cached, engine.slowdown):
                continue
            paths = self._db.listening.paths(key, engine.slowdown)
            # The stored hash describes the last slowdown used. Returning to 1.6 can reuse its earlier file.
            published = json.loads(cached["settings_json"]).get("slowdown", engine.slowdown) if cached else None
            hashed = {"normal": cached is not None, "slow": published == engine.slowdown}
            missing = {}
            for speed, path in paths.items():
                try:
                    duration(path)
                    # Previously published hashes also detect plausible but changed WAVs.
                    if hashed[speed] and digest(path) != cached[f"{speed}_sha256"]:
                        missing[speed] = path
                except (OSError, EOFError, ValueError, wave.Error):
                    missing[speed] = path
            if missing:
                jobs[key] = (text, missing)
            prepared.append((key, paths))
        if jobs:
            engine.render_many(list(jobs.values()), report)
        for key, paths in prepared:
            settings = engine.config.model_dump(mode="json") if hasattr(engine, "config") else {}
            self._db.listening.store_asset(key, engine.profile, paths, settings=settings | {"slowdown": engine.slowdown})
        return result
