"""Install Windows video dependencies, e.g. before the first YouTube download."""

import argparse
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
from typing import NamedTuple

from lexifluent import cfg
from lexifluent import mpv_process
from lexifluent import proc
from lexifluent import windows_mpv


_PACKAGES = {"uv": "astral-sh.uv", "ffmpeg": "Gyan.FFmpeg", "mpv": "shinchiro.mpv", "deno": "DenoLand.Deno"}
_TOOLS = tuple(_PACKAGES)
_NO_UPDATE = 0x8A15002B  # WinGet APPINSTALLER_CLI_ERROR_UPDATE_NOT_APPLICABLE


def refresh_path() -> None:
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


def _registered_exe(tool: str, values: dict[str, str]) -> Path | None:
    """Resolve actual files from registry hints, e.g. a quoted icon path with an index."""

    for key in ("AppPath", "InstallLocation", "DisplayIcon", "UninstallString", "QuietUninstallString"):
        raw = values.get(key)
        if not isinstance(raw, str) or not raw.strip():
            continue
        value = os.path.expandvars(raw.strip())
        if key == "InstallLocation":
            folder = Path(value.strip('"'))
        else:
            match = re.match(r'^"?(.+?\.exe)(?:"|,|\s|$)', value, re.IGNORECASE)
            if not match:
                continue
            folder = Path(match[1]).parent
        if folder.is_absolute():
            for base in (folder, folder / "bin"):
                exe = base / f"{tool}.exe"
                if exe.is_file():
                    return exe
    return None


def _registered(tool: str, family: str) -> Path | str | None:
    """Look past incomplete entries, e.g. a display name without an install folder."""

    if os.name != "nt":
        return None
    import winreg

    base = r"Software\Microsoft\Windows\CurrentVersion"
    hint = None
    for app in (rf"Applications\{tool}.exe", tool):
        try:
            command = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, rf"{app}\shell\open\command")
            if exe := _registered_exe(tool, {"AppPath": command}):
                return exe
        except FileNotFoundError:
            pass
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            path = winreg.QueryValue(hive, rf"{base}\App Paths\{tool}.exe")
            if exe := _registered_exe(tool, {"AppPath": path}):
                return exe
            hint = path or hint
        except FileNotFoundError:
            pass
        try:
            with winreg.OpenKey(hive, base + r"\Uninstall") as apps:
                keys = [winreg.EnumKey(apps, idx) for idx in range(winreg.QueryInfoKey(apps)[0])]
        except FileNotFoundError:
            continue
        for key in keys:
            try:
                with winreg.OpenKey(hive, base + "\\Uninstall\\" + key) as entry:
                    values = dict(winreg.EnumValue(entry, idx)[:2] for idx in range(winreg.QueryInfoKey(entry)[1]))
            except (FileNotFoundError, PermissionError):
                continue
            title = values.get("DisplayName", "")
            known = key.lower().startswith(_PACKAGES[family].lower() + "_")
            if known or re.match(rf"^{family}(?:$|[\s-])", str(title), re.IGNORECASE):
                if exe := _registered_exe(tool, values):
                    return exe
                hint = title or key
    return hint


def _outside_path(tool: str) -> Path | str | None:
    """Prefer stable aliases, e.g. a Scoop shim over the current version's directory."""

    family = "ffmpeg" if tool == "ffprobe" else tool
    local = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local"))
    programs = Path(os.getenv("ProgramFiles", "C:/Program Files"))
    roots = [programs / family, local / "Programs" / family, Path.home() / f".{family}", Path("C:/") / family]
    if x86 := os.getenv("ProgramFiles(x86)"):
        roots.append(Path(x86) / family)
    bins = [Path.home() / ".local/bin", local / "Microsoft/WinGet/Links", programs / "WinGet/Links",
            Path(os.getenv("ChocolateyInstall", "C:/ProgramData/chocolatey")) / "bin"]
    for root in _scoop_roots():
        bins.append(root / "shims")
        roots.append(root / "apps" / family / "current")
    for root in roots:
        bins.extend([root, root / "bin"])
    for folder in bins:
        if (exe := folder / f"{tool}.exe").is_file():
            return exe
    for root in (local / "Microsoft/WinGet/Packages", programs / "WinGet/Packages"):
        for package in root.glob(f"{_PACKAGES[family]}_*"):
            if exe := next(package.rglob(f"{tool}.exe"), None):
                return exe
    return _registered(tool, family)


def _persist(exe: Path) -> None:
    """Share the bootstrap's user PATH writer, e.g. preserve unexpanded Windows variables."""

    system = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = cfg.PROJECT_DIR / "tools/windows-path.ps1"
    cmd = [system, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script, "-Executable", exe]
    if subprocess.run(cmd, check=False).returncode:
        raise RuntimeError(f"Could not save the user PATH entry for {exe}.")


def _binaries(tools: tuple[str, ...]) -> tuple[str, ...]:
    """Include the companion executable when selecting FFmpeg, e.g. for duration checks."""

    return (*tools, "ffprobe") if "ffmpeg" in tools else tools


def _find(tool: str) -> str | None:
    """Resolve the same executable during setup and playback, including managed mpv."""

    return mpv_process.find() if tool == "mpv" else shutil.which(tool)


def repair_path(tools: tuple[str, ...] = _TOOLS) -> dict[str, str]:
    """Expose installed tools immediately and for future launches, e.g. after a WinGet upgrade."""

    refresh_path()
    unresolved = {}
    for tool in _binaries(tools):
        if _find(tool):
            continue
        found = _outside_path(tool)
        if isinstance(found, str):
            unresolved[tool] = found
        elif found is not None:
            if not found.is_absolute() or found.name.lower() != f"{tool}.exe" or not found.is_file():
                raise RuntimeError(f"Invalid executable for {tool}: {found}")
            _persist(found)
            os.environ["PATH"] = os.pathsep.join([*os.get_exec_path(), str(found.parent)])
            if not _find(tool):
                raise RuntimeError(f"Windows could not resolve {tool} after adding {found.parent}.")
            print(f"Added {found.parent} to your user PATH for {tool}.", flush=True)
    return unresolved


def _plan(tools: tuple[str, ...] = _TOOLS) -> list[tuple[str, Package]]:
    """Plan each package separately before changes, e.g. protect a partial FFmpeg install."""

    unresolved = repair_path(tools)
    plan = []
    for tool in tools:
        identifier = _PACKAGES[tool]
        exe = _find(tool)
        if exe:
            package = _owner(Path(exe), tool)
            if not package or not shutil.which(package.manager):
                print(f"Keeping {exe} unchanged. Use its original installer for updates.")
                continue
            plan.append(("update", package))
            continue
        existing = unresolved.get(tool)
        if tool == "ffmpeg":
            existing = existing or shutil.which("ffprobe") or unresolved.get("ffprobe")
        if existing:
            raise RuntimeError(f"Found {existing}, but {tool}.exe is missing. Repair the original installation to avoid a duplicate.")
        if shutil.which("scoop"):
            plan.append(("install", Package("scoop", tool)))
        elif shutil.which("winget"):
            plan.append(("install", Package("winget", identifier)))
        else:
            raise RuntimeError(f"Missing {tool}. Install App Installer (WinGet) from Microsoft Store or install Scoop.")
    return plan


def _install_packages(tools: tuple[str, ...]) -> None:
    """Apply package-manager changes, e.g. update an existing Scoop FFmpeg."""

    if not tools:
        return
    for action, package in _plan(tools):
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
    repair_path(tools)
    missing = [name for name in _binaries(tools) if not _find(name)]
    if missing:
        raise RuntimeError(f"Missing from PATH: {', '.join(missing)}. Check the original installation and retry.")


def _setup_mpv(arch: str) -> None:
    """Keep working system players where possible and install the standard build when needed."""

    if not (windows_mpv.needs_baseline(arch) or mpv_process.managed_exe()):
        try:
            repair_path(("mpv",))
            if mpv_process.find():
                _install_packages(("mpv",))
                mpv_process.run(["--no-config", "--version"], probe=True)
                return
        except (OSError, RuntimeError) as exc:
            print(f"System mpv setup failed: {exc}", flush=True)
    windows_mpv.install(arch)


def install(tools: tuple[str, ...] = _TOOLS) -> None:
    """Share optional tool setup between the Windows installer and updater."""

    if "mpv" in tools and (arch := windows_mpv.architecture()):
        _setup_mpv(arch)
        tools = tuple(tool for tool in tools if tool != "mpv")
    _install_packages(tools)
    if "mpv" in tools:
        mpv_process.run(["--no-config", "--version"], probe=True)


def main() -> None:
    """Apply the Windows setup menu's confirmed package list, e.g. only mpv."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", nargs="+", choices=_TOOLS)
    args = parser.parse_args()
    try:
        install(tuple(dict.fromkeys(args.tools)))
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
