"""Small policy helpers derived from parsed command-line options.

Example: `opts.should_compact_subtitles(args, is_reference=False)`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from lexifluent import cfg
from lexifluent import language_pairs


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
    """Resolve the reference language, e.g. use source-language glosses for standalone Spanish."""

    primary = primary_subtitle_language(args)
    default_ref = language_pairs.DEFAULT.reference if primary == language_pairs.DEFAULT.learning else primary
    return getattr(args, "reference_language", None) or default_ref


def primary_subtitle_language(args: argparse.Namespace) -> str:
    """Identify the text language, e.g. Whisper's audio translation writes English subtitles."""

    if getattr(args, "task", "transcribe") == "translate":
        return "en"
    language = getattr(args, "language", None) or language_pairs.DEFAULT.learning
    return language_pairs.DEFAULT.learning if is_dutch_language(language) else language.casefold()


def language_pair(args: argparse.Namespace) -> language_pairs.LanguagePair:
    """Provide subtitle prompt roles, including the default Dutch–English policy."""

    return language_pairs.LanguagePair(primary_subtitle_language(args), reference_language(args))


def output_root(args: argparse.Namespace, base: Path) -> Path:
    """Route CLI yields by language and task, for example Spanish into its own cache."""

    profile = language_pairs.Profile.nested_at_root(base)
    requested = language_pair(args) if args.reference_language else None
    if profile is not None:
        managed = profile.pair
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


def whisper_translation_model(args: argparse.Namespace) -> str:
    """Choose the local Whisper model used for audio translation.

    Example: `whisper_translation_model(args)` returns `medium` when the main model is `turbo`.
    """

    if args.whisper_translation_model:
        return args.whisper_translation_model
    if args.model == "turbo":
        return "medium"
    return args.model


def uses_openai_reference_translation(args: argparse.Namespace) -> bool:
    """Check whether the reference subtitles come from cue-text translation.

    Example: `uses_openai_reference_translation(args)`.
    """

    return getattr(args, "reference_translation_provider", "openai") == "openai"


def makes_reference(args: argparse.Namespace) -> bool:
    """Check whether a run writes reference subtitles, e.g. not when both languages are the same."""

    pair = language_pair(args)
    return args.reference_subs and args.task == "transcribe" and pair.learning != pair.reference


def should_compact_subtitles(args: argparse.Namespace, *, is_reference: bool) -> bool:
    """Centralize compaction routing so primary and reference cues stay aligned.

    Example: `should_compact_subtitles(args, is_reference=True)`.
    """

    if args.compact_subs == "none":
        return False
    translated = uses_openai_reference_translation(args)
    if is_reference:
        return not translated  # Translated cues copy the primary's finished timing.
    return args.compact_subs == "all" or (translated and makes_reference(args))


def should_soften_period_boundaries(args: argparse.Namespace, *, is_reference: bool) -> bool:
    """Apply the English word-list heuristic only to English subtitles.

    Example: `should_soften_period_boundaries(args, is_reference=False)`.
    """

    mode = getattr(args, "compact_soft_periods", cfg.DEFAULT_COMPACT_SOFT_PERIODS)
    language = reference_language(args) if is_reference else primary_subtitle_language(args)
    english = language.casefold() in {"en", "english"}
    return english and (mode == "all" or (mode == "reference" and is_reference))
