"""Install and verify a standard Windows mpv build for Lexifluent."""

import ctypes
import hashlib
import os
import platform
import shutil
import tempfile
import uuid
import zipfile
from pathlib import Path
from urllib import request

from lexifluent import mpv_process
from lexifluent import output_lock
from lexifluent import yield_files

_RELEASE = "0.42.0"
_SHA256 = {
    "x86_64": "c7d4ff6a67dd33659f71d81efa56335fea2213c7522fd67235f3abf0d9ea1dbd",
    "aarch64": "6ea73a506a9c4372b253494c84b1a58d7b2cd09bcd290e4521cddee1f74401c6",
}
_PF_AVX2 = 40  # Windows PF_AVX2_INSTRUCTIONS_AVAILABLE.


def architecture() -> str | None:
    """Map the native Windows architecture to an upstream asset, e.g. AMD64 to x86_64."""

    if os.name == "nt":
        return {"AMD64": "x86_64", "ARM64": "aarch64"}.get(platform.machine().upper())
    return None


def needs_baseline(arch: str) -> bool:
    """Choose the standard build before probing on a CPU such as the AMD FX-8350."""

    return arch == "x86_64" and not ctypes.windll.kernel32.IsProcessorFeaturePresent(_PF_AVX2)


def install(arch: str) -> None:
    """Activate a verified native player only after it decodes a test frame."""

    prefix = f"{_RELEASE}-{arch}-"
    root = mpv_process.managed_root()
    smoke_args = [
        "--no-config", "--vo=null", "--ao=null", "--frames=1",
        "av://lavfi:color=size=64x64:rate=1",
    ]
    with output_lock.OutputLock(root, "mpv-install"):
        previous = mpv_process.managed_exe()
        if previous and previous.parent.name.startswith(prefix):
            try:
                mpv_process.run(smoke_args, probe=True, exe=previous)
            except (OSError, RuntimeError) as exc:
                print(f"Repairing Lexifluent's mpv installation after {exc}", flush=True)
            else:
                return

        filename = f"mpv-v{_RELEASE}-{arch}-w64-mingw32-full.zip"
        url = f"https://github.com/mpv-player/mpv/releases/download/v{_RELEASE}/{filename}"
        print(f"Downloading standard mpv {_RELEASE} for {arch}...", flush=True)
        with tempfile.TemporaryDirectory(prefix="setup-", dir=root) as tmp:
            stage = Path(tmp)
            archive = stage / filename
            with request.urlopen(url, timeout=60) as response, archive.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            with archive.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != _SHA256[arch]:
                    raise RuntimeError(f"SHA-256 verification failed for {filename}.")
            unpacked = stage / "player"
            with zipfile.ZipFile(archive) as bundle:
                bundle.extractall(unpacked)
            mpv_process.run(smoke_args, probe=True, exe=unpacked / "mpv.exe")
            target = root / f"{prefix}{uuid.uuid4().hex}"
            unpacked.rename(target)
            yield_files.atomic_write(root / "active", target.name)
        print(f"Lexifluent will use {target / 'mpv.exe'}.", flush=True)
