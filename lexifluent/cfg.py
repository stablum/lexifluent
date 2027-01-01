"""Central defaults shared by the subtitle pipeline modules.

Example: `cfg.DEFAULT_OUTPUT_DIR` points at the normal yield root.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import lexifluent

PROJECT_DIR = Path(__file__).resolve().parent.parent
APP_LOGO = PROJECT_DIR / "logo.png"
LAUNCHER_ICON = PROJECT_DIR / "logo-256.png"
WINDOWS_ICON = APP_LOGO.with_suffix(".ico")
CLI_SCRIPT = PROJECT_DIR / "lexifluent_cli.py"
# Content-Length in bytes for the checkpoints in the locked openai-whisper release.
WHISPER_BYTES = {
    "tiny": 75_572_083,
    "base": 145_262_807,
    "small": 483_617_219,
    "medium": 1_528_008_539,
    "large-v2": 3_086_999_982,
    "large-v3": 3_087_371_615,
    "turbo": 1_617_941_637,
}
WHISPER_ALIASES = {"large": "large-v3"}
MODEL_CHOICES = (*WHISPER_BYTES, *WHISPER_ALIASES)
DEFAULT_OUTPUT_DIR = Path.home() / "Videos" / lexifluent.APP_NAME
# Libraries from before the rename stay here because their catalogs store absolute media paths.
LEGACY_OUTPUT_DIR = DEFAULT_OUTPUT_DIR.with_name("yt-whisper-subs")
OUTPUT_SCRATCH_DIR_NAME = ".tmp"
DEFAULT_OPENAI_ENV_FILE = PROJECT_DIR / ".env"
DEFAULT_WHISPER_MODEL = "turbo"
DEFAULT_OPENAI_TRANSLATION_MODEL = "gpt-6-luna"
DEFAULT_OPENAI_TRANSLATION_REASONING = "medium"
DEFAULT_TRANSCRIPTION_REVIEW = True
DEFAULT_PRACTICE_MODEL = "gpt-6-luna"
DEFAULT_PRACTICE_REASONING = "medium"
DEFAULT_OPENAI_TIMEOUT = 900.0
DEFAULT_OPENAI_MAX_RETRIES = 3
DEFAULT_OPENAI_RETRY_INITIAL_DELAY = 5.0
GPT_5_MINI_REASONING_EFFORTS = ("minimal", "low", "medium", "high")
GPT_6_LUNA_REASONING_EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")
DEFAULT_OPENAI_TRANSLATION_CHUNK_CUES = 120
DEFAULT_OPENAI_TRANSLATION_CONTEXT_CUES = 3
DEFAULT_CHAPTER_MINUTES = 4.0
DEFAULT_DUAL_SUB_PRIMARY_COLOR = "#FFE066"
DEFAULT_DUAL_SUB_SECONDARY_COLOR = "#66D9EF"
DEFAULT_DUAL_SUB_PRIMARY_POS = 100
DEFAULT_DUAL_SUB_SECONDARY_POS = 8
DEFAULT_DUAL_SUB_FONT_SIZE = 80
DEFAULT_DUAL_SUB_PRIMARY_FONT_SCALE = 0.45
DEFAULT_DOWNLOAD_PROGRESS_DELTA = 1.0
DEFAULT_VIDEO_RESOLUTION = 720
DEFAULT_ALLOW_HIGHER_RESOLUTION = True
VIDEO_RESOLUTIONS = (0, 360, 480, 720, 1080, 1440, 2160, 4320)
DEFAULT_LIBRARY_CHECK_HOURS = 12.0
DEFAULT_LIBRARY_MINIMIZE_TO_TRAY = True
DEFAULT_LIBRARY_METADATA_PACE_SECONDS = 60
DEFAULT_LIBRARY_METADATA_IDLE_SECONDS = 15 * 60
DEFAULT_LIBRARY_METADATA_RETRY_HOURS = 24.0
DEFAULT_LIBRARY_LIVE_RECHECK_SECONDS = 15 * 60
DEFAULT_LIBRARY_CHANNEL_RECENT_LIMIT = 50
MAX_LIBRARY_CHANNEL_RECENT_LIMIT = 500
DEFAULT_LIBRARY_TRACE_LINES = 5000
DEFAULT_PLAYBACK_PROGRESS_SECONDS = 5.0
MPV_SPEED_PERCENT_RANGE = (25, 200)
DEFAULT_MPV_SEEK_SECONDS = 1.5
MPV_SEEK_SECONDS_RANGE = (0.05, 3600.0)
DEFAULT_LIBRARY_WATCHED_PERCENT = 95.0
DEFAULT_PLAYBACK_IPC_TIMEOUT_SECONDS = 10.0
DEFAULT_COMPACT_GAP = 0.9
DEFAULT_COMPACT_MAX_DURATION = 9.0
DEFAULT_COMPACT_MAX_CHARS = 180
DEFAULT_COMPACT_MAX_CPS = 25.0
DEFAULT_COMPACT_LINE_WIDTH = 50
DEFAULT_SUBTITLE_GAP_EXTENSION = 5.0
DEFAULT_COMPACT_SOFT_PERIODS = "reference"
DEFAULT_SUBPROCESS_SILENCE_SECONDS = 60.0
AUDIO_FORMAT_CHOICES = ("opus", "m4a", "mp3")
MEDIA_SUFFIXES = (".mkv", ".mp4", ".webm")
YT_DLP_JS_RUNTIMES = ("deno", "node")


def venv_dir() -> Path:
    """Resolve the managed environment, e.g. a custom UV_PROJECT_ENVIRONMENT."""

    return PROJECT_DIR / os.environ.get("UV_PROJECT_ENVIRONMENT", ".venv")


def install_receipt() -> Path:
    """Locate engine choices outside the environment so they survive a rebuild."""

    env = venv_dir()
    return env.with_name(f"{env.name.removeprefix('.')}.install-options.json")


def whisper_device() -> str:
    """Match CPU-only installations without importing torch, e.g. during CLI startup."""

    try:
        options = json.loads(install_receipt().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "cuda"
    return "cpu" if isinstance(options, dict) and options.get("whisper") == "cpu" else "cuda"


def default_output_dir() -> Path:
    """Reuse this machine's library root or choose a writable one, e.g. when Windows protects Videos."""

    local_app_data = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None
    app_data = Path(local_app_data) / lexifluent.APP_NAME / "data" if local_app_data else None
    for root in (app_data, LEGACY_OUTPUT_DIR, DEFAULT_OUTPUT_DIR):
        if root and root.is_dir():
            return root
    if app_data:
        try:
            DEFAULT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        except (PermissionError, FileNotFoundError):
            # Windows Controlled Folder Access can report a blocked creation as a missing path.
            app_data.mkdir(parents=True, exist_ok=True)
            return app_data
    return DEFAULT_OUTPUT_DIR


def resolve_output_dir(out_dir: str | None) -> Path:
    """Resolve the configured output root or the default yield root.

    Example: `resolve_output_dir(args.out_dir)`.
    """

    if out_dir:
        return Path(out_dir).expanduser().resolve()
    return default_output_dir().resolve()


def output_scratch_dir(out_dir: Path) -> Path:
    """Locate transient tool files under the configured output root.

    Example: `output_scratch_dir(Path("D:/Videos"))` returns `D:/Videos/.tmp`.
    """

    return out_dir / OUTPUT_SCRATCH_DIR_NAME
