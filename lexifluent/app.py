"""Application entry point that wires CLI, logging, and pipeline modules.

Example: `app.main()` is used by both the script and `python -m`.
"""

from __future__ import annotations

import os
import sqlite3
import sys

from lexifluent import ai_health, ai_profiles
from lexifluent import cli
from lexifluent import i18n
from lexifluent import language_pairs
from lexifluent import library_db
from lexifluent import opts
from lexifluent import pipeline
from lexifluent import pipeline_progress as progress
from lexifluent import proc
from lexifluent import resource_usage
from lexifluent import runlog
from lexifluent import windows_tools


def main() -> int:
    """Run the command-line application and convert failures into exit code 1.

    Example: `raise SystemExit(main())`.
    """

    proc.configure_stdio()
    if locale := os.environ.get(progress.ENV_UI_LANGUAGE):
        i18n.configure(locale)
    args = cli.parse_args()
    try:
        if args.install_tools and not (args.url or args.video_file):
            windows_tools.install()
            return 0
        base = pipeline.resolve_output_dir(args.out_dir)
        out_dir = opts.output_root(args, base)
        app_root = language_pairs.output_base(out_dir)
        if args.library_ai:
            db = library_db.LibraryDb(app_root / "library" / "catalog.sqlite3")
            settings = ai_profiles.load(db) if db.path.is_file() else ai_profiles.Settings()
            args._ai_settings = settings
            args.model, args.device = settings.local_model, settings.local_device
            translation = settings.chain(ai_profiles.Purpose.TRANSLATION)
            review = settings.chain(ai_profiles.Purpose.TRANSLATION_REVIEW)
            if translation or review:
                limits = {ai_profiles.Provider.CLOUDFLARE: ai_profiles.CLOUDFLARE_TEXT_CUES,
                          ai_profiles.Provider.GROQ: 40}
                limit = min((limits[p.provider] for p in (*translation, *review) if p.provider in limits), default=0)
                if limit:
                    args.openai_translation_chunk_cues = min(args.openai_translation_chunk_cues or limit, limit)
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    log_path = runlog.resolve_log_path(args, out_dir)

    with runlog.RunLogger(log_path):
        runlog.print_run_header(args, out_dir, log_path)
        try:
            with (resource_usage.track(app_root), ai_health.track(app_root),
                  ai_profiles.snapshot(getattr(args, "_ai_settings", None))):
                return pipeline.run_pipeline(args, proc.venv_paths(), out_dir, log_path)
        except Exception as exc:
            progress.emit_failure(exc)
            print(f"error: {exc}", file=sys.stderr)
            return 1
