# Command line

Running the one-video subtitle pipeline from a terminal with `lexifluent_cli.py`. Back to the [README](../README.md).

## Running The CLI

Run the one-video subtitle CLI from the checkout:

```powershell
uv run --no-sync python lexifluent_cli.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

or:

```powershell
uv run --no-sync python lexifluent_cli.py --url "https://www.youtube.com/watch?v=VIDEO_ID"
```

For hosted transcription from the CLI, add a profile to the **Transcription**
order in **AI providers** and pass `--library-ai`. For local transcription, install Whisper with `--whisper`.
The CLI uses the installed runtime by default. Override with `--device cpu`
or `--device cuda` when supported.

For transcription review, translation or chapters, select a text provider
in **AI providers** and pass `--library-ai` for CLI runs. To use OpenAI directly
instead, create a `.env` file next to the script:

```dotenv
OPENAI_API_KEY=sk-...
```

Do not commit `.env`.

Run without opening `mpv`:

```powershell
uv run --no-sync python lexifluent_cli.py --no-play "https://www.youtube.com/watch?v=VIDEO_ID"
```

Force a fresh download and fresh subtitle generation:

```powershell
uv run --no-sync python lexifluent_cli.py --force "https://www.youtube.com/watch?v=VIDEO_ID"
```

Regenerate only the English subtitle yield from the existing Dutch SRT:

```powershell
uv run --no-sync python lexifluent_cli.py --force-reference "https://www.youtube.com/watch?v=VIDEO_ID"
```

Generate chapters while otherwise reusing existing yields:

```powershell
uv run --no-sync python lexifluent_cli.py --chapters "https://www.youtube.com/watch?v=VIDEO_ID"
```

Regenerate only an existing chapter plan:

```powershell
uv run --no-sync python lexifluent_cli.py --force-chapters "https://www.youtube.com/watch?v=VIDEO_ID"
```

Use local Whisper audio translation instead of OpenAI SRT translation:

```powershell
uv run --no-sync python lexifluent_cli.py --reference-translation-provider whisper "https://www.youtube.com/watch?v=VIDEO_ID"
```

Use a local video file:

```powershell
uv run --no-sync python lexifluent_cli.py --video-file "C:\path\to\video.mkv"
```

Pass browser cookies to yt-dlp:

```powershell
uv run --no-sync python lexifluent_cli.py --cookies-from-browser firefox "https://www.youtube.com/watch?v=VIDEO_ID"
```

## Command Line Reference

### Source Arguments

| Option | Meaning |
| --- | --- |
| `source` | Positional URL or local video path. |
| `--url URL` | Explicit YouTube/video URL. Mutually exclusive with `--video-file`. |
| `--video-file PATH` | Explicit local video file. Mutually exclusive with `--url`. |

Provide exactly one source for video processing. Omit it for standalone `--install-tools`.

### Output And Source Language

| Option | Default | Meaning |
| --- | --- | --- |
| `--out-dir DIR` | `~/Videos/lexifluent`, or an [existing older folder](data-and-backups.md#output-root) | Base for media, subtitles, chapters, metadata, logs, and library state. You can also pass a matching catalog or standalone run directory directly. |
| `--language LANGUAGE` | `nl` | Whisper language code, or `auto`. |
| `--reference-language CODE` | Automatic English for Dutch | Set a reference language for an explicit `--language`. OpenAI translates subtitle text. Whisper audio translation supports English output. |
| `--task transcribe|translate` | `transcribe` | Primary Whisper task. |

For example, `python lexifluent_cli.py VIDEO_URL --language es --reference-language fr --chapters`
uses the Spanish–French catalog under `language-pairs/es-fr`. Add the same pair
from the desktop selector to open that catalog. To pass an additional pair's
directory directly, supply both language flags with matching codes. The base
directory targets the first profile for the specified pair. To target another
learner, pass that profile's [catalog root](data-and-backups.md#language-pair-catalogs)
to `--out-dir`, for example `--out-dir /path/to/output/language-pairs/nl-en-2 --language nl --reference-language en`.

Non-Dutch transcriptions without a reference language and all primary Whisper
translations use `standalone/<language>-<task>/` under the base directory.
For example, `--language es` uses `standalone/es-transcribe/`, and
`--language auto --task translate` uses `standalone/auto-translate/`. When
passing a standalone run directory directly, use matching language and task
options. Additional profiles and standalone runs keep the sidecars for external
input videos in their own `local-subtitles` directory.

### Whisper And CUDA

| Option | Default | Meaning |
| --- | --- | --- |
| `--model MODEL` | `turbo` | Primary Whisper model. |
| `--transcription-review` / `--no-transcription-review` | on | Conservative sound-alike word, punctuation and capitalization check on newly transcribed primary subtitles. |
| `--force-transcription-review` | off | Check existing primary subtitles without repeating the full transcription and invalidate dependent English subtitles and chapters. Requires `transcribe` and enabled review. |
| `--device cuda\|cpu` | Installed runtime | Whisper/PyTorch device. Defaults to CUDA without a CPU install receipt. |

Whisper model choices:

```text
tiny, base, small, medium, large, large-v2, large-v3, turbo
```

### English Translation

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-reference-subs` | off | Disable reference subtitles for the selected language pair. |
| `--reference-translation-provider openai|whisper` | `openai` | Select OpenAI SRT translation or Whisper audio translation. |
| `--whisper-translation-model MODEL` | conditional | Whisper model for the `whisper` provider only. |
| `--openai-translation-model MODEL` | `gpt-6-luna` | Model shared by transcription review, OpenAI SRT translation/review, word lookups and chapter generation. |
| `--openai-reasoning-effort EFFORT` | `medium` | Reasoning effort shared by transcription review, translation/review, word lookups and chapters. |
| `--openai-timeout SECONDS` | `900` | API request timeout. |
| `--openai-max-retries INT` | `3` | Retries for transient OpenAI request failures. |
| `--openai-translation-chunk-cues INT` | `120` | Maximum cues per generation request; `0` means the full cue list. Semantic review remains bounded to 40 pairs. |
| `--openai-translation-context-cues INT` | `3` | Neighboring cues sent as context around each chunk. |
| `--openai-env-file PATH` | `.env` beside script | Env file to load for `OPENAI_API_KEY`. |

OpenAI reasoning effort choices:

```text
none, minimal, low, medium, high, xhigh, max
```

The default `gpt-6-luna` model accepts `none`, `low`, `medium`, `high`, `xhigh`,
and `max`; `minimal` is rejected locally. An explicit `gpt-5-mini` override accepts
`minimal`, `low`, `medium`, and `high`. Known model/effort combinations are
validated before sending a request.

### Chapters

| Option | Default | Meaning |
| --- | --- | --- |
| `--chapters` | off in direct CLI; on for library downloads | Generate durable primary-language/English chapters from finished subtitles. |
| `--force-chapters` | off | Imply `--chapters` and regenerate only the chapter plan while reusing media/subtitles. |
| `--chapter-minutes FLOAT` | `4` | Maximum average minutes per chapter; real topic transitions choose boundaries. |

### Download And Media

| Option | Default | Meaning |
| --- | --- | --- |
| `--download-only` | off | Download the video of a URL and stop before audio and subtitles. Can run while another command processes a video; waits for another download to finish. A later run without it reuses the file. |
| `--video-resolution HEIGHT` | `720` | Try this height, next lower preset, higher, then remaining lower; choices: `0` (best available), `360`, `480`, `720`, `1080`, `1440`, `2160`, `4320`. |
| `--allow-higher-resolution` / `--no-allow-higher-resolution` | allowed | Allow the higher stage after both preferred heights are missing; disabling sets a strict resolution ceiling. |
| `--video-format FORMAT` | derived from resolution preferences | Explicit yt-dlp format selector; overrides both resolution preferences. |
| `--merge-output-format mkv|mp4|webm` | `mkv` | Container for downloaded streams. |
| `--min-video-duration SECONDS` | off | Check a URL video's local duration before transcription; the library sets this for explicit `post_live` attempts and retries of failed local media with known duration. |
| `--download-progress-delta SECONDS` | `1` | Minimum interval between yt-dlp progress updates. |
| `--audio-format opus|m4a|mp3` | `opus` | Kept lossy audio format for Whisper. |
| `--keep-audio` | on | Keep extracted audio. |
| `--delete-audio` | off | Delete extracted audio after the run. |
| `--cookies-from-browser BROWSER` | unset | Forward browser cookies to yt-dlp. |

### Playback

| Option | Default | Meaning |
| --- | --- | --- |
| `--no-play` | off | Do not open mpv. |
| `--mpv-seek-seconds SECONDS` | `1.5` | Exact Left/Right arrow seek step; `0.05`–`3600` seconds. |
| `--no-dual-subs` | off | Load multiple subtitle tracks but do not display both at once. |
| `--dual-sub-primary-color COLOR` | `#FFE066` | Primary subtitle color. |
| `--dual-sub-secondary-color COLOR` | `#66D9EF` | Secondary subtitle color. |
| `--dual-sub-primary-pos FLOAT` | `100` | Primary subtitle position. |
| `--dual-sub-secondary-pos FLOAT` | `8` | Secondary subtitle position. |
| `--dual-sub-font-size FLOAT` | `80` | Base dual subtitle font size. |
| `--dual-sub-primary-font-size FLOAT` | derived | Override primary font size. |
| `--dual-sub-secondary-font-size FLOAT` | derived | Override secondary font size. |

Colors must be `#RRGGBB` or `#RRGGBBAA`.

### Compaction

| Option | Default | Meaning |
| --- | --- | --- |
| `--compact-subs reference|all|none` | `reference` | Which subtitles to compact. |
| `--no-compact-subs` | off | Same as `--compact-subs none`. |
| `--compact-soft-periods reference|all|none` | `reference` | Allow likely false periods in English text to be mergeable. |
| `--no-compact-soft-periods` | off | Same as `--compact-soft-periods none`. |
| `--compact-gap FLOAT` | `0.9` | Maximum cue gap that may merge. |
| `--compact-max-duration FLOAT` | `9.0` | Maximum merged cue duration. |
| `--compact-max-chars INT` | `180` | Maximum merged cue character length. |
| `--compact-max-cps FLOAT` | `25.0` | Maximum merged reading speed. |
| `--compact-line-width INT` | `50` | Wrap width when rendering compacted SRT. |
| `--subtitle-gap-extension FLOAT` | `5` | Seconds to extend each cue into following silence, capped by the next cue start; `0` disables it. |

### Execution Control

| Option | Default | Meaning |
| --- | --- | --- |
| `--force` | off | Re-download URL videos and regenerate subtitles. |
| `--force-reference` | off | Regenerate only the reference subtitles from existing primary subtitles when possible. |
| `--force-chapters` | off | Regenerate only chapters from existing subtitles when possible. |
| `--install-tools` | off | Install missing uv, FFmpeg, mpv and Deno, and update recognized packages through their original manager. Can run without a source. |

### Logging

| Option | Default | Meaning |
| --- | --- | --- |
| `--log-file PATH` | `logs\source-YYYYMMDD-HHMMSS.log` | Write the run log to a specific path. |

Every normal run writes a comprehensive UTF-8 log file. For YouTube URLs, the
default log filename starts with the video ID. The log records the command line,
resolved arguments, output root, yield paths, script messages, and subprocess
output from tools such as yt-dlp, ffmpeg, Whisper, and mpv. It does not print
environment variables or the OpenAI API key.
