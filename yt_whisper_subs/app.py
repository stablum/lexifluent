"""Application entry point that wires CLI, logging, and pipeline modules.

Example: `app.main()` is used by both the script and `python -m`.
"""

from __future__ import annotations

import sqlite3
import sys

from yt_whisper_subs import ai_profiles
from yt_whisper_subs import cli
from yt_whisper_subs import language_pairs
from yt_whisper_subs import library_db
from yt_whisper_subs import opts
from yt_whisper_subs import pipeline
from yt_whisper_subs import pipeline_progress as progress
from yt_whisper_subs import proc
from yt_whisper_subs import runlog


def main() -> int:
    """Run the command-line application and convert failures into exit code 1.

    Example: `raise SystemExit(main())`.
    """

    proc.configure_stdio()
    args = cli.parse_args()
    try:
        base = pipeline.resolve_output_dir(args.out_dir)
        out_dir = opts.output_root(args, base)
        if args.library_ai:
            root = out_dir.parent.parent if language_pairs.LanguagePair.nested_at_root(out_dir) else out_dir
            db = library_db.LibraryDb(root / "library" / "catalog.sqlite3")
            settings = ai_profiles.load(db) if db.path.is_file() else ai_profiles.Settings()
            args._ai_settings = settings
            args.model, args.device = settings.local_model, settings.local_device
            if profile := settings.text:
                args.openai_translation_model = profile.spec.text_model
                if profile.provider == ai_profiles.Provider.GROQ:
                    args.openai_translation_chunk_cues = min(args.openai_translation_chunk_cues or 40, 40)
    except (ValueError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    log_path = runlog.resolve_log_path(args, out_dir)

    with runlog.RunLogger(log_path):
        runlog.print_run_header(args, out_dir, log_path)
        try:
            with ai_profiles.snapshot(getattr(args, "_ai_settings", None)):
                return pipeline.run_pipeline(args, proc.venv_paths(), out_dir, log_path)
        except Exception as exc:
            progress.emit_failure(exc)
            print(f"error: {exc}", file=sys.stderr)
            return 1
