"""YouTube ID naming, cache lookup, migration, and yt-dlp download logic.

Example: `youtube.latest_downloaded_video(video_dir, url)`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
from enum import StrEnum
from pathlib import Path
from urllib.parse import parse_qs
from urllib.parse import urlparse

from lexifluent import cfg
from lexifluent import proc
from lexifluent import resource_usage as resources
from lexifluent import youtube_schedule

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
INTERMEDIATE_FORMAT_RE = re.compile(r"\.f\d+\.(?:m4a|mkv|mp4|webm)$", re.IGNORECASE)
YOUTUBE_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_METER_MARK = "\t__lexifluent_transfer__\t"
_METER_TEMPLATE = (
    "download:[download] %(progress._default_template)s" + _METER_MARK
    + "%(progress.filename)j\t%(progress.downloaded_bytes)s\t%(progress.status)s"
)


class DownloadMeter:
    """Estimate new media bytes from yt-dlp counters, subtracting already-held partial files."""

    def __init__(self, directories: tuple[Path, ...], video_id: str | None, *, force: bool) -> None:
        """Snapshot relevant paths before one attempt, for example when resuming an Opus track."""

        self._existing: dict[str, int] = {}
        self._seen: dict[str, int] = {}
        self._pending = 0
        self._last_save = time.monotonic()
        if not force:
            for directory in directories:
                for path in directory.glob(f"{video_id or '*'}.*"):
                    if path.suffix not in (*cfg.MEDIA_SUFFIXES, ".part", ".m4a"):
                        continue
                    try:
                        name = path.name.removesuffix(".part")
                        self._existing[name] = max(path.stat().st_size, self._existing.get(name, 0))
                    except OSError:
                        continue

    def filter(self, line: str) -> str:
        """Remove machine fields and retain the human progress line and any appended error."""

        display, mark, fields = line.partition(_METER_MARK)
        if not mark:
            return line
        raw_name, _, rest = fields.partition("\t")
        raw_count, _, status = rest.partition("\t")
        try:
            name = Path(json.loads(raw_name)).name
            count = int(raw_count)
        except (ValueError, TypeError):
            count, name = 0, ""
        if name and count > 0:
            before = self._seen.get(name)
            if before is None:
                prior = self._existing.get(name, 0)
                before = prior if prior <= count else 0
            self._pending += max(0, count - before)
            self._seen[name] = max(count, before)
            if status.startswith("finished") or time.monotonic() - self._last_save >= 5:
                self.flush()
        error = status.casefold().find("error:")
        return display if error < 0 else f"{display} {status[error:]}"

    def flush(self) -> None:
        """Publish progress in batches so an interruption keeps earlier measured bytes."""

        if self._pending:
            resources.record(resources.Kind.MEDIA, "YouTube", received=self._pending)
            self._pending = 0
        self._last_save = time.monotonic()


class DownloadMode(StrEnum):
    """Choose one yt-dlp player and transport per attempt.

    Example: `DownloadMode.HLS` reuses the default client's working manifests.
    """

    DEFAULT = "default formats"
    EMBEDDED = "embedded player"
    HLS = "default-client HLS"
    SAFARI = "web_safari HLS"

    @classmethod
    def for_video(cls, video_id: str | None, cookies: str | None) -> DownloadMode:
        """Start signed-out YouTube videos on the embedded player, e.g. a pasted watch URL."""

        return cls.EMBEDDED if video_id and not cookies else cls.DEFAULT

    def fallback(self, error: str, *, media: bool) -> DownloadMode | None:
        """Try regular formats before HLS, e.g. when the embed only returns storyboards."""

        message = error.casefold().replace("’", "'")
        missing = any(phrase in message for phrase in (
            "requested format is not available", "no video formats found", "no formats found",
            "only images are available", "no suitable format",
        ))
        if self is DownloadMode.EMBEDDED:
            disabled = any(phrase in message for phrase in (
                "embedding disabled", "embedding is disabled", "embedding has been disabled",
                "not available for embedding", "not embeddable", "playback on other websites",
                "playback on other sites", "embedded mode", "op andere websites", "auf anderen websites",
                "sur d'autres sites", "su altri siti", "en otros sitios",
            ))
            if disabled or missing:
                return DownloadMode.DEFAULT
        if media and (missing or "http error 403" in message) and self is not DownloadMode.SAFARI:
            return DownloadMode.SAFARI if self is DownloadMode.HLS else DownloadMode.HLS
        return None

    def command_args(self, language: str | None = None) -> list[str]:
        """Prefer HLS for both tracks without replacing the user's selector.

        Example: an HLS video must not be paired with rejected HTTPS audio.
        """

        args = []
        if self in (DownloadMode.HLS, DownloadMode.SAFARI):
            args.extend(("--format-sort-force", "--format-sort", "proto:m3u8"))
        clients = {DownloadMode.EMBEDDED: "web_embedded", DownloadMode.SAFARI: "web_safari"}
        options = [f"player_client={clients[self]}"] if self in clients else []
        if locale := metadata_locale(language):
            options.append(f"lang={locale}")
        if options:
            args.extend(("--extractor-args", "youtube:" + ";".join(options)))
        return args


class PlayerRequest:
    """Share player selection and pacing across attempts, e.g. a desktop lookup or a CLI download."""

    def __init__(
        self, video_id: str | None, cookies: str | None, schedule: youtube_schedule.Schedule | None,
        *, metadata: bool = False,
    ) -> None:
        """Keep retries distinct, e.g. a background lookup cannot consume the download's fallback."""

        self._schedule = schedule
        self._media = bool(video_id) and not metadata
        self._mode = DownloadMode.for_video(video_id, cookies)
        self._key = None
        if self._mode is DownloadMode.EMBEDDED:
            kind = "metadata" if metadata else "download"
            self._key = hashlib.sha256(f"{kind}:{video_id}".encode()).digest()

    def start(self) -> DownloadMode:
        """Claim a pending regular-player retry only after the pause, e.g. after a restart."""

        if self._schedule and self._schedule.wait(embedded=self._key):
            self._mode = DownloadMode.DEFAULT
            self._key = None
        return self._mode

    def retry(self, error: str) -> DownloadMode | None:
        """Honor refusals before transport retries, e.g. a bot check followed by a format error."""

        if self._schedule:
            self._schedule.check_error(error, embedded=self._key)
        elif youtube_schedule.robot_check(error) or youtube_schedule.rate_limit(error):
            return None
        if mode := self._mode.fallback(error, media=self._media):
            self._mode = mode
            self._key = None
            return mode
        return None


# yt-dlp rejects unsupported YouTube locales, even for flat channel listings.
_YOUTUBE_LANGS = frozenset("""
af az id ms bs ca cs da de et en es eu fil fr gl hr zu is it sw lv lt hu nl no
uz pl pt ro sq sk sl fi sv vi tr be bg ky kk mk mn ru sr uk el hy iw ur ar fa
ne mr hi as bn pa gu or ta te kn ml si th lo my ka am km zh-CN zh-HK ja ko
""".split())


def metadata_locale(language: str | None) -> str | None:
    """Map speech codes to YouTube preferences, e.g. Hebrew uses iw."""

    locale = {"he": "iw", "zh": "zh-CN", "yue": "zh-HK", "tl": "fil", "nn": "no"}.get(language, language)
    return locale if locale in _YOUTUBE_LANGS else None


def session_args(cookies: str | None) -> list[str]:
    """Keep guest sessions independent of external yt-dlp settings, e.g. a personal cookie file."""

    return ["--cookies-from-browser", cookies] if cookies else ["--ignore-config"]


def yt_dlp_js_runtime_args() -> list[str]:
    """Let yt-dlp choose a supported version, e.g. fall back to Node when Deno is too old.

    Example: an installed Node returns `["--js-runtimes", "node"]`.
    """

    args = []
    for name in cfg.YT_DLP_JS_RUNTIMES:
        if shutil.which(name):
            args.extend(("--js-runtimes", name))
    return args


def clean_output_line(line: str) -> str:
    """Strip terminal control sequences from yt-dlp output lines.

    Example: `clean_output_line(raw_line)`.
    """

    return ANSI_ESCAPE_RE.sub("", line).strip().strip('"')


def normalize_youtube_video_id(value: str | None) -> str | None:
    """Validate a potential 11-character YouTube video ID.

    Example: `normalize_youtube_video_id("dQw4w9WgXcQ")`.
    """

    if not value:
        return None

    candidate = value.strip().strip("/")
    if YOUTUBE_VIDEO_ID_RE.fullmatch(candidate):
        return candidate
    return None


def single_video_id(value: str) -> str | None:
    """Accept an ID or a pasted YouTube link, e.g. youtu.be links without a scheme."""

    raw = value.strip()
    if YOUTUBE_VIDEO_ID_RE.fullmatch(raw):
        return raw
    if "://" not in raw:
        raw = f"https://{raw}"
    try:
        if urlparse(raw).scheme in {"http", "https"}:
            return youtube_video_id(raw)
    except ValueError:
        pass  # Malformed host in pasted text.
    return None


def youtube_video_id(url: str) -> str | None:
    """Extract the canonical YouTube video ID from supported URL shapes.

    Example: `youtube_video_id("https://youtu.be/dQw4w9WgXcQ")`.
    """

    parsed = urlparse(url)
    host = parsed.netloc.casefold().removeprefix("www.")

    path_parts = [part for part in parsed.path.split("/") if part]
    if host == "youtu.be":
        return normalize_youtube_video_id(path_parts[0] if path_parts else None)

    youtube_hosts = {
        "youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
    }
    if host not in youtube_hosts:
        return None

    query_video_ids = parse_qs(parsed.query).get("v", [])
    query_video_id = normalize_youtube_video_id(query_video_ids[0] if query_video_ids else None)
    if query_video_id:
        return query_video_id

    if len(path_parts) >= 2 and path_parts[0] in {"embed", "live", "shorts", "v"}:
        return normalize_youtube_video_id(path_parts[1])

    return None


def watch_url(video_id: str) -> str:
    """Build the canonical link for a known ID, e.g. for metadata lookups and the details panel."""

    return f"https://www.youtube.com/watch?v={video_id}"


def youtube_id_matches_video_file(path: Path, video_id: str) -> bool:
    """Check canonical and old title-with-ID cache filename forms.

    Example: `youtube_id_matches_video_file(path, video_id)`.
    """

    return path.stem == video_id or path.stem.endswith(f"[{video_id}]")


def video_id_from_filename(path: Path) -> str | None:
    """Recover a YouTube ID from canonical or old title-based media names.

    Example: `video_id_from_filename(Path("Title [dQw4w9WgXcQ].mkv"))`.
    """

    canonical_id = normalize_youtube_video_id(path.stem)
    if canonical_id:
        return canonical_id
    legacy_match = re.search(r"\[([A-Za-z0-9_-]{11})\]$", path.stem)
    return normalize_youtube_video_id(legacy_match.group(1) if legacy_match else None)


def canonicalize_youtube_video_filename(video_path: Path, video_id: str) -> Path:
    """Rename legacy title-based video yields to the ID-only convention.

    Example: `canonicalize_youtube_video_filename(path, "abc123abc12")`.
    """

    if video_path.stem == video_id:
        return video_path.resolve()

    target_path = video_path.with_name(f"{video_id}{video_path.suffix}")
    if target_path.exists() and target_path.resolve() != video_path.resolve():
        print(f"Using existing video-id video filename instead of legacy title filename: {target_path}")
        return target_path.resolve()

    video_path.replace(target_path)
    print(f"Renamed video to video-id filename: {target_path}")
    return target_path.resolve()


def legacy_youtube_named_files(directory: Path, video_id: str, suffix: str) -> list[Path]:
    """Find old title-derived yields for one YouTube ID and suffix.

    Example: `legacy_youtube_named_files(video_dir, video_id, ".mkv")`.
    """

    if not directory.exists():
        return []
    canonical_name = f"{video_id}{suffix}"
    return sorted(
        [
            path
            for path in directory.iterdir()
            if path.is_file()
            and path.name != canonical_name
            and path.name.endswith(f"[{video_id}]{suffix}")
        ],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )


def migrate_legacy_youtube_file(directory: Path, video_id: str, suffix: str, label: str) -> None:
    """Rename one matching legacy yield when no canonical target exists.

    Example: `migrate_legacy_youtube_file(video_dir, video_id, ".srt", "subtitle")`.
    """

    target_path = directory / f"{video_id}{suffix}"
    for legacy_path in legacy_youtube_named_files(directory, video_id, suffix):
        if target_path.exists():
            print(
                f"Leaving legacy {label} filename in place because the video-id filename already exists: "
                f"{legacy_path}"
            )
            continue

        target_path.parent.mkdir(parents=True, exist_ok=True)
        legacy_path.replace(target_path)
        print(f"Renamed legacy {label} to video-id filename: {target_path}")


def migrate_legacy_youtube_yields_to_video_id(
    video_id: str,
    video_dir: Path,
    audio_dir: Path,
    subs_dir: Path,
    *,
    reference: str | None,
) -> None:
    """Migrate every known sidecar/archive/audio yield to ID-only names.

    Example: `migrate_legacy_youtube_yields_to_video_id(video_id, videos, audio, subs, reference="fr")`.
    """

    for suffix in cfg.MEDIA_SUFFIXES:
        migrate_legacy_youtube_file(video_dir, video_id, suffix, "video")

    suffixes = [".srt", ".uncompact.srt", ".srt.stale", ".srt.transcription-review.pending.json"]
    if reference:
        suffixes.extend(f".{reference}{suffix}" for suffix in (".srt", ".uncompact.srt", ".srt.stale", ".partial.json"))
    for suffix in suffixes:
        migrate_legacy_youtube_file(video_dir, video_id, suffix, "video sidecar subtitle")
        migrate_legacy_youtube_file(subs_dir, video_id, suffix, "subtitle archive")

    for audio_format in cfg.AUDIO_FORMAT_CHOICES:
        migrate_legacy_youtube_file(audio_dir, video_id, f".{audio_format}", "audio")


def latest_downloaded_video(video_dir: Path, url: str) -> Path | None:
    """Return an exact YouTube-ID cache hit, never a newest-file guess.

    Example: `latest_downloaded_video(video_dir, url)`.
    """

    video_id = youtube_video_id(url)
    files = [
        path
        for path in video_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() in cfg.MEDIA_SUFFIXES
        and not path.name.endswith(".part")
        and not INTERMEDIATE_FORMAT_RE.search(path.name)
    ]

    if video_id:
        canonical_matches = [path for path in files if path.stem == video_id]
        if canonical_matches:
            return max(canonical_matches, key=lambda path: path.stat().st_mtime).resolve()

        legacy_matches = [path for path in files if youtube_id_matches_video_file(path, video_id)]
        if legacy_matches:
            return max(legacy_matches, key=lambda path: path.stat().st_mtime).resolve()

    return None


def download_command(
    url: str,
    video_dir: Path,
    metadata_dir: Path,
    paths: dict[str, Path],
    args: argparse.Namespace,
    *,
    mode: DownloadMode | None = None,
) -> list[str | os.PathLike[str]]:
    """Build the metadata-preserving yt-dlp command for one video.

    Example: `download_command(url, videos, metadata, paths, args)`.
    """

    template = video_dir / "%(id)s.%(ext)s"
    video_id = single_video_id(url)
    if mode is None:
        mode = DownloadMode.for_video(video_id, args.cookies_from_browser)
    scratch_dir = cfg.output_scratch_dir(video_dir.parent)
    cmd: list[str | os.PathLike[str]] = [
        paths["python"],
        "-m",
        "yt_dlp",
        *yt_dlp_js_runtime_args(),
        *youtube_schedule.EXTRACTOR_PACING,
        "--no-playlist",
        "--windows-filenames",
        "--part",
        "--progress",
        "--progress-delta",
        f"{args.download_progress_delta:g}",
        "--paths",
        f"temp:{scratch_dir}",
        "-f",
        args.video_format,
        "--merge-output-format",
        args.merge_output_format,
        "--write-info-json",
        "--embed-metadata",
        "--embed-info-json",
        "--print",
        "after_move:filepath",
        "-o",
        template,
        "-o",
        f"infojson:{metadata_dir / '%(id)s.%(ext)s'}",
    ]
    cmd.append("--force-overwrites" if args.force else "--continue")
    cmd += mode.command_args(getattr(args, "language", None))
    if args.cookies_from_browser or video_id:
        cmd += session_args(args.cookies_from_browser)
    if resources.enabled():
        cmd += ["--progress-template", _METER_TEMPLATE]
    cmd.append(url)
    return cmd


def _yt_dlp_error(lines: list[str], returncode: int) -> str:
    """Recover an error even when yt-dlp appends it to a progress record.

    Example: a carriage-return progress line ending in `ERROR: ...` keeps its cause.
    """

    last = ""
    for line in reversed(lines):
        idx = line.casefold().find("error:")
        if idx >= 0:
            error = line[idx:]
            if youtube_schedule.robot_check(error) or youtube_schedule.rate_limit(error):
                return error
            last = last or error
    if last:
        return last
    return f"yt-dlp failed with exit code {returncode}"


def _attempt(url: str, video_dir: Path, cmd: list[str | os.PathLike[str]], *, force: bool) -> Path | str:
    """Run one yt-dlp command and return the final video, or else its error, e.g. an HTTP 403."""

    meter = None
    if resources.enabled():
        directories = (cfg.output_scratch_dir(video_dir.parent), video_dir)
        meter = DownloadMeter(directories, youtube_video_id(url), force=force)
        resources.record(resources.Kind.MEDIA, "YouTube", attempts=1)
    try:
        output_filter = {"output_filter": meter.filter} if meter else {}
        result = proc.run(cmd, capture_stdout=True, stream_stdout=True, check=False, **output_filter)
    finally:
        if meter:
            meter.flush()
    lines = [cleaned for line in (result.stdout or "").splitlines() if (cleaned := clean_output_line(line))]
    existing_paths = [Path(line) for line in lines if Path(line).exists()]
    if existing_paths:
        return existing_paths[-1].resolve()

    fallback_path = latest_downloaded_video(video_dir, url)
    if fallback_path and (result.returncode == 0 or not force):
        if result.returncode != 0:
            print(f"yt-dlp exited with {result.returncode}, but found final video: {fallback_path}")
        return fallback_path

    if result.returncode == 0:
        raise RuntimeError("could not determine downloaded video path from yt-dlp output")
    return _yt_dlp_error(lines, result.returncode)


def download_video(
    url: str,
    video_dir: Path,
    metadata_dir: Path,
    paths: dict[str, Path],
    args: argparse.Namespace,
) -> Path:
    """Download a compressed source video with yt-dlp and return the final path.

    Example: `download_video(url, video_dir, metadata_dir, paths, args)`.
    """

    for directory in (video_dir, metadata_dir, cfg.output_scratch_dir(video_dir.parent)):
        directory.mkdir(parents=True, exist_ok=True)
    video_id = single_video_id(url)
    schedule = youtube_schedule.Schedule(video_dir.parent) if video_id else None
    request = PlayerRequest(video_id, args.cookies_from_browser, schedule)
    failures: list[str] = []
    while True:
        cmd = download_command(url, video_dir, metadata_dir, paths, args, mode=request.start())
        outcome = _attempt(url, video_dir, cmd, force=args.force)
        if isinstance(outcome, Path):
            if schedule:
                schedule.downloaded()
            return outcome
        failures.append(outcome)
        if not (mode := request.retry(outcome)):
            raise RuntimeError("; ".join(dict.fromkeys(failures)))
        print(f"YouTube media attempt failed: {outcome}; retrying with {mode.value}.")
