"""Probe local Whisper support in child processes, e.g. before downloading PyTorch."""

import ctypes
from pathlib import Path
import subprocess
import sys


def _driver_ready() -> bool:
    """Check the device Whisper will use, e.g. GPU 0 after CUDA_VISIBLE_DEVICES filtering."""

    if sys.platform == "win32":
        driver = ctypes.WinDLL("nvcuda.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    else:
        driver = ctypes.CDLL("libcuda.so.1")
    version, device = ctypes.c_int(), ctypes.c_int()
    if driver.cuInit(0) or driver.cuDriverGetVersion(ctypes.byref(version)):
        return False
    if driver.cuDeviceGet(ctypes.byref(device), 0):
        return False
    major, minor = ctypes.c_int(), ctypes.c_int()
    # CUDA driver enum values for compute capability major and minor.
    for attr, value in ((75, major), (76, minor)):
        if driver.cuDeviceGetAttribute(ctypes.byref(value), attr, device):
            return False
    # The locked cu130 PyTorch wheel starts at sm_75.
    return version.value >= 13000 and (major.value, minor.value) >= (7, 5)


def _torch_ready() -> bool:
    """Exercise a half-precision CUDA kernel, e.g. catch unsupported PyTorch architectures."""

    import torch

    if not torch.cuda.is_available():
        return False
    sample = torch.ones((16, 16), device="cuda", dtype=torch.float16)
    return (sample @ sample)[0, 0].item() == 16


def probe(python: Path, *, verify: bool = False) -> bool:
    """Contain native driver errors and hangs, e.g. during the first PyTorch import."""

    stage = "torch" if verify else "driver"
    cmd = [str(python), "-I", str(Path(__file__).resolve()), stage]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=90 if verify else 15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Whisper {stage} check failed: {exc}", flush=True)
        return False
    if result.returncode and result.stderr:
        print(result.stderr.decode(errors="replace").strip(), flush=True)
    return result.returncode == 0


if __name__ == "__main__":
    try:
        ready = _torch_ready() if sys.argv[1] == "torch" else _driver_ready()
    except (AttributeError, ImportError, OSError, RuntimeError) as exc:
        print(f"CUDA unavailable: {exc}", file=sys.stderr)
        ready = False
    raise SystemExit(0 if ready else 1)
