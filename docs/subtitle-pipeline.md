# Subtitle pipeline

How a video becomes reviewed bilingual subtitles and chapters: download, transcription, review, translation and compaction. Back to the [README](../README.md).

## Intended Workflow

The script is optimized for this workflow:

1. Run it on a Dutch YouTube video.
2. Keep a local lossy video file under `videos` in the
   [output root](data-and-backups.md#output-root), named from the YouTube video ID.
3. Generate Dutch subtitles locally with Whisper, then retry bounded internal
   gaps for confident speech that the first decode omitted.
4. Compact the Dutch subtitle cues so fragmented speech becomes easier to read,
   then extend cue end times slightly into following silence. Check new
   transcriptions for rare sound-alike errors plus clear punctuation/case errors
   before generating translations or chapters.
5. Send the compacted and gap-extended Dutch cue texts to the OpenAI API as
   bounded indexed JSON chunks whose cue order is dispersed inside each batch.
6. Receive natural English translations with the exact same cue count and time
   markings as the compacted and gap-extended Dutch SRT.
7. Store subtitle archives under `subtitles` in the output root.
8. Store the `.srt` sidecars beside the video so `mpv` can discover them.
9. When requested, generate durable primary-language/English topic chapters
   whose boundaries are mapped locally to real subtitle timestamps.
10. Write a timestamped run log under `logs` in the output root.
11. Re-run cheaply: if the video and requested subtitles/chapters already
    exist, skip download, audio extraction, CUDA checks, Whisper, and OpenAI,
    then just open `mpv`.

The script can also be used on a local video file, can skip playback, can avoid
English translation, and can fall back to Whisper's built-in audio translation.

## What The Script Produces

For a YouTube URL, the default [output root](data-and-backups.md#output-root) on a new installation is:

```text
C:\Users\<you>\Videos\lexifluent
```

Inside it:

```text
lexifluent\
  .tmp\
    download.lock
    library.lock
    pipeline.lock
  videos\
    youtube_id.mkv
    youtube_id.srt
    youtube_id.en.srt
  audio\
    youtube_id.opus
    youtube_id.opus.source.json
  logs\
    youtube_id-YYYYMMDD-HHMMSS.log
  metadata\
    youtube_id.info.json
  subtitles\
    youtube_id.srt
    youtube_id.srt.transcription-review.json
    youtube_id.en.srt
    youtube_id.uncompact.srt
    youtube_id.en.uncompact.srt
  chapters\
    youtube_id.chapters.json
    youtube_id.chapters.ffmetadata
  library\
    catalog.sqlite3
    backups\
      catalog-YYYYMMDDTHHMMSSffffffZ.sqlite3
```

The application-owned `.tmp` directory is the explicit working directory for
GUI-launched pipelines and the explicit yt-dlp temporary path. This prevents a
Windows shortcut, startup entry, or shell launch from redirecting scratch files
into an inherited directory such as `C:\Windows\System32`. Its contents are
transient and are never treated as durable video yields.

The exact `.uncompact.*` files appear only when compaction changed an existing
subtitle file and a backup did not already exist.

When upstream subtitles are regenerated, `.en.srt.stale` in `subtitles\` and
`.chapters.json.stale` in `chapters\` record unfinished downstream work.
These markers survive failure, cancellation, and restart; they disappear only
after usable replacements are committed. Old outputs remain on disk while
marked stale and are not treated as ready or shown as current chapters.

For YouTube URLs, filenames are based on the video ID instead of the title. This
avoids title punctuation, Unicode, path length, and title-change problems. If an
older title-based yield such as `Video title [youtube_id].mkv` exists, the
script migrates it to `youtube_id.mkv` when the ID-named target does not already
exist. Local video files still use the local file stem.

The script writes subtitles in two places:

1. Sidecar subtitles beside the video, for `mpv` auto-detection:
   `videos\youtube_id.srt` and `videos\youtube_id.en.srt`.
2. Archive subtitles under `subtitles\`, so subtitle yields survive even if
   sidecars are moved or missing.

This duplication is intentional. Sidecars are for playback ergonomics. The
archive directory is for durable yield tracking.

Chapter JSON is the authoritative bilingual plan, including exact millisecond
boundaries, generation time, language, model, and video duration. The adjacent
FFmetadata file is a derived mpv input. It can be reconstructed from JSON and
does not modify or remux the downloaded video.

Every new YouTube download also writes the extractor's cleaned `.info.json`
under `metadata\`, embeds normal media metadata into the downloaded container,
and embeds the info JSON as an MKV attachment when the container supports it.
The sidecar is the catalog's durable source for title, channel, upload time,
duration, views, description, thumbnail URL, source URL, and other yt-dlp
fields. Its `live_status` is only a past observation: fresh channel listings or
an explicitly requested video lookup take precedence for current stream state.
The library database is a query cache and subscription store; deleting it does
not delete any videos or metadata sidecars, and the next library start can
rebuild local download state.

Privacy note: yt-dlp warns that info JSON can contain personal information and
temporary extractor URLs. Keep the `metadata\` directory private; the project
does not upload these sidecars or put them in the repository. Only the public
title, the channel and names found on the video's page go to the AI provider, as
part of the [transcription review](#conservative-transcription-review).

The video file is intentionally not lossless. New downloads try 720p, then
480p, then higher than 720p, then remaining lower resolutions. This saves disk
space when 480p is available alongside higher resolutions but 720p is missing.
The yt-dlp format selector keeps YouTube's already-compressed audio/video streams
and merges them into an `mkv` container without resizing or re-encoding. Audio
extracted for Whisper is also lossy, defaulting to Opus at 48 kbps, mono, 16 kHz.

## The End-To-End Pipeline

The main flow is:

```text
parse args
start timestamped run log
resolve source
  if URL:
    find exact cached video by YouTube ID unless --force
    otherwise download with yt-dlp
    if requested, check local media duration before reusing it or transcribing
    canonicalize URL yields to video-id filenames
  if local file:
    resolve local path
derive yield paths from video ID for URLs or video stem for local files
hydrate missing sidecar/archive subtitle pairs
compact existing subtitles when needed
extend subtitle cues into following silence when needed
print yield paths
if all requested yields exist and not --force:
  skip expensive work
  optionally delete audio
  optionally play in mpv
otherwise:
  decide whether Whisper is needed
  if Whisper is needed:
    ensure .venv
    check ffmpeg
    check CUDA if --device cuda
  generate primary subtitles if needed
  review new/pending primary text; optionally review cached primary on explicit request
  generate English subtitles if requested and needed
  generate bilingual chapters if requested and needed
  optionally delete audio
  optionally play in mpv
```

The most important engineering property is parsimony: the script should not
consume bandwidth, GPU time, CPU time, or OpenAI API calls when the requested
yields are already present.

## Yield Reuse And `--force`

On normal runs, the script reuses existing yields.

Missing or invalid subtitle sidecars are restored from a usable archive before
generation is considered. A usable canonical copy takes precedence over an
older uncompacted backup. Invalid sidecars never overwrite usable archives;
copying, transforming, and replacing subtitle files uses atomic staged writes.

Primary regeneration marks English and chapters stale before generating new
cues. English regeneration marks chapters stale too. A retry therefore resumes
unfinished dependent stages even when obsolete files still parse successfully,
while retaining a primary or English replacement that already succeeded.
Unrequested dependent stages remain marked stale for a later requested run.

Audio extraction also writes into a staging file and promotes it only after
ffmpeg succeeds and ffprobe validates the output. When the source audio stream
reports a duration, the result must match within 2% or 500 milliseconds,
whichever is larger. This compares audio stream length rather than the whole
video, which can legitimately continue after its audio ends. A `.source.json`
record binds the validated cache to the source and audio file revisions.
Unvalidated, externally modified, or differently sourced audio is rebuilt when
extraction is needed. A failed replacement preserves the previous audio.

For URL input, the video cache lookup is intentionally exact. The script extracts
the YouTube video ID from supported URL shapes and looks first for a final media
file whose stem is exactly `video_id`. It also recognizes the older
`Video title [video_id]` cache form so existing downloads can be migrated. It
does not pick "the newest downloaded video" as a fallback. That earlier behavior
was risky because a new URL could
accidentally play a previously downloaded video.

Supported YouTube URL shapes include:

- `https://www.youtube.com/watch?v=VIDEO_ID`
- `https://youtu.be/VIDEO_ID`
- `/shorts/VIDEO_ID`
- `/live/VIDEO_ID`
- `/embed/VIDEO_ID`
- `/v/VIDEO_ID`

If everything requested already exists, the script prints a skip message and
does not run yt-dlp, ffmpeg, CUDA probing, Whisper, or OpenAI. It still launches
`mpv` unless `--no-play` is set.

`--force` means:

- Re-download URL videos instead of reusing a cached one.
- Pass `--force-overwrites` to yt-dlp.
- Regenerate subtitles.
- Do not fall back to an existing final video if yt-dlp fails during a forced
  redownload.

This is deliberately strong. It is useful when a previous yield is corrupt or
when the user wants to replace old English subtitles with the current OpenAI
translation path. It is also expensive.

If only one yield is unwanted, manually deleting that yield can be cheaper than
using `--force`. For example, deleting only `*.en.srt` lets the script regenerate
English translation from an existing primary SRT without re-downloading video or
rerunning Whisper.

`--force-reference` is the supported shortcut for that common case. It keeps the
cached video, audio, and primary Dutch subtitles, then regenerates only the
Dutch-to-English subtitle yield when English generation is enabled for the run.

`--force-chapters` similarly implies `--chapters` and regenerates only the
chapter plan from reusable subtitles. It does not redownload the video, and it
does not rerun Whisper when primary subtitles already exist. Direct CLI chapter
generation remains opt-in so established one-video CLI interaction and API cost
do not change unexpectedly; native-library downloads explicitly enable it.

## Source Handling

For video processing, choose exactly one source.

- positional `source`
- `--url`
- `--video-file`

If a positional source starts with `http://` or `https://`, it is treated as a
URL. Otherwise it is treated as a local video file.

Local video files are resolved with `Path(...).expanduser().resolve()` and must
already exist.

## Download Design

The download command is built around yt-dlp:

```text
python -m yt_dlp
  --js-runtimes <installed deno-or-node>
  --no-playlist
  --windows-filenames
  --part
  --continue
  --progress
  --progress-delta <seconds>
  -f <format selector>
  --merge-output-format <container>
  --write-info-json
  --embed-metadata
  --embed-info-json
  --print after_move:filepath
  -o "%(id)s.%(ext)s"
  -o "infojson:<metadata directory>/%(id)s.%(ext)s"
```

Design notes:

- Guest YouTube downloads and library lookups run with `--ignore-config` so
  personal yt-dlp settings, including account cookies, stay outside Lexifluent.
  yt-dlp can use the guest cookies YouTube issues during that run. Lexifluent
  does not save a cookie jar or import browser data in this mode. The
  [browser cookie option](cli.md#command-line-reference) is an explicit opt-in.
- `--no-playlist` avoids accidentally downloading an entire playlist.
- `--windows-filenames` prevents filenames that are awkward on Windows.
- `--part` and `--continue` keep yt-dlp's normal resume behavior explicit, so
  interrupted downloads can continue instead of fetching the same bytes again.
- `--progress-delta` defaults to `1`, so progress output is visible but not too
  noisy.
- `--write-info-json` preserves the full cleaned extractor result outside the
  media container, where the catalog can ingest it cheaply.
- `--embed-metadata` adds standard title, uploader, date, description, and
  related tags supported by the selected container.
- `--embed-info-json` also attaches the complete JSON to MKV when supported.
- The typed `infojson:` output template keeps metadata under `metadata\`
  instead of cluttering `videos\`. A typed output template is used instead of
  `--paths`, because yt-dlp ignores `--paths` when the main media template is an
  absolute path.
- `--print after_move:filepath` gives the script the final filename.
- The output filename is the extractor/video ID only, which avoids title-derived
  filesystem problems and makes exact cache lookup direct.

The default format selector is:

```text
bv*[height=720]+ba/b[height=720]/bv*[height=480]+ba/b[height=480]/bv*[height>720]+ba/b[height>720]/bv*[height<720]+ba/b[height<720]/bv*+ba/b
```

This tries four stages: exactly 720 pixels high, exactly 480 pixels high,
higher than 720 pixels, then remaining lower heights. Within each stage it
selects the best video stream with the best audio, or a combined format. Formats
with unreported heights are a last resort after all known heights. The stages
are checked before transport preferences on HLS retries. These are compressed
source streams; the script does not resize or re-encode them.

In **Settings**, choose **Preferred video resolution** (360p through
4320p, or **Best available**) and **Allow higher resolution when preferred is
unavailable**. The defaults are 720p with higher-resolution fallback enabled.
A library with saved settings keeps its saved resolution when the default changes.
Choosing another preferred resolution substitutes that target and its next
lower preset: for example, 1440p → 1080p → higher than 1440p → remaining lower
heights. The lowest preset, 360p, has no second preferred preset. Turning higher
fallback off skips the higher stage and rejects unreported heights, keeping the
selected preference as a strict ceiling. If every format exceeds that ceiling,
the download fails instead of exceeding it. Settings are persisted in SQLite and
apply to subsequent downloads, including videos already queued. An active
download keeps its current settings,
and existing downloaded videos remain reusable at their original resolution.

The CLI has the same preferences. For example, to cap new downloads at 720p:

```powershell
uv run --no-sync python lexifluent_cli.py --video-resolution 720 --no-allow-higher-resolution "https://www.youtube.com/watch?v=VIDEO_ID"
```

Use `--video-resolution 0` for best available quality. An explicit
`--video-format FORMAT` overrides both resolution preferences. Direct CLI runs
use their own flags/defaults; the desktop library passes its saved preferences
to the shared pipeline. Source video height defines the `p` value.

Signed-out YouTube downloads and single-video lookups start with yt-dlp's
embedded player (`youtube:player_client=web_embedded`). A recognized embedding
restriction or missing format triggers one attempt with yt-dlp's regular
players. A lower resolution allowed by the selected format rules still counts
as a match. Channel listings and explicit browser-cookie sessions keep their
usual players.

If the regular players still lack a matching format, downloads try HLS on
those players, then HLS on `web_safari`. An HTTP 403 during a download goes
directly to the next HLS attempt. Both HLS retries use
`--format-sort-force --format-sort proto:m3u8` so video and audio prefer HLS.
All attempts preserve the learning language and format selector. A combined
HLS format may keep its own container. Unrelated errors stop immediately,
and the final error retains the causes from failed download attempts.

Lexifluent requests titles in the learning language. It keeps YouTube's
original refusal, such as *Log in om te bevestigen dat je geen bot bent*,
and recognizes common bot checks locally. It never repeats a request just to
translate the error. A [bot check or rate limit](troubleshooting.md#youtube-suspects-a-robot)
takes priority over retries for unavailable formats.

The app and CLI space YouTube operations at least two seconds apart, including
Atom reads and yt-dlp launches. Each yt-dlp process also waits a second between
extraction requests and backs off on extraction, HTTP and fragment retries.
These limits apply to request starts. A video transfer can continue during a
[channel check](library.md#channel-subscription-checks).

The default merge container is:

```text
mkv
```

`mkv` is a forgiving container for mixed codecs, which is useful for YouTube
downloads.

## Audio Extraction

Whisper does not need the original video stream. The script extracts a compact
audio file:

```text
ffmpeg -hide_banner -y -i <video> -vn -ac 1 -ar 16000 <codec args> <audio>
```

Supported kept audio formats:

| Format | Codec args |
| --- | --- |
| `opus` | `-c:a libopus -b:a 48k -vbr on` |
| `m4a` | `-c:a aac -b:a 64k` |
| `mp3` | `-c:a libmp3lame -b:a 64k` |

The default is Opus because it is small and suitable for speech. The audio is
kept by default because it can be useful for reruns and inspection. Use
`--delete-audio` to remove it after the run.

## Local Whisper Transcription

Primary subtitles are generated with the local Whisper command inside `.venv`:

```text
whisper.exe <audio>
  --model <model>
  --task <transcribe|translate>
  --output_format srt
  --device <cuda|cpu>
  --fp16 True|False
  --language <language>
  --condition_on_previous_text False
  --word_timestamps True
  --hallucination_silence_threshold 2
  --output_dir <temporary subtitle directory>
```

The default task is `transcribe`, default language is `nl`, and default model is
`turbo`.

If the language is not `auto`, the script passes it explicitly to Whisper. This
is faster and more deterministic for the intended Dutch workflow.

Previous-text conditioning is disabled because this makes Whisper less prone to
getting stuck in a repeated failure loop. Word timestamps enable its
hallucination-silence skipping, which removes suspect segments around silence
instead of manufacturing long station-ident or credit phrases. After Whisper
exits, the shared SRT validator also rejects any remaining run of three or more
identical consecutive cues displayed for at least one minute before the new file
can replace a durable sidecar. The same validator drives pipeline reuse, the GUI
Issues view, Repair, and mpv sidecar selection.

Python subprocesses inherit `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` from the
wrapper. This keeps Whisper's live transcript output from failing on Windows
code pages when recognized speech contains characters outside the local console
encoding.

Long-running tools such as Whisper, yt-dlp, and ffmpeg are streamed through the
wrapper. If a child process stays alive but produces no output for 60 seconds,
the wrapper prints a heartbeat line:

```text
[subprocess still running; no output for 60s]
```

This line is diagnostic only. It does not kill the child process. It exists so a
Whisper model load, network stall, or unusually quiet transcription phase is
visible in both the terminal and the timestamped run log. Playback through `mpv`
does not use this heartbeat, because a quiet player process is normal while a
video is open.

Before running Whisper on CUDA, the script checks PyTorch CUDA visibility:

```python
torch.cuda.is_available()
torch.cuda.device_count()
torch.cuda.get_device_name(0)
```

If CUDA is requested but not visible, the script exits with a clear error rather
than silently running a huge job on CPU.

### Managing local Whisper models

Open **AI providers → Manage Whisper models** to inspect the shared cache,
including when hosted transcription is selected. Each row shows the expected
model size, the actual file size and whether the file is downloaded, incomplete
or absent. The selected local model is marked. The total includes all regular
`.pt` files in the cache, including checkpoints from other applications.
`large` and `large-v3` share a file and appear together. The total excludes
Python, PyTorch and installation caches.

To switch models, remove any accounts listed under **Transcription**, pick a
**Local Whisper model** and save. If the new model is missing or incomplete,
the app asks for confirmation and shows its size. The download happens on
first use. Switching models leaves existing downloads in place. The CLI
announces a download before starting it, including when local English audio
translation uses Medium alongside Turbo.

To reclaim space, select an unused model in the manager, choose **Remove**
and confirm the filename and size. Removal affects every app sharing that
cache. Lexifluent protects the saved local model and blocks removal during
video processing across language pairs in the same app. Close other programs
using the file first. The default cache is `~/.cache/whisper` or
`$XDG_CACHE_HOME/whisper` when configured.

The script also checks and removes corrupt or zero-byte Whisper model cache files
when it can infer the expected SHA-256 from Whisper's model URL. This protects
against interrupted model downloads.

### Recovering Missing Speech

Since `0.5.24`, Whisper's generated SRT is checked for internal gaps of 8–30
seconds before compaction or gap extension can mask them. At most eight ranges
are retried together in one extra Whisper process, using `--clip_timestamps`
on the cached audio. The configured model, language and anti-loop controls stay
the same. Normal short pauses, leading/trailing silence and longer gaps do not
trigger this retry. The original download is reused.

Only additional cues wholly inside a genuinely uncovered range are eligible;
overlapping existing cues do not create false gaps. A recovered segment needs
at least three words, mean word probability ≥0.8, average log probability ≥−0.5,
no-speech probability ≤0.35, and compression ratio ≤2.0. Non-finite scores,
overlapping recovered cues and repeated output are rejected. Existing text and
timings remain intact. The result then follows the normal compaction, Luna
review, translation and chapter pipeline. This recovered five omitted cues in
the reported 8:22–8:45 interval of `OaWX4D3P6rk` in a local audio test.

These are conservative decoder-confidence checks, not a guarantee of complete
audio coverage; short or uncertain speech can remain omitted. A text-only Luna
review cannot reconstruct missing audio. Completed cached subtitles do not
automatically rerun Whisper when the application is upgraded.

## Dutch Time Words

Whisper often glues the clipped article `'s` to the word after it: `s'avonds`,
`Snachts`, `smiddags` or `zochtens` for `'s avonds`, `'s nachts`, `'s middags` and
`'s ochtends`. None of these forms exists in Dutch, so `dutch_spelling.py` corrects
them in every new Dutch transcript with a fixed rule, before compaction and before
any AI request. At a sentence start the capital moves to the noun: `'s Avonds`.
The rule needs no AI and also works in a fully local run. Forms that need context
stay as they are. `Vanmiddags`, for example, can stand for `vanmiddag` or `'s middags`.

Libraries saved before version `0.9.52` are corrected once, when they are first
opened with it. See [schema 14](data-and-backups.md#schema-versions-and-migrations).

## Conservative Transcription Review

Since `0.5.15`, new primary subtitles from `--task transcribe` automatically get
a conservative OpenAI pass after normal compaction/gap extension and before
English translation or chapters. The native library uses the same pipeline and
enables this by default. The pass shares `--openai-translation-model` (default
`gpt-6-luna`), `--openai-reasoning-effort` (`medium`), credentials, timeout and
retry settings with translation. It runs even when English generation is off
or uses Whisper; `--task translate` is not reviewed as an original transcript.

The model reviews chronological batches of at most 40 cues (six on Workers AI),
with three read-only neighboring cues on each side. Every editable cue must be
accounted for exactly once. Workers AI requests constrain the coverage to the
requested cue indexes and retry an incomplete proposal in smaller batches.
Workers AI can start the next proposal while the current batch is in flight,
with at most two requests in flight for the review. Audio checks, independent
verification and checkpoints proceed in cue order. The run log records the
time spent on each Workers AI proposal and verification request, including
format retries. Workers AI starts verification with named function results
because its native schema can exhaust the output budget on short verdicts.
The model proposes sparse changes. A separate, fresh
verification request checks eligible candidates. Clean batches need only one
request. Both requests use strict
[structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses),
with local validation of the permitted edits:

- Word corrections normally replace one exact word with one close word,
  only when the original is clearly wrong in context and the replacement sounds
  nearly identical. Doubt means keep the original. The local validator measures
  spelling distance after removing a compound's internal space or hyphen. It
  allows at most three letter edits and a ratio of three edits per seven letters
  of the longer form. The second check still judges pronunciation and context.
  For example, `ex-fro` can become `ex-vrouw`, and `middelig gebruik` can become
  `middelengebruik` when the surrounding context makes the error clear.
  A written form that does not exist in the language counts as an error even when its
  sound and meaning are clear, because a speaker does not spell: `depriehouding`
  becomes `deprihouding`. The speaker's informal, regional or invented word stays,
  so `depri` never becomes `depressief`. To keep the reviewer from reading past
  such forms, each cue lists its words that the offline wordfreq dictionary of the
  language hardly knows (Zipf frequency below 1.5, about 1–2% of the words in Dutch),
  except, in Dutch, those with a capital inside a sentence.
  The list only directs attention. Unlisted words are checked too, and most listed
  words are correct compounds.
  Each span stays within one cue and covers at most two neighboring words.
  A single internal space or hyphen can be repaired in a compound. Each word
  must have at least three letters in total. The one exception joins `af`, `in`,
  `na`, `om` or `op` to the next word without changing a letter, as in
  `op gevraagd` → `opgevraagd`. General phrase replacements and
  spans containing other punctuation are rejected.
  Each cue can carry two different word repairs that do not overlap, such as
  `kast` → `kas` and `oosten` → `oogsten`, besides corrected names. If the same
  recognition error repeats within a cue, each proposed occurrence is verified at
  its own word index. The batch and transcript limits allow one corrected cue per
  started group of 100 words, and count a corrected name once however often it
  returns. Suspiciously dense batches are rejected. The prompt asks
  the reviewer to consider regional vocabulary, such as Surinamese Dutch
  `pinaren` (to go without) for `binaren` when the context supports that reading.
  It excludes guesses about names, substitutions that change the
  named entity, and edits to numbers, quantities, pronouns, negation and modal
  verbs. Local guards protect capitalized source words and common Dutch/English negation,
  pronouns, number words and modals. A capital that only marks the start of a sentence
  or cue does not protect a word: `Vergaande glorie` becomes `Vergane glorie`. The
  reviewer must then give the correction in lowercase, as an ordinary word, and the
  program restores the capital. This is refused for a word that the transcript also
  capitalizes inside a sentence or that is a known name. A lowercase misrecognition can become one
  initially capitalized word with at most one letter change, as in
  `warewet` or `ware wet` → `Warenwet`. For a named title, the verifier must
  find clear evidence in nearby cues that the correction refers to the same
  entity. A case-only change stays in the formatting pass.
- A misheard name can be corrected only to a spelling
  with written evidence, as in `Azen` → `ASN` or `Pound` → `PowNed`. The evidence is
  the video's own YouTube page, or at least two mentions inside sentences of the same
  transcript while the misheard form occurs there at most once. `video_names.py`
  reads the title, channel, tags and description from the saved info JSON, and
  collects at most 80 capitalized names. Links and e-mail addresses are left out, and
  so are words that the transcript itself mostly writes in lowercase. Review requests
  contain the title, the channel and those names. Up to half of the letters may differ, common
  lowercase words never turn into a name, and the independent check must still agree.
  Names without such evidence stay as they were heard, for example `Koekel` for Google
  in a video whose page does not mention Google. Local files have no page, so only the
  transcript counts.
  Because batches are reviewed separately, one can miss a name that another corrects. After
  the last batch, the program therefore looks for the same misspelling in the rest of the
  transcript and sends every place it finds to the independent check. When `Sovereign` →
  `Soverin` is approved in one line, the other lines about that company follow, but a gold
  Sovereign stays. An existing lowercase word, such as `soeverein`, is not looked up, nor is
  a spelling that stood for two different names. This takes an extra request only when there
  is such a place.
- For a suspected two-to-one word error, Luna can request a short local audio
  check. The configured cached Whisper model decodes the cue without seeing the
  proposed text. A correction needs one confident match of the replacement
  between unchanged neighboring words inside the cue, followed by an independent
  Luna approval. This can correct a spurious article as part of a near-match,
  such as `een hamper` → `amper` when the audio supports it. It can also complete
  a partial proposal for a split word such as `stoïs zijn` → `stoïcijns` when
  the proposed word closely preserves the sound and spelling of the ending.
  This specific ending is only eligible for an audio check. Bare article deletions
  and edits to standalone pronouns, negation or quantities are excluded.
  An audio-confirmed split takes priority over a competing text-only edit in the
  same cue. The pass checks at most six cues per video, each up to 12 seconds
  long with surrounding padding. For a retained split ending, it also checks a
  tighter clip when the uncompacted subtitle identifies one matching span.
  Audio checks prefer the validated cached Whisper input and skip the proposal when
  the audio or cached model is unavailable. The audit records each checked cue
  and any matching phrase. The GUI shows “Checking transcription” during the retry.
- A single word that hardly occurs in the language can differ from the right word by more
  than three letters. `Gerouilleer`, for example, is how Whisper wrote `geroyeerd`
  (expelled), five edits away. If the text rules cannot settle such a proposal,
  because of its spelling distance or the reviewer's doubt, the local Whisper model
  scores the subtitle with both wordings against the audio. The new wording must fit
  better than the present one and differ in at most half of its letters, and the
  independent check must still approve it. Letting Whisper transcribe the clip again
  would not help, since it repeats its own spelling. Existing words never take this
  route: `overlast verzorgen` stays, because the speaker can really have said it.
  If the independent check refuses a text-only correction of such an unknown word, the
  audio comparison gets the last word on its sound: when it favors the correction, the
  check is asked once more with that evidence. `Kwekensrecht` → `kwekersrecht` was
  accepted this way.
  These comparisons share the limit of six audio checks per video, and the run log
  shows each score. Above zero favors the new wording.
- Some errors span several words, so that no one-word correction can be right. Whisper
  wrote a police warning as `Doet u dit niet zand en geruif worden gebruikt`, where the
  speaker said `Doet u dit niet, dan zal er geweld worden gebruikt`. The sound rightly
  refused `gruis` for `geruif`. Such lines are
  [heard again](#hearing-unclear-lines-again) after the last batch.
- Punctuation and capitalization are checked separately. These edits must
  preserve every word and number, word order, apostrophe, hyphen and whitespace
  boundary. Numeric punctuation cannot change. Each cue permits four punctuation
  character edits, rising to one per four words in longer cues, up to eight.
  Ordinary words cannot become all-caps, unlike a name from the video's page such as ASN. Sentence
  boundaries may continue across cues, so a cue end alone is no reason to add
  a period. These changes do not consume the rare-word correction allowance.
- No grammar cleanup, paraphrasing, additions, deletions, translation or factual
  correction is allowed. Clear malformed words are checked even when the
  surrounding spoken grammar is rough; that surrounding grammar stays as spoken.
  The verifier defaults to rejecting doubtful changes. A proposed compound
  correction must resolve the complete compound instead of leaving a partial fix.

These rules apply to every language that writes spaces between words, and a few
points differ outside Dutch:

- The model judges what depends on the language. Before each verdict, the independent
  check classifies the word as ordinary, a name, or protected: a number, quantity,
  negation, pronoun or modal verb. The program then refuses every protected word, and
  a name without written evidence, even if the check approved it. German `kein` →
  `ein` is stopped this way.
- A capital does not mark a word as a possible name, because German nouns have one:
  `Regirung` becomes `Regierung`. The independent check decides whether it is a name, also
  for words with other capitals, as in `Chat-Rollette` → `Chat-Roulette`. Apostrophes do not count as a spelling difference, as
  in `aujourdhui` → `aujourd'hui`, and any split word can be joined, not only one
  that starts with `af`, `in`, `na`, `om` or `op`.
- The reviewer can read past a misheard name that looks like a real one. The program
  therefore offers the independent check every capitalized word that differs from a name
  on the video's page in at most a quarter of its letters, such as `Burkhardt` in a talk by
  Fritz-Dietrich Burghardt. Everyday words (Zipf frequency of 3.5 or more) and inflections
  such as `Landwirt` beside `Landwirts` are left out. This can take an extra request for a batch.
- For a form that does not exist, the independent check also looks for other words that
  it could stand for, and refuses the correction if one of them fits as well.
- In scripts without capitals, such as Hebrew, Hindi or Korean, only a word from the
  video's page can confirm a name.
- The list of rare words, and the audio check of a single unknown word, need a word list.
  wordfreq has one for 39 of the learning languages, but those for Korean, Japanese and
  Chinese need extra packages that are not installed. Elsewhere the review works without it.
- Burmese, Cantonese, Chinese, Japanese, Khmer, Lao, Thai and Tibetan get only
  punctuation and capitalization, because their words have no position in the line.

Dutch is the most tested language. The others were tried with `gpt-6-luna` on short
texts with planted errors in German, English, Italian, French, Spanish, Russian, Korean
and Hindi, on one real English video and on 200 lines of three German talks with
subtitles by volunteers. In those talks it corrected seven misheard words, all correctly,
and left about 18 others as they were. Other models may miss more.

### Hearing Unclear Lines Again

After the word corrections, the review looks for lines that still hold a broken word:

1. The reviewer's own proposals for a rare word that were refused count as unclear. One
   extra request then asks which of the other rare words cannot be what was said, without
   asking for the right word. The reviewer often stays silent about a broken word that it
   cannot correct. An hour of Dutch speech leaves about 100 rare words, most of them
   correct compounds that this request leaves alone.
2. The configured local Whisper model transcribes each of those lines three times, with
   different amounts of speech before and after it: 0.3, 3 and 6 seconds before the line.
   Whisper writes the same sound differently in each of them. Around the police warning it
   wrote `zon en geluid` and `dan er genoeg`. At most 20 lines are heard again per video on
   a CUDA graphics card, which takes one to two minutes, and 6 on a processor.
3. One request compares these hearings with the line, its neighbors and the video's title,
   and proposes what the speaker said. The right words may be in none of the hearings. It
   also sees up to three similar words that the speakers use more than once in the same
   video, each with its nearest line. A host who said `techproducten` twenty seconds earlier
   explains `techbedrukte`, which Whisper wrote in every hearing. Everyday words do not count.
4. Local limits apply to each proposal. It must contain the broken word, and neither side
   may exceed five words or differ by more than two. At most half of the letters may differ
   from the nearest hearing. A negation, pronoun or number cannot disappear, and can only
   appear when a hearing has it. In Dutch, a new name needs the written evidence described
   above.
5. An independent request approves or refuses each repaired line, and defaults to refusing.
   It compares the repair with its rivals: those similar words, and a one-word proposal that
   was refused before. The first request does not see that refused proposal. In trials it
   either avoided the word, although the sound check can refuse a right one, or copied it.

This step needs local transcription with a cached model and a language with a list of rare
words. Without them, the lines stay as they are. The audit file keeps the
hearings and the repairs under `rehearing`. The repairs do not count towards the limit
of one corrected cue per 100 words, because the number of lines heard again is limited.

Only approved changes are applied to exact original text spans. Cue count,
timestamps and other text stay intact. Existing line breaks are preserved except
inside an approved compound span, where joining across a wrapped line can remove
that line break. The finalized primary SRT
then becomes the source for OpenAI English translation and chapters. Whisper
audio translation continues to work independently from the audio.

The exact pre-review SRT, settings and accepted edits are retained beside the
archive in `VIDEO_ID.srt.transcription-review.json`. During work, the file is
`VIDEO_ID.srt.transcription-review.pending.json`; it checkpoints completed
batches. Failed, malformed or incomplete requests stop the pipeline before
downstream publication. The next normal run (or Library Repair/Resume) resumes
without rerunning Whisper or charging again for completed batches. A pending
review remains required even if a later invocation disables review for new
transcriptions. External changes to either subtitle copy are preserved and
require an explicit fresh review. A fresh review uses the playback sidecar;
any differing archive text is retained in its audit JSON. These files are included in the library's
normal exact per-video removal manifest.

Version `0.5.24` adds compound repairs, smaller batches and explicit cue coverage.
Version `0.6.28` admits hyphenated compounds and slightly wider spelling
differences, checks edit density after verification, and scales the punctuation
allowance for longer cues.
Version `0.6.39` allows a tightly bounded spelling correction to include the
conventional initial capital of a clearly identified title.
Version `0.6.40` adds local audio confirmation for suspected two-to-one word errors.
Version `0.6.47` completes eligible split-word proposals and uses uncompacted cue
timings for a tightly focused audio check.
Version `0.6.54` checks regional sound-alikes and can repair repeated instances of
the same word error within a cue.
Version `0.9.27` corrects misspelled forms of words that were heard correctly and
points the reviewer at rare words.
Version `0.9.28` lets the local audio decide about unknown words that are spelled very
differently from the right one.
Version `0.9.52` repairs two different errors in one cue, ordinary words at a sentence
start and names that the video's page or the transcript confirms, and lets the audio
answer a refusal over an unknown word.
Version `0.9.53` carries an approved name to the lines where other batches missed it.
Version `0.9.54` corrects words and names in every language that writes spaces between words.
Before that, only Dutch had more than punctuation and capitalization fixes.
Version `0.9.55` lets the model judge capitalized words in those languages and asks it about
words that resemble a name on the video's page.
Version `0.9.58` hears lines with a broken word again and can repair a short phrase in them.
Version `0.9.60` also looks for the right word in what the speakers say elsewhere in the video.
Unfinished reviews from an older policy restart their audit using the stored
original text. Completed older reviews remain cached until explicitly requested
again. Logs give specific reasons for locally rejected edits and record
the separate verifier's decisions.

Existing completed subtitles remain cached on ordinary runs. To review an
existing video without downloading it or repeating the full transcription:

```powershell
uv run --no-sync python lexifluent_cli.py --force-transcription-review --no-play --chapters "https://www.youtube.com/watch?v=VIDEO_ID"
```

This invalidates existing English and chapters, regenerating those requested
by the run. Omit `--chapters` if chapters are not wanted now. To keep new primary
transcription fully local, use `--no-transcription-review` together with
`--no-reference-subs` (or `--reference-translation-provider whisper`) and omit
`--chapters`. An API key is needed for the default review even when translation
is local or disabled.

Apart from the local audio checks above, this is a text-only quality filter. It
deliberately misses ambiguous or very short words, names without written evidence, and
existing words that differ more from the right one. A misheard line in which every word
exists is not heard again either. Similar spelling alone cannot prove similar pronunciation or the
speaker's intent, and the two model judgments cannot guarantee correctness.

## Reference Subtitle Translation Modes

Reference subtitles are generated when all of these apply.

- The run uses `--task transcribe`, which is the default.
- The selected pair supplies a reference language. The default Dutch course
  uses English when no reference is supplied.
- Reference subtitle generation is enabled. `--no-reference-subs` disables it.

Important: `--language auto` will not trigger the Dutch-to-English path, even if
Whisper would have detected Dutch. This is intentional in the current code
because the decision is made before Whisper runs.

OpenAI translates cue text to the selected reference language. Whisper audio
translation supplies English output.

### Default: OpenAI SRT Translation

The default is:

```text
--reference-translation-provider openai
```

This mode does not translate from audio. Instead, it translates from the primary
SRT after primary compaction has occurred.

The contract is:

1. The primary SRT is parsed into cues.
2. The complete compacted and gap-extended primary SRT is parsed into cues and
   split into indexed cue-text JSON chunks when it is longer than the configured
   OpenAI chunk size.
3. The prompt requests natural phrasing in the selected reference language.
4. The prompt forbids merging, splitting, adding, or omitting cues.
5. Each source cue is sent as an object with an explicit `index` and `text`, and
   the prompt tells the model to translate only that cue's text for the matching
   output index. This is important for sentence fragments that span multiple
   cues: the model must not complete a fragment with neighboring cue text.
6. Cues inside each chunk are deliberately sent in a non-chronological
   even-then-odd order while keeping their 1-based indexes. This reduces the
   model's tendency to complete one subtitle fragment with the next cue and
   shift subsequent translations by one.
7. Each chunk includes a small amount of neighboring text as context, but the
   model is asked to translate only the current chunk.
8. Semantically reviewed chunks are saved to a temporary `.en.partial.json` checkpoint next
   to the English sidecar, so an interrupted or failed run can resume without
   paying for already reviewed chunks again. Checkpoint identity includes the
   source hash, model, reasoning, chunk/context settings, and review policy
   version. Older unreviewed checkpoints are rejected.
9. If a chunk response is valid JSON but incomplete, for example 91 usable
   translations for 92 source cues, the script keeps the usable indexed
   translations and sends a small repair request for only the missing cues.
10. The API is asked for strict JSON:

   ```json
   {
     "translations": [
       {
         "index": 1,
         "text": "..."
       }
     ]
   }
   ```

11. The script validates that:
   - the JSON parses,
   - `translations` is a list,
   - every expected 1-based cue index has exactly one usable translation,
   - each text value is a non-empty string.
12. A fresh stateless semantic review checks every translated cue against its
    own source, in chronological batches of at most 40 pairs with nearby
    context. It checks substantive omissions, unsupported additions, changed
    meaning, dates/numbers/tense/negation, and content assigned to the wrong cue.
    The review must explicitly cover every requested index. Ordinary fragments,
    synonymous wording and plausible interpretations of uncertain transcription
    are accepted; this is not a style-polishing pass.
13. Flagged cues and one immediate neighbor on either side are corrected together
    to repair both sides of a crossed boundary. Only those spans can change.
    Repair targets carry both their original chunk index and their output-slot
    index, so sparse renumbering cannot confuse the finding with another cue.
    Nearby unchanged cues supply **both current Dutch and English text** as
    read-only context. This lets a repaired continuation fit the actual English
    auxiliary/subject on the other side of a boundary, rather than duplicating
    a predicate or breaking a previously repaired fragment. Generation and
    correction share a split-predicate rule, permitting harmless active/passive
    phrasing while preserving each cue's facts, tense and fragment boundaries.
    Their new texts and an unchanged guard cue on either side are reviewed again;
    the other texts retain their original review. After two standard corrections
    per chunk, Workers AI independently confirms remaining findings and attempts
    one focused repair. If a finding persists, it retranslates the disputed span
    from the original source without the rejected wording or earlier feedback.
    A fresh check must approve the changes and their boundaries. If issues
    remain, the pipeline saves the draft separately from approved chunks and
    checks later chunks. A normal retry rechecks the draft and reuses approved
    chunks without republishing unreviewed text. The run log identifies
    unresolved local cue indexes and reasons.
14. The script renders a new English SRT by pairing each translated text with the
   original source cue start and end timestamps.

This gives the English file the same cue count and cue timings as the compacted
and gap-extended Dutch file. That property is the main reason this mode exists.

The OpenAI request uses:

```text
POST https://api.openai.com/v1/responses
```

with:

```json
{
  "model": "gpt-6-luna",
  "input": "...prompt and current indexed cue JSON chunk...",
  "reasoning": {
    "effort": "medium"
  },
  "text": {
    "format": {
      "type": "json_schema",
      "name": "srt_translation",
      "strict": true,
      "schema": "..."
    }
  },
  "store": false
}
```

Transient OpenAI request failures are retried before the run fails. This covers
dropped connections such as Windows `WinError 10054`, timeouts, and temporary
HTTP responses such as 429 or 5xx. Authentication, model, schema, and validation
errors still fail immediately or after the API returns a final non-retryable
response. Incomplete but parseable translation chunks are handled separately by
the missing-cue repair request described above.

Set `--openai-translation-chunk-cues 0` to translate the full cue list together.
Semantic review still uses bounded batches, and whole-file mode is checkpointed.
The chunked default is more resilient for longer videos and avoids connection
resets seen with large JSON responses.

The exact default model and effort are configurable:

```powershell
uv run --no-sync python lexifluent_cli.py `
  --openai-translation-model gpt-6-luna `
  --openai-reasoning-effort medium `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

The API key is loaded from either:

- `OPENAI_API_KEY` already in the environment, or
- `.env` beside the script, or
- a custom path passed with `--openai-env-file`.

The `.env` parser is intentionally simple. It supports:

```dotenv
OPENAI_API_KEY=...
export OPENAI_API_KEY=...
OPENAI_API_KEY="..."
OPENAI_API_KEY='...'
```

It skips blank lines and comments.

Privacy note: this mode sends the compacted subtitle text to OpenAI. That is
deliberate for translation quality, but it is still a cloud API call containing
the transcript.

Cost note: generation, semantic review, and any correction/review retries are
separate API requests. This costs more and takes longer than translation alone.
Incomplete responses may also add a small missing-cue repair request. Token
usage for each operation is printed separately in the activity trace/run log.

Cost controls are intentionally conservative by default:

- `gpt-6-luna` with `medium` reasoning handles translation, review, and correction.
- review batches contain at most 40 pairs, and correction is bounded to two rounds.
- only three neighboring cues are sent as context around each chunk.
- token usage is printed after each successful OpenAI response when the API
  returns usage metadata.

Raise the model, reasoning effort, or context window only when quality demands
it for a specific source.

Word lookups and chapter generation share the OpenAI defaults. In library
mode, **Vocabulary**, **Chapters** and **Practice** can each use a custom order. Existing finished English
subtitles are reused as before. Restart the library to load new defaults; use
`--force-reference` to apply translation and semantic review to an existing video.
No bulk regeneration runs automatically.

Semantic review is an AI-assisted quality check, not a proof of accuracy. It can
miss errors or raise a false alarm, particularly with fragmented or uncertain
Whisper text. Matching timestamps alone also does not prove correct meaning.

### Bilingual AI Chapters

Chapter planning is intentionally a fresh Responses API request rather than a
continuation of a translation conversation. Translation is checkpointed in
independent cue chunks and has a strict cue-by-cue objective; chaptering is a
whole-video editorial task. Keeping the requests stateless (`store: false`, no
conversation or previous-response ID) prevents partial translation retries from
leaking into chapter structure and makes regeneration deterministic and
independently retryable.

The planner does not trust the model to invent timestamps. It:

1. Reads the actual container duration with hidden `ffprobe`, plus the final
   primary SRT and, when available, its exactly aligned English SRT. Transcript
   duration is the fallback for containers that do not expose a duration.
2. Coalesces cues into at most 240 chronological transcript windows, normally
   about 30 seconds each.
3. Requests strict JSON containing only a window index plus a concise title in
   the primary language and in English.
4. Requires the first chapter at the opening window, increasing unique indexes,
   whole-video coverage, and a minimum density of one chapter per four minutes.
   A 60-minute video therefore requires at least 15 chapters.
5. Maps every returned index back to the locally held SRT timestamp and writes
   the authoritative JSON plus a derived mpv FFmetadata sidecar.

If structured output fails local validation, one fresh correction request is
made with the specific validation error. No incomplete plan is persisted.
Direct CLI chapter creation uses the same OpenAI defaults as translation.
With `--library-ai`, it follows the **Chapters** order. It works from the primary transcript even
when no English SRT exists; the planner still produces both title languages.

Native-library downloads request chapters automatically. For an older local
download, select it and use **Generate** in the chapter pane or **Video →
Generate chapters**. The action reuses the local video and subtitles. Use
`--chapters` to opt a direct CLI run in, `--force-chapters` to regenerate only
the plan, and `--chapter-minutes` to adjust minimum density.

Privacy and cost note: chapter generation sends the timestamped transcript text
to OpenAI in one additional request, with at most one validation-repair request.
This is separate from any requests used to translate the subtitles.

### Fallback: Whisper Audio Translation

The older path is still available:

```text
--reference-translation-provider whisper
```

This runs Whisper again on the audio with:

```text
--task translate
--language <source language>
--model <english model>
```

The default English Whisper model is:

- `medium` when the primary model is `turbo`
- otherwise the same as `--model`

This is because Whisper `turbo` is optimized for transcription and is not the
preferred path for translation in this script. OpenAI SRT translation is now the
default because it gives better English prose and uses full subtitle context.

Whisper-translated English subtitles can be compacted afterward. OpenAI
translated English subtitles are not compacted afterward, because compacting
them would break the exact cue-count/timestamp relationship with the compacted
Dutch source.

## Subtitle Compaction And Gap Extension

Whisper often emits subtitle cues that are too fragmented. The script has a
downstream compaction step that merges adjacent cues when doing so appears safe.

The compaction parser is deliberately simple and SRT-specific:

- normalize line endings,
- split on blank lines,
- ignore numeric cue indexes,
- parse `HH:MM:SS,mmm --> HH:MM:SS,mmm`,
- normalize cue text whitespace.

Two adjacent cues may merge when:

- the gap between them is at most `--compact-gap`,
- the first cue does not end in strong punctuation, unless the period is judged
  to be a likely false Whisper period,
- the merged duration is at most `--compact-max-duration`,
- the merged text length is at most `--compact-max-chars`,
- the merged characters-per-second rate is at most `--compact-max-cps`.

The soft-period logic exists because Whisper sometimes inserts periods inside a
sentence. It checks common English function words at the end and beginning of
cues and can remove a false terminal period before merging.

Defaults:

```text
--compact-subs reference
--compact-soft-periods reference
--compact-gap 0.9
--compact-max-duration 9.0
--compact-max-chars 180
--compact-max-cps 25.0
--compact-line-width 50
```

In normal non-OpenAI mode, `reference` compacts only the configured reference subtitle track. The false-period word list applies only to English text.

In default OpenAI mode, the script sets an internal flag so the primary Dutch
SRT is also compacted first. After gap extension, this lets the translated
English file match the displayed Dutch SRT exactly.

After compaction, subtitle cue timing is smoothed so short no-speech gaps do not
drop all text immediately. By default each cue is extended by up to 5 seconds
into the following gap, capped at the next cue's start time so cues do not
overlap. The final cue is left unchanged because there is no following cue to
cap against. Use `--subtitle-gap-extension 0` to disable this.

Compaction and gap extension run once when generated subtitles are finalized.
Ordinary replay and pipeline retries hydrate cached copies without repeating
those transforms. In particular, a long silent gap cannot keep extending a cue
by another five seconds on each retry or invalidate a reviewed translation
checkpoint by changing the primary SRT hash. Regenerate subtitles explicitly
to apply changed compaction or gap-extension settings to existing yields.

For the default OpenAI translation path, this timing extension happens on the
primary SRT before translation. The English SRT is rendered onto those same cue
timings, so original and translated subtitles keep matching cue boundaries. On
reruns, an existing OpenAI-style English SRT with the same cue count is also
realigned to the primary SRT timings before the script decides all yields are
ready.

Compaction writes backups. For a file:

```text
youtube_id.srt
```

the backup is:

```text
youtube_id.uncompact.srt
```

Backups are created only if the compacted output differs and no backup already
exists. After successful replacement speech recognition, its sidecar becomes
authoritative: the old archive and stale transform backups are replaced before
the new transcript is finalized. If a final
compacted subtitle is later missing but the new `.uncompact.srt` backup exists,
the script can rebuild the final file from that backup according to the current
compaction settings.

This backup design was chosen because compaction is heuristic. It should be
reversible enough that future tuning does not require rerunning Whisper.
