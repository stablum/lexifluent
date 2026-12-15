"""Install the locked app and remember optional engines across upgrades."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

from tools import desktop
from tools import linux_setup
from tools import upgrade_checkout
from tools import whisper_device
from lexifluent import cfg
from lexifluent import mpv_process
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


def _sync(args: argparse.Namespace, saved: Options, python: Path) -> int:
    """Sync and save a usable engine selection, e.g. switch failed CUDA setup to CPU."""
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
        if not whisper_device.probe(python, verify=True):
            print("CUDA test failed. Installing CPU Whisper instead.", flush=True)
            options = options._replace(whisper="cpu")
            if code := options.sync():
                return code
    yield_files.atomic_write(cfg.install_receipt(), json.dumps(options._asdict(), indent=2) + "\n")
    print("Installed " + (", ".join(options.extras()) if options.extras() else "the base app for hosted inference") + ".")
    return 0


def installed_options(python: Path) -> Options:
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
    parser.add_argument("--desktop", action=argparse.BooleanOptionalAction,
                        help="Create per-user app shortcuts (Start menu and desktop on Windows).")
    parser.set_defaults(linux_setup=False, component_menu=False, install_tools=False, zonos=False, yes=False)
    if sys.platform == "linux":
        parser.add_argument("--linux-setup", action="store_true", help=argparse.SUPPRESS)
        parser.add_argument("--component-menu", action="store_true", help="Choose Linux setup components interactively.")
        parser.add_argument("--install-tools", action="store_true", help="Install Linux desktop libraries and video tools.")
        parser.add_argument("--zonos", action="store_true", help="Build ZONOS3-Mini with the existing C/C++ and Rust toolchain.")
        parser.add_argument("--yes", action="store_true", help="Accept package manager prompts with --install-tools.")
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
    try:
        if path.exists():
            saved = Options(**json.loads(path.read_text(encoding="utf-8")))
        elif args.piper is not None and args.whisper is not None:
            saved = Options()
        else:
            saved = installed_options(paths["python"])
    except (OSError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Could not read the installed engines: {exc}. Check {path} or specify your engine choices.",
              file=sys.stderr)
        return 1

    linux_choices = None
    if args.linux_setup or args.component_menu or args.install_tools:
        try:
            fresh = not path.exists() and not paths["python"].is_file()
            linux_choices = linux_setup.configure(args, saved.piper, saved.whisper, fresh=fresh)
            if args.component_menu and linux_choices is None:
                print("Setup cancelled.")
                return 0
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
            print(f"Linux components setup failed: {exc}", file=sys.stderr)
            return 1
    if code := _sync(args, saved, paths["python"]):
        return code
    if args.desktop:
        try:
            desktop.check_runtime(paths)
            if sys.platform == "win32":
                windows_tools.repair_path()
            desktop.register(paths)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
    if args.zonos:
        cmd = [str(paths["python"]), "-m", "lexifluent.zonos_install"]
        if code := subprocess.run(cmd, check=False, cwd=cfg.PROJECT_DIR).returncode:
            print("ZONOS3-Mini setup failed. Resolve the build error and retry with ./install.sh --zonos.", file=sys.stderr)
            return code
    if linux_choices is not None:
        yield_files.atomic_write(linux_setup.receipt(), json.dumps(linux_choices, indent=2) + "\n")
    if args.desktop:
        if sys.platform == "win32":
            print("Open Lexifluent from the desktop or Start menu.")
        else:
            print("Open lexifluent from your application menu.")
    missing = [exe for exe in ("ffmpeg", "ffprobe") if not shutil.which(exe)]
    if not mpv_process.find():
        missing.append("mpv")
    js = linux_setup.supported_js() if args.linux_setup else any(map(shutil.which, cfg.YT_DLP_JS_RUNTIMES))
    if not js:
        missing.append("Deno or Node")
    if missing:
        hint = "See Quick Start in README.md."
        if args.linux_setup:
            hint = "Run ./install.sh --install-tools or see Linux Quick Start in README.md."
        print("Video tools missing or outdated: " + ", ".join(missing) + ". " + hint)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
