# Architecture

Design decisions, the internal module map, and invariants to preserve when changing the code. Back to the [README](../README.md).

## Minimal Mental Model

If you remember only one thing, remember this:

```text
Downloaded video is the durable media yield.
YouTube info JSON is the durable source metadata yield.
SQLite retains catalog metadata, subscriptions, and durable download/watch/removal history.
Primary compacted and gap-extended SRT is the timing authority.
OpenAI conservatively checks primary text, then translates text only.
The script renders English onto the primary SRT timings.
Sidecars are for mpv; archives are for durable reuse.
Second runs should be cheap.
Initial channel checks must never auto-download the backlog.
```
## Software Engineering Decisions

### Desktop and command-line launchers

The package entry point and `lexifluent.pyw` start the installed desktop app
through `library_bootstrap.py`. The desktop app uses `lexifluent_cli.py` to run
subtitle jobs from its scratch directory. The CLI delegates the pipeline to
separate modules for media, subtitle processing, translation, and playback.

The split is intentionally responsibility-oriented:

- `cli.py` owns argument parsing.
- `opts.py` owns option-derived policy decisions.
- `cfg.py` is the single source of truth for shared defaults. Each exercise module
  owns [its own](defaults.md#important-defaults).
- `proc.py` owns subprocess execution, stdio setup, tool checks, CUDA probing,
  and the script-local `.venv`.
- `runlog.py` owns timestamped run logging.
- `youtube.py` owns YouTube ID extraction, cache lookup, migration, and yt-dlp
  downloads.
- `media.py` owns local video paths and audio extraction.
- `whisper_local.py` owns Whisper execution and model-cache validation.
- `whisper_cloud.py` owns hosted Whisper: clips, uploads, the choice of account per
  clip, checkpoints and joining.
- `whisper_gaps.py` owns bounded uncovered-audio retries, confidence filtering,
  and insertion without replacing existing speech.
- `dutch_spelling.py` corrects glued time words such as `s'avonds` in new Dutch
  transcripts; `subtitle_respelling.py` applies the same rule once to a saved library.
- `transcription_review.py` owns conservative primary word/punctuation/case
  proposals, independent verification and resumable auditing.
- `transcription_rules.py` decides locally which proposals are small and well-founded
  enough to verify, and applies approved ones to the exact text.
- `video_names.py` reads the names on a video's own page as evidence for that review.
- `transcription_audio.py` checks specific subtitle hypotheses against short
  local clips: an unprompted Whisper decode with surrounding words as anchors for
  split words, or a comparison of both wordings for a word that hardly exists. It also
  transcribes unclear lines again with more speech around them.
- `transcription_rehearing.py` finds the lines that still hold a broken word and repairs
  short phrases in them from those new hearings.
- `whisper_compare.py` scores those two wordings as a separate script, so PyTorch
  never loads in the pipeline process.
- `srt.py` owns the subtitle cue model, SRT parsing/rendering, compaction, and
  gap extension.
- `openai_client.py` owns dotenv loading, Responses API calls, retry behavior,
  and response text extraction.
- `openai_translate.py` owns the indexed-cue translation strategy through
  `OpenAISrtTranslator`, `TranslationChunk`, and `TranslationCheckpoint`.
- `translation_response.py` owns the shared indexed response schema, parsing,
  and stateless request policy for translation and correction.
- `translation_review.py` owns bounded semantic review, coverage validation,
  targeted span correction, and the correction/review budget.
- `subtitle_files.py` owns sidecar/archive repair, compaction backups, timing
  alignment, and pair finalization through `SubtitlePair`.
- `yield_files.py` owns shared atomic yield writes/copies and stale-marker paths.
- `output_lock.py` owns OS-enforced output-root ownership for library instances,
  pipeline writers and downloads.
- `playback.py` owns ASS generation and mpv launch details.
- `pipeline.py` owns end-to-end orchestration, concrete yield paths, and cheap
  reuse through `PipelineRunner`, `YieldDirs`, and `RunYields`.
- `app.py` wires CLI parsing, logging, and pipeline execution.

### Cohesive Runtime Objects

Several modules use small, behavior-bearing value objects instead of passing
long path and state argument lists through orchestration code:

- `subtitle_files.SubtitlePair` keeps the sidecar/archive subtitle lifecycle in
  one place: hydration, archive syncing, compaction backups, gap extension, and
  timing alignment.
- `pipeline.YieldDirs` and `pipeline.RunYields` describe the concrete files for
  one run, while `pipeline.PipelineRunner` owns the workflow state such as
  whether the managed Python dependencies have already been checked.
- `openai_translate.OpenAISrtTranslator` owns chunked translation, repair
  requests, and checkpoint reuse. `TranslationCheckpoint` owns the partial JSON
  persistence contract, and `TranslationChunk` owns chunk labels and context
  windows.

### Script-Local `.venv`

The installer manages `.venv` beside the source checkout with `uv`. This avoids
global Python state and keeps optional inference runtimes isolated.

This was chosen because PyTorch, Whisper, and Python minor versions can be
sensitive. A global Python update should not silently break the workflow.

### Standard Library OpenAI Client

The OpenAI API path uses `urllib` instead of the OpenAI SDK. The reason is
dependency parsimony: the existing venv exists primarily for Whisper and yt-dlp.
Adding the SDK would be convenient but not necessary for one JSON HTTP request.

If future code adds retries, streaming, file uploads, or richer API usage, the
SDK may become worthwhile.

### Exact YouTube ID Cache Matching

The cache lookup uses the YouTube video ID as the filename stem. It does not
guess by newest file. Older `Video title [id]` filenames are still recognized
and migrated to `id.*` when no ID-named target exists.

This prevents a serious UX failure: running the script on a new URL and seeing a
previous video launch because it happened to be the newest local media file.

### Lossy-Only Media Storage

The script avoids lossless video and audio yields. YouTube streams are already
lossy, and Whisper only needs compact speech audio. This keeps disk use under
control.

### Resumable yt-dlp Downloads

The script uses yt-dlp's `.part` files and `--continue` behavior. This keeps
interrupted downloads resumable: if the script is stopped during the download
or before yt-dlp finishes merging streams, the next run can reuse the partial
state instead of downloading the video bytes again.

When the wrapper is interrupted while streaming yt-dlp output, it explicitly
terminates the child process before exiting. That prevents a second run from
starting a duplicate download while an orphaned yt-dlp process is still active.

The cache lookup still treats only final merged media files as durable video
yields. Partial files and yt-dlp intermediate stream files are left for yt-dlp
to resume or clean up on the next download attempt.

### Indexed-Cue OpenAI Translation

The OpenAI path translates indexed cue text in bounded chunks, derived from the
compacted and gap-extended SRT. Each chunk keeps the script's strict cue-count
contract and includes neighboring cue context for terminology continuity. This
is the resilient version of the original whole-document architecture:

- The model sees enough surrounding discourse for local consistency.
- It can translate recurring terms consistently.
- It can avoid locally plausible but globally wrong choices.
- It avoids the large single response that can trigger remote connection resets.
- Completed chunks are checkpointed and reused on rerun.
- The explicit cue JSON format reduces semantic drift where the model merges a
  split sentence into one cue and shifts later translations by one index.
- The source cue JSON is emitted in an even-then-odd index order inside each
  chunk. This keeps neighboring source cues away from each other in the prompt
  while preserving the numeric indexes used to reconstruct the final SRT.

The script validates structured output and reviews cue-local meaning before
checkpointing each chunk. Targeted span corrections are reviewed again with
boundary guards. Only reviewed chunks are reusable, and unresolved findings stop
publication. The script applies accepted translations to the original compacted
and gap-extended cue timings itself; timestamps always come from the Dutch SRT.

### Compact Before Translating

Compacting and extending cue gaps before translation was chosen because the
final Dutch and English files should describe the same subtitle regions. If
English were translated from uncompacted Dutch and then compacted or
gap-extended independently, the two languages could drift in cue count and
timing.

Default OpenAI mode therefore creates this invariant:

```text
primary compacted and gap-extended SRT cues == English translated SRT cues
```

where equality means same number of cues and same start/end timestamps.

### Back Up Before Heuristic Compaction

Compaction is useful but heuristic. The `.uncompact.srt` backup preserves the
pre-compaction text so tuning parameters later does not require rerunning
Whisper.

### Separate Sidecar And Archive Subtitles

Sidecars are for playback. Archives are for persistence. This duplication also
lets the script repair one from the other:

- missing sidecar can be seeded from archive,
- missing archive can be synced from sidecar.

### ASS Only For Secondary Subtitles

The secondary subtitle track is converted to temporary ASS to allow separate
color, font, and position. The primary remains SRT so mpv's primary subtitle
controls remain closer to normal.

### Fail Early On CUDA Mismatch

If `--device cuda` is requested and PyTorch cannot see CUDA, the script fails
before Whisper starts. This avoids surprising multi-hour CPU runs.

## Internal Module Map

High-level groups:

| Module | Responsibility |
| --- | --- |
| `lexifluent.cli` | CLI definition and source disambiguation. |
| `lexifluent.opts` | Language, translation-provider, compaction, and soft-period policy helpers. |
| `lexifluent.cfg` | Shared defaults and choices. |
| `lexifluent.proc` | Subprocess execution, hidden/visible and isolated Windows child policy, process-tree termination, external command checks, CUDA probing, and `.venv` maintenance. |
| `lexifluent.runlog` | Timestamped run logging and log-path creation. |
| `lexifluent.youtube` | Exact YouTube ID cache lookup, yield migration, yt-dlp invocation and shared [player selection](subtitle-pipeline.md#download-design) for video lookups and downloads. |
| `lexifluent.youtube_schedule` | Shared request timing, localized challenge detection and persistent [YouTube pauses](troubleshooting.md#youtube-suspects-a-robot) across desktop workers and CLI processes. |
| `lexifluent.media` | Local video path validation and ffmpeg audio extraction. |
| `lexifluent.whisper_local` | Whisper CLI execution and model-cache cleanup. |
| `lexifluent.whisper_cloud` | Hosted Whisper requests, per-clip dispatch among accounts, checkpoints and clip joining. |
| `lexifluent.srt` | `SubtitleCue`, SRT parsing/rendering, file-yield validation, cue compaction, and gap extension. |
| `lexifluent.openai_client` | `.env` loading, Responses API requests, retries, response text extraction, JSON cleanup, and shared usage reporting. |
| `lexifluent.openai_translate` | `OpenAISrtTranslator`, chunk objects, checkpoint persistence, prompts, repair requests, validation, and English SRT rendering. |
| `lexifluent.dutch_spelling` | Fixed correction of Dutch time words that Whisper glues together, and word positions in the corrected text. |
| `lexifluent.subtitle_respelling` | One-time correction of saved subtitles, with a backup, and of the vocabulary that quotes them. |
| `lexifluent.transcription_review` | Sparse primary word/punctuation/case correction, verification, original-source audit and batch checkpoints. |
| `lexifluent.transcription_rules` | Local limits for proposed corrections, evidence for names, wordings for the audio check and exact-span edits. |
| `lexifluent.video_names` | Title, channel and names from a video's saved info JSON, without links or addresses. |
| `lexifluent.transcription_audio` | Short local audio retries, confident matching of proposed words in their cue, comparison of two wordings, and new hearings of a line. |
| `lexifluent.transcription_rehearing` | Search for broken words that are left, and phrase repairs from several hearings of their lines. |
| `lexifluent.whisper_compare` | Script that scores two wordings of a clip with a cached Whisper model. |
| `lexifluent.whisper_gaps` | Bounded internal audio-gap retries with the same Whisper policy, confidence filtering and preservation of existing cues. |
| `lexifluent.openai_chapters` | Transcript windowing, stateless bilingual chapter prompting, structured validation/repair, and trusted timestamp mapping. |
| `lexifluent.chapters` | Versioned chapter JSON, validation, atomic persistence, and derived mpv FFmetadata rendering. |
| `lexifluent.subtitle_files` | `SubtitlePair` sidecar/archive hydration, syncing, backups, timing alignment, and finalization. |
| `lexifluent.playback` | ASS secondary subtitles, launch-scoped mpv policy, and thread-safe ownership of the active library player. |
| `lexifluent.mpv_ipc` | Launch-scoped duplex IPC, queued seeks, script messages, paced progress, and EOF handling. |
| `lexifluent.mpv_pipe` | Cancellable overlapped Windows pipe reads/writes without reader/writer stalls. |
| `lexifluent.vocabulary` | Source snapshots, Unicode token spans, occurrence context, structured word meanings, and the spelling rules that make two texts the same term. |
| `lexifluent.vocabulary_db` | Relational click history, context caches, leased requests, and derived term/video counts. |
| `lexifluent.vocabulary_terms_db` | What counts as one entry: filing lookups with their reviews under the [complete term](library.md#complete-terms), expressions, and refreshing older entries. |
| `lexifluent.vocabulary_translate` | Complete dictionary terms and strict contextual glosses through the existing OpenAI client. |
| `lexifluent.vocabulary_accretion`, `vocabulary_accretion_worker` | Batched lexical discovery, exact compound structure checks, independent positive-proposal verification and resumable background execution. |
| `lexifluent.vocabulary_accretion_db`, `vocabulary_accretion_schema` | Cached audit stages, source validity, derived-word provenance, transferred quiz failures and unassessed dictation discoveries. |
| `lexifluent.vocabulary_cleanup` | Reviewed spelling repairs, reversible exclusions and independently retained constituents. |
| `lexifluent.vocabulary_maintenance` | Repairs that span vocabulary and practice in one transaction, such as removing a word and retiring its exercises. |
| `lexifluent.listening_tts` / `listening_synth` | Verified Dutch voice assets, content-addressed speech cache and isolated batch synthesis. |
| `lexifluent.listening_voices` / `zonos_speech` / `zonos_install` | Named sound presets, full native Zonos steering strategy and shared verified source/model installation. |
| `lexifluent.library_voice_config` / `library_voice_controls` | Native preset management, local previews, calibrated expression sliders and quick starting styles. |
| `lexifluent.listening_grade` / `listening_db` | Local dictation alignment, relational audio provenance and timestamped replay assistance. |
| `lexifluent.library_listening` | Native concealed listening card, normal/slow replay, background audio recovery, and the mixin that grays out listen buttons during a render. |
| `lexifluent.library_pronunciation` | Shared Read aloud controls, round audio preparation, and gates that gray out buttons until `library_practice_ready` has recorded their clips. |
| `lexifluent.comprehension`, `comprehension_generate`, `comprehension_service` | Grounded long-form Dutch passage contracts, blind independent question audits, shared adaptive vocabulary and checkpointed open grading. |
| `lexifluent.comprehension_schema`, `comprehension_db`, `comprehension_review_db`, `comprehension_stats` | Relational passage stock, immutable answers, partial content credit, lexical evidence and Polars trends. |
| `lexifluent.comprehension_audio`, `library_comprehension_audio` | Cached bounded narration, sequential playback, paragraph navigation and asynchronous speech repair. |
| `lexifluent.library_comprehension`, `library_comprehension_view`, `library_comprehension_controls`, `library_comprehension_progress` | Native reading/listening destinations, concealed transcripts, mixed questions, review rail, round menu and analytics. |
| `lexifluent.correction_queue`, `library_checks` | Shared durable leases, bounded automatic retries after provider faults and independent correction lanes for verb transformations, remote translation, local dictation and open comprehension. |
| `lexifluent.library_queued_writing`, `written_review_db` | Shared submit-and-advance flow, correction sidebar, saved drafts and unread review for verb transformations, translations and dictation. |
| `lexifluent.vocabulary_worker` | Independent durable-save and translation lanes with restart recovery. |
| `lexifluent.vocabulary_playback` | Launch-bound word selection validation and Lua/SQLite acknowledgements. |
| `lexifluent.library_vocabulary` | Native searchable terms, complete occurrence history, and replay. |
| `lexifluent.playback_progress` | Typed playback updates, configurable watched policy, worker-signal encoding that preserves completion, and observed-position fraction math. |
| `lexifluent.pipeline` | `PipelineRunner`, yield directory/path objects, skip logic, generation routing, and playback handoff. |
| `lexifluent.pipeline_progress` | Opt-in structured phase protocol, stage weights, overall progress math, and yt-dlp/Whisper percentage recognition. |
| `lexifluent.library_pipeline` | Controlled CLI pipeline launch, process-tree pause/resume, trace forwarding, and durable progress checkpointing. |
| `lexifluent.app` | Top-level CLI, logging, error handling, and pipeline wiring. |
| `lexifluent.library_types` | Compositional channel, video metadata, local media, playback, and catalog records. |
| `lexifluent.i18n`, `library_locale` | Gettext interface catalogs, named/plural messages, locale formatting and native Qt translations. |
| `lexifluent.library_practice_labels` | Localized presentation of stable practice status and grammar/error codes. |
| `tools/update_translations.py`, `lexifluent/locales/` | Extracted English message template, editable translations, validation and compiled runtime catalogs. |
| `lexifluent.catalog` | The catalog file, its connection settings, table rebuilds for schema changes, and the base for one independent area of SQL, including saved preferences. |
| `lexifluent.language_pairs`, `library_language_pairs` | Language roles drive exercises and subtitle flags. Stable profile keys identify catalogs and live windows. The registry owns names, selection and [legacy pair upgrades](data-and-backups.md#language-pair-catalogs). |
| `lexifluent.library_db` | Composition of the catalog's areas, plus subscriptions, complete-snapshot retention, and playback state. |
| `lexifluent.library_schema` | Startup catalog tables, indexes, and schema changes. |
| `lexifluent.legacy_roles` | One-time upgrade of Dutch–English-named fields, directions, settings and ledger tasks to language roles. |
| `lexifluent.library_backup` | Verified online catalog snapshots, ten-file rotation, partial cleanup, and an independent cancellable startup worker. |
| `lexifluent.library_media_db` | Individual video additions, batched local-file reconciliation and durable sidecar metadata updates. |
| `lexifluent.library_metadata_db` | Paced metadata lookups with a cooldown after each attempt. |
| `lexifluent.library_job_db` | SQLite queue, ownership, next step, progress checkpoints, and retry deadlines for library pipelines. |
| `lexifluent.yield_files` | Atomic staged yield replacement and durable dependency-marker paths. |
| `lexifluent.output_lock` | OS locks for a single library instance, shared CLI/GUI pipeline writes, and downloads, which wait for each other. |
| `lexifluent.library_artifacts` | On-demand metadata sidecars and file-stamped SRT-health/parsed-chapter caches for I/O-free Qt painting. |
| `lexifluent.library_feed` | Bounded adaptive yt-dlp Videos/Streams discovery, Atom timestamps, and full metadata lookup. |
| `lexifluent.library_service` | Local scanning, retention policy, bounded metadata hydration, channel checks, safe auto-download, and playback orchestration. |
| `lexifluent.library_job_service` | One step of a queued video at a time: download, then processing; live checks, recovery after a crash, and recorded failures. |
| `lexifluent.library_channel_service` | Bounded channel-snapshot merging, live transitions, and automatic-download eligibility. |
| `lexifluent.library_channels` | Sidebar subscription presentation and transient per-channel check animation. |
| `lexifluent.library_notifications` | Pinned-discovery aggregation, reminder scheduling, and tray balloon actions. |
| `lexifluent.library_balloon` | Shared native balloon, scrollable video list, hover timer, and monitor-aware placement. |
| `lexifluent.library_practice_reminders` | Daily eligibility, persisted snooze deadlines, reminder settings, and the inline practice section. |
| `lexifluent.practice_activity` | Shared submitted-answer/day accounting, zero-filled rolling week, and habit streaks. |
| `lexifluent.library_practice_activity` | Shared weekly bar chart and a native calendar with selected-day details. |
| `lexifluent.practice_score`, `practice_trend` | Daily score across practice types, and its smoothed trend: a NumPy Kalman filter and RTS smoother with a fading slope, where the evidence of a day sets its weight. |
| `lexifluent.library_practice_progress` | Native dated line chart shared by the progress pages, and the Overall and Vocabulary pages. |
| `lexifluent.library_practice_controls` | Answer targets, guarded mouse/keyboard continuation, and `AnswerField`, which gives every written answer box the keys typed elsewhere in its window. |
| `lexifluent.exercise_options` | Saved options of each exercise, and which options its open round began with, so that a later change resizes or replaces the round. |
| `lexifluent.practice_resize` | Drops or adds unanswered questions in an open round of any exercise with a number of questions. |
| `lexifluent.library_exercise_options`, `library_exercise_settings` | One set of option fields, shown in each exercise's round menu and on the Exercise settings tab. |
| `lexifluent.library_practice`, `library_word_quiz` | Top-level direction pages and independent, resumable word-quiz controllers. |
| `lexifluent.word_dictation` | Writes Word dictation questions on this computer in place of the AI question generator, and decides which of them need the meaning to tell homophones apart. |
| `lexifluent.word_reviews` | Word review evidence shared by quizzes, sentences, verbs and comprehension, and the schedules rebuilt from it. |
| `lexifluent.grammar_practice`, `grammar_db`, `library_grammar` | Grammar topics per language, the built-in Dutch gaps and their translations (`grammar_nl.json`), gap selection, independent review cards, and native rounds and topic progress. |
| `lexifluent.grammar_generate`, `grammar_service` | AI-written gaps with a blind solver, and the stock of approved gaps for languages without a built-in set. |
| `lexifluent.practice_tracks`, `practice_stock` | Shared destination identity and ordered relational standby plans without exposure or answer-history side effects. |
| `lexifluent.practice_sequence`, `library_practice_sequence` | Shared Full practice position, pending modes and guided navigation. |
| `lexifluent.library_practice_ready`, `practice_ready` | Four background workers, per-direction leases, live progress, atomic standby consumption and bounded failure backoff. |
| `lexifluent.practice_ai` | Shared strict Responses transport, language-role instructions for every pair, and dedicated practice model policy. |
| `lexifluent.verb_practice`, `verb_syllabus` | Typed transformation contracts, constrained Dutch syllabus and error-aware NumPy selection. |
| `lexifluent.verb_modes`, `verb_forms`, `verb_tables` | The kind of verb exercise that a round is saved under, and the options, prompts, checked answers and local grading of single forms and whole tables. |
| `lexifluent.verb_generate`, `verb_service` | Independent linguistic generation/audit, bounded repairs, durable correction orchestration and approved-answer fast path. |
| `lexifluent.verb_schema`, `verb_db`, `verb_stats` | Relational typed history, first-attempt transactions, schedule replay and Polars diagnostics. |
| `lexifluent.sentence_score` | Shared local word-edit partial credit from immutable answer/correction text, including historical answers. |
| `lexifluent.verb_catalog_db`, `verb_vocabulary` | Deduplicated vocabulary-to-verb links, contextual lexical audits and incremental import policy. |
| `lexifluent.library_verbs`, `library_verb_controls`, `library_verb_progress` | Native sentence input/correction and inspectable learning trends. |
| `lexifluent.library_verb_forms`, `library_verb_tables` | Native rounds of single verb forms and of conjugation tables, with a field and a mark for each person. |
| `lexifluent.library_model` | Indexed sortable Qt table, in-memory channel/search/smart-view proxy, single-pass facets, and completion-aware watched presentation. |
| `lexifluent.library_progress` | Native pipeline and watched progress-bar rendering. |
| `lexifluent.library_problems` | One ordered table that recognizes stored technical errors and gives each kind a plain title, cause, remedy and action when it is shown. Some kinds apply only to videos or only to the other pages. |
| `lexifluent.library_problem_view` | Problem panel for a video or page, message boxes and status lines, and the actions behind their buttons. Pages find the main window themselves and log the original error there. |
| `lexifluent.library_pipeline_text` | Row labels, tooltips and status-bar captions that combine pipeline progress with an explained problem. |
| `lexifluent.library_layout` | Default, persisted, and resettable table-column and video-inspector geometry. |
| `lexifluent.library_widgets` | Native smart-filter shelf, dialogs, scroll-bounded bilingual chapter inspector, selected-video details, and activity trace. |
| `lexifluent.library_settings` / `lexifluent.library_ai_settings` | Settings and AI providers tabs, including profile editing and the cloud provider guide. |
| `lexifluent.library_ai_routes` / `lexifluent.library_ai_models` | Text and transcription orders, inline provider tests and model selection. |
| `lexifluent.ai_health` / `lexifluent.ai_quota` | Recent text and transcription outcomes, rejected corrections, adaptive selection, recovery, waiting for limits and quota boundaries. |
| `lexifluent.library_resources` / `lexifluent.library_resource_charts` | Native resource dashboard, sortable breakdowns, and usage charts. |
| `lexifluent.resource_storage` / `lexifluent.resource_usage` | Live file inventory and shared daily counters for measured transfers and provider-reported usage. |
| `lexifluent.library_chapter_actions` | GUI chapter generation, live-player seeking, and timestamp-aware playback fallback. |
| `lexifluent.library_window_actions`, `library_window_menus` | Selection, settings, download/repair actions, and translated menu/tray construction. |
| `lexifluent.library_removal_actions` | Per-video removal availability, selected/filtered scope capture, shared exact-file confirmation, and cleanup dispatch in the processing lane or beside other videos' pipelines. |
| `lexifluent.library_removal` | Write ownership of removal batches, pending/playback protection, durable history, and cancellation-safe reconciliation. |
| `lexifluent.library_yields` | Single-pass exact yield inventory, name-only leftover detection, validated manifests, and non-recursive individual-file removal. |
| `lexifluent.task_cancel` | Qt-independent task controls for cooperative pause/resume, cancellation, and active process hooks. |
| `lexifluent.library_workers` | Background Qt task signalling with pause/resume, per-channel catalog updates, and distinct completion, failure, and cancellation outcomes. |
| `lexifluent.library_video_queue` | Visible duplicate-safe FIFO admission, and the choice of the next ready video for each lane. |
| `lexifluent.library_lanes` | The download and processing lanes, their running workers and outcomes, status bar, Pause and Cancel. |
| `lexifluent.library_lookups` | Channel checks and their schedule, added videos and channels, metadata pacing, and folder scans on two workers beside the video lanes. |
| `lexifluent.library_window_support` | Failure messages, independent playback, tray, and shutdown. |
| `lexifluent.library_theme` | Application palette, Fusion style, shared stylesheet, and font scaling. |
| `lexifluent.library_gui` | Main native window, catalog layout, and widget wiring. |
| `lexifluent.library_workspaces` | Tab routing, lazy loading, and Practice opening feedback and retry. |
| `lexifluent.library_bootstrap` / `library_app` | Interruptible managed Qt runtime bootstrap and desktop entry point. |
| `lexifluent.startup` | The stages of a launch, who hears about each step, the progress measured from the previous launch, and preferences read before the catalog is opened. |
| `lexifluent.library_splash` | The [loading screen](install.md#loading-screen), and the silent launch for the tray. |
| `lexifluent.linux_desktop` | Shared Linux menu and login launcher. Settings manages `$XDG_CONFIG_HOME/autostart/lexifluent.desktop` (default `~/.config/autostart/lexifluent.desktop`). |
| `lexifluent.windows_startup` | Exact per-user HKCU Run registration and safely quoted quiet-tray launch command. |

The central data model is:

```python
class SubtitleCue(NamedTuple):
    start_ms: int
    end_ms: int
    text: str
```

This keeps SRT logic timestamp-based internally and avoids string manipulation
until final rendering.

Other structural data models are deliberately close to their behavior:

- `SubtitlePair` owns the two-file sidecar/archive subtitle contract.
- `RunYields` owns the concrete files requested by one source run.
- `TranslationCheckpoint` owns reusable partial OpenAI translation state.
- `ChapterSet` and `ChapterFiles` own authoritative bilingual plans and their
  derived mpv sidecars.
- `VideoMeta` composes identity, origin, and optional details without coupling
  remote metadata to local file state.
- `VideoRecord` adds subscription ownership, optional `LocalMedia`, and optional
  durable `PlaybackState` to that metadata.
- `Catalog` owns the database file and opens every connection. `Catalog.at_root` alone
  knows where an output root keeps it.
- `LibraryDb` composes the areas of SQL as separate `Repo` objects: `db.jobs`,
  `db.metadata`, `db.lexicon`, `db.written`, `db.listening`, `db.stock` (spare rounds),
  `db.prep` (preparation leases and saved-round checks), `db.reviews` (word schedules
  shared by the vocabulary modes) and `db.vocab` (saved words, words from corrected
  mistakes, compound audits and reviewed cleanup).
- Each practice mode has a repository named after it: `db.practice` (the word quiz),
  `db.sentence`, `db.verb`, `db.comprehension`, `db.word_order` and `db.grammar`. The first
  four extend `vocabulary_db.ModeDb`, which gives them `db.vocab` and `db.reviews`.
- Channels and videos, startup upgrades and word removal stay in `LibraryDb` itself. The
  last two span several areas.
- A repository method that takes `conn` joins the caller's transaction, such as
  `db.jobs.insert` during a channel check.
- Services call these named methods instead of writing SQL. Only the correction queue and
  the statistics modules run their own queries, through `db.catalog.connect()`.
- `db.practice_op(kind, name)` is the only place that finds a practice mode's method by
  name, for callers that handle every mode alike.

## Responsiveness And Derived-State Safety

The [loading screen](install.md#loading-screen) has to appear before the large modules load.
`library_app` and everything it imports at the top therefore stay small: no NumPy, Polars,
Pydantic or main window. The rest loads through `library_language_pairs` on another thread,
while the main thread keeps the screen up to date. That other thread stays alive until the app
quits: on Windows, Polars' memory allocator treats the thread that loads it as the main one, and
[crashes the app](https://github.com/pola-rs/polars/issues/31525) when Windows gives the address
of that thread to a later one. Building the main window needs the main thread, so each step is painted at once when it begins, without handling other events that
could reach a half-built window. Code that can take long during a launch announces itself with
`startup.step()`, which does nothing once the window is open.

Channel selection no longer queries SQLite or resets and resorts thousands of
table rows. The complete current catalog lives in one Qt source model and the
selected channel or channel group is applied by its proxy as an in-memory scope.
Stable YouTube IDs have an O(1) row index for pipeline/playback updates and
selection restore; facet counts classify each matching row once instead of
evaluating every view strategy repeatedly. Cell painting formats only the
requested field and never opens or parses a file. Sorting compares plain values, such
as Unix times, because a library of 1,000 videos needs more than 10,000 of them for each
sort; only cells on screen turn theirs into a date or number. Pipeline progress updates do
not recalculate watched facets. The Pipeline facet refreshes only when a row
enters or leaves active work, while percentage updates remain local to that row.
Playback updates refresh watched facets only when their classification can change.

SQLite, media, SRT, and chapter files remain the sources of truth. The only
cross-refresh cache contains derived SRT validity and parsed chapter data. Every
entry carries the authoritative file path, size, and nanosecond modification
time, so changing, replacing, deleting, or creating a sidecar invalidates that
entry automatically. Catalog mutations still trigger a fresh SQLite snapshot.
WAL mode is configured once when the database opens instead of being renegotiated
for every short read connection.

The window also watches the output root and the media, metadata, and chapter
directories for local changes. It coalesces notifications into one scan after
three quiet seconds and waits for active work to finish; it does not poll the
disk. External media deletion or subtitle repair therefore updates the table
and Issues view while the app is open.

Startup and local reconciliation read info JSON only for catalog entries and
local media actually being reconciled. Archived metadata for unrelated historical
videos stays unopened. Channel discovery loads an archived sidecar on demand if
that video reappears, preserving its publication cutoff and preventing repeated
metadata lookups. A scan or check shares each parsed sidecar within that operation;
later operations reread requested files so external metadata edits are respected.
Large archives therefore do not need to be decoded before the window appears.
The launcher also probes the managed Python version and GUI dependencies in one
child process; a launch already inside the managed environment checks its own
module specs directly instead of spawning another interpreter for each module.

Background subprocesses launched from the desktop application—including
dependency setup, channel discovery, downloads, ffmpeg, and Whisper—use
Windows' hidden, no-console process mode. mpv uses a distinct visible-application
policy: its console is suppressed, but its video window, taskbar icon, and
Alt+Tab entry remain visible. This keeps computational work visually quiet
without hiding the application the user explicitly asked to open.

Open the **Activity trace** tab for a full-window view of the same live log.
Lines starting with **AI →** identify outgoing generation, transcription and
speech requests by task, provider and model when available. Each retry (↻)
or fallback gets its own line. These summaries omit prompts, replies and keys.
For practice, the log distinguishes preparation from answer correction and
names the exercise, including the language direction where applicable.
Local grading and cached rounds generate no AI request lines.
A line indicates an attempt, not a successful result or a confirmed charge.
**Copy all** and **Clear** act on the shared history in both views.
Choose **View → Activity trace** or press **Ctrl+Shift+L** to open the dockable
trace panel. It timestamps download progress, command lines, ffmpeg and Whisper
output, OpenAI translation/chapter stages and token usage, channel checks, task
completion, and failures. The newest 5,000 lines are retained in memory even
while the panel is hidden; **Copy all** and **Clear** are available in the
panel. Visibility is remembered across launches. Durable per-video pipeline
logs continue to be written under `logs\`.

## Maintenance Invariants

Start by preserving these invariants:

1. A second run on the same URL with all yields present must skip yt-dlp,
   ffmpeg, CUDA, Whisper, and OpenAI.
2. URL cache hits must be by exact YouTube video ID, not newest file.
3. Default OpenAI English translation must use the compacted and gap-extended
   primary SRT.
4. Default OpenAI English output must have the same cue count and timestamps as
   the compacted and gap-extended primary SRT.
5. Do not independently compact OpenAI English output after translation.
6. Do not print or commit `.env` or API keys.
7. Keep video and subtitle yields under the default [output root](data-and-backups.md#output-root), and
   keep using a library folder from before the project was renamed.
8. Keep video storage lossy.
9. Keep local Whisper/PyTorch dependencies in `.venv` beside the script.
10. Preserve sidecar/archive repair behavior.
11. Preserve the timestamped run log and avoid logging secrets.
12. Keep the first channel check as a no-download baseline.
13. Keep GUI downloads routed through the existing one-video CLI pipeline.
14. Keep GUI and CLI mpv behavior routed through `PlaybackPrefs` and
    `playback.play_video`.
15. Keep YouTube metadata sidecars outside `videos\`; rebuild catalog metadata
    from local files while preserving personal history and subscriptions in SQLite.
16. Keep hidden subprocesses observable through the timestamped activity trace.
17. Keep structured GUI progress opt-in so direct CLI output remains unchanged.
18. Keep a terminal-launched library interruptible without orphaning pythonw.exe.
19. Keep watched progress monotonic and mark videos watched above the configured threshold, manually, or on
    confirmed mpv EOF, storing the timestamp separately from the actual position.
    Keep the displayed percentage and bar fill independent of watched status.
20. Keep playback IPC launch-scoped; never rewrite or bypass the user's mpv
    configuration.
21. Keep smart-view predicates single-sourced with their facet counts; channel,
    search, and view scopes must remain independently composable.
22. Persist new channel placeholders before network discovery and allow multiple
    additions while busy. Run YouTube lookups on their own two workers, so that
    checks and the video lanes never wait for each other.
23. Keep chapter requests stateless and separate from translation requests;
    model output selects transcript-window indexes, never authoritative times.
24. Keep chapter JSON authoritative and FFmetadata derived; never rewrite the
    downloaded media or the user's mpv configuration for chapters.
25. Preserve a minimum default chapter density of one per four minutes, so an
    hour-long video receives at least 15 chapters.
26. Route chapter jumps only to a matching active library player; otherwise use
    the existing launch-at-time path, without persistent mpv configuration.
27. Keep table-column and inspector-split state in the existing settings store,
    with shipped defaults and visible reset actions.
28. Bound each channel section, expand only to recover known overlap, prune only
    complete snapshots, and preserve all download, watch, and removal history.
    Commit the Atom comparison key with the snapshot. An unchanged feed only
    advances the check time, so it cannot postpone the next full scan.
29. Ignore Shorts in subscriptions and treat absent Videos/Streams tabs as valid
    empty sections; resolve channel identity independently before saving a snapshot.
30. Do not establish the automatic-download baseline from a partial channel
    refresh; surface the warning and retry safely.
31. Run downloads and video processing in separate lanes, each one video at a time
    across all language pairs. A job's saved `fetched` flag chooses its lane, so that
    a restart, retry or repair never downloads again needlessly.
    Keep visible mpv playback independent from both lanes,
    while retaining live watched progress and pipeline status.
32. A completed stage must correspond to usable durable yields; missing, empty,
    corrupt, and cue-less SRT files remain repairable Issues.
33. Cancel or pause only one running video and its isolated child process tree: the
    selected one, otherwise the processed one. Do not stop the other lane, independent
    playback, a channel check, or queued work. Stopping a check likewise leaves
    running videos alone.
34. Remove selected or filtered videos' yields only through exact inspected
    manifests, one non-recursive unlink at a time. Attribute each filename, ID-only
    or title-based, to at most one video. Freeze filter matches before
    preview, protect pending work and players in batches, and record completed
    removals before reconciliation; keep catalog rows, dates, and watched progress
    permanently, including after partial cancellation or failure. Offer removal
    for any video with files, blocked only by that video's own pipeline or another
    removal; hold back the next queued videos until it finishes, and never let a
    concurrent media scan restore a removed entry.
35. Derive changing live status from scheduled flat channel listings or an
    explicitly requested full lookup; only an explicit row double-click may
    bypass per-video lookup cooldowns. Every request respects the shared
    YouTube pause. Keep sidecars for durable metadata rather than
    current stream state.
36. Reconcile external file edits from debounced directory notifications while
    video work and lookups are idle, without periodic filesystem scans.
37. Persist dependent-yield invalidation before upstream regeneration; keep
    old files unavailable until validated replacements complete.
38. Never overwrite a usable subtitle archive from a damaged sidecar, and
    stage durable replacements so a failed write preserves the previous file.
39. Reuse audio only with successful extraction/validation evidence matching
    the current source and cached audio revisions.
40. Preserve unfinished pipeline jobs through every catalog pruning path and
    recover only work whose process owner is gone.
41. Enforce one native-library instance and one yield generator per output root;
    only removal may run beside it, for videos other than the one it processes;
    release write ownership before independent playback.
42. Notify only post-baseline discoveries from currently pinned subscriptions;
    batch all channels before downloads and retain committed results on cancellation.
    Discard alerts, never queue them, while the user is in the app or watching.
