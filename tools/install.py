"""Install the locked app and remember optional engines across upgrades."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

from tools import desktop
from tools import upgrade_checkout
from tools import whisper_device
from lexifluent import cfg
from lexifluent import proc
from lexifluent import windows_tools
from lexifluent import yield_files


class Options(NamedTuple):
    """Keep installed Python engines independent of active providers, e.g. keep Piper installed with a cloud voice selected."""

    piper: bool = False
    whisper: str = "none"

    def extras(self) -> list[str]:
        """Return the chosen uv extras, e.g. Whisper CPU and Piper."""

        extras = ["piper"] if self.piper else []
        if self.whisper != "none":
            extras.append(f"whisper-{self.whisper}")
        return extras

    def sync(self) -> int:
        """Install one concrete selection, e.g. retain Piper when retrying Whisper on CPU."""

        cmd = ["uv", "sync", "--locked", "--project", str(cfg.PROJECT_DIR)]
        for extra in self.extras():
            cmd.extend(("--extra", extra))
        return subprocess.run(cmd, check=False).returncode


def _installed_options(python: Path) -> Options:
    """Recover the existing Piper and Whisper selections when no receipt exists."""

    if not python.is_file():
        return Options()
    probe = """
from importlib.metadata import distributions
import json
installed = {entry.metadata["Name"].lower(): entry.version for entry in distributions()}
torch = installed.get("torch", "")
whisper = "none" if "openai-whisper" not in installed else "cuda" if "+cu" in torch else "cpu"
print(json.dumps({"piper": "piper-tts" in installed, "whisper": whisper}))
"""
    result = subprocess.run([str(python), "-I", "-c", probe], check=True, capture_output=True, text=True)
    return Options(**json.loads(result.stdout))


def main(argv: list[str] | None = None) -> int:
    """Sync the selected extras with uv, e.g. `python -m tools.install --piper --whisper cpu`."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="Update a clean main checkout to the latest stable version.")
    parser.add_argument("--piper", action=argparse.BooleanOptionalAction, help="Install or remove local Piper.")
    parser.add_argument("--whisper", nargs="?", const="auto", choices=("auto", "none", "cpu", "cuda"),
                        help="Install local Whisper. Detect CUDA or CPU when no device is specified.")
    parser.add_argument("--desktop", action=argparse.BooleanOptionalAction, default=False,
                        help="Register the desktop app in the current user's application menu.")
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    if args.update:
        try:
            if upgrade_checkout.advance(cfg.PROJECT_DIR):
                # Run the new installer's code after switching the checkout.
                cmd = [sys.executable, "-m", "tools.install", *(arg for arg in argv if arg != "--update")]
                result = subprocess.run(cmd, check=False, cwd=cfg.PROJECT_DIR)
                if result.returncode:
                    print("The source was updated. Rerun the installer without --update to finish.", file=sys.stderr)
                return result.returncode
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    paths = proc.venv_paths()
    path = cfg.install_receipt()
    if path.exists():
        saved = Options(**json.loads(path.read_text(encoding="utf-8")))
    elif args.piper is not None and args.whisper is not None:
        saved = Options()
    else:
        try:
            saved = _installed_options(paths["python"])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"Could not read the installed engines: {exc}. Choose --piper or --no-piper and --whisper explicitly.",
                  file=sys.stderr)
            return 1
    device = args.whisper or saved.whisper
    if args.whisper == "auto":
        print("Checking NVIDIA CUDA support for Whisper...", flush=True)
        device = "cuda" if whisper_device.probe(Path(sys.executable)) else "cpu"
        print(f"Whisper auto-detection selected {device.upper()}.", flush=True)
    options = Options(saved.piper if args.piper is None else args.piper, device)
    if code := options.sync():
        return code
    if args.whisper == "auto" and device == "cuda":
        print("Testing Whisper's CUDA runtime with PyTorch...", flush=True)
        if not whisper_device.probe(paths["python"], verify=True):
            print("CUDA test failed. Installing CPU Whisper instead.", flush=True)
            options = options._replace(whisper="cpu")
            if code := options.sync():
                return code
    yield_files.atomic_write(path, json.dumps(options._asdict(), indent=2) + "\n")
    if args.desktop:
        try:
            desktop.check_runtime(paths)
            if sys.platform == "win32":
                windows_tools.repair_path()
            desktop.register(paths)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
    print("Installed " + (", ".join(options.extras()) if options.extras() else "the base app for hosted inference") + ".")
    if args.desktop:
        print("Open lexifluent from your application menu.")
    missing = [exe for exe in ("ffmpeg", "ffprobe", "mpv") if not shutil.which(exe)]
    if not any(map(shutil.which, cfg.YT_DLP_JS_RUNTIMES)):
        missing.append("Deno or Node")
    if missing:
        print("Video tools missing from PATH: " + ", ".join(missing) + ". See Quick Start in README.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
