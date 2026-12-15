"""Local Whisper execution and model-cache validation.

Example: `whisper_local.run_whisper(audio, srt, subs_dir, paths, args)`.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

from lexifluent import cfg
from lexifluent import i18n
from lexifluent import pipeline_progress as progress
from lexifluent import proc
from lexifluent import srt
from lexifluent import whisper_gaps
from lexifluent import yield_files


MISSING = "Local Whisper for {device} is not installed."
INSTALL = "install-whisper.cmd" if os.name == "nt" else "./install.sh --whisper"
_PROGRESS_LINE = re.compile(r"Whisper (?P<unit>frames|iB) (?P<done>\d+)/(?P<total>\d+)")


def _report_progress(line: str, stage: progress.Stage) -> str:
    """Forward this Whisper run's measured progress, e.g. frames decoded, and keep its trace line."""
    match = _PROGRESS_LINE.fullmatch(line)
    if not match:
        return line
    done, total = int(match["done"]), int(match["total"])
    if not total or done > total:
        return line
    fraction = done / total
    if match["unit"] == "iB":
        label = i18n.tr('Model download · {value:.0%}', value=fraction)
        progress.emit(stage, 0.0, label)
    else:
        label = i18n.tr('{label} · {value:.0%}', label=i18n.tr(progress.stage_label(stage)), value=fraction)
        progress.emit(stage, fraction, label)
    return line


def missing(error: str) -> bool:
    """Recognize the CLI diagnostic inside a stored failure, e.g. after a restart."""

    return any(MISSING.format(device=device) in error for device in ("CPU", "CUDA"))


def run_whisper(
    audio_path: Path,
    srt_path: Path,
    subs_dir: Path,
    paths: dict[str, Path],
    args: argparse.Namespace,
    *,
    stage: progress.Stage = progress.Stage.TRANSCRIBING,
    task: str | None = None,
    language: str | None = None,
    model: str | None = None,
) -> None:
    """Run the Whisper CLI and move the generated SRT to its final path.

    Example: `run_whisper(audio, sidecar_srt, subs_dir, paths, args)`.
    """

    task = task or args.task
    language = args.language if language is None else language
    model = model or args.model
    progress.emit(stage, 0.0, i18n.tr('Loading Whisper'))
    remove_invalid_whisper_model_cache(paths, model)
    if not model_path(model).is_file():
        mb = round(model_bytes(model) / 1_000_000)  # Decimal megabytes.
        print(f"Whisper will download {model} (about {mb} MB) to {whisper_cache_root()}.", flush=True)

    whisper_cmd: list[str | os.PathLike[str]] = [
        paths["whisper"],
        audio_path,
        "--model",
        model,
        "--task",
        task,
        "--output_format",
        "srt",
        "--device",
        args.device,
        "--fp16",
        "True" if args.device == "cuda" else "False",
        "--condition_on_previous_text",
        "False",
        "--word_timestamps",
        "True",
        "--hallucination_silence_threshold",
        "2",
    ]

    if language and language != "auto":
        whisper_cmd += ["--language", language]

    with tempfile.TemporaryDirectory(prefix="whisper-", dir=subs_dir) as tmp_dir:
        tmp_output_dir = Path(tmp_dir)
        whisper_cmd += ["--output_dir", tmp_output_dir]
        if os.environ.get(progress.ENV_VIDEO_ID):
            # Whisper's non-verbose mode enables frame counts. A newline flushes each
            # tqdm update to the pipe before the next decode window has to finish.
            env = {
                "TQDM_BAR_FORMAT": "Whisper {unit} {n}/{total}\n",
                "TQDM_MININTERVAL": "0.5",
                "TQDM_MINITERS": "1",
            }
            proc.run(
                [*whisper_cmd, "--verbose", "False"],
                env_overrides=env,
                output_filter=lambda line: _report_progress(line, stage),
            )
        else:
            proc.run(whisper_cmd)

        generated_srt = tmp_output_dir / f"{audio_path.stem}.srt"
        if issue := srt.file_issue(generated_srt):
            raise RuntimeError(f"Whisper finished, but its subtitles {issue}: {generated_srt}")

        progress.emit(stage, 1.0, i18n.tr('Checking audio gaps'))
        whisper_gaps.recover(generated_srt, whisper_cmd, args)
        yield_files.atomic_copy(generated_srt, srt_path)


def whisper_cache_root() -> Path:
    """Return the cache directory used by OpenAI Whisper model downloads.

    Example: `whisper_cache_root() / "model.pt"`.
    """

    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "whisper"


def model_path(model: str) -> Path:
    """Map a supported choice to its shared checkpoint, e.g. turbo uses large-v3-turbo.pt."""

    if model not in cfg.MODEL_CHOICES:
        raise ValueError(f"Unknown Whisper model: {model}")
    stem = "large-v3-turbo" if model == "turbo" else cfg.WHISPER_ALIASES.get(model, model)
    return whisper_cache_root() / f"{stem}.pt"


def model_bytes(model: str) -> int:
    """Estimate the download before Whisper is installed, e.g. for the large alias."""

    return cfg.WHISPER_BYTES[cfg.WHISPER_ALIASES.get(model, model)]


def whisper_model_url(paths: dict[str, Path], model: str) -> str | None:
    """Ask the installed Whisper package for the download URL of a model.

    Example: `whisper_model_url(paths, "turbo")`.
    """

    result = subprocess.run(
        [
            str(paths["python"]),
            "-c",
            "import sys, whisper; print(whisper._MODELS[sys.argv[1]])",
            model,
        ],
        **proc.child_process_kwargs(),
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def sha256_file(path: Path) -> str:
    """Stream a file through SHA-256 without loading large model files at once.

    Example: `sha256_file(cache_path)`.
    """

    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def remove_invalid_whisper_model_cache(paths: dict[str, Path], model: str) -> None:
    """Delete empty or hash-mismatched Whisper model cache files before running.

    Example: `remove_invalid_whisper_model_cache(paths, "turbo")`.
    """

    url = whisper_model_url(paths, model)
    if not url:
        return

    url_parts = url.rstrip("/").split("/")
    if len(url_parts) < 2:
        return

    expected_sha256 = url_parts[-2].casefold()
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        return

    cache_path = whisper_cache_root() / url_parts[-1]
    if not cache_path.exists():
        return

    if cache_path.stat().st_size == 0:
        cache_path.unlink()
        print(f"Removed empty Whisper model cache file: {cache_path}")
        return

    actual_sha256 = sha256_file(cache_path).casefold()
    if actual_sha256 != expected_sha256:
        cache_path.unlink()
        print(f"Removed corrupt Whisper model cache file: {cache_path}")
