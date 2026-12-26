"""Inventory application-owned files by yield and language pair."""

from __future__ import annotations

import heapq
import os
import shutil
import stat
from collections import defaultdict
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from lexifluent import cfg
from lexifluent import language_pairs
from lexifluent import task_cancel
from lexifluent import whisper_local
from lexifluent import zonos_install


ALL_OUTPUT = "all-output"
STANDALONE = "standalone"
RUNTIMES = "runtimes"


class Bucket(StrEnum):
    """Keep distinct physical yields apart, including the two copies of playback subtitles."""

    VIDEO = "video"
    AUDIO = "audio"
    PRIMARY = "primary"
    TRANSLATED = "translated"
    SIDECARS = "sidecars"
    CHECKPOINTS = "checkpoints"
    CHAPTERS = "chapters"
    METADATA = "metadata"
    CATALOG = "catalog"
    BACKUPS = "backups"
    PRACTICE_AUDIO = "practice-audio"
    PIPER = "piper"
    LOGS = "logs"
    TEMP = "temp"
    OTHER = "other"
    ENVIRONMENT = "environment"
    WHISPER = "whisper"
    ZONOS = "zonos"


class Group(NamedTuple):
    """Show both file count and logical bytes for a single type of storage."""

    bucket: Bucket
    files: int
    size: int


class File(NamedTuple):
    """Carry one largest-file result with its exact byte size and location."""

    size: int
    path: Path
    bucket: Bucket


class Breakdown(NamedTuple):
    """Keep a bounded list of large files and complete yield totals for one scope."""

    groups: tuple[Group, ...]
    largest: tuple[File, ...]

    @property
    def size(self) -> int:
        """Return the size of all yields in this scope, including small categories."""

        return sum(group.size for group in self.groups)


class Snapshot(NamedTuple):
    """Combine file inventory and the free-space reading for the output drive."""

    scopes: dict[str, Breakdown]
    drive_total: int
    drive_free: int
    unreadable: int


_LARGEST = 20
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
_BY_DIR = {
    ".tmp": Bucket.TEMP,
    "audio": Bucket.AUDIO,
    "chapters": Bucket.CHAPTERS,
    "logs": Bucket.LOGS,
    "metadata": Bucket.METADATA,
    "local-subtitles": Bucket.SIDECARS,
}
_LIBRARY_DIRS = {"backups": Bucket.BACKUPS, "practice-audio": Bucket.PRACTICE_AUDIO}


def _storage_type(parts: tuple[str, ...], default_pair: language_pairs.LanguagePair) -> tuple[str, Bucket]:
    """Classify a path relative to the output root, for example a translated SRT archive."""

    pair, scope = default_pair, default_pair.key
    if len(parts) >= 3 and parts[0] == language_pairs.PAIR_DIR:
        try:
            profile = language_pairs.Profile.parse(parts[1])
        except ValueError:
            return scope, Bucket.OTHER
        pair, scope, parts = profile.pair, profile.key, parts[2:]
    elif len(parts) >= 3 and parts[0] == language_pairs.STANDALONE_DIR:
        scope, parts = STANDALONE, parts[2:]
    if len(parts) < 2:
        return scope, Bucket.OTHER
    folder, *tail = parts
    name = tail[-1].lower()
    if name.endswith((".part", ".tmp")):
        return scope, Bucket.TEMP
    if folder == "videos":
        if name.endswith(".srt"):
            return scope, Bucket.SIDECARS
        video_suffixes = cfg.MEDIA_SUFFIXES + (".mov", ".avi", ".m4v", ".flv", ".ts", ".wmv")
        return scope, Bucket.VIDEO if name.endswith(video_suffixes) else Bucket.OTHER
    if folder == "subtitles":
        if not name.endswith(".srt") or ".uncompact." in name:
            return scope, Bucket.CHECKPOINTS
        bucket = Bucket.TRANSLATED if name.endswith(f".{pair.reference}.srt") else Bucket.PRIMARY
        return scope, bucket
    if folder == "library":
        if tail[:2] == ["practice-audio", "voices"]:
            return scope, Bucket.PIPER
        return scope, _LIBRARY_DIRS.get(tail[0], Bucket.CATALOG)
    return scope, _BY_DIR.get(folder, Bucket.OTHER)


class _Inventory:
    """Accumulate complete totals while keeping only the largest rows in memory."""

    def __init__(self) -> None:
        """Start with no files and track skipped entries for partial scans."""

        self._totals: defaultdict[tuple[str, Bucket], tuple[int, int]] = defaultdict(lambda: (0, 0))
        self._largest: defaultdict[str, list[File]] = defaultdict(list)
        self.unreadable = 0

    def walk(self, root: Path, classify) -> None:
        """Scan without following symbolic links or directory junctions outside the chosen root."""

        pending = [root]
        control = task_cancel.current()
        while pending:
            if control:
                control.checkpoint()
            folder = pending.pop()
            try:
                with os.scandir(folder) as entries:
                    for idx, entry in enumerate(entries):
                        if control and idx % 256 == 0:
                            control.checkpoint()
                        try:
                            info = entry.stat(follow_symlinks=False)
                        except FileNotFoundError:
                            continue
                        except OSError:
                            self.unreadable += 1
                            continue
                        if getattr(info, "st_file_attributes", 0) & _REPARSE_POINT:
                            continue
                        path = Path(entry.path)
                        if stat.S_ISDIR(info.st_mode):
                            pending.append(path)
                        elif stat.S_ISREG(info.st_mode):
                            self._add(classify(path), path, info.st_size)
            except FileNotFoundError:
                continue
            except OSError:
                self.unreadable += 1

    def _add(self, key: tuple[str, Bucket], path: Path, size: int) -> None:
        """Count a file once per relevant scope, for example both German and all output."""

        scope, bucket = key
        scopes = (scope,) if scope == RUNTIMES else (scope, ALL_OUTPUT)
        for owner in scopes:
            n, total = self._totals[owner, bucket]
            self._totals[owner, bucket] = (n + 1, total + size)
            heap = self._largest[owner]
            item = File(size, path, bucket)
            if len(heap) < _LARGEST:
                heapq.heappush(heap, item)
            else:
                heapq.heappushpop(heap, item)

    def breakdowns(self) -> dict[str, Breakdown]:
        """Return exact category totals and a ranked list for each detected scope."""

        return {
            scope: Breakdown(
                tuple(sorted((Group(bucket, n, size) for (owner, bucket), (n, size) in self._totals.items()
                              if owner == scope), key=lambda group: group.size, reverse=True)),
                tuple(sorted(files, reverse=True)),
            )
            for scope, files in self._largest.items()
        }


def scan(root: Path, venv: Path | None) -> Snapshot:
    """Measure live output and optional local engines, for example before displaying Resources."""

    inventory = _Inventory()
    inventory.walk(root, lambda path: _storage_type(path.relative_to(root).parts, language_pairs.DEFAULT))
    for path, bucket in ((venv, Bucket.ENVIRONMENT), (whisper_local.whisper_cache_root(), Bucket.WHISPER),
                         (zonos_install.root(), Bucket.ZONOS), (zonos_install.model_cache(), Bucket.ZONOS)):
        if path is not None and not path.is_relative_to(root):
            inventory.walk(path, lambda _path: (RUNTIMES, bucket))
    try:
        total, _used, free = shutil.disk_usage(root)
    except OSError:
        total, free = 0, 0
    return Snapshot(inventory.breakdowns(), total, free, inventory.unreadable)
