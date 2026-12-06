"""Install the locked app and remember optional engines across upgrades."""

import argparse
import json
import shutil
import subprocess
from typing import NamedTuple

from tools import desktop
from yt_whisper_subs import cfg
from yt_whisper_subs import proc
from yt_whisper_subs import yield_files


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


def main(argv: list[str] | None = None) -> int:
    """Sync the selected extras with uv, e.g. `python -m tools.install --piper --whisper cpu`."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--piper", action=argparse.BooleanOptionalAction, help="Install or remove local Piper.")
    parser.add_argument("--whisper", choices=("none", "cpu", "cuda"), help="Choose the local Whisper runtime.")
    parser.add_argument("--desktop", action=argparse.BooleanOptionalAction, default=False,
                        help="Register the desktop app in the current user's application menu.")
    args = parser.parse_args(argv)
    paths = proc.venv_paths()
    env = paths["venv_dir"]
    path = env.with_name(f"{env.name.removeprefix('.')}.install-options.json")
    saved = Options(**json.loads(path.read_text(encoding="utf-8"))) if path.exists() else Options()
    options = Options(saved.piper if args.piper is None else args.piper, args.whisper or saved.whisper)
    cmd = ["uv", "sync", "--locked", "--project", str(cfg.PROJECT_DIR)]
    for extra in options.extras():
        cmd.extend(("--extra", extra))
    result = subprocess.run(cmd, check=False)
    if result.returncode:
        return result.returncode
    yield_files.atomic_write(path, json.dumps(options._asdict(), indent=2) + "\n")
    print("Installed " + (", ".join(options.extras()) if options.extras() else "the base app for hosted inference") + ".")
    if args.desktop:
        desktop.register(paths)
        print("Open yt-whisper-subs from your application menu.")
    missing = [exe for exe in ("ffmpeg", "ffprobe", "mpv") if not shutil.which(exe)]
    if not any(map(shutil.which, cfg.YT_DLP_JS_RUNTIMES)):
        missing.append("Deno or Node")
    if missing:
        print("Video tools missing from PATH: " + ", ".join(missing) + ". See Quick Start in README.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
