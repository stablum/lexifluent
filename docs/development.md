# Development

Running the tests, maintaining interface translations, and releasing new versions. Back to the [README](../README.md).

## Tests And Verification

When changing the project, useful verification commands are:

```powershell
python -m compileall .\lexifluent_cli.py .\lexifluent .\tests
python -m unittest discover -s tests
python -m py_compile .\lexifluent_cli.py
uv run --no-sync python lexifluent_cli.py --help
uv run --no-sync python -m lexifluent --help
uv run --no-sync python lexifluent.pyw --help
```

The tests run offline. `tests/__init__.py` hides the OpenAI key of the environment and `.env`, and
refuses connections to other computers, because a tested window also starts its background jobs.
Only the live trial that `LEXIFLUENT_LIVE_CLOUDFLARE_DB` switches on is exempt.

The tracked tests cover the OpenAI translator's timing preservation, chunk
repair, and checkpoint cleanup; bilingual chapter density, stateless payloads,
validation repair, exact timestamp mapping, persistence, and mpv sidecars;
`SubtitlePair` archive hydration, syncing,
compaction, and backup behavior; metadata-preserving yt-dlp commands; shared
playback policy, CLI seek-step validation, native seek-step save/reload, and
propagation to normal and vocabulary playback; channel normalization and timestamp mapping; SQLite catalog
semantics; playback IPC event handling; the strict configurable watched boundary,
settings persistence and active-session changes, manual completion without fake progress, saved
progress classification, accurate watched percentages (including removed entries
and unknown duration), sticky completion persistence, and one-time activity
announcements; smart
view classification, live transitions, search-scoped counts, combined Pinned and
Other channels navigation and subscription changes, sidecar ingestion;
persisted live-probe pacing, explicit double-click overrides, unknown-state
handling, pending stream releases,
external-file reconciliation, and stale error/progress cleanup;
native table-header resizing, reordering, persistence, and reset behavior;
resizable inspector geometry, long-description containment, and split persistence;
channel checks, added links and downloads beside each other, with separate stop controls and a
schedule that survives an unfinished check; per-channel activity feedback and refreshes before
batch completion, GUI-thread delivery, browsing-state preservation, and partial
results after cancellation; empty and stream-only channel
identity recovery, with failed lookups preserving history; the crucial future-only
automatic-download baseline; bounded adaptive feed scans; and complete-snapshot
retention that preserves local media; playback dispatch during active work,
one-time playback after a repeated pipeline-row activation, target preservation
across selection changes, and cancellation/failure cleanup;
single-Dutch-track mpv selection; invalid-yield repair classification; exact
single-video and filtered removal isolation, composed channel/search/watched
scope, stale/foreign manifests, writer ownership, protected playback and jobs,
removal beside another video's pipeline, leftovers of cancelled downloads,
one-pass directory inventory, junction rejection, and partial-batch cancellation
and file-error reconciliation; and active process-tree cancellation.
`tests.test_youtube_schedule` replays localized refusals, 429 responses and
a 29-channel refresh with simulated time. It checks per-video retries across
restarts, concurrent refusals and whether a separate Python process sees the
desktop cooldown without contacting YouTube. The feed and download tests
cover disabled embedding, unavailable formats and player order.

Lane tests run real workers against a held stand-in for the CLI: the next video
downloads during a transcription, neither step ever overlaps itself, also across
language pairs, Pause and Cancel follow the selected row, a failed download leaves
the transcription alone, and a restart continues with the right step.
Notification tests cover grouped worker delivery on the GUI thread,
baseline/archive/repeat suppression, cancellation after commit,
fixed-delay ID deduplication, current pin membership, immediate deactivation,
silence while the app is in front or mpv is open, hidden-only delivery,
dismissal and hover timers, exact title navigation,
persisted settings, large scrollable batches, and multi-monitor tray positioning.
Practice reminder tests cover snooze/restart persistence, close/Escape/stop,
the 24-hour practice interval across midnight/restart, vocabulary, verb and sentence credit,
long local days, inactivity wording, first practice, both sections in the same
balloon, grouping delay, independent video timeout and practice snooze,
opening without completion credit, settings, and routing into the embedded
Practice tab. Workspace tests cover tab switching with the same catalog search
and quiz question, and reopening Practice from the tray while maximized.
Activity tests exercise real SQLite answers,
both directions, mistakes, idempotency, reported/unanswered questions, local
answer dates, zero days, streaks, and native calendar navigation.
Trend tests check the smoothed practice score on synthetic histories: breaks,
daily noise over slow progress, days with few answers, and the 0–100% limits.
Practice-flow tests cover automatic start/resume, stable answer positions,
double-click and held-key guards, card/answer/keyboard continuation, explanations
and reports, settings-entry isolation, round completion, healthy empty states,
one-round early review, cached opening without variant replenishment, safe
replacement failure, cancellation on close, and no hidden exposures on analytics.
Answer-box tests send keys to the native window while other controls have the
focus, including replaying a dictation in the middle of a sentence.
The progress tests additionally cover protocol round trips, opt-in CLI behavior,
phase weighting, tool percentage recognition, GUI-child scoping, and terminal
failure reporting.
Bootstrap tests cover normal managed-GUI exit propagation and Ctrl+C cleanup;
startup checks cover selective archive reads and local scanning after window creation;
native Windows startup tests check actual window visibility and tray restoration
when Qt's visibility state disagrees with Windows;
loading-screen tests check that the entry point imports no large module, that the
bar never moves back and follows the previous launch, that a damaged launch record is
ignored, that the screen closes before the main window or an error message, and that
Polars keeps working in new threads after it was loaded behind the screen;
the subprocess tests independently require child termination before an
interrupt returns terminal control.

Yield-recovery tests cover failed translation and chapter regeneration followed
by a fresh runner, invalid sidecar recovery from a valid archive, failed atomic
copies, cancelled/forced audio extraction, source/output cache invalidation,
source audio shorter than its video container, and write-lock release before
playback. Ownership tests exercise real cross-process exclusion, abrupt owner
death, PID reuse, live/paused owner protection, old-schema migration, and all
three pruning paths while an unfinished job exists.

Exercise translation, review and correction without making an API call:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_dutch_spelling tests.test_transcription_review tests.test_openai_translate tests.test_translation_review -v
```

The mocked tests exercise exact source timestamps, missing/duplicate translation
repair, cue swaps, sparse correction spans, review coverage, bounded failure,
whole-file mode, and resuming only reviewed checkpoints. They also check the
Luna defaults and model-specific reasoning validation.

Transcription tests cover verified sound-alike replacements, repeated regional
word repairs, lexical limits,
the reported `middelig gebruik` compound confusion, joins/splits inside one cue,
strict cue coverage and restarting an unfinished older-policy review,
punctuation/case isolation, quantity/whitespace protection, doubtful candidate
rejection, exact timestamp/line-break preservation, partial publication and
batch recovery, external edits, GUI issue invalidation, the local opt-out, and
explicit review of cached subtitles without rerunning Whisper.

Audio-gap tests cover bounded internal ranges, overlapping original cues,
absolute retry timestamps, preservation of existing speech, reuse of decoding
policy, confidence/no-speech checks, non-finite scores, repeated noise output,
and skipping ordinary short pauses. Run them without CUDA with:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_whisper_local tests.test_whisper_gaps -v
```

Check compaction routing for default OpenAI mode:

```powershell
python -c "import argparse; from lexifluent import opts; args=argparse.Namespace(compact_subs='reference', reference_translation_provider='openai', reference_subs=True, task='transcribe'); print(opts.should_compact_subtitles(args, is_reference=False)); print(opts.should_compact_subtitles(args, is_reference=True))"
```

Expected output:

```text
True
False
```

For a real API smoke test, use a tiny SRT and the `.env` file. Keep it tiny to
avoid unnecessary cost.

Run the isolated backup and background-startup checks:

```powershell
python -m unittest tests.test_library_backup -v
```

## Chromebook checks

The `chromebook-linux` jobs in [Install smoke tests](../.github/workflows/install.yml)
use clean Debian containers on native x86-64 and ARM64 runners. They install
the [Chromebook configuration](install.md#chromebook) as a regular user,
validate the menu entry and check that Qt can render the installed icon using
the app's desktop file ID. They load Piper and exercise practice and clickable
subtitles with a virtual X11 display. The player test uses real
FFmpeg, mpv and SQLite with a fake translator. ChromeOS Launcher integration,
speaker output and touchpad behavior still require a physical Chromebook.

Keep the 256 × 256 PNG from `logo.ico` as `logo-256.png` when updating the logo.
The [ChromeOS Linux app service](https://chromium.googlesource.com/chromiumos/platform2/+/HEAD/vm_tools/garcon/service_impl.cc#60)
limits icons to 1 MiB.

## Trying The Running App

The tests replace AI, speech and downloads with fakes and never show how a whole
screen behaves. To check a change in the real app without spending money or
touching your learning history, use the [try-app skill](../.claude/skills/try-app/SKILL.md).
It opens the app on a throwaway copy of the library with outside access blocked,
and its scripts can click, type and take screenshots. Claude Code finds it by
itself, and the same commands work by hand.

## Interface Translations

Translations use Python's standard [gettext catalogs](https://docs.python.org/3/library/gettext.html):
English source messages in code, a shared `lexifluent/locales/ui.pot`, and
editable UTF-8 `locales/{nl,fr,it,de,es}/LC_MESSAGES/ui.po` files with shipped compiled
`ui.mo` catalogs. Babel supplies catalog validation/compilation and locale
formatting; Qt supplies [native control translations](https://doc.qt.io/qt-6/localization.html).
No translation API or runtime internet access is needed. Missing messages or
unsupported language codes fall back to English.

For maintenance, wrap complete literal UI messages with `i18n.tr()`, interpolate
named fields **after** translation, and use `i18n.nt()` for singular/plural
messages. Use a gettext context (`ctx="voice style"`, for example) when identical
English words have different meanings, such as Clear in a log versus a voice.
Mark shared source labels with `i18n.mark()` and translate them when
displayed, so importing modules before locale initialization cannot freeze
English labels. Keep persisted keys, model prompts and exercise text separate
from presentation. The extractor reads literal calls from the Python AST;
dynamic dictionary lookups are never mistaken for translatable storage keys.
The supported-language registry lives in `i18n.LANGUAGES`.

Raise and store errors in technical English, and never show them directly.
`library_problems.explain()` turns the text into a
[plain explanation](library.md#when-something-goes-wrong) when it is displayed.
For a new kind of failure, add an entry to its ordered table, with a remedy that
the user can carry out, and add the wording to `tests/test_library_problems.py`.
Lexifluent works without a browser and without a Google login, so a remedy never
sends the user to YouTube's website or to a sign-in there.
The first matching entry wins, so put specific wordings before general ones.
Set `video` on an entry whose wording means something else on the other pages, such
as an HTTP 404 from YouTube.

Pages show failures through `library_problem_view`, which also logs the original
text in the Activity trace: a `ProblemCard(video=False)` where there is room, `line()`
or `report().brief()` in a status line, and `warn()` for a message box. Translate a
message where it is raised only if it is already plain and tells the learner what to
do, such as `NothingToPractice` or a form that is not filled in correctly. Never pass
on text that may contain a key or a hidden passage: see `ai_probe.Failure` and
`library_comprehension._public()`.

After editing UI messages, update catalogs, edit any new translations with a
gettext editor such as Poedit, then compile and validate:

```powershell
.venv\Scripts\python.exe tools\update_translations.py
.venv\Scripts\python.exe tools\update_translations.py --check
.venv\Scripts\python.exe -m unittest tests.test_i18n -v
```

The update command reports missing/fuzzy entries and rejects changed placeholder
names, conversions or format specifications. `--check` also verifies that the
shipped compiled catalogs match their editable sources. The regression tests
render every catalog message, exercise language-specific plurals and separators,
construct the actual settings/practice widgets in all six languages, check
native Save captions and stable exercise identities, and persist a language
through the real Settings save path without restarting in-flight work.

Release verification for **0.6.10**: all 893 catalog messages validate; the
629-test suite has 626 passes, two skips and one existing offscreen Qt Alt+E
verb-help failure (`test_source_english_reveal_is_instant_scoped_and_preserves_typing`).
That same test also fails unchanged on the preceding `0.6.9` commit.

## Documentation

[README.md](../README.md) is the short landing page: what Lexifluent is, the
screenshots, a quick start and an index of these pages. Everything else lives
in one topic page under `docs/`, so each fact has a single home. Update the page
that owns a behavior together with the code change, link to other pages
instead of repeating them, and check that relative links and `#anchors` still
resolve after renaming a heading. `lexifluent/releases.py` links the in-app
update notice to `docs/install.md#first-launch-and-updates`, and the installer
scripts under `tools/` point to `docs/install.md` and `docs/troubleshooting.md`.

`README.md` is also translated into the other
[interface languages](library.md#interface-languages), as `README.nl.md`,
`README.fr.md`, `README.it.md`, `README.de.md` and `README.es.md`. The pages under
`docs/` are in English only. After changing `README.md`, make the same change in
each translation, and use the names that the app shows in that language (from its
`ui.po`) for tabs and exercises. `tests/test_readme.py` checks that every interface
language has a README with the same sections, pictures, links and commands, and
that its links resolve. It cannot notice outdated wording.

## Versioning And Releases

Versions are `major.minor.patch`. The major number changes only on request,
the minor number after considerable changes (at most once every 14 days), and
the patch number for everything else. The version lives in
`lexifluent/__init__.py`, `pyproject.toml` and the `lexifluent` entry of
`uv.lock`. Each release commit starts with the version number and is tagged
with it; the in-app update check looks for those tags on GitHub.

The [one-command install](install.md#install-with-one-command) downloads
`install.cmd`, `install.ps1` and `install.sh` straight from `main`, so a push to
`main` publishes them at once. `StandaloneInstallTests` in `tests/test_install.py`
runs them without a checkout against a local Git origin.

## Possible Future Improvements

These are intentionally not implemented yet:

- Extend the existing YouTube metadata sidecar with subtitle-generation models,
  compaction settings, prompt version, and generation timestamps.
- Add a `--translate-existing-srt` mode for translating an SRT without touching
  video/audio.
- Add an optional OpenAI SDK implementation if API usage grows.
- Broaden tests around SRT parser edge cases, CLI validation, and cheap-reuse
  orchestration without invoking external tools.
- Add provider metadata into generated subtitle comments or adjacent JSON.
- Add better language detection handoff so `--language auto` can still trigger
  English translation when Whisper detects Dutch.
