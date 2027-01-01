# Data, catalogs, and backups

Where each learner profile keeps its data, automatic catalog backups, restoring them, and schema migrations. Back to the [README](../README.md).

## Output Root

A new installation keeps its library, media and logs in `~/Videos/lexifluent`.
If `~/Videos/yt-whisper-subs` exists, Lexifluent keeps using it: that was the
folder name before the project was renamed, and the catalog stores absolute media
paths. Both the desktop app and the command line follow this rule. When Windows
blocks the Videos folder, Lexifluent uses the
[fallback folder](install.md#windows). Pass `--out-dir` to choose another folder.

The output root's `library/youtube-schedule.sqlite3` stores the shared
[YouTube pause](troubleshooting.md#youtube-suspects-a-robot), request timing
and pending player retries. Each pending retry stores a hash of the operation
and video ID, removed when that retry starts. The file contains no account
information, plain video IDs or URLs. It is separate from per-profile backups.

`library/last-launch.json` holds the app version and the number of steps and seconds of each
part of the last visible launch, for the [loading screen](install.md#loading-screen). You can
delete it at any time. The next launch then uses rough proportions.

## Language-Pair Catalogs

Each [learner profile](language-pairs.md#create-or-switch-profiles) has a
catalog root containing `library/catalog.sqlite3`, media, subtitles and chapters.

| Profile | Catalog root relative to the output root |
| --- | --- |
| Original Dutch–English | The output root itself |
| First profile for any other pair | `language-pairs/<learning>-<reference>/`, for example `language-pairs/es-fr/` |
| Additional profiles | Numbered folders such as `language-pairs/nl-en-2/` and `language-pairs/es-fr-2/` |

**Upgrading** keeps every existing catalog in place as its pair's first
profile, including your last selection. You can name it without moving files.
Lexifluent reads the old pair list directly. On the first change, it saves
the old `library/language-pairs.json` as `library/language-pairs.pre-profiles.json`
beside it before atomically saving the profile names and selection. If either
step fails, the original registry stays in use. Installations with only the
default catalog may have no registry until the first change.

Include the current registry when copying the catalogs to another machine.
Automatic database backups cover each catalog separately. They do not include
the registry or media. Standalone CLI runs use a separate cache keyed by source language
and Whisper task. With no reference track configured, standalone chapter titles
and word glosses use the subtitle text's language. Each opened catalog gets the
same startup backup policy.

Every pair stores exercises, grades and preferences under the same
language-role names. Bilingual fields are `learning_text`, `reference_text`,
`learning_forms`, `reference_forms` and `reference_translation`. Practice directions are
`to_reference` (read the learning language, answer in the reference language),
`to_learning` (the reverse), `dictation` (whole sentences), `sound_alike` and
`word_dictation`, so tracks read, for example, `sentence:to_learning`. AI providers receive exactly these names for every
pair, preceded by the pair's actual language names. Only the Dutch–English
verb transformations keep English-specific field names such as `source_english`.

## Automatic Database Backups

Every library startup, including a quiet tray launch, schedules one
database backup on its own background worker. The window opens without waiting
for the copy, and channel checks, downloads, and playback keep their own workers.
Backups live in `<catalog root>/library/backups`, beside `catalog.sqlite3`.
The catalog contains subscriptions,
watch history, settings, vocabulary, and all practice modes and answer history.

The SQLite online backup API includes committed WAL changes while the library
continues using its database. Each snapshot is checked with SQLite's full
integrity check and published as a standalone timestamped `.sqlite3` file only
after it succeeds. The newest **10 automatic backups** are retained; older
automatic snapshots are deleted after the new one is verified. Other filenames
are left alone. At the current catalog size, ten snapshots use about 155 MiB;
space scales with the size of the database. Media and cached speech are not copied.

Failures appear in **View → Activity trace** without a blocking dialog. Failed
or cancelled copies are removed, and unfinished copies from a crashed process
are cleaned up at the next startup. Backup work times out after two minutes;
Quit requests cooperative cancellation without waiting on the GUI thread.
A failed copy or integrity check preserves the previous successful backups.

To restore a snapshot, quit the library and any CLI process using that catalog
root. In the intended profile's folder, preserve the current catalog and any `catalog.sqlite3-wal` and
`catalog.sqlite3-shm` companions elsewhere, then copy the chosen snapshot to
`library/catalog.sqlite3` with no old WAL/SHM files alongside it. Reopen the library.

## Schema Versions And Migrations

Add future schema changes as new steps in `library_schema.py`. Changes to the
fresh-install schema also need a migration for catalogs already in use.
The migration tests open a frozen catalog from a shipped release and compare
its upgraded structure with a fresh catalog. Schema 3 adds the practice
preparation failure reason to existing catalogs and preserves their rounds,
answers, and preparation state. Schema 5 renames the original Dutch–English
names (`dutch`, `english`, `nl_en`, `en_nl`, `listen_nl`, `sound_nl`) to the
language roles described under [Language-Pair Catalogs](#language-pair-catalogs). It renames
columns, rebuilds `CHECK` constraints, and rewrites stored JSON documents,
directions, track names and settings keys in every catalog, whichever release
created it. `legacy_roles.py` is the only module that still knows the old names.
The app-wide `library/resource-usage.sqlite3` and `library/ai-routing.sqlite3`
ledgers rename their recorded tasks the first time the new version opens them.
Schema 6 adds a separate table for unfinished [sentence builds](practice.md#word-order-and-phrase-and-clause-order)
without changing approved questions, active rounds or grades. Schema 7 adds the
translation, model and prompt version of AI-written gaps to the
[grammar](practice.md#grammar-practice) questions. Schema 8 files each saved lookup, with its
clicks, answers and review dates, under its [complete term](library.md#complete-terms)
instead of the clicked spelling. If forms with separate schedules come together, their answers
are replayed in time order into one schedule. Unopened Sound alike questions about another
form of the word are retired. Schema 9 records for each queued video whether its file has been
[downloaded](library.md#pipeline-progress-and-diagnostics), so that a restart continues with the right step.
Schema 10 gives the [commas](practice.md#commas-as-blocks) in saved Word order and Phrase and clause order
exercises their own blocks. It renumbers the blocks in questions, open rounds, answers and
unfinished drafts, and keeps every recorded score. Schema 11 allows rounds of
[conjugation tables](practice.md#conjugation-table) and keeps all earlier verb rounds.
Schema 12 allows questions, rounds and review dates of [Word dictation](practice.md#word-dictation)
and keeps all earlier word rounds. Schema 13 takes sentence punctuation and curly apostrophes out of
saved [terms](library.md#complete-terms). Spellings that become the same term share one entry and
schedule, and unopened exercises that quoted the old punctuation are retired.
Schema 14 corrects misspelled [Dutch time words](subtitle-pipeline.md#dutch-time-words) such as
`s'avonds` in the saved subtitles of a Dutch library: the copies in `videos` and `subtitles`
and their uncompacted backups. The original files that change are first stored together in
`library/backups/subtitles-before-spelling-*.zip`, which stays until you remove it. Translations
are left alone, and so are a video whose transcription review is unfinished and a file that
cannot be written, for example because it is read-only. Sentences quoted by
saved words, questions and finished answer checks change along with the files, so clicked words
stay underlined and keep their translation.

The app tracks the schema independently in each SQLite catalog. On first
opening an older schema, it takes a verified snapshot of committed data,
applies the pending migrations in one SQLite transaction, and checks foreign
keys before committing. A failed upgrade rolls back and reports the catalog
path and the snapshot path if one was created. Catalogs from a newer schema
require a newer app version.

Pre-upgrade snapshots are named `catalog-before-vN-*.sqlite3` and stay alongside
the daily snapshots until you remove them. Use the restore steps under
[Automatic Database Backups](#automatic-database-backups) to open
a pre-upgrade snapshot with the previous app version. To bring back the subtitles from before
schema 14 as well, unpack `subtitles-before-spelling-*.zip` into the profile's folder.

## App-Wide Ledgers

Two SQLite ledgers under `<output root>/library` are shared by every language
pair, the desktop app and the CLI. Neither stores prompts, replies, learner
answers or credentials.

- `resource-usage.sqlite3` holds the daily transfer, token and model-performance
  counters shown in the [Resources tab](library.md#resources).
- `ai-routing.sqlite3` holds recent provider outcomes and cooldowns used by
  [adaptive text routing](ai-providers.md#adaptive-text-routing).
