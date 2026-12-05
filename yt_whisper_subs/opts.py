"""Small policy helpers derived from parsed command-line options.

Example: `opts.should_compact_subtitles(args, is_english=False)`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from yt_whisper_subs import cfg
from yt_whisper_subs import language_pairs


def looks_like_url(value: str) -> bool:
    """Detect source strings that should be routed to yt-dlp.

    Example: `looks_like_url("https://youtu.be/id")`.
    """

    lowered = value.lower()
    return lowered.startswith(("http://", "https://"))


def is_dutch_language(language: str | None) -> bool:
    """Recognize the language values that trigger Dutch-to-English subtitles.

    Example: `is_dutch_language("nl")`.
    """

    if not language:
        return False
    return language.casefold() in {"nl", "dutch", "nederlands"}


def reference_language(args: argparse.Namespace) -> str:
    """Resolve the translation target, including the default English subtitle."""

    return getattr(args, "reference_language", None) or "en"


def language_pair(args: argparse.Namespace) -> language_pairs.LanguagePair:
    """Provide subtitle prompt roles, including the default Dutch–English policy."""

    learning = getattr(args, "language", "nl")
    return language_pairs.LanguagePair("nl" if is_dutch_language(learning) else learning, reference_language(args))


def output_root(args: argparse.Namespace, base: Path) -> Path:
    """Route CLI yields by language and task, for example Spanish into its own cache."""

    managed = language_pairs.LanguagePair.nested_at_root(base)
    requested = language_pair(args) if args.reference_language else None
    if managed is not None:
        if requested is None:
            raise ValueError(f"Use --language {managed.learning} --reference-language {managed.reference} "
                             "with this language pair's output directory")
        if requested != managed:
            raise ValueError(f"The requested language pair does not match the output directory ({managed.key})")
        return base

    standalone = args.task == "translate" or (requested is None and not is_dutch_language(args.language))
    run_name = f"{args.language.casefold()}-{args.task}" if standalone else None
    if base.name.casefold() == language_pairs.STANDALONE_DIR:
        raise ValueError(f"Use the base output directory: {base.parent}")
    if language_pairs.standalone_at_root(base):
        if base.name.casefold() != run_name:
            raise ValueError(f"The language and task do not match this standalone output directory; "
                             f"use the base output directory: {base.parent.parent}")
        return base
    if run_name is not None:
        return base / language_pairs.STANDALONE_DIR / run_name
    return requested.root(base) if requested is not None else base


def english_model(args: argparse.Namespace) -> str:
    """Choose the local Whisper model used for audio translation.

    Example: `english_model(args)` returns `medium` when the main model is `turbo`.
    """

    if args.english_model:
        return args.english_model
    if args.model == "turbo":
        return "medium"
    return args.model


def uses_openai_english_translation(args: argparse.Namespace) -> bool:
    """Check whether English generation is the cue-text OpenAI path.

    Example: `uses_openai_english_translation(args)`.
    """

    return getattr(args, "english_translation_provider", "openai") == "openai"


def should_compact_subtitles(args: argparse.Namespace, *, is_english: bool) -> bool:
    """Centralize compaction routing so primary and English cues stay aligned.

    Example: `should_compact_subtitles(args, is_english=True)`.
    """

    if args.compact_subs == "none":
        return False
    if is_english and uses_openai_english_translation(args):
        return False
    if not is_english and getattr(args, "compact_primary_for_openai_translation", False):
        return True
    if args.compact_subs == "all":
        return True
    return is_english


def should_soften_period_boundaries(args: argparse.Namespace, *, is_english: bool) -> bool:
    """Gate heuristic period removal behind one option-aware decision point.

    Example: `should_soften_period_boundaries(args, is_english=False)`.
    """

    mode = getattr(args, "compact_soft_periods", cfg.DEFAULT_COMPACT_SOFT_PERIODS)
    if mode == "none":
        return False
    if mode == "all":
        return True
    return is_english
