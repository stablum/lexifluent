"""Native lexifluent desktop entry point and argument parsing.

Example: `python -m lexifluent.library_app --out-dir D:\\Videos`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

import lexifluent
from lexifluent import ai_health, cfg
from lexifluent import library_theme
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_language_pairs
from lexifluent import library_locale
from lexifluent import library_problem_view
from lexifluent import library_problems
from lexifluent import pipeline
from lexifluent import output_lock
from lexifluent import proc
from lexifluent import resource_usage
from lexifluent import windows_startup


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse only the output root needed by the desktop app.

    Example: `parse_args(["--out-dir", "D:\\Videos"])`.
    """

    parser = argparse.ArgumentParser(description="Open the lexifluent language-learning app.")
    parser.add_argument("--out-dir", help="Output root shared with the subtitle CLI.")
    parser.add_argument(
        "--check-startup",
        action="store_true",
        help="Verify that the desktop runtime can initialize and exit.",
    )
    parser.add_argument("--start-hidden", action="store_true", help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def _prepare_keyring_prompts() -> None:
    """Pass the desktop display to D-Bus activation, for example on a fresh WSLg session."""

    if sys.platform != "linux" or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return
    display = [name for name in ("DISPLAY", "WAYLAND_DISPLAY") if os.environ.get(name)]
    if not display or not shutil.which("dbus-update-activation-environment"):
        return
    if os.environ.get("XDG_RUNTIME_DIR"):
        display.append("XDG_RUNTIME_DIR")
    try:
        subprocess.run(["dbus-update-activation-environment", "--systemd", *display], timeout=3,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _relaunch(out_dir: Path) -> None:
    """Open the same library visibly, e.g. after a hidden login launch."""

    args = ["--out-dir", str(out_dir.resolve())]
    options = proc.child_process_kwargs(proc.ChildWindow.VISIBLE, cwd=cfg.PROJECT_DIR)
    if sys.platform == "win32":
        cmd = windows_startup.launch_args(proc.venv_paths()["venv_dir"], args)
    else:
        cmd = [sys.executable, "-m", "lexifluent.library_app", *args]
        options["start_new_session"] = True
    # Inherited pipes would keep the previous Windows diagnostics launcher waiting.
    options.update(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(cmd, **options)


def _progress(message: str) -> None:
    """Keep shutdown working even if the terminal or its output pipe closed."""
    try:
        os.write(3, (message + "\n").encode())
    except OSError:
        pass


def _drain_workers(app: QtWidgets.QApplication) -> None:
    """Keep Qt signal owners alive until cancelled tasks finish, e.g. practice preparation."""
    pools = {QtCore.QThreadPool.globalInstance()}
    for owner in [app, *app.topLevelWidgets()]:
        pools.update(owner.findChildren(QtCore.QThreadPool))
    start = time.monotonic()
    report_at = start + 1
    for pool in pools:
        while not pool.waitForDone(250):
            now = time.monotonic()
            if now >= report_at:
                owner = pool.parent()
                name = type(owner).__name__ if owner else "shared Qt pool"
                _progress(f"Waiting for background work ({name}, {now - start:.0f}s elapsed)...")
                report_at = now + 3


def _run_desktop(app: QtWidgets.QApplication) -> int:
    """Turn terminal interrupts into orderly Qt exits, e.g. while hidden in the tray."""

    if sys.platform != "linux" or os.environ.pop("LEXIFLUENT_LINUX_LAUNCHER", "") != "1":
        return app.exec()

    interrupted = False

    def interrupt(*_) -> None:
        """Only set a flag, so Ctrl+C cannot interrupt a database save with an exception."""
        nonlocal interrupted
        interrupted = True

    def poll() -> None:
        """Give Python regular signal checkpoints even when Qt is idle."""
        if interrupted:
            timer.stop()
            _progress("\nCtrl+C received. Stopping background work and playback...")
            app.exit(130)

    timer = QtCore.QTimer()
    timer.timeout.connect(poll)
    previous = signal.signal(signal.SIGINT, interrupt)
    try:
        timer.start(150)
        result = app.exec()
        if interrupted:
            _drain_workers(app)
            _progress("Closing the library and releasing its lock...")
        return result
    finally:
        timer.stop()
        signal.signal(signal.SIGINT, previous)


def main(argv: list[str] | None = None) -> int:
    """Create the service and run the native Qt event loop.

    Example: `raise SystemExit(main())` from the Windows launcher.
    """

    proc.configure_stdio()
    report_in_launcher = os.environ.pop("LEXIFLUENT_WINDOWS_LAUNCHER", "") == "1"
    args = parse_args(argv)
    if not args.check_startup:
        _prepare_keyring_prompts()
    if sys.platform == "win32":
        import ctypes
        from lexifluent import windows_taskbar

        # Give the taskbar its own group even when launched by pythonw.exe.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(windows_taskbar.APP_ID)
    # Match the Linux launcher on X11 (argv[0]) and Wayland (desktop file ID).
    qt_args = [lexifluent.APP_NAME] if sys.platform == "linux" else sys.argv[:1]
    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(qt_args)
    qt_app.setApplicationName(lexifluent.APP_NAME)
    if sys.platform == "linux":
        qt_app.setDesktopFileName(lexifluent.APP_NAME)
    logo = cfg.WINDOWS_ICON if sys.platform == "win32" else cfg.APP_LOGO
    qt_app.setWindowIcon(QtGui.QIcon(str(logo)))
    library_theme.install(qt_app)
    if args.check_startup:
        if sys.platform == "linux":
            # Practice loads Qt Multimedia separately from the main window.
            from PySide6 import QtMultimedia

            output = QtMultimedia.QMediaDevices.defaultAudioOutput()
            print("Practice audio output:", output.description() if not output.isNull() else "no device detected")
        print(f"Desktop runtime OK (Qt platform: {qt_app.platformName()}).")
        return 0
    qt_app.setOrganizationName(lexifluent.APP_NAME)
    qt_app.setQuitOnLastWindowClosed(False)
    try:
        out_dir = language_pairs.output_base(pipeline.resolve_output_dir(args.out_dir))
        with output_lock.OutputLock(out_dir, "library"), resource_usage.track(out_dir), ai_health.track(out_dir):
            registry = language_pairs.Registry(out_dir)
            sessions = library_language_pairs.Sessions(registry, proc.venv_paths(), qt_app)
            library_locale.install(qt_app, sessions.settings.setting("ui_language", "en"))
            library_theme.restore_theme(sessions.settings)
            library_theme.apply_size(
                library_theme.saved_size(sessions.settings),
                exercise_scale=library_theme.saved_exercise_scale(sessions.settings),
            )
            window = sessions.window(registry.active)
            window.show_at_startup(args.start_hidden)
            qt_app.setProperty("restartRequested", False)
            result = _run_desktop(qt_app)
        if result == 0 and qt_app.property("restartRequested"):
            _relaunch(out_dir)
        return result
    except output_lock.OutputBusyError:
        QtWidgets.QMessageBox.information(
            None, i18n.tr("lexifluent is already running"),
            i18n.tr("Use the open window or the system tray icon."),
        )
        return 0
    except Exception as exc:
        if report_in_launcher:
            raise
        error = str(exc) or type(exc).__name__
        problem = library_problems.explain(error, video=False)
        library_problem_view.box(None, i18n.tr("Could not open lexifluent"), error, problem).exec()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
