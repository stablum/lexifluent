"""Install Windows video dependencies, e.g. before the first YouTube download."""

import json
import os
import re
from pathlib import Path
import shutil
from typing import NamedTuple

from lexifluent import proc


_PACKAGES = {"uv": "astral-sh.uv", "ffmpeg": "Gyan.FFmpeg", "mpv": "shinchiro.mpv", "deno": "DenoLand.Deno"}
_NO_UPDATE = 0x8A15002B  # WinGet APPINSTALLER_CLI_ERROR_UPDATE_NOT_APPLICABLE


def _refresh_path() -> None:
    """Keep process overrides and pick up new WinGet paths before starting mpv."""

    if os.name != "nt":
        return
    import winreg

    keys = (
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    )
    entries = os.get_exec_path()
    known = {os.path.normcase(entry) for entry in entries}
    for hive, name in keys:
        try:
            with winreg.OpenKey(hive, name) as key:
                value, _ = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            continue
        for entry in winreg.ExpandEnvironmentStrings(value).split(";"):
            if entry and os.path.normcase(entry) not in known:
                entries.append(entry)
                known.add(os.path.normcase(entry))
    os.environ["PATH"] = os.pathsep.join(entries)


class Package(NamedTuple):
    """Keep provenance with the executable, e.g. a WinGet mpv beside Scoop FFmpeg."""

    manager: str
    name: str
    shared: bool = False


def _scoop_roots() -> dict[Path, bool]:
    """Include custom and global locations, e.g. shims outside the user profile."""

    roots = {Path(os.getenv("SCOOP", Path.home() / "scoop")): False}
    if exe := shutil.which("scoop"):
        roots[Path(exe).parent.parent] = False
    shared = Path(os.getenv("ProgramData", "C:/ProgramData")) / "scoop"
    roots[Path(os.getenv("SCOOP_GLOBAL", shared))] = True
    return roots


def _owner(path: Path, tool: str) -> Package | None:
    """Require a matching installation path, e.g. a manual mpv always stays manual."""

    target = path.resolve()
    for root, shared in _scoop_roots().items():
        if path.parent == root / "shims":
            shim = path.with_suffix(".shim")
            if not shim.is_file():
                continue
            match = re.search(r'^path = "([^"]+)"', shim.read_text("utf-8-sig"), re.MULTILINE)
            if not match:
                continue
            target = Path(match[1]).resolve()
        apps = (root / "apps").resolve()
        if apps in target.parents:
            name = target.relative_to(apps).parts[0]
            if tool not in name.lower():
                return None  # An unrelated app can bundle ffmpeg.
            current = apps / name / "current"
            receipts = (current / "install.json", current / "scoop-install.json")
            for receipt in receipts:
                if receipt.is_file() and target.is_relative_to(current.resolve()):
                    info = json.loads(receipt.read_text("utf-8-sig"))
                    if info.get("hold") or not re.fullmatch(r"[\w][\w.-]*", name):
                        return None
                    return Package("scoop", name, shared)
    for folder in target.parents:
        if folder.parent.name.lower() == "packages" and folder.parent.parent.name.lower() == "winget":
            name, _, source = folder.name.partition("_Microsoft.Winget.Source_")
            if source and tool in name.lower() and re.fullmatch(r"[\w][\w.-]*", name):
                return Package("winget", name)
    choco = Path(os.getenv("ChocolateyInstall", "C:/ProgramData/chocolatey"))
    if path.parent == choco / "bin" and (choco / "lib" / tool / f"{tool}.nuspec").is_file():
        return Package("choco", tool)
    return None


def _registered(tool: str) -> str | None:
    """Treat registered programs as present even without PATH, e.g. a manual mpv installer."""

    if os.name != "nt":
        return None
    import winreg

    base = r"Software\Microsoft\Windows\CurrentVersion"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            path = winreg.QueryValue(hive, rf"{base}\App Paths\{tool}.exe")
            if path:
                return path
        except FileNotFoundError:
            pass
        try:
            with winreg.OpenKey(hive, base + r"\Uninstall") as apps:
                for idx in range(winreg.QueryInfoKey(apps)[0]):
                    key = winreg.EnumKey(apps, idx)
                    if key.lower().startswith(_PACKAGES[tool].lower() + "_"):
                        return key
                    try:
                        with winreg.OpenKey(apps, key) as entry:
                            title, _ = winreg.QueryValueEx(entry, "DisplayName")
                    except (FileNotFoundError, PermissionError):
                        continue
                    if re.match(rf"^{tool}(?:$|[\s-])", title, re.IGNORECASE):
                        return title
        except FileNotFoundError:
            pass
    return None


def _outside_path(tool: str) -> Path | str | None:
    """Guard against duplicates after a stale PATH, e.g. a portable mpv copy."""

    local = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local"))
    programs = Path(os.getenv("ProgramFiles", "C:/Program Files"))
    roots = [programs / tool, local / "Programs" / tool, Path.home() / f".{tool}", Path("C:/") / tool]
    bins = [Path.home() / ".local/bin", local / "Microsoft/WinGet/Links",
            Path(os.getenv("ChocolateyInstall", "C:/ProgramData/chocolatey")) / "bin"]
    for root in _scoop_roots():
        bins.append(root / "shims")
        roots.append(root / "apps" / tool / "current")
    for root in roots:
        bins.extend([root, root / "bin"])
    for folder in bins:
        for name in (("ffmpeg", "ffprobe") if tool == "ffmpeg" else (tool,)):
            if (exe := folder / f"{name}.exe").is_file():
                return exe
    for root in (local / "Microsoft/WinGet/Packages", programs / "WinGet/Packages"):
        for package in root.glob(f"{_PACKAGES[tool]}_*"):
            if exe := next(package.rglob(f"{tool}.exe"), None):
                return exe
    return _registered(tool)


def _plan() -> list[tuple[str, Package]]:
    """Plan each package separately before changes, e.g. protect a partial FFmpeg install."""

    plan = []
    for tool, identifier in _PACKAGES.items():
        exe = shutil.which(tool)
        if exe:
            package = _owner(Path(exe), tool)
            if not package or not shutil.which(package.manager):
                print(f"Keeping {exe} unchanged. Use its original installer for updates.")
                continue
            plan.append(("update", package))
            continue
        existing = _outside_path(tool)
        if tool == "ffmpeg":
            existing = existing or shutil.which("ffprobe")
        if existing:
            raise RuntimeError(f"Found {existing}. Make {tool} available on PATH before retrying to avoid duplicates.")
        if shutil.which("scoop"):
            plan.append(("install", Package("scoop", tool)))
        elif shutil.which("winget"):
            plan.append(("install", Package("winget", identifier)))
        else:
            raise RuntimeError(f"Missing {tool}. Install App Installer (WinGet) from Microsoft Store or install Scoop.")
    return plan


def install() -> None:
    """Use each tool's own manager and prefer Scoop only for missing programs."""

    _refresh_path()
    for action, package in _plan():
        manager, name = package.manager, package.name
        exe = shutil.which(manager)
        if not exe:
            raise RuntimeError(f"{manager} unavailable for {name}.")
        print(f"{action} {name} via {manager}", flush=True)
        if manager == "scoop":
            if action == "install" and name == "mpv":
                buckets = proc.run([exe, "bucket", "list"], capture_stdout=True).stdout.split()
                if "extras" not in buckets:
                    proc.run([exe, "bucket", "add", "extras"])
            flags = ["--global"] if package.shared else []
            proc.run([exe, action, name, *flags], silence_seconds=None)
        elif manager == "choco":
            proc.run([exe, "upgrade", name, "--fail-on-not-installed", "-y"], silence_seconds=None)
        else:
            verb = "upgrade" if action == "update" else "install"
            cmd = [exe, verb, "--source", "winget", "--exact", "--id", name]
            result = proc.run(cmd, check=False, silence_seconds=None)
            code = result.returncode & 0xFFFFFFFF  # Windows HRESULT as an unsigned 32-bit value.
            if code and not (verb == "upgrade" and code == _NO_UPDATE):
                raise RuntimeError(f"WinGet failed for {name} (exit code {result.returncode}).")
    _refresh_path()
    missing = [name for name in (*_PACKAGES, "ffprobe") if not shutil.which(name)]
    if missing:
        raise RuntimeError(f"Missing from PATH: {', '.join(missing)}. Check the original installation and retry.")
