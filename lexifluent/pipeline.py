"""End-to-end orchestration for download, subtitle generation, reuse, and playback.

Example: `pipeline.run_pipeline(args, paths, out_dir, log_path)`.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import NamedTuple

from lexifluent import i18n
from lexifluent import ai_profiles
from lexifluent import chapters
from lexifluent import cfg
from lexifluent import dutch_spelling
from lexifluent import language_pairs
from lexifluent import media
from lexifluent import mpv_process
from lexifluent import openai_chapters
from lexifluent import openai_translate
from lexifluent import opts
from lexifluent import output_lock
from lexifluent import playback
from lexifluent import pipeline_progress as progress
from lexifluent import proc
from lexifluent import srt
from lexifluent import subtitle_files
from lexifluent import transcription_audio
from lexifluent import transcription_review
from lexifluent import whisper_cloud
from lexifluent import whisper_local
from lexifluent import youtube
from lexifluent import yield_files
from lexifluent import library_db
from lexifluent import vocabulary
from lexifluent import vocabulary_playback
from lexifluent import vocabulary_translate
from lexifluent import vocabulary_worker


class YieldDirs(NamedTuple):
    """Output directories that hold durable media, subtitle, and chapter yields.

    Example: `YieldDirs.from_output_root(out_dir).create()`.
    """

    video: Path
    audio: Path
    subs: Path
    metadata: Path
    chapters: Path

    @classmethod
    def from_output_root(cls, out_dir: Path) -> YieldDirs:
        """Build the standard yield directory layout under one output root.

        Example: `YieldDirs.from_output_root(Path("~/Videos"))`.
        """

        return cls(
            video=out_dir / "videos",
            audio=out_dir / "audio",
            subs=out_dir / "subtitles",
            metadata=out_dir / "metadata",
            chapters=out_dir / "chapters",
        )

    def create(self) -> None:
        """Create all yield directories before a run starts writing files.

        Example: `dirs.create()`.
        """

        for directory in self:
            directory.mkdir(parents=True, exist_ok=True)


class RunYields(NamedTuple):
    """Concrete file yields for one source video and optional AI additions.

    Example: `run_yields.primary.ready()`.
    """

    video: Path
    audio: Path
    primary: subtitle_files.SubtitlePair
    reference: subtitle_files.SubtitlePair
    make_reference: bool
    chapters: chapters.ChapterFiles
    make_chapters: bool

    def all_ready(self) -> bool:
        """Check whether all requested durable yields are already present.

        Example: `if run_yields.all_ready(): ...`.
        """

        reference_ready = (not self.make_reference) or self.reference.ready()
        chapters_ready = (not self.make_chapters) or self.chapters.ready()
        review_done = not transcription_review.pending_path(self.primary.archive).exists()
        return self.video.exists() and self.primary.ready() and review_done and reference_ready and chapters_ready

    def srt_paths(self) -> list[Path]:
        """Return subtitle sidecars in the playback order expected by mpv.

        Example: `playback.play_video(video, run_yields.srt_paths(), prefs)`.
        """

        paths = []
        if self.make_reference:
            paths.append(self.reference.sidecar)
        paths.append(self.primary.sidecar)
        return paths

    def print_paths(self, log_path: Path) -> None:
        """Print the expected media, log, sidecar, and archive yields.

        Example: `run_yields.print_paths(log_path)`.
        """

        print()
        print(f"Video: {self.video}")
        print(f"Audio: {self.audio}")
        print(f"Log:   {log_path}")
        print(f"SRT:   {self.primary.sidecar}")
        print(f"Archive SRT: {self.primary.archive}")
        if self.make_reference:
            print(f"Reference SRT: {self.reference.sidecar}")
            print(f"Reference Archive SRT: {self.reference.archive}")
        if self.make_chapters or self.chapters.ready():
            print(f"Chapters: {self.chapters.archive}")

    def print_done(self, log_path: Path) -> None:
        """Print the final run summary after generation or cheap reuse.

        Example: `run_yields.print_done(log_path)`.
        """

        print()
        print("Done.")
        print(f"Video: {self.video}")
        print(f"Audio: {self.audio if self.audio.exists() else '(deleted)'}")
        print(f"Log:   {log_path}")
        print(f"Subs:  {self.primary.sidecar}")
        print(f"Archive Subs: {self.primary.archive}")
        if self.make_reference:
            print(f"Reference Subs: {self.reference.sidecar}")
            print(f"Reference Archive Subs: {self.reference.archive}")
        if self.chapters.ready():
            print(f"Chapters: {self.chapters.archive}")


class PipelineRunner:
    """Coordinate one subtitle run while keeping state local to the workflow.

    Example: `PipelineRunner(args, paths, out_dir, log_path).run()`.
    """

    def __init__(self, args: argparse.Namespace, paths: dict[str, Path], out_dir: Path, log_path: Path) -> None:
        self._args = args
        self._paths = paths
        self._log_path = log_path
        self._dirs = YieldDirs.from_output_root(out_dir)
        self._cloud = ai_profiles.speech_chain(args)

    def run(self) -> int:
        """Run the full pipeline with cheap-yield reuse as the first-class path.

        Example: `runner.run()`.
        """

        if self._args.download_only:
            # Another video may be transcribed meanwhile, so this step leaves the pipeline lock alone.
            self._prepare()
            print(f"Video: {self._resolve_video()[1]}")
            return 0
        with output_lock.OutputLock(self._dirs.video.parent, "pipeline"):
            run_yields = self._run_locked()
            chapter_path = run_yields.chapters.ensure_mpv() if not self._args.no_play else None
        # Playback may last hours; release write ownership before launching mpv.
        if self._args.no_play:
            run_yields.print_done(self._log_path)
        else:
            self._play(run_yields, chapter_path)
        return 0

    def _run_locked(self) -> RunYields:
        """Resolve and finalize yields while this process owns all pipeline writes.

        Example: CLI and GUI children cannot extract into the same cache concurrently.
        """

        self._prepare()
        source_video_id, video_path = self._resolve_video()
        run_yields = self._build_yields(video_path, source_video_id)
        self._prepare_existing_subtitles(run_yields)
        run_yields.print_paths(self._log_path)
        review_requested = self._args.force_transcription_review
        review_pending = transcription_review.pending_path(run_yields.primary.archive).exists()

        if (
            run_yields.all_ready()
            and not self._args.force
            and not self._force_reference(run_yields)
            and not self._force_chapters(run_yields)
            and not review_requested
        ):
            progress.emit(progress.Stage.FINALIZING, 0.0, i18n.tr("Reusing completed files"))
            self._reuse_ready_yields(run_yields)
            progress.emit(progress.Stage.READY, 1.0)
            return run_yields

        review_source_ready = review_pending and all(srt.file_is_usable(path) for path in run_yields.primary)
        need_primary_generation = self._args.force or (not run_yields.primary.ready() and not review_source_ready)
        if need_primary_generation or review_requested or review_pending:
            pair = opts.language_pair(self._args)
            if pair.learning != pair.reference:
                run_yields.reference.invalidate()
            run_yields.chapters.invalidate()
        need_reference_generation = run_yields.make_reference and (
            (not run_yields.reference.ready()) or self._args.force or self._force_reference(run_yields)
        )
        if need_reference_generation:
            run_yields.chapters.invalidate()
        need_whisper = (need_primary_generation and not self._cloud) or (
            need_reference_generation and not opts.uses_openai_reference_translation(self._args)
        )

        if need_whisper:
            self._ensure_whisper_ready()

        if need_primary_generation:
            self._generate_primary_subs(run_yields)
        else:
            print()
            print("Subtitle file already exists. Use --force to regenerate.")

        review = self._transcription_review(run_yields)
        if review_requested and not need_primary_generation:
            review.begin()
        if transcription_review.pending_path(run_yields.primary.archive).exists():
            progress.emit(progress.Stage.TRANSCRIBING, 1.0, i18n.tr("Checking transcription"))
            review.run()

        if run_yields.make_reference:
            self._generate_reference_subs(run_yields, regenerate=need_primary_generation)
        if run_yields.make_chapters:
            subtitles_changed = need_primary_generation or need_reference_generation
            self._generate_chapters(run_yields, regenerate=subtitles_changed)

        progress.emit(progress.Stage.FINALIZING, 0.0, i18n.tr("Finalizing files"))
        self._delete_audio_if_requested(run_yields)
        if not run_yields.all_ready():
            raise RuntimeError("pipeline finished without all requested usable subtitle and chapter yields")
        progress.emit(progress.Stage.FINALIZING, 1.0, i18n.tr("Files finalized"))
        progress.emit(progress.Stage.READY, 1.0)
        return run_yields

    def _prepare(self) -> None:
        """Install optional tools, create folders and fail early if requested playback cannot run.

        Example: called once at runner startup.
        """

        progress.emit(progress.Stage.PREPARING, 0.0, i18n.tr("Preparing pipeline"))
        if self._args.install_tools:
            from lexifluent import windows_tools

            windows_tools.install()
        if not (self._args.no_play or self._args.download_only):
            mpv_process.require()
        self._dirs.create()
        progress.emit(progress.Stage.PREPARING, 1.0, i18n.tr("Pipeline ready"))

    def _resolve_video(self) -> tuple[str | None, Path]:
        """Resolve, reuse, or download the source video for this run.

        Example: `source_video_id, video_path = self._resolve_video()`.
        """

        if not self._args.url:
            return None, media.resolve_video_path(self._args.video_file)

        source_video_id = youtube.youtube_video_id(self._args.url)
        progress.emit(progress.Stage.DOWNLOADING, 0.0)
        video_path = None if self._args.force else youtube.latest_downloaded_video(self._dirs.video, self._args.url)
        min_duration = getattr(self._args, "min_video_duration", None)
        duration_ms = None
        retry_short = False
        if video_path and min_duration:
            duration_ms = media.probe_duration_ms(video_path)
            retry_short = duration_ms is None or duration_ms < min_duration * 1000
            if retry_short:
                print(f"Existing replay is too short or unreadable; retrying its download: {video_path}")
                video_path = None
        if video_path:
            print()
            print(f"Found existing video yield: {video_path}")
            progress.emit(progress.Stage.DOWNLOADING, 1.0, i18n.tr("Using downloaded video"))
        else:
            proc.require_command("ffmpeg")
            # A prior short final file must not make yt-dlp skip this explicit retry.
            download_args = argparse.Namespace(**(vars(self._args) | {"force": True})) if retry_short else self._args
            with output_lock.OutputLock(self._dirs.video.parent, "download", wait=True):
                # Another run may have finished this same video while this one waited for its turn.
                if not download_args.force:
                    video_path = youtube.latest_downloaded_video(self._dirs.video, self._args.url)
                if not video_path:
                    print()
                    print("Downloading compressed lossy video stream...")
                    video_path = youtube.download_video(
                        self._args.url, self._dirs.video, self._dirs.metadata, self._paths, download_args,
                    )
            progress.emit(progress.Stage.DOWNLOADING, 1.0, i18n.tr("Video downloaded"))

        if min_duration:
            if duration_ms is None or retry_short:
                duration_ms = media.probe_duration_ms(video_path)
            if duration_ms is None or duration_ms < min_duration * 1000:
                found = "unknown" if duration_ms is None else f"{duration_ms / 1000:g}s"
                raise RuntimeError(
                    f"Downloaded replay is shorter than expected ({found}; need at least "
                    f"{min_duration:g}s). The media was kept for inspection; transcription was skipped."
                )

        if source_video_id:
            video_path = youtube.canonicalize_youtube_video_filename(video_path, source_video_id)
            pair = opts.language_pair(self._args)
            youtube.migrate_legacy_youtube_yields_to_video_id(
                source_video_id,
                self._dirs.video,
                self._dirs.audio,
                self._dirs.subs,
                reference=pair.reference if pair.reference != pair.learning else None,
            )

        return source_video_id, video_path

    def _build_yields(self, video_path: Path, source_video_id: str | None) -> RunYields:
        """Derive every concrete yield path from the resolved source video.

        Example: `run_yields = self._build_yields(video, "abc123")`.
        """

        subtitle_base = language_pairs.subtitle_base(self._dirs.video.parent, video_path)
        video_base = source_video_id or subtitle_base.stem
        primary_pair = subtitle_files.SubtitlePair(
            sidecar=subtitle_base.with_suffix(".srt"),
            archive=self._dirs.subs / f"{video_base}.srt",
        )
        pair = opts.language_pair(self._args)
        reference_pair = subtitle_files.SubtitlePair(
            sidecar=language_pairs.subtitle_path(subtitle_base.with_stem(video_base), pair.reference),
            archive=language_pairs.subtitle_path(self._dirs.subs / f"{video_base}.mkv", pair.reference),
        )
        audio_path = self._dirs.audio / f"{video_base}.{self._args.audio_format}"
        chapter_files = chapters.ChapterFiles.in_directory(self._dirs.chapters, video_base)
        return RunYields(
            video=video_path,
            audio=audio_path,
            primary=primary_pair,
            reference=reference_pair,
            make_reference=opts.makes_reference(self._args),
            chapters=chapter_files,
            make_chapters=bool(getattr(self._args, "chapters", False)),
        )

    def _prepare_existing_subtitles(self, run_yields: RunYields) -> None:
        """Hydrate reusable subtitles without repeating generation transforms.

        Example: `self._prepare_existing_subtitles(run_yields)`.
        """

        run_yields.primary.hydrate("primary", self._args, is_reference=False, force=self._args.force)
        if run_yields.make_reference:
            run_yields.reference.hydrate(opts.reference_language(self._args), self._args, is_reference=True, force=self._args.force)

        if transcription_review.pending_path(run_yields.primary.archive).exists():
            return  # Pending review owns exact text spans; defer further normalization.

        # Finalization already compacted and extended generated cues. Repeating it
        # moves end times again and invalidates translation checkpoints on every retry.
        if not run_yields.make_reference or yield_files.stale_path(run_yields.reference.archive).exists():
            return

        if opts.uses_openai_reference_translation(self._args):
            run_yields.reference.align_timings_to(
                run_yields.primary.sidecar,
                self._args,
                label=opts.reference_language(self._args),
                force=self._args.force,
            )

    def _reuse_ready_yields(self, run_yields: RunYields) -> None:
        """Handle the cheap path when all requested yields already exist.

        Example: `self._reuse_ready_yields(run_yields)` avoids expensive generation.
        """

        print()
        print("All requested yields are already present; skipping yt-dlp, ffmpeg, CUDA, Whisper, and OpenAI.")
        self._delete_audio_if_requested(run_yields)

    def _ensure_whisper_ready(self) -> None:
        """Validate local tools and CUDA visibility before Whisper work.

        Example: `self._ensure_whisper_ready()` before generation.
        """

        if not self._paths["whisper"].is_file():
            reason = whisper_local.MISSING.format(device=self._args.device.upper())
            raise RuntimeError(f"{reason} Run {whisper_local.INSTALL} or select hosted transcription in AI providers.")
        proc.require_command("ffmpeg")
        if self._args.device == "cuda":
            print("Checking PyTorch CUDA visibility...")
            if not proc.check_cuda(self._paths):
                raise RuntimeError("CUDA is not visible to PyTorch. Check the NVIDIA driver and install the "
                                   "Whisper CUDA option, or select CPU Whisper or hosted Whisper.")

    def _generate_primary_subs(self, run_yields: RunYields) -> None:
        """Generate the primary SRT from extracted audio and finalize its pair.

        Example: `self._generate_primary_subs(run_yields)`.
        """

        print()
        print(f"Extracting mono 16 kHz lossy {self._args.audio_format} audio...")
        progress.emit(progress.Stage.EXTRACTING, 0.0)
        media.extract_audio(run_yields.video, run_yields.audio, self._args.audio_format, self._args.force)
        progress.emit(progress.Stage.EXTRACTING, 1.0, i18n.tr("Audio ready"))

        print()
        hosts = ", ".join(dict.fromkeys(profile.spec.label for profile in self._cloud))
        backend = f"hosted Whisper on {hosts}" if hosts else "local Whisper"
        print(f"Running {backend}...")
        progress.emit(progress.Stage.TRANSCRIBING, 0.0)
        run_yields.primary.invalidate()
        checkpoint = run_yields.primary.archive.with_suffix(".srt.cloud-asr.json")
        if self._cloud:
            whisper_cloud.transcribe(run_yields.audio, run_yields.primary.sidecar, checkpoint, self._args)
        else:
            whisper_local.run_whisper(
                run_yields.audio, run_yields.primary.sidecar, self._dirs.subs, self._paths, self._args,
            )
        run_yields.primary.accept_sidecar_replacement()
        if self._args.task == "transcribe" and opts.is_dutch_language(self._args.language):
            for path in run_yields.primary:  # Before compaction copies the text to its backups.
                dutch_spelling.correct_file(path)
        run_yields.primary.finalize(self._args, is_reference=False, label="primary")
        if self._args.task == "transcribe" and self._args.transcription_review:
            self._transcription_review(run_yields).begin()
        else:
            transcription_review.pending_path(run_yields.primary.archive).unlink(missing_ok=True)
            run_yields.primary.complete()
        checkpoint.unlink(missing_ok=True)
        progress.emit(progress.Stage.TRANSCRIBING, 1.0, i18n.tr("Speech-to-text complete"))

    def _transcription_review(self, run_yields: RunYields) -> transcription_review.TranscriptionReview:
        """Give the review its evidence: local sound, and the names on the video's own page.

        Example: a saved `metadata/ID.info.json` shows that Verphone is Fairphone.
        """

        audio_probe = None
        if not self._cloud:
            audio_probe = transcription_audio.Probe(run_yields.video, self._paths, self._args, audio=run_yields.audio)
        info = self._dirs.metadata / f"{run_yields.primary.archive.stem}.info.json"
        return transcription_review.TranscriptionReview(run_yields.primary, self._args, audio_probe, info)

    def _generate_reference_subs(self, run_yields: RunYields, *, regenerate: bool = False) -> None:
        """Generate or reuse English subtitles with the selected provider.

        Example: `self._generate_reference_subs(run_yields, regenerate=True)` follows regenerated primary cues.
        """

        if (
            run_yields.reference.ready()
            and not regenerate
            and not self._args.force
            and not self._force_reference(run_yields)
        ):
            print()
            print("Reference subtitle file already exists. Use --force-reference or --force to regenerate.")
            return

        if opts.uses_openai_reference_translation(self._args):
            self._generate_openai_reference_subs(run_yields)
        else:
            self._generate_whisper_translation(run_yields)

    def _generate_openai_reference_subs(self, run_yields: RunYields) -> None:
        """Translate primary cue text through OpenAI while preserving timings.

        Example: `self._generate_openai_reference_subs(run_yields)`.
        """

        run_yields.reference.invalidate()
        if not srt.file_is_usable(run_yields.primary.sidecar):
            raise RuntimeError("primary subtitles are required before OpenAI translation can run.")

        print()
        print(f"Generating {opts.reference_language(self._args)} subtitles from indexed primary cue text with OpenAI...")
        progress.emit(progress.Stage.TRANSLATING, 0.0, i18n.tr("Preparing translation"))
        openai_translate.translate_srt_with_openai(
            run_yields.primary.sidecar,
            run_yields.reference.sidecar,
            self._args,
        )
        run_yields.reference.accept_sidecar_replacement()
        run_yields.reference.align_timings_to(
            run_yields.primary.sidecar,
            self._args,
            label=opts.reference_language(self._args),
            force=False,
        )
        run_yields.reference.complete()
        progress.emit(progress.Stage.TRANSLATING, 1.0, i18n.tr("Translation complete"))

    def _generate_whisper_translation(self, run_yields: RunYields) -> None:
        """Generate English subtitles with Whisper's audio translation task.

        Example: `self._generate_whisper_translation(run_yields)`.
        """

        print()
        print(f"Generating English subtitles from {self._args.language} audio...")
        run_yields.reference.invalidate()
        progress.emit(progress.Stage.TRANSLATING, 0.0, i18n.tr("Preparing speech translation"))
        media.extract_audio(run_yields.video, run_yields.audio, self._args.audio_format, self._args.force)
        whisper_local.run_whisper(
            run_yields.audio,
            run_yields.reference.sidecar,
            self._dirs.subs,
            self._paths,
            self._args,
            stage=progress.Stage.TRANSLATING,
            task="translate",
            language=self._args.language,
            model=opts.whisper_translation_model(self._args),
        )
        run_yields.reference.accept_sidecar_replacement()
        run_yields.reference.finalize(self._args, is_reference=True, label="English")
        run_yields.reference.complete()
        progress.emit(progress.Stage.TRANSLATING, 1.0, i18n.tr("Speech translation complete"))

    def _generate_chapters(self, run_yields: RunYields, *, regenerate: bool = False) -> None:
        """Create a durable bilingual chapter plan from final subtitle cues.

        Example: `self._generate_chapters(run_yields, regenerate=True)` follows new subtitles.
        """

        if (
            run_yields.chapters.ready()
            and not regenerate
            and not self._args.force
            and not self._force_chapters(run_yields)
        ):
            print()
            print("Chapter plan already exists. Use --force-chapters or --force to regenerate.")
            return

        print()
        print("Creating bilingual topic chapters with OpenAI...")
        run_yields.chapters.invalidate()
        progress.emit(progress.Stage.CHAPTERING, 0.0, i18n.tr("Reading timestamped transcript"))
        pair = opts.language_pair(self._args)
        reference_path = run_yields.reference.sidecar if pair.learning != pair.reference and run_yields.reference.ready() else None
        duration_ms = media.probe_duration_ms(run_yields.video)
        source = openai_chapters.ChapterSource(
            video_id=run_yields.video.stem,
            pair=pair,
            primary_srt=run_yields.primary.sidecar,
            reference_srt=reference_path,
            duration_ms=duration_ms,
        )
        chapter_set = openai_chapters.generate_chapters(
            source,
            run_yields.chapters,
            self._args,
        )
        count = len(chapter_set.chapters)
        progress.emit(progress.Stage.CHAPTERING, 1.0, i18n.tr("Bilingual chapters created · {count}", count=count))
        print(f"Created {count} bilingual chapters: {run_yields.chapters.archive}")

    def _delete_audio_if_requested(self, run_yields: RunYields) -> None:
        """Remove the extracted audio cache only when the user requested it.

        Example: `self._delete_audio_if_requested(run_yields)`.
        """

        if not self._args.keep_audio:
            media.remove_audio(run_yields.audio)

    def _force_reference(self, run_yields: RunYields) -> bool:
        """Check whether only the English subtitle yield should be regenerated.

        Example: `self._force_reference(run_yields)` inside skip logic.
        """

        return run_yields.make_reference and bool(getattr(self._args, "force_reference", False))

    def _force_chapters(self, run_yields: RunYields) -> bool:
        """Check whether only the chapter plan should be regenerated.

        Example: `self._force_chapters(run_yields)` keeps subtitles reusable.
        """

        return run_yields.make_chapters and bool(getattr(self._args, "force_chapters", False))

    def _play(self, run_yields: RunYields, chapter_path: Path | None) -> None:
        """Launch mpv with the sidecar subtitles selected for this run.

        Example: `self._play(run_yields, chapter_path)` after releasing write ownership.
        """

        print()
        print("Opening in mpv with subtitles...")
        db = library_db.LibraryDb.at_root(self._dirs.video.parent)
        db.initialize()
        service = vocabulary_worker.VocabularyService(db, vocabulary_translate.WordTranslator(self._args))
        source = vocabulary.Source.local(run_yields.video)
        known = db.video(run_yields.video.stem)
        if self._args.url:
            video_id = youtube.youtube_video_id(self._args.url) or run_yields.video.stem
            source = vocabulary.Source(f"youtube:{video_id}", video_id, video_id,
                                       self._args.url, str(run_yields.video.resolve()))
        if known:
            identity = known.meta.identity
            source = vocabulary.Source(f"youtube:{identity.video_id}", identity.video_id, identity.title,
                                       identity.url, str(run_yields.video.resolve()))
        pair = opts.language_pair(self._args)
        capture = vocabulary_playback.WordCapture(service, source, pair.learning, reference=pair.reference)
        try:
            service.start()
            playback.play_video(
                run_yields.video, run_yields.srt_paths(), playback.PlaybackPrefs.from_args(self._args),
                playback.PlaybackSession(chapter_path=chapter_path, words=capture),
            )
        finally:
            service.close()


def resolve_output_dir(out_dir: str | None) -> Path:
    """Resolve the configured output root or the default yield root.

    Example: `resolve_output_dir(args.out_dir)`.
    """

    if out_dir:
        return Path(out_dir).expanduser().resolve()
    return cfg.default_output_dir().resolve()


def run_pipeline(args: argparse.Namespace, paths: dict[str, Path], out_dir: Path, log_path: Path) -> int:
    """Run the subtitle pipeline through the cohesive runner object.

    Example: `run_pipeline(args, proc.venv_paths(), out_dir, log_path)`.
    """

    return PipelineRunner(args, paths, out_dir, log_path).run()
