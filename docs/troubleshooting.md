# Troubleshooting and known limitations

Fixes for common installation, provider, transcription and playback problems. Back to the [README](../README.md).

## Check exercise generation on Cloudflare Workers AI

The live battery generates small, independently checked rounds with synthetic
vocabulary. It covers both word quiz directions, typed recall, Sound alike,
verb transformations and forms, both sentence translation directions,
dictation, word and phrase ordering, and reading and listening comprehension.
It also writes German grammar gaps, and tests mixed and focused Dutch grammar
rounds locally. The battery uses
temporary catalogs and silent audio fixtures for the listening exercises. It
prints the actual number of checked exercises for rounds that can open with
fewer items, and checks the built-in Sound alike recovery without a text request.
Live requests use the quota of the saved Cloudflare profile.

Use the command below from a Linux or Debian WSL checkout with Lexifluent
installed and the saved profile available to the system credential store.

```sh
LEXIFLUENT_LIVE_CLOUDFLARE_DB="$HOME/Videos/lexifluent/library/catalog.sqlite3" \
  .venv/bin/python -u -m unittest -v tests.test_exercise_generation
```

Set `LEXIFLUENT_LIVE_CLOUDFLARE_DB` to the main `library/catalog.sqlite3` under
your [output root](data-and-backups.md#output-root) if it differs. On Windows, set the same variable
with `$env:LEXIFLUENT_LIVE_CLOUDFLARE_DB` and run the test with
`.venv\Scripts\python.exe`. Without this variable, the test suite runs only
the local Dutch grammar cases from this battery.

## Windows cannot find uv after installation

Double-click **repair-uv.cmd** in the extracted Lexifluent folder. Close all
terminal windows and reopen Windows Terminal from Start. If necessary, sign
out of Windows and back in. The optional check `uv --version` works in both
PowerShell and Command Prompt.

Starting with 0.7.37, the Windows installer and repair action add the local
uv folder (`%USERPROFILE%\.local\bin`) to the current user's PATH when using
that copy of uv. They preserve existing entries and do not change the system
PATH. If uv is already provided elsewhere, such as by WinGet, they reuse it.

If an install or update stops at **Verify uv** with two `uv.exe` paths in the
message, WinGet has listed uv twice on your PATH. Version 0.9.20 and later use
the first copy. An older Git checkout gets the fix with the next
**update.cmd**, which pulls before it installs.

## Windows installation or startup fails

Open `%LOCALAPPDATA%\lexifluent\logs` in File Explorer. `install.log` records
the latest Windows install attempt. `startup.log` records the latest failed
launch from `launch.cmd` or either Windows shortcut, including errors raised
before Qt can open a window. If a launch is still in progress, its output is in a
`startup-*.log` file in the same folder. If you moved the checkout, run
`install.cmd` in its new location to refresh the shortcuts.

To check the desktop runtime without opening your library, run this from the
checkout in Command Prompt or PowerShell:

```powershell
.\launch.cmd --check-startup
```

If the log reports a missing Microsoft Visual C++ runtime DLL, install the
[Microsoft Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/)
for your system architecture and rerun `install.cmd`.

## Lexifluent closes with code 0xC0000005

Versions 0.9.57 to 0.9.60 could close at any moment on Windows, for example when opening
**Progress**, with `Python exited with code 0xC0000005`. Update to version 0.9.61 or later.
If a later version still does this, `startup.log` shows what the app was doing under
`Windows fatal exception`.

## mpv exits with a Windows CPU error

Windows reports `3221225501` (`0xC000001D`) when a program executes an illegal
CPU instruction. An older Intel or AMD PC can run the standard x86_64 build
of mpv. The x86_64-v3 build requires newer instructions, including AVX2.

Quit Lexifluent from the tray. In a Git checkout, run **update.cmd** to get
version 0.7.76 or later. If mpv was skipped in setup, run **install-tools.cmd**
and select **mpv**. This installs the standard build automatically on x86-64
without AVX2. Reopen Lexifluent and play the same downloaded video.

If playback still crashes, the error shows the exact player path. Check the
`mpv.exe` Application Error in Windows Event Viewer for the faulting module.

## Linux installation or startup fails

Open `${XDG_STATE_HOME:-$HOME/.local/state}/lexifluent/logs`. The latest
installer transcript is `install.log`, and the latest failed app launch
is `startup.log`. For a desktop check that leaves your library closed, run
`sh ./launch.sh --check-startup` in the project folder from your graphical
session. The check also loads Qt Multimedia and lists the default practice
audio output. If it says `no device detected`, check the desktop's audio
output and try playing sound in another Linux app. On a Chromebook, check
the [Linux environment requirements](install.md#chromebook) and make sure
you can hear audio from Linux before troubleshooting voice providers.

If Qt reports a missing library, rerun `sh ./install.sh --install-tools`
or install the equivalent libraries from your distribution. If Qt cannot
connect to the display under WSL, check that WSLg is running and open the
launcher from a WSL terminal.

## The terminal prompt does not return after closing the library window

Closing the main window hides the library in the system tray by default so
scheduled channel checks continue. That is a running application, so a terminal
launcher correctly remains attached. Select the **Quit** power button to the
right of the language pair, choose **lexifluent → Quit**, or use **Quit** from
the tray menu. To make the window's close button exit the app, disable
**Keep checking when the window is closed** in Settings. From a terminal,
**Ctrl+C** is also supported: version `0.2.5` and newer terminate the managed
`pythonw.exe` child, avoid leaving an orphan tray process, and return exit code
`130` to the shell.

## `OPENAI_API_KEY is not set`

Create `.env` beside the script or set the environment variable:

```dotenv
OPENAI_API_KEY=sk-...
```

If using a custom env file:

```powershell
uv run --no-sync python lexifluent_cli.py --openai-env-file C:\path\to\.env <source>
```

## OpenAI returns a model error

The default model is a script constant. If model availability changes for the
account or API, pass another model:

```powershell
uv run --no-sync python lexifluent_cli.py --openai-translation-model MODEL <source>
```

or update `DEFAULT_OPENAI_TRANSLATION_MODEL`.

If the API reports that a reasoning effort is unsupported, pass a supported
effort explicitly. For the default `gpt-6-luna` model, use one of:

```text
none, low, medium, high, xhigh, max
```

## Subtitle semantic review still failed for a chunk

This means the final review still had a substantive finding after correction.
Retry the same video normally. Keep the provider, language pair, and source
subtitles the same to reuse checked chunks and resume any separately saved
Workers AI draft from the partial translation file.
The run log under `logs` in the output directory gives each blocked chunk's
local cue numbers and the reviewer's reason.

## OpenAI connection reset or timeout

Errors such as this are treated as transient:

```text
[WinError 10054] An existing connection was forcibly closed by the remote host
```

The script retries transient OpenAI network/server failures with exponential
backoff. Increase retries for flaky connections:

```powershell
uv run --no-sync python lexifluent_cli.py --openai-max-retries 5 <source>
```

If failures persist with longer videos, reduce the OpenAI chunk size:

```powershell
uv run --no-sync python lexifluent_cli.py --openai-translation-chunk-cues 60 <source>
```

If OpenAI returns fewer translations than requested for a chunk, the script
keeps the valid indexed translations and automatically asks OpenAI to repair
only the missing cue indexes. If that repair request also fails validation,
rerunning normally should reuse any previously checkpointed chunks and retry the
incomplete chunk.

Semantic review is mandatory for newly generated English subtitles. Clear
meaning/omission/alignment findings trigger correction of the affected spans,
followed by another review. After two unsuccessful correction rounds, the run
fails with cue indexes and details in the log; it preserves any existing English
SRT and checkpoints only chunks that passed review. A failed or malformed review
also stops publication. Retry normally to reuse passed chunks. Old finished
English files require explicit regeneration to receive this check.

If the failure happened after the primary SRT was generated, rerunning normally
should reuse the downloaded video and primary subtitles, then retry only the
missing English subtitle yield. If a `.en.partial.json` checkpoint exists, the
script also reuses completed OpenAI translation chunks. Avoid `--force` unless
you intentionally want to redownload and regenerate everything.

An old English file or chapter archive marked `.stale` also counts as unfinished
work: rerun normally to replace it without retranscribing a usable primary SRT.

## CUDA is not visible

On Windows, double-click **install-whisper.cmd** to rerun automatic detection.
The script prints PyTorch CUDA visibility before Whisper. If CUDA is false:

- confirm Windows can see the NVIDIA GPU with `nvidia-smi`,
- update NVIDIA drivers if `nvidia-smi` is missing or cannot see the GPU,
- install the CUDA extra with `uv run --no-project --python 3.14 python -m tools.install --whisper cuda`,
- or install the CPU extra and use `--device cpu`.

Useful local check:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.__version__); print(torch.version.cuda); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'no cuda')"
```

Expected CUDA output has a Torch version ending in `+cu130`,
prints CUDA runtime version `13.0`, and reports `True` for
`torch.cuda.is_available()`.

## Whisper prints no transcript lines

In the desktop app, the video row and status bar show Whisper's current work
even before the first window finishes. On a slow CPU, that window can take
minutes. The activity trace records the raw frame, layer, and decoder counts
for diagnosis. The standalone CLI run log reports when a subprocess has been
quiet for a long period, which can occur while CUDA initializes or the model
loads. In the CLI, press Ctrl-C once to terminate a run if the heartbeat
repeats for a long time with no GPU or CPU activity.

## Whisper reports `UnicodeEncodeError`

Whisper prints recognized text while transcribing. The wrapper forces UTF-8 mode
for Python subprocesses so characters outside the Windows console code page do
not abort Whisper before it writes the `.srt` file. Re-run the same command with
the fixed version; if a partial temporary subtitle directory remains under
`subtitles\whisper-*`, it can be ignored because the next run creates a fresh
temporary directory.

## yt-dlp warns about JavaScript runtimes, HTTP 403, or unavailable formats

The script installs yt-dlp's EJS component and automatically uses Deno or Node
when either executable is on `PATH`. The managed yt-dlp package is also checked
for updates weekly. Restart the library once to trigger an overdue update. If
the default YouTube media URL returns HTTP 403 or no requested format is
available, the downloader first retries with HLS preferred on the default
clients, then with `web_safari` HLS. Safari can expose only images even when
another client has usable media. If all three attempts fail, the GUI preserves
each distinct yt-dlp error, including errors appended to progress lines. Install a
current Deno (preferred by yt-dlp) or Node release if a JavaScript warning
remains. Cookies may still be needed for private, age-gated, or account-specific
videos.

## YouTube suspects a robot

If YouTube asks you to confirm you are not a bot, leave the download queued.
Lexifluent can run without a browser or a Google account. Only YouTube decides
when to allow the download again.

A recognized bot check or HTTP 429 pauses new YouTube requests for five minutes
across all profiles and CLI runs sharing the same output folder. Further
refusals double the pause up to one hour. A successful download or an hour
without another refusal after the pause ends resets the delay. Restarting the
app and pressing **Resume** cannot bypass the pause.

If the embedded player triggers a bot check, the next signed-out attempt for
that video after the pause starts with yt-dlp's regular players. This switch
applies once and survives a restart. Lookups and downloads retry separately,
so a background lookup cannot use up a queued download's retry. Another bot
check pauses requests again. An HTTP 429 alone does not trigger a player switch.
See [Download design](subtitle-pipeline.md#download-design) for the usual
player order and guest session handling.

The desktop queue retries automatically. Check the **Pipeline** column for the
next attempt. New downloads can join the queue while it waits. Local processing,
playback and practice can continue. If you were adding a link that needs a
lookup, try adding it again after the pause. A standalone CLI command reports
the failure and exits.

## yt-dlp download output is noisy

The script defaults to:

```text
--download-progress-delta 1
```

Increase it:

```powershell
uv run --no-sync python lexifluent_cli.py --download-progress-delta 5 <source>
```

## A repeated run plays the wrong video

This should not happen for supported YouTube URL shapes because cache lookup is
by exact video ID. If it happens, inspect the filenames under `videos` in your
[output root](data-and-backups.md#output-root).

The final video filename should end with:

```text
VIDEO_ID.mkv
```

Unsupported URL shapes may not yield a video ID, in which case no cache hit is
used.

## Regenerate the reference subtitles only

Avoid `--force` if you do not want to redownload the URL video or rerun
Whisper. Use `--force-reference` instead:

```powershell
uv run --no-sync python lexifluent_cli.py --force-reference "https://www.youtube.com/watch?v=VIDEO_ID"
```

The script should reuse the video and primary subtitles, then regenerate
English with the selected Dutch-to-English provider.

## I want chapters for an existing download

Select the downloaded row in the native library and click **Generate** in the
chapter pane. From the CLI, request only the missing chapter yield with:

```powershell
uv run --no-sync python lexifluent_cli.py --chapters "https://www.youtube.com/watch?v=VIDEO_ID"
```

If a plan already exists and should be replaced, use `--force-chapters` instead.
Both paths reuse the local video and subtitle yields; they do not rerun yt-dlp
or Whisper when those prerequisite yields exist. If subtitles are missing, the
normal pipeline creates them first. The new stage and OpenAI token usage appear
in the activity trace and timestamped run log.

## `mpv` does not auto-detect subtitles

The script writes sidecar subtitles beside the video specifically for
auto-detection:

```text
VIDEO_ID.srt
VIDEO_ID.en.srt
```

However, when the script launches `mpv`, it passes subtitle files explicitly and
uses `--sub-auto=no`. That prevents mpv from adding extra auto-detected tracks
on top of the ones the script selected.

## mpv audio plays but no video window appears

Current releases launch mpv with the visible-application child policy. Its
console remains suppressed on Windows, while the video window must appear in
the taskbar and Alt+Tab switcher. Background tools use the separate hidden
policy. If audio plays without a window, confirm that the running package is
version `0.2.4` or newer and restart the library so it loads the updated process
policy.

## What are `.ass` files?

ASS is Advanced SubStation Alpha, a subtitle format with styling. The script
creates a temporary ASS file for the secondary subtitle track so it can have a
different color, position, and font size. These temporary files are not the
authoritative subtitle yields.

## Known Limitations

- The OpenAI translation path is chunked by cue count. Very long videos can
  still be expensive.
- Chapter generation is a separate whole-transcript OpenAI request and can add
  cost for long videos; input is compressed to at most 240 timed windows.
- `--language auto` does not trigger automatic English-for-Dutch translation.
- Existing `.en.srt` files are reusable regardless of whether they were produced
  by Whisper or OpenAI, provided they parse and do not contain a detected long
  repeated phrase loop and have no durable stale marker. Use `--force-reference`
  or `--force` for other semantic translation problems.
- The YouTube `.info.json` sidecar does not yet record subtitle-generation
  provenance such as Whisper/OpenAI models, prompt version, or compaction
  settings.
- SRT parsing is intentionally pragmatic, not a full subtitle spec
  implementation.
- Compaction heuristics are tuned for readability, not linguistic perfection.
- Automatic startup requires a desktop session that processes login entries.
- `--force` is broad: for URL inputs it redownloads the video too.
- Periodic channel checks require the native app process to be open or in the
  system tray; the optional current-user login setting starts it quietly, but
  there is intentionally no privileged background service.
- YouTube flat channel listings omit some upload timestamps. Atom enriches the
  latest entries, while remaining retained rows are hydrated one at a time at
  the configured gentle pace and can temporarily show `—` for their date.
