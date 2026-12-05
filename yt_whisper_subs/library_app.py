"""Native library application entry point and minimal argument parsing.

Example: `python -m yt_whisper_subs.library_app --out-dir D:\\Videos`.
"""

from __future__ import annotations

import argparse
import sys

from PySide6 import QtWidgets

from yt_whisper_subs import i18n
from yt_whisper_subs import language_pairs
from yt_whisper_subs import library_language_pairs
from yt_whisper_subs import library_locale
from yt_whisper_subs import pipeline
from yt_whisper_subs import output_lock
from yt_whisper_subs import proc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse only the output root needed by the library companion.

    Example: `parse_args(["--out-dir", "D:\\Videos"])`.
    """

    parser = argparse.ArgumentParser(description="Open the native yt-whisper-subs YouTube library.")
    parser.add_argument("--out-dir", help="Output root shared with the subtitle CLI.")
    parser.add_argument(
        "--start-hidden",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Create the service and run the native Qt event loop.

    Example: `raise SystemExit(main())` from the Windows launcher.
    """

    proc.configure_stdio()
    args = parse_args(argv)
    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    qt_app.setApplicationName("yt-whisper-subs YouTube Library")
    qt_app.setOrganizationName("yt-whisper-subs")
    qt_app.setQuitOnLastWindowClosed(False)
    try:
        out_dir = pipeline.resolve_output_dir(args.out_dir)
        if out_dir.name.casefold() == language_pairs.STANDALONE_DIR:
            out_dir = out_dir.parent
        elif (language_pairs.standalone_at_root(out_dir)
              or language_pairs.LanguagePair.nested_at_root(out_dir) is not None):
            out_dir = out_dir.parent.parent
        with output_lock.OutputLock(out_dir, "library"):
            registry = language_pairs.Registry(out_dir)
            sessions = library_language_pairs.Sessions(registry, proc.venv_paths(), qt_app)
            library_locale.install(qt_app, sessions.settings.setting("ui_language", "en"))
            window = sessions.window(registry.active)
            start_in_tray = args.start_hidden and QtWidgets.QSystemTrayIcon.isSystemTrayAvailable()
            if not start_in_tray:
                window.show()
            return qt_app.exec()
    except output_lock.OutputBusyError:
        QtWidgets.QMessageBox.information(
            None, i18n.tr("Library is already running"),
            i18n.tr("This library is already open. Use its window or system tray icon."),
        )
        return 0
    except Exception as exc:
        QtWidgets.QMessageBox.critical(None, i18n.tr("Could not open YouTube Library"), str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
