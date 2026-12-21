# lexifluent

<img src="logo.png" width="96" alt="Lexifluent logo">

lexifluent is a Windows and Linux desktop app for learning languages with
YouTube and local videos. It brings bilingual subtitles, saved vocabulary, and
spaced practice together in the **YouTube Library**, **Vocabulary**, and
**Practice** tabs. Use **Settings** and **AI providers** to configure the app
and **Resources** to inspect storage, transfers, and AI usage. Launch it with
`python -m lexifluent` or, on Windows,
`lexifluent.pyw`. The [language pair selector](#language-pairs) switches
catalogs and exercises without restarting.

[Install on Windows](#windows) or [install on Linux and WSL](#linux-and-wsl).

`lexifluent_cli.py` runs the subtitle pipeline from a terminal. It accepts
YouTube URLs or local video files, transcribes audio with local or hosted
Whisper, and can review subtitles, translate them, generate bilingual chapters,
and open both subtitle tracks in mpv. The desktop app uses this same pipeline
for downloads and repairs.

## Screenshots

These captures show Lexifluent on Windows with a sample video library and
Dutch–English practice data. Select any image to open it at full size.
See also [pipeline activity](#pipeline-progress-and-diagnostics) and
[voice presets](#voice-presets-and-expression), or jump to [Quick Start](#quick-start).

### YouTube library

Browse pinned channels, filter by download or watch status, and jump to
bilingual chapters in the selected video.

[![YouTube Library with its main tabs, language-pair selector, pinned channels, watch progress, and bilingual chapters](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Clickable subtitles in mpv

Click a word in either subtitle track to save it to Vocabulary. The saved
word *liep* is green and underlined. mpv shows the meaning *walked* and
the count of one click in one video. When you click several words, each color
links a selected word, its meaning, and the matching reference subtitle text.

[![mpv showing Dutch and English subtitles over a market scene, with the clicked word liep highlighted and its English meaning displayed](docs/screenshots/mpv-clickable-subtitles.jpg)](docs/screenshots/mpv-clickable-subtitles.jpg)

### Vocabulary and progress

Review saved words in context, see a daily score across practice modes, and
choose a date in the activity calendar.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Saved vocabulary</strong><br>
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Vocabulary tab grouped by dictionary form, with saved occurrences of liep and the selected subtitle sentence"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Practice activity</strong><br>
      <a href="docs/screenshots/practice-activity.png"><img src="docs/screenshots/practice-activity.png" alt="Weekly answer counts, monthly activity calendar, and the breakdown for a selected day"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Vocabulary progress</strong><br>
      <a href="docs/screenshots/vocabulary-progress.png"><img src="docs/screenshots/vocabulary-progress.png" alt="Daily word quiz accuracy, vocabulary coverage, and the next review time for each word"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Practice progress</strong><br>
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Overall practice score plotted by day with tabs for detailed progress by exercise type"></a>
    </td>
  </tr>
</table>

### Practice exercises

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Word quiz · Dutch → English</strong><br>
      <a href="docs/screenshots/word-quiz.png"><img src="docs/screenshots/word-quiz.png" alt="The Dutch plural huizen, three English choices, and feedback showing huis and house"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Word quiz · English → Dutch</strong><br>
      <a href="docs/screenshots/reverse-word-quiz.png"><img src="docs/screenshots/reverse-word-quiz.png" alt="The English prompt houses, a plural cue, and three Dutch choices"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Sound quiz</strong><br>
      <a href="docs/screenshots/sound-quiz.png"><img src="docs/screenshots/sound-quiz.png" alt="A listening prompt with replay and three similar-sounding Dutch words"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Dictation</strong><br>
      <a href="docs/screenshots/dutch-dictation.png"><img src="docs/screenshots/dutch-dictation.png" alt="A Dutch dictation exercise with normal and slow replay, a shared voice selector, and a draft transcription"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Verb transformations</strong><br>
      <a href="docs/screenshots/verb-transformations.png"><img src="docs/screenshots/verb-transformations.png" alt="A Dutch sentence rewrite with agreement feedback and the corrected verb ending"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Verb forms</strong><br>
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="An isolated Dutch conjugation for a given subject and tense with the accepted form"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Sentence translation · English → Dutch</strong><br>
      <a href="docs/screenshots/sentence-translation.png"><img src="docs/screenshots/sentence-translation.png" alt="An English prompt and a Dutch answer with the exact error highlighted and the corrected sentence"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Sentence translation · Dutch → English</strong><br>
      <a href="docs/screenshots/sentence-translation-into-english.png"><img src="docs/screenshots/sentence-translation-into-english.png" alt="A Dutch prompt and a draft English translation"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Word order</strong><br>
      <a href="docs/screenshots/word-order.png"><img src="docs/screenshots/word-order.png" alt="A partially assembled Dutch translation and available word blocks"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Phrase and clause order</strong><br>
      <a href="docs/screenshots/phrase-order.png"><img src="docs/screenshots/phrase-order.png" alt="A Dutch translation in progress using longer phrase and clause blocks"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Reading comprehension</strong><br>
      <a href="docs/screenshots/reading-comprehension.png"><img src="docs/screenshots/reading-comprehension.png" alt="A Dutch article alongside a multiple-choice comprehension question"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Listening comprehension</strong><br>
      <a href="docs/screenshots/listening-comprehension.png"><img src="docs/screenshots/listening-comprehension.png" alt="Narration controls and an open-response question while the transcript is hidden"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Dutch grammar</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="A Dutch article gap with a completed sentence, explanation, and next review time"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Full practice</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Guided practice in progress with the current mode, daily sidebar markers, and skip and pause controls"></a>
    </td>
  </tr>
</table>

### Tray notifications

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>Combined notification</strong><br>
      <a href="docs/screenshots/notification-combined.png"><img src="docs/screenshots/notification-combined.png" alt="One tray balloon with grouped new video titles and a due practice reminder"></a>
    </td>
    <td width="33%" valign="top">
      <strong>New videos</strong><br>
      <a href="docs/screenshots/notification-videos.png"><img src="docs/screenshots/notification-videos.png" alt="Three new videos grouped under two pinned channels"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Practice reminder</strong><br>
      <a href="docs/screenshots/notification-practice.png"><img src="docs/screenshots/notification-practice.png" alt="Daily practice reminder with seven days of activity, snooze, and practice controls"></a>
    </td>
  </tr>
</table>

### Settings, providers, and resources

Configure the app and its AI providers, inspect resource usage, or choose
a new learning and reference language.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Settings</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Interface and exercise sizing, playback, download, background, and reminder preferences in the Settings tab"></a>
    </td>
    <td width="50%" valign="top">
      <strong>AI providers</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Profile tests, text provider order and transcription settings"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Resources · Disk usage</strong><br>
      <a href="docs/screenshots/resources-disk.png"><img src="docs/screenshots/resources-disk.png" alt="Storage by file type and language pair, with the largest files listed"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Resources · Network</strong><br>
      <a href="docs/screenshots/resources-network.png"><img src="docs/screenshots/resources-network.png" alt="Download and upload history and transfer totals by service"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Resources · AI usage</strong><br>
      <a href="docs/screenshots/resources-ai.png"><img src="docs/screenshots/resources-ai.png" alt="Token history by model alongside transcription duration and speech character counts"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Add a language pair</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="The dialog for choosing separate learning and reference languages"></a>
    </td>
  </tr>
</table>

## Current Intent

The script is optimized for this workflow:

1. Run it on a Dutch YouTube video.
2. Keep a local lossy video file under `~/Videos/yt-whisper-subs/videos`,
   named from the YouTube video ID.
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
7. Store subtitle archives under `~/Videos/yt-whisper-subs/subtitles`.
8. Store the `.srt` sidecars beside the video so `mpv` can discover them.
9. When requested, generate durable primary-language/English topic chapters
   whose boundaries are mapped locally to real subtitle timestamps.
10. Write a timestamped run log under `~/Videos/yt-whisper-subs/logs`.
11. Re-run cheaply: if the video and requested subtitles/chapters already
    exist, skip download, audio extraction, CUDA checks, Whisper, and OpenAI,
    then just open `mpv`.

The script can also be used on a local video file, can skip playback, can avoid
English translation, and can fall back to Whisper's built-in audio translation.

The desktop app supports this workflow:

1. Scan every existing ID-named or old title-with-ID video into a durable SQLite
   catalog.
2. Backfill old download titles, source channels, upload dates, duration, view
   count, description, and thumbnails from YouTube when metadata is missing.
3. [Add individual YouTube videos](#adding-a-single-video) by link or ID, or
   track a channel for a bounded recent history of its long-form videos and streams.
4. Pin the most relevant subscriptions into a dedicated quick-access shelf.
5. Check channels every twelve hours while the app is open or in the system tray.
6. Optionally run the unchanged one-video subtitle pipeline for videos first
   discovered after a channel's initial baseline check.
7. Double-click downloaded videos to open the same English-first dual-subtitle
   `mpv` view used by the CLI and resume unfinished videos from catalog progress.
8. Track furthest watched position and automatic watched status for library-launched
   playback without changing the user's mpv configuration.
9. Queue multiple selected videos for serial download, repair, resume, or chapter
   generation without waiting for the current pipeline to finish.
10. Generate bilingual chapters for new downloads, show them in the selected-video
   inspector, and double-click any chapter to open or seek mpv at that moment.
11. Cancel the active download/transcription/translation pipeline without stopping
   playback or discarding channel work already waiting in the serial queue.
12. Preserve download, watch, and deliberate-removal history after deleting a
    video's files; use the Removed filter to find those entries again.
13. Pause and resume the active pipeline process tree without discarding its
    in-memory model state.
14. Automatically resume queued and interrupted pipelines when the library
    reopens, and retry failures while reusing complete yields and saved checkpoints.
15. Detect missing, corrupt, or long repeated Whisper-loop subtitle yields, show
    the exact reason as an Issue, and offer one-click Repair instead of claiming
    that the pipeline is complete.
16. Announce new pinned-channel discoveries in a shared tray balloon, with titles
    grouped by channel and the daily practice reminder included when it's due.
17. Click subtitle words inside mpv, preserve every selection in SQLite, and
    review contextual English meanings, repeated clicks, and distinct-video counts.
18. Practice dictionary meanings and inflected forms in both directions with
    multiple choice or typed recall, adaptive spaced review and a progress dashboard.
19. Get a daily practice reminder with a persistent snooze and seven-day activity
    chart; browse answered-question counts in the practice activity calendar.
20. Rewrite Dutch sentences using captured vocabulary verbs plus a starter set,
    for different subjects, tenses, moods and situations;
    learn from precise corrections and adaptive verb-form review, including
    conditionals and the Dutch subjunctive. Practise isolated conjugations in
    **Verb forms** with the same verb pool and its own review schedule.
21. Translate complete sentences between English and Dutch using saved vocabulary
    in varied everyday situations, with natural supporting words, diagnostic
    corrections and independent review of vocabulary and sentence writing.
22. Listen to Dutch sentences built around saved vocabulary, type what you hear,
    then review the transcript and English meaning, with local speech, slow replay,
    adaptive word review and separate listening progress. Compare the same sentence
    through Piper and multiple independently configured ZONOS3-Mini voice presets.
23. Practise **Leesbegrip** and **Luisterbegrip** with Dutch stories,
    fictional news or reflective texts, independently checked nuanced choices,
    and open answers with partial comprehension credit and Dutch corrections.
24. Practise **Dutch grammar** with locally checked gaps and spaced review for
    definite articles, adjective endings, and fixed prepositions.

## Important Defaults

These defaults describe the original Dutch–English language pair. Operational
defaults live in `cfg.py` and the feature modules or preference types that own them.

| Area | Default |
| --- | --- |
| Interface font size | 10 pt by default, adjustable from 5 to 20 pt in Settings |
| Exercise scale | 100% by default, adjustable from 25% to 125% in Settings |
| Library/practice interface language | English by default. Dutch, French, Italian, German and Spanish are also available in Settings. Changes apply when you save. |
| Output root | `~/Videos/yt-whisper-subs` |
| Pipeline scratch directory | `.tmp` under the configured output root |
| Managed virtual environment | `.venv` beside the script |
| Whisper language | `nl` |
| Primary Whisper model | `turbo` |
| Library AI providers | Local Whisper and OpenAI from the environment. Text jobs adapt to recent performance within the default or per-task provider order. Transcription and speech synthesis stay independent. |
| Whisper anti-loop decoding | previous-text conditioning off; word timestamps and hallucination silence skipping on |
| Whisper gap recovery | one extra decode for up to 8 internal gaps of 8–30 seconds; only confident speech inside those gaps is inserted |
| English translation provider | `openai` |
| OpenAI translation model | `gpt-6-luna` |
| OpenAI reasoning effort | `medium` |
| Primary transcription review | enabled for new `transcribe` output; configurable provider order for transcription review; up to 40 cues per batch (6 on Workers AI), plus 3 neighbors per side; explicit cue coverage and independent verification |
| Subtitle semantic review | configurable provider order for translation review, shared reasoning effort; batches of up to `40` cues, up to `2` standard corrections, then focused repair and fresh retranslation for persistent Workers AI findings |
| Practice question generation and quality review | `gpt-6-luna`, reasoning `medium` |
| Verb transformations and diagnostic correction | same dedicated practice model, 3 exercises, configurable 1–50 |
| Verb forms | infinitive, subject and indicative tense, 5 exercises, configurable 1–50, checked forms graded locally |
| Verb sources | saved Dutch vocabulary plus 36 starter verbs; captured verbs receive extra priority |
| Verb sentence meanings | Show translation / Alt+E reveals the source meaning; feedback includes the corrected sentence's translation |
| Word quizzes and Sound alike | 5 questions each, configurable 1–50. The reverse quiz offers three choices by default and optional typed recall for the same saved words and review schedule. |
| Sentence translations | Both directions, English → Dutch by default. Round size 1–50 (default 3). Maximum 1–3 saved targets per sentence (default 2). |
| Dutch grammar practice | Mixed or focused rounds with up to 5 gaps by default (configurable 1–20), local feedback and independent spaced review |
| Sentence generation, audit and correction | same dedicated `gpt-6-luna` / `medium` practice model; varied life contexts and word forms |
| Word order and Phrase and clause order | 3 questions each, configurable 1–30, with 2 extra blocks per question, configurable 0–4 |
| Ready practice rounds | up to twelve generated destinations with four background workers and one bounded standby per mode. Grammar rounds are assembled locally on entry. |
| Listening | Dictation in the learning language, 3 questions, configurable 1–50. The transcript and reference translation stay hidden until feedback. |
| Practice voice | one saved preset per language pair for dictation, listening comprehension, and read-aloud. Choose local Piper or ZONOS3-Mini, or cloud-based Speechify or Cartesia. |
| Optional pronunciation | **Read aloud** and **Listen slowly** in text-based exercises. **Auto-read** is off initially and remembered across practice modes. |
| Comprehension | Reading and listening in the learning language at A1, A2, B1, B2 (default), or C1. Each passage defaults to 5 paragraphs, 2 multiple-choice questions and 1 open question. |
| Comprehension narration | normal and slow clips for the selected local or cloud voice. Switch voices on the same passage and see the transcript and feedback after submitting all answers. |
| Shared vocabulary learning | word quizzes, translation, verb word-choice corrections and evidenced open comprehension answers share meaning reviews; dictation has its own review schedule and can discover unassessed vocabulary |
| Vocabulary accretion | independent background lane; up to 12 discoveries per batch; cached positive/negative analyses; positive proposals independently verified before publication |
| OpenAI timeout | `900` seconds |
| OpenAI transient retries | `3` |
| OpenAI translation chunk size | `120` cues |
| OpenAI translation context | `3` neighboring cues |
| AI chapter density | at least `1` chapter per `4` minutes; 15 for 60 minutes |
| CLI chapter generation | opt-in with `--chapters`; library downloads enable it |
| Subprocess silence heartbeat | `60` seconds |
| OpenAI env file | `.env` beside the script |
| Run logs | timestamped under `~/Videos/yt-whisper-subs/logs` |
| Device | Installed Whisper runtime (CUDA by default) |
| Python version for uv venv | `3.14` |
| Local Whisper CUDA extra | PyTorch CUDA 13.0 wheels |
| Downloaded video container | `mkv` |
| Preferred video resolution | `1080p`; configurable in Settings and the CLI |
| Resolution preference order | `1080p` → `720p` → higher than `1080p` → remaining lower resolutions |
| Higher-resolution fallback | allowed only after the preferred resolution and next lower preset are unavailable |
| yt-dlp format selector | derived from the resolution preferences; explicit CLI override supported |
| YouTube media fallback | default-client HLS, then `web_safari` HLS; at most three attempts |
| yt-dlp progress interval | `1` second |
| Extracted audio format | `opus` |
| Keep audio after run | yes |
| Play after generation | yes |
| Dutch-to-English subtitles | yes, when `--language` is Dutch and task is `transcribe` |
| Dual subtitle mode | yes |
| Primary subtitle color | `#FFE066` |
| Secondary subtitle color | `#66D9EF` |
| Primary subtitle position | `100` |
| Secondary subtitle position | `8` |
| Dual subtitle font size | `80` |
| Primary font scale | `0.45` |
| Library channel check interval | `12` hours |
| Recent channel history | `50` entries per Videos/Streams section; Shorts ignored |
| Adaptive channel scan ceiling | `500` entries per section when bridging an offline gap |
| Earliest publication date | optional; disabled until configured |
| Channel feed enrichment | publication date and description from one Atom request |
| Library metadata hydration pace | at most `1` video lookup per minute |
| Failed metadata lookup cooldown | `24` hours |
| Metadata queue pause before other ready work after failure | `15` minutes |
| Retention metadata memory | durable info sidecars prevent old videos from re-queuing |
| Library close behavior | keep running in the system tray; explicit Quit closes owned mpv/workers |
| Library database backups | one asynchronous verified snapshot per startup; newest `10` retained under `<output root>/library/backups` |
| Start at sign-in | disabled; optional per-user quiet tray launch |
| Library activity trace | hidden by default; last `5,000` lines retained per session |
| Library pipeline display | segmented per-video phase bar with live stage wording |
| Library watched-progress sample | every `5` seconds during mpv playback |
| Library playback speed | 100% by default, adjustable in **Settings → Default mpv speed** |
| mpv Left / Right arrows | exact `−1.5` / `+1.5` second seeks; configurable in Settings and with `--mpv-seek-seconds` |
| mpv word capture | saved selections are underlined, and colors link each clicked word to its reference text and translation |
| mpv word translation display | centered stack with each translation visible for at least 6 seconds and until the next subtitle cue appears |
| Vocabulary review | Vocabulary tab or `Ctrl+Shift+W` |
| Word translation | on-demand contextual OpenAI lookup; English meaning and source dictionary form |
| Vocabulary persistence | every intentional click, including repeats; same catalog SQLite file |
| Library watched rule | configurable threshold, default more than `95%`; confirmed mpv end-of-file or manual marking also completes |
| Library smart view | counted Pipeline filter plus remembered browsing views; search and channel remain independent |
| Channel quick access | clickable Pinned and Other channels groups; right-click or `Alt+P` to pin |
| Pinned-channel notifications | enabled; scrollable video list in the shared tray balloon |
| Notification grouping delay | `30` seconds after channel discovery; adjustable from `0` to `3,600` |
| New-video list timeout | `20` seconds, paused while hovering; `0` keeps the list visible until dismissed |
| Notification visibility | visible and hidden library windows by default; optional hidden/minimized only |
| Daily practice reminders | enabled once eligible Dutch vocabulary exists or a verb or grammar round has been started; quiet for at least 24 hours after any submitted answer and throughout its local calendar day |
| Practice reminder snooze | `12` hours; configurable from `1` to `72` hours; persisted across restarts |
| Practice activity amount | submitted vocabulary, verb, translation, grammar, dictation and comprehension answers, including mistakes and pending corrections; seven-day bars and monthly calendar |
| Library column layout | resizable, reorderable, and remembered across launches |
| Library inspector layout | automatic on first use, then remembers visibility and divider position |
| Library execution queue | visible FIFO for video pipelines; one heavy-work lane |
| Library cancellation | visible Cancel button during active work; `Ctrl+Shift+X` |
| Library pause/resume | process-tree suspension; `Ctrl+Shift+P` |
| Library pipeline recovery | durable queue and progress checkpoints; automatic resume on launch and retry backoff from one minute to one hour |
| Library yield removal | selected video or captured filter matches; confirmed exact manifests; individual non-recursive unlinks; durable Removed state |
| Library personal history | download/removal dates and watch progress survive retention and channel removal |
| Channel auto-download baseline | future discoveries only; never the initial backlog |
| Subtitle compaction mode | `reference` |
| Compaction gap | `0.9` seconds |
| Compaction max merged duration | `9.0` seconds |
| Compaction max merged chars | `180` |
| Compaction max characters per second | `25.0` |
| Wrapped subtitle line width | `50` |
| Subtitle gap extension | `5` seconds |

One subtle default matters: when OpenAI English translation is enabled, the
primary Dutch SRT is compacted before translation even though `--compact-subs`
defaults to `reference`. It is also gap-extended before translation. This exists
so the OpenAI-translated English file has the same timestamps and cue count as
the Dutch file that the user actually wants to read.

If `--no-compact-subs` is used, the compaction override is disabled. In that
case OpenAI receives cue text from the un-compacted primary SRT, still
gap-extended unless `--subtitle-gap-extension 0` is used.

## Quick Start

Keep a checkout or extracted release archive in a permanent location and run
the installer from that directory. Both installers use [uv](https://docs.astral.sh/uv/getting-started/installation/)
to install Python and the locked base app. They can install uv into your
user directory when it is missing.

The base app includes the [Polars compatibility runtime](https://docs.pola.rs/user-guide/installation/#legacy-cpu)
so the desktop app can start on x86-64 CPUs without AVX2, including AMD FX processors.

### Windows

Lexifluent requires 64-bit Windows 10 version 1809 (build 17763) or later.
Extract the whole archive first. In File Explorer, double-click **launch.cmd**
to open Lexifluent. If the Python environment is missing, choose **Y** to
install and launch it. No terminal commands are required.

| Double-click | Purpose |
| --- | --- |
| **launch.cmd** | Open the desktop app directly, even when Windows cannot find uv. |
| **install.cmd** | Install or refresh the app and its desktop and Start menu shortcuts. |
| **install-whisper.cmd** | Install local Whisper with automatic GPU detection. |
| **install-tools.cmd** | Choose and install optional engines and Windows tools from an interactive menu. |
| **update.cmd** | Pull the latest main branch and refresh the selected components. |
| **repair-uv.cmd** | Check or install uv and repair its user PATH entry without reinstalling Lexifluent. |

Run `launch.cmd` from Command Prompt to open Lexifluent. The launcher returns
the prompt while Lexifluent runs in the background without a separate console.

Windows uses the multi-size `logo.ico` for the window, tray, taskbar, desktop
and Start menu. Each library window gives Explorer the icon path and a command
to reopen the same library. Normal updates refresh both shortcuts when **App
shortcuts** is enabled. Restart Lexifluent after updating to refresh the running
taskbar button. Lexifluent reapplies the icon after the window appears so
Explorer can recover if the library was busy loading. Linux uses `logo.png` for the window, tray and launchers.

After installation, double-click **lexifluent** on your desktop or open it
from the Start menu. The installer checks that Python and Qt can start before
creating the shortcuts. It keeps the terminal open if installation fails. The
log lives at `%LOCALAPPDATA%\lexifluent\logs\install.log`.

When Windows blocks creation of the default library in Videos, Lexifluent uses
`%LOCALAPPDATA%\lexifluent\data` for the new library and reuses it on later
launches. Use `--out-dir` to choose another folder explicitly.

To pass install options or run from an existing PowerShell terminal, use:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

Close Lexifluent, including its tray icon, and double-click **install-tools.cmd**.
Use **Up/Down** to move, **Space** to toggle a component, and **Left/Right**
to choose **Off**, **Auto**, **CPU**, or **CUDA** for Whisper. Choose
**Install selected** and press **Enter** to start setup. **Esc** cancels
before installation. Python and uv support the base app.

The menu starts with the existing Piper and Whisper settings. A fresh setup
selects Piper, FFmpeg, mpv, Deno, and **App shortcuts** for the desktop and Start
menu. Select ZONOS3-Mini to build its local voice engine if Visual Studio C++
Build Tools and Rust are already installed. Setting Piper or Whisper to **Off**
removes that Python engine from Lexifluent’s environment. Clearing a video tool
skips its installation and updates, leaving any existing copy in place.

To skip the menu and refresh all Windows video tools and the saved Python
engines, run `install.cmd --install-tools`. Windows setup checks the origin
of each tool separately, including uv.

- For missing FFmpeg or Deno, setup prefers Scoop, then WinGet from Microsoft's
  App Installer. The initial Python bootstrap can install uv directly.
- Existing tools are updated only through a recognized original package
  manager (Scoop, WinGet portable packages or Chocolatey). For uv installed by
  Lexifluent, the bootstrap checks its saved executable hash before updating
  an older version to the project's pinned version.
- Manual, held or unidentified tools are kept in place. Setup searches common
  installation folders and Windows registrations for missing commands. When
  it finds the executable, it adds its directory to the current user's PATH
  and makes it available immediately. It checks again after package updates.
  If a registration exists but the executable cannot be located, setup reports
  the incomplete installation and avoids installing a duplicate. Portable
  files in arbitrary unregistered folders cannot be detected reliably.
- When mpv is selected, setup checks the system player. If it is missing or
  setup cannot use it, Lexifluent installs the official Windows build for the
  CPU architecture. On x86-64 CPUs without AVX2, including AMD FX, setup selects
  the standard build directly. It verifies the archive's SHA-256 and plays a
  test frame before selecting the player in `%LOCALAPPDATA%\lexifluent\tools\mpv`.
  The desktop app and CLI open this copy by absolute path. **update.cmd** runs the same checks for
  selected components and refreshes the managed player when the pinned release
  changes. An interrupted or failed download leaves the previous selection in place.

If an older installer asked you to put mpv on PATH, close Lexifluent and
double-click **update.cmd** in your Git checkout. On version 0.7.39 or later,
**install.cmd** also repairs the paths of existing tools without requesting
package upgrades. Reopen any terminals that were already running to pick up
the new PATH. The desktop launcher reads the saved paths on startup.

To set up tools from the installed subtitle CLI without processing a video,
run `.\.venv\Scripts\python.exe lexifluent_cli.py --install-tools` in the
project directory. You can also supply a video to continue into the pipeline.

### Linux and WSL

Extract the whole [source archive](https://github.com/stablum/lexifluent/tags)
or clone the repository into a folder you want to keep. Open a terminal in
that folder and run setup as your desktop user.

```sh
sh ./install.sh
```

Press **Enter** for the recommended setup, type a component's number to change
it, or type **Q** to cancel. A fresh setup selects Piper for local voices,
Qt and keyring libraries, FFmpeg, mpv, YouTube download support, and both
desktop and application menu shortcuts. Whisper starts **Off**. Press **2** to cycle
through **Auto**, **CPU**, **CUDA**, and **Off**. **Auto** checks for a usable
NVIDIA GPU and falls back to CPU. You can rerun the menu to change your choices.
Select **ZONOS3-Mini** to build its local voice engine if you already have
C/C++ build tools and Rust installed.

On Debian, Ubuntu, Fedora, Arch, and derivatives using the same package
manager, setup reuses existing tools and asks for `sudo` when selected system
packages are missing. It installs Deno in `~/.local/bin` when needed for
YouTube and reuses a supported Deno or Node already on your PATH. If uv is
missing, setup uses curl or wget to install it for your account.

On other distributions, install FFmpeg (including `ffprobe`), mpv, a Secret
Service keyring such as GNOME Keyring, and the equivalent Qt runtime libraries
from your package manager. The [Qt requirements](https://doc.qt.io/qt-6/linux-requirements.html)
list the X11/XCB dependencies. The locked PySide6 wheels require glibc 2.34
or newer on x86-64 and 2.39 or newer on ARM64. Fedora's default
`ffmpeg-free` has fewer codecs. Setup reuses an existing full FFmpeg build.

Open **lexifluent** from the desktop or application menu, or run `sh ./launch.sh`
from the project folder. The launcher uses the installed Python environment
directly. Setup and updates refresh both shortcuts when option **7** is enabled.
To repair them after moving the folder or upgrading from a menu-only install,
run `sh ./install.sh --desktop` in the updated folder.

Setup prints the launcher paths and uses your configured Linux desktop folder,
including localized names. If the desktop folder is disabled or unavailable
(common in WSL), use the application menu. If your file manager asks whether
to trust `lexifluent.desktop`, check that it points to your checkout and allow
launching. Some desktops hide icons in their desktop settings.

When running `bash launch.sh` or `sh launch.sh` in a terminal, press **Ctrl+C**
to quit, including from the tray. The terminal reports shutdown progress,
identifies background workers still finishing, and returns exit code 130.
Cancelled practice tasks stop waiting for provider replies and retry delays.
A provider may still process and bill a request it already received.

The desktop app reserves separate workers for tasks that can run during
slow AI requests. Two utility workers handle settings saves, cached
pronunciation playback, model lists and voice installation. Two speech
workers handle synthesis, previews and recording repairs. These limits
apply across language windows. Cached playback and settings saves take
priority over queued utility work. Update checks have their own worker.

For unattended setup on a supported distribution, use
`sh ./install.sh --install-tools --yes` with passwordless sudo for missing
packages. Plain `sh ./install.sh` without a terminal refreshes the locked app
and saved Python engines. Add `--no-desktop` to skip shortcut registration.

For WSL, run setup inside the Linux distribution, keep the project under its
Linux home directory, and use WSLg for the window and audio. For hosted
providers, unlock the desktop keyring when saving your first API key. Create
a default keyring if prompted. The AI providers tab keeps your draft if
saving fails so you can retry after unlocking the keyring.

### First launch and updates

The desktop app checks GitHub version tags in the background shortly after
startup and once a day while it is open. Click the status bar (including the
installed version) to check immediately. Update checks run on a dedicated
worker so they can start even when practice preparation and corrections
occupy all shared workers. A newer stable version adds an
**Update available** action next to the installed version in the status bar.
In a Git checkout, select **Update available** to quit Lexifluent and start the
updater. It waits for the desktop and its tray icon to exit, shows installation
progress, and automatically reopens the same library after success. If setup
fails, its output stays visible. In a source archive, the notice opens these
instructions. Network failures during the background check are quiet.

On Linux and WSLg, the updater opens a progress window and installs the latest
stable tag on a clean `main` branch, using the existing Piper, Whisper and
shortcut selections. It saves installation output to `install.log` in the
[Linux logs folder](#linux-installation-or-startup-fails). In-app updates start
with 0.7.59 on Linux and 0.7.56 on Windows. To install these versions from an
earlier release, use the manual commands below and reopen the app once.

On Windows, quit Lexifluent (including its tray icon) and double-click
**update.cmd** in a Git checkout. It runs `git pull --ff-only origin main`
on main, then refreshes the app and selected Windows tools even when Git is
already up to date. It stops before installation if Git fails or tracked
files have local changes. Python packages follow the pulled `uv.lock`.
Updates reuse your saved Piper, Whisper, video tool, and shortcut selections.
After running **update.cmd** yourself, use **launch.cmd** to reopen the app.
If setup fails after pulling, retry with **install-tools.cmd**. For a first
update from a version without these scripts, use `git pull` once.

To update an existing Git checkout to the latest stable tag from a terminal,
quit Lexifluent from the **lexifluent** menu or tray, then run the installer
with `--update` from the project folder.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 --update
```

```sh
sh ./install.sh --update
```

The installer advances a clean main branch to the latest stable tag and syncs
the locked dependencies. If dependency installation is interrupted after the
source update, rerun the installer without `--update`. Installations from a
[source archive](https://github.com/stablum/lexifluent/tags) can extract the new
tag into a permanent folder and run the installer there with their preferred
local engine flags. Open the same library output root to keep using its data.

Version 0.7.16 makes `python -m lexifluent` open the desktop app. For terminal
subtitle jobs, use `python lexifluent_cli.py`. If Windows sign-in was configured
before this launcher change, save **Start quietly in the system tray when I
sign in** in Settings to refresh the registered command. The catalog and media
are still in `~/Videos/yt-whisper-subs` by default.

In the **AI providers** tab, choose a hosted
transcription and text provider. Choose a cloud voice in **Practice →
Configure voices**. Run the same installer again after updating the checkout
or moving it. Add `--piper` or `--whisper` to install
local engines. Add `--no-desktop` to skip creating shortcuts.

The window first opens the saved catalog, then scans local downloads in the
background and refreshes the results. An overdue channel check and the
gently paced metadata queue then run in the background without freezing the
GUI. On Windows, background child operations run without opening or flashing a
terminal window. mpv remains a normal visible application with a taskbar icon
and Alt+Tab entry. Phase progress remains visible in the table and status bar,
while exact tool output and errors remain available in the activity trace and
run logs.

When this launcher is started from PowerShell, WezTerm, or another terminal, the
outer process remains attached until the managed GUI exits. Pressing **Ctrl+C**
now terminates that managed `pythonw.exe` process and immediately restores the
prompt with the conventional interrupted exit code `130`. Closing the window
can still hide it in the tray by design; use **lexifluent → Quit** or the tray
icon's persistent **Quit** action for a normal zero-code exit. Explicit shutdown
hides the icon immediately, cancels owned background work, and asks every
library-launched mpv session to close so worker threads cannot strand the process.

The managed GUI uses the visible-application launch policy: its console stays
suppressed, while Windows is allowed to show the library window. On Windows it
receives null standard input because keyboard input belongs to its own window;
this also avoids uv's **Making stdin inheritable failed** warning when launching
from a terminal. The tray's **Open lexifluent** action resets Qt's visibility before
restoring the window, recovering even when Windows hid it while Qt still
considered it visible. **Start quietly in the system tray** remains controlled
by the application's explicit startup flag.

In **Settings → Startup**, enable **Start quietly in the system tray when I
sign in** and click **Save**. This applies to your account across language
pairs and keeps your selected library folder. Clear the checkbox and save to
stop automatic launches. Opening the app yourself still shows the main window.

The same setting works on Windows and Linux desktops that support XDG
Autostart, including Lubuntu’s LXQt. No administrator access is needed.
At sign-in Lexifluent allows up to ten seconds for the tray to appear.
If no tray is available, the window opens so you can still reach the app.
Closing the window without a tray quits the app.

Use the same non-default output root as the CLI:

```powershell
uv run --no-sync python lexifluent.pyw --out-dir "D:\Videos\lexifluent"
```

Run the one-video subtitle CLI from the checkout:

```powershell
uv run --no-sync python lexifluent_cli.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

or:

```powershell
uv run --no-sync python lexifluent_cli.py --url "https://www.youtube.com/watch?v=VIDEO_ID"
```

For hosted transcription from the CLI, save a profile in **AI providers** and
pass `--library-ai`. For local transcription, install Whisper with `--whisper`.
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

## What The Script Produces

For a YouTube URL, the default output root is:

```text
C:\Users\<you>\Videos\yt-whisper-subs
```

Inside it:

```text
yt-whisper-subs\
  .tmp\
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
does not upload these sidecars or put them in the repository.

The video file is intentionally not lossless. New downloads try 1080p, then
720p, then higher than 1080p, then remaining lower resolutions. This saves disk
space when 720p is available alongside higher resolutions but 1080p is missing.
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

## Dependency Management

`pyproject.toml` declares required packages and optional engines.
`uv.lock` pins the Windows and Linux resolutions. The launcher uses the
installed environment and leaves updates to the installer.

| Choice | What is installed |
| --- | --- |
| Base | Python 3.14, the Qt desktop app and CLI dependencies, yt-dlp and its EJS solver, and access to hosted transcription, text, and speech providers. |
| Piper | The Python voice engine and its CPU runtime. The app downloads and verifies the voice for your learning language on first use. |
| Whisper CPU | Local Whisper and CPU-only PyTorch. Whisper downloads the selected model on first use. |
| Whisper CUDA | Local Whisper and PyTorch's CUDA 13.0 build. Use a compatible NVIDIA GPU and driver. |
| ZONOS3-Mini | A native optional engine installed from **Practice → Configure voices**. Installation uses isolated, locked build tools and stores the native engine and weights in the user cache. |

For local transcription on Windows, close Lexifluent and double-click
**install-whisper.cmd** in the project folder. This runs `.\install.cmd --whisper`
from either PowerShell or Command Prompt. On Linux, run `./install.sh --whisper`.
Reopen Lexifluent after installation.

Automatic selection checks the default visible NVIDIA GPU and driver against
the locked PyTorch build (CUDA 13, compute capability 7.5 or newer). It selects
CPU if the check fails, including on AMD and Intel systems. After installing
CUDA it runs a small PyTorch calculation and switches to CPU if that fails.
Use `--whisper cpu` or `--whisper cuda` to skip detection and force a build.
Updates retain the selected build. CPU-only installs use CPU even if the
desktop had a saved CUDA preference.

When local Whisper is missing, the library row says **Whisper not installed**.
Hover over it for the scheduled retry time. The red error panel above the
description explains how to install Whisper or choose hosted transcription
under **AI providers**. Other video errors also appear in this separate panel.
The previous error disappears when the video is queued for another attempt.
If that attempt fails, the panel shows the new error.

To add Piper and CPU Whisper, or replace CPU Whisper with the CUDA build:

```sh
uv run --no-project --python 3.14 python -m tools.install --piper --whisper cpu
uv run --no-project --python 3.14 python -m tools.install --whisper cuda
```

The installer saves the selected extras next to the environment in
`venv.install-options.json`. Run the same command with no flags after updating
the project to reinstall those choices from the new lockfile. Use `--no-piper`
or `--whisper none` to remove those runtimes. Choose Local Whisper in
**AI providers** and a local voice in **Practice → Configure voices**.
An existing environment without an installation receipt is inspected for Piper
and CPU or CUDA Whisper so those selections carry through the first update.

You can also use `uv sync --locked` directly and pass `--extra piper`,
`--extra whisper-cpu`, or `--extra whisper-cuda` yourself. Pass the desired
extras on each direct sync. Launch with `uv run --no-sync` to use the installed
environment. The CPU and CUDA Whisper extras are mutually exclusive.

FFmpeg, mpv, and the JavaScript runtime are system executables. The locked
yt-dlp build is updated through new lockfiles. When usable, the app selects
Deno or Node from `PATH` for YouTube's JavaScript challenges. Sound alike
uses its independent language audit when Piper's local phonemizer is absent.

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
bv*[height=1080]+ba/b[height=1080]/bv*[height=720]+ba/b[height=720]/bv*[height>1080]+ba/b[height>1080]/bv*[height<1080]+ba/b[height<1080]/bv*+ba/b
```

This tries four stages: exactly 1080 pixels high, exactly 720 pixels high,
higher than 1080 pixels, then remaining lower heights. Within each stage it
selects the best video stream with the best audio, or a combined format. Formats
with unreported heights are a last resort after all known heights. The stages
are checked before transport preferences on HLS retries. These are compressed
source streams; the script does not resize or re-encode them.

In **Settings**, choose **Preferred video resolution** (360p through
4320p, or **Best available**) and **Allow higher resolution when preferred is
unavailable**. The defaults are 1080p with higher-resolution fallback enabled.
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

For YouTube HTTP 403 or unavailable-format failures, downloads retry with HLS
preferred on the default clients first, then with `web_safari` HLS. Some videos
expose working HLS on the default client while Safari exposes only storyboard
images. Both retries use `--format-sort-force --format-sort proto:m3u8` so video
and audio prefer HLS; the user's `--video-format` selector still applies. There
are at most three attempts, unrelated errors stop immediately, and the final
error retains the causes from failed attempts. A retry can select a combined HLS
format and therefore does not necessarily use the requested merge container.

The default merge container is:

```text
mkv
```

`mkv` is a forgiving container for mixed codecs, which is useful for YouTube
downloads.

## Native YouTube Library

The desktop library uses Qt's Fusion style and opens in dark mode by default.
Use the [sun or moon button](#light-and-dark-mode) beside the language pair
to change the app's appearance. Select the **Quit** power button to the right
of the language pair to exit the app.
Lexifluent opens maximized if the normal window (initially 1480 × 900)
would exceed the desktop space available after panels and taskbars. On very
small screens, scrollbars keep the workspace controls within reach. You can
still restore and resize the window.

Use **YouTube Library**, **Vocabulary**, and **Practice** at the top to switch
between videos, saved words, and exercises. Each uses the full main window
and keeps its place when you switch, including the catalog filters, the open
practice question, and the selected vocabulary occurrence. **Ctrl+Shift+R**
opens Practice, **Ctrl+Shift+W** opens Vocabulary, and **Escape** returns to the
catalog. Tray actions and reminders reuse the same window and preserve its
maximized state. Vocabulary, Practice, Settings, AI providers, and Resources
load on their first visit.

Open **Settings** to configure the interface, downloads, playback, scheduling,
and reminders. Open **AI providers** to manage profiles, active models, and
Local Whisper. Both tabs keep drafts as you move between pages. **Save**
applies the changes and **Cancel** restores saved values. The corresponding app
menu actions open the same tabs.

The library contains:

- counted smart views for All, On device, Available, Removed, Pipeline, Unwatched,
  Continue, Watched, and Issues;
- an **Added videos** list for individual picks in the current language pair;
- counted, clickable **Pinned** and **Other channels** groups for combined videos;
- instant title, channel, and YouTube-ID search that composes with smart views;
- sortable, resizable, and reorderable pipeline, watched, title, channel,
  published, downloaded, duration, size, and view-count columns;
- a selected-video inspector with a scrollable description, local path, errors,
  and a scrollable bilingual chapter list with exact jump points. Click the
  YouTube ID beneath the title to open the video in your default browser;
- manual Check, Download/Repair/Resume, Pause, Cancel, Play, Open on YouTube,
  and exact-yield removal actions;
- configurable browser cookies, check interval, and automatic startup at sign-in;
- an optional timestamped activity trace for live pipeline and subprocess output;
- a system tray so periodic checks continue when the main window is closed;
- aggregated, dismissible new-video balloons for pinned channels, with a full
  scrollable list and configurable grouping, dismissal, and visibility.

The current application version appears in the title bar and at the far right
of the status bar, where it stays visible during activity messages. Both use
`lexifluent.__version__`.

### Resources

The **Resources** tab shows the output size, received and sent data, and
provider-reported token totals at a glance. Use **Refresh** after a job
finishes. Switching back to the tab also refreshes older readings.

- **Disk usage** charts the output drive's free space, compares catalogs, and
  ranks yield types. The breakdown separates videos, extracted audio, original
  and translated subtitle archives, playback copies, subtitle checkpoints,
  chapters, metadata, catalogs, backups, logs, practice audio, and temporary
  files. Use **Storage scope** to inspect an individual catalog, standalone CLI
  output, or local runtimes and shared caches. Double-click a row under
  **Largest files** to open its folder. Sizes are logical file lengths, so they
  can differ from allocated disk blocks. The scan covers existing output files,
  skips links and junctions inside scanned folders, and reports unavailable paths.
- **Network** charts received and sent data over time and by activity, with
  byte counts and attempts by source. YouTube media bytes are estimates from
  yt-dlp progress that take existing partial files into account. HTTP
  measurements cover cloud AI payloads, the YouTube Atom feed, and Piper voice
  downloads. The figures can differ from network-interface totals because they
  measure payloads, with gaps for interruptions and services outside those paths.
- **AI usage** charts input and output tokens over time and totals by model.
  The table shows how many successful text responses reported usage and
  includes cached input and reasoning tokens when reported. Hosted speech
  charts show the duration of submitted transcription clips and the number of
  characters submitted for synthesis. Transcription duration includes overlap
  between clips. These are usage figures. Provider billing can use different
  rates or units.
- **Model performance** compares text models for one **Task** at a time.
  Select a task such as **Word order · de-it · Generation**. Click **Valid
  replies**, **Approved drafts** or **Average time** to sort in either direction.
  Check the counts beside each percentage before drawing conclusions from a small sample.
  Each row identifies the provider, requested model and any explicit effort override.
  Profiles with the same combination share a row.

**Valid replies** counts requests that returned usable, correctly formatted
output. **Invalid output**, quota or payment **Limits** (HTTP 429 and 402)
and **Other failures** account for the remaining attempts. Average time
includes failed attempts. Each provider tried during fallback gets its own
result. Internal retries on that provider count together. Single-provider
jobs count too. Provider tests, cancelled requests and cache hits are excluded.

**Approved drafts** measures how many evaluated exercise drafts passed local
checks and independent review. An exercise writer gets credit even if another
model reviewed it. Each question counts once for word, sentence, ordering
and verb batches. A comprehension passage with its questions counts as one
draft. Repairs have their own results. An em dash means there were no evaluated
drafts for that row, for example when a model only reviewed answers.
Approval reflects the checks used by Lexifluent and can miss language errors.

The **Usage period** selector applies to model performance, the Network and AI charts and the
usage cards. Choose the last 7, 30, or 90 days, or all recorded usage. Wider
ranges group nearby days so the charts remain readable. Lexifluent 0.7.22 starts
recording daily counters under `library/resource-usage.sqlite3` in the base
output directory. The desktop app and CLI share those counters across language
pairs. The ledger contains dates, operation types, provider and model names,
and numeric totals. Model performance starts with 0.8.25 and adds task,
exercise language pair and stage where available. These local totals do not
include prompts, generated text, learner answers, profile names or credentials.
Earlier usage records lack the information needed to reconstruct these results.

### AI Providers

The **AI providers** tab opens without a profile or API key. On the first
visit it shows a loading message. If the editor cannot open, the tab shows
the cause and a **Try again** button. Diagnostic details go to the activity trace.

Local Whisper handles speech recognition. Translation, review, chapters,
vocabulary and AI-generated exercises need a text provider. The video
warning for missing setup offers **Configure AI providers…**.

1. In **Provider profiles**, choose **Add profile…** and enter a name and a
   provider. Most providers require an API key. Cloudflare needs your account
   ID and an API token with Workers AI access. Saving a profile makes it
   available for selection. It does not add it to an order automatically.
2. In **Text provider order**, start with **Default for text**. Use **Add to
   order** for each profile you want. Select a row and use **Move up** or
   **Move down** to change initial priority. **Remove** takes it out of that order.
   **Remove profile** deletes the account from all orders when you save.
3. For a different order just for exercises, choose **Practice**, uncheck
   **Use default order** and edit the copy. For example, put Workers AI first
   and **[Free] z-ai/glm-5.3:free** second. Remove paid entries for free-only
   use. The task menu marks independent orders **Custom**. Check **Use
   default order** again to follow future changes to the default. Translation,
   translation review, transcription review, chapters and vocabulary each
   have the same option. Sentence and verb exercises use **Practice** for
   both preparation and correction, including repairs to the feedback.
   Later enrichment of historical corrections uses **Vocabulary**.
4. Choose **Save** to apply changes to new work across all language pairs.
   **Cancel** restores saved choices. The status beside **Save** shows
   progress and confirms storage. A failed save keeps the draft for retry.

**OpenAI · .env** appears alongside named profiles when Lexifluent finds
`OPENAI_API_KEY` in the environment or project `.env`. You can test it and
place it anywhere in an order. Change the key at its source. Lexifluent
never copies it into the profile store. Existing orders keep their starting priority
on upgrade, including automatic OpenAI use for previously unconfigured
installations with a key. An explicitly emptied order disables text requests
for that selection, even if an environment key is present.

#### Adaptive text routing

The saved order is the starting preference for desktop jobs, background
preparation and CLI runs with `--library-ai`. Only listed profiles can receive
the text. A single profile stays pinned. With several profiles, Lexifluent
learns separately for each task, even when two tasks inherit the same order.
The saved order and the model list used to identify reusable work stay stable.

Keep the profiles you want to compete next to one another. Free OpenRouter
variants, Workers Free models, direct ModelScope quota models, **Groq** and
**SambaNova** GPT-OSS 120B and Gemma 4 31B form one group. Other profiles
form a separate group. Groq and these two SambaNova models are treated as
free-tier eligible regardless of account plan. Check your plan before adding
them. Listed accounts may receive the same text and use quota or incur charges.
Keep paid profiles out of the list for free-only use. A later group can take
over on quota or payment limits (HTTP 429 or 402).

- Lexifluent ranks each available profile by its last 12 attempts for that
  task. For exercise batches it learns separately by exercise, language pair
  and stage, so a failed Word order generation does not lower a model's
  ranking for reviewing those exercises. Draft approval rates are for
  comparison only. A success costs up to 45 seconds of measured time, a failure counts
  as 60 seconds, and a new profile starts with one 5-second estimate.
  Each newer result reduces the weight of older results by 30%. Most of the
  weight (90%) halves every ten minutes. The remaining 10% halves daily,
  retaining a weak preference overnight. Lower scores win. Saved order breaks close calls
  and concurrent work adds five seconds per active request in this process.
- After nine attempts or ten minutes of lighter use, the next real job can
  revisit the least recently tried idle profile. A successful recheck cuts
  the weight of pre-recovery history by 90%. There are no scheduled test
  calls. The router measures request outcomes, including malformed replies
  caught by the provider client. It cannot judge linguistic quality.
- HTTP 403 temporarily excludes the denied profile and retries within its
  group. For example, if ModelScope hits a limit and both Groq models deny
  access, preparation can continue on a listed free OpenRouter model.
  Network errors, HTTP 408 and common server failures can also switch
  between free-tier profiles. During timed practice preparation and
  correction, a malformed response can trigger one format retry on another
  available free-tier profile within the same time budget. That retry cannot
  reach a paid group. A single selected profile stays pinned. Authentication
  failures (HTTP 401) and explicit chat content filters stop the request.
  Workers AI receives a simplified grammar for strings that combine a pattern
  with length limits. Lexifluent still checks both constraints locally.

Queued exercise corrections have an HTTP time budget of
90 seconds per answer, shared across grading and follow-up checks. Exercise
preparation allows up to 90 seconds for each generation or review request,
including time spent switching providers. A full round can take several
requests. GLM-5.3 Free uses low reasoning effort during preparation unless the profile overrides it.
For both corrections and preparation, a slow free-tier request can move
to another available profile in its group after 25 seconds. A timeout
alone never unlocks the paid group. An abandoned request may still consume provider quota.
Saved answers and approved questions remain available for retry.
Transcription and speech synthesis retain their own
selections. Choose the transcription method in **Transcription** and
configure voices in **Practice → Configure voices**.

Workers skip limited profiles until the server's Retry-After time.
OpenRouter's daily free-model limit can also supply a reset timestamp
inside the error response. An explicit Workers Free daily exhaustion
message uses midnight UTC.
Without a reset hint, the wait is one minute for 429 or 15 minutes for 402
or 403. When all eligible profiles are blocked, the request fails.
The desktop app and CLI share recent results and cooldowns across restarts in
`library/ai-routing.sqlite3` under the output root. It stores a profile
fingerprint, task, timing, outcome, cooldown and recheck flag. Prompts,
replies and keys stay out of this journal. Scores are rebuilt from those
observations on demand. The journal keeps up to 12 results per task and
profile for seven days, pruning on writes and retaining longer active cooldowns.
Usage tracking records the provider and model that handled each attempt.

Select a profile and click the **Test** button bearing its name. For accounts
that support multiple jobs, choose text generation or transcription beside
the button. The sample and result appear in place. In **Add profile…** or
**Edit profile…**, **Run test** checks the current model and key before
saving, even before you name the profile. A test contacts only that profile
and leaves provider selections and stored credentials unchanged.

- Text generation requests a short `OK` reply from the configured model.
- Hosted transcription sends one second of generated silence and checks
  for a valid transcription response. No microphone or library media is used.
- Speechify and Cartesia check access to the voice catalog. To check a
  particular voice, use **Practice → Configure voices**.

The test runs in the background. Text and transcription requests can use
provider quota or incur charges. The result applies to the selected role.
A successful test does not save the profile. Choose **Save** to keep changes.

If OpenRouter reports **HTTP 429** with a temporarily overloaded model host,
the test shows the suggested wait when available. This can happen even with
unused daily quota. Retry later or edit the profile and select
**[Free] openrouter/free** to let OpenRouter pick an available free model.
The test always targets the chosen profile, even when backups are configured.

In **Add profile…** or **Edit profile…**, choose **Compare providers…** beside
the provider selector to see which jobs each API supports, free allowances,
card and account requirements, and links to current plan details.

| Provider | Transcription | Translation, review, chapters, vocabulary, and practice | Practice speech |
| --- | --- | --- | --- |
| OpenAI | — | GPT-6 Luna by default, selectable | — |
| Claude subscription | — | Claude Haiku 5.5 by default, selectable | — |
| FreeModel | — | GPT-6 Luna by default, selectable | — |
| OpenRouter | — | GLM-5.3 Free by default, selectable free and paid models | — |
| ModelScope | — | Qwen 3.8 27B by default, selectable | — |
| Groq | Hosted Whisper Large v3 Turbo | Qwen 3.8 27B by default, selectable | — |
| SambaNova | — | GPT-OSS 120B by default, selectable | — |
| Cloudflare Workers AI | Hosted Whisper Large v3 Turbo | Gemma 4 26B A4B by default, selectable Workers Free models | — |
| Speechify | — | — | Simba 3.5 |
| Cartesia | — | — | Sonic 3.6 |

For **OpenRouter**, create an [OpenRouter API key](https://openrouter.ai/settings/keys),
add an **OpenRouter** profile in **AI providers**, then use **Add to order** under
**Text provider order** and click **Save**. CLI runs use this
selection with `--library-ai`. New profiles suggest `z-ai/glm-5.3:free`.
Existing 0.7.109 profiles retain their paid `~openai/gpt-luna-latest` route.
Edit those profiles to switch to a free model.

For **SambaNova**, create a [SambaCloud API key](https://cloud.sambanova.ai/apis)
and choose **AI providers → Add profile… → SambaNova**. Select a model and
**Thinking effort**, then choose **Run test** to check the draft. Add the
profile to **Text provider order** and **Save**. The CLI uses the same order
with `--library-ai`. **Automatic** leaves reasoning to SambaNova.

| SambaNova model | Thinking effort in addition to Automatic |
| --- | --- |
| `gpt-oss-120b` (default) | low, medium, high |
| `gemma-4-31B-it` | off, on |
| `GLM-5.3` | low, high, max |
| `MiniMax-M3.1-Flash` | low, medium, high, xhigh, max |

The picker checks the [public catalog](https://api.sambanova.ai/v1/models)
without sending a key and keeps built-in suggestions if offline. SambaNova
lists these as [preview models](https://docs.sambanova.ai/docs/en/models/sambacloud-models).
**[Free quota]** marks GPT-OSS and Gemma on accounts without a payment method.
Linking a payment method switches the account to the Developer tier. Check
[SambaNova limits](https://docs.sambanova.ai/docs/en/models/rate-limits)
before enabling background work. Lexifluent treats GLM and MiniMax as paid
because the free-tier table does not list them. Tests also use quota and can
allow up to 2,048 output tokens for automatic reasoning.

Choose **ModelScope (.ai)** for an [international token](https://modelscope.ai/my/myaccesstoken)
or **ModelScope (.cn)** for a [Chinese site token](https://modelscope.cn/my/myaccesstoken).
Existing profiles stay on .cn until you change them. The app never tries your
token on the other site automatically. For HTTP 401, check the selected site.
If HTTP 403 asks you to bind an account, [link Alibaba Cloud](https://modelscope.ai/my/settings/account)
even if your email is verified.

The list loads recognized chat models from the selected public catalog without
sending a token. **[Free quota]** marks direct ModelScope routes that consume
account credits. The label does not check your balance or eligibility.
Commercial provider routes such as `:DashScope` use external billing and are
marked **[Paid]** if already saved. The picker only discovers direct routes.

In **AI providers → Edit profile**, choose **Thinking effort** below the text
model when it supports a known control. **Automatic** keeps the task or provider
default, including low for Claude Code and thinking off for Workers AI.
OpenRouter choices come from model metadata. Some models offer only on/off.
An explicit choice applies to new requests, including profile tests and
background preparation. Each fallback uses its own profile. Changing effort
changes the cache identity for generated work. Higher levels may increase
latency and consume more tokens. **Run test** checks the selected route before
saving. An explicit thinking level can raise the test output cap to 2,048 tokens.

Groq, OpenAI and FreeModel show built-in text suggestions immediately. Enter a key
or reuse the saved key and click **Refresh models** to list matching account
models (Groq Qwen, GPT-OSS and Llama, or GPT-5/6 text models on the Responses
API). This sends the key to that provider’s models endpoint without generating
text. FreeModel needs `models:read`. Suggestions may be unavailable on your plan.
Use **Test** to check the selected model. Claude subscription profiles also
offer the Sonnet and Opus aliases through Claude Code. Audio choices are independent.

If Groq reports **HTTP 403** with the plain-text message **error code: 1010**,
Cloudflare rejected the HTTP client signature before Groq could check the
API key. Update to 0.8.21 or later. Provider requests and model catalog
downloads now identify Lexifluent by name, version and public project URL.
Use **Refresh models** to check account access without generating text.
A 403 with a different response can have another cause, such as a model
permission restriction.

Groq can return **HTTP 400** with code **`json_validate_failed`** when
its model produces an answer outside the requested schema. Lexifluent treats
this as invalid output. Word order can then replace the rejected batch
within its normal preparation budget. Other HTTP 400 errors still surface.

In the profile editor, type part of a name in **Text model** and select a
match. The OpenRouter list starts with [free variants](https://openrouter.ai/collections/free-models/)
and the [free router](https://openrouter.ai/openrouter/free/). These carry
**[Free]** and send zero maximum prompt, completion and request prices.
**Include paid models** also shows **[Paid]** options and separate zero-price
entries that may require funding. Checking the box alone does not select a
paid model. Text models without native structured output receive a schema in
the prompt, with local validation. Quality and endpoint availability vary.

The Cloudflare list cross-checks the [active catalog](https://developers.cloudflare.com/workers-ai/models/)
against [Neuron pricing and paid-only restrictions](https://developers.cloudflare.com/workers-ai/platform/pricing/).
**[Workers Free]** means eligible for the shared free allowance. A paid
Cloudflare account can bill overages before returning a quota error.
For card-free use, stay on Workers Free and select only free OpenRouter routes.

Both lists load in the background without API keys or inference. Opening the
editor reuses successful results for up to one hour. **Refresh models** checks
again immediately. A failed refresh or delisting leaves the saved ID intact
and shows a warning. A model change applies when you save the profile page.

For **Claude subscription**, install the current
[native Claude Code CLI](https://code.claude.com/docs/en/setup) and run
`claude auth login` in a terminal. Choose your
paid Claude account in the browser. Add a **Claude subscription** profile,
add it to **Text provider order**, and click **Save**.
The profile uses the current local Claude Code sign-in and shares its
[subscription usage limits](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).
Lexifluent sends each text request in a fresh Claude Code session with tools
and session history disabled. For CLI runs, use `--library-ai` to select the
same saved profile.

Select **Local Whisper** to show the local model and CPU or NVIDIA CUDA
settings. Selecting a cloud transcription profile shows its hosted model.
Add **OpenAI · .env** to a text order to use `OPENAI_API_KEY` from the environment or `.env` file.
Whisper's local audio verification is available with local transcription.
With hosted Whisper, transcript review still checks the text and abstains
from corrections that require audio confirmation.

Hosted Whisper uploads extracted audio in overlapping clips and saves
completed clips until the primary SRT is ready. Strong matches at the
boundaries join duplicated speech once. Long hosted segments are split
at phrase boundaries into up to two lines before review and translation.
Internal split times are estimated within the original segment. Cue
compaction also keeps merged cues within two lines. A retry reuses completed
clips for unchanged audio, model, and language. Provider limits and billing
follow the selected account's plan. A provider error leaves the work
retryable and keeps the selected provider. When Workers AI is in a task's
order, Lexifluent plans compatible batches before choosing the provider.
Transcription review uses at most six cues per request and translation uses at most 12.
A malformed or incomplete review reply is retried in two smaller groups.
After confirming cue coverage, Lexifluent discards malformed suggestions
and independently verifies eligible edits. If verification returns malformed
or incomplete verdicts, the original cue text is kept.
Gemma requests use a named JSON Schema with thinking disabled. Lexifluent
inlines nested schema definitions before sending them to Workers AI. If the
service rejects the grammar with an error such as HTTP 400 / 8007, Lexifluent
requests a JSON object with the schema in the prompt. It retries an invalid
structured reply once as a named function result. Every reply must pass the
original schema locally. Authentication errors are reported directly.
Word and sentence batches constrain response counts and target IDs before
generation. The quiz still sends well-formed questions for independent review
when other questions in the batch have invalid choices.
Request waits are capped before work returns to the queue. After the two
standard corrections, Workers AI confirms persistent translation findings
against exact cue evidence. Confirmed findings get one source-first repair in
small spans. The app checks revised cues and their neighbors again before saving
the chunk. Each cue can preserve an unfinished phrase from the source.

Profile names, provider choices, and active selections are shared across
language pairs in the app-wide SQLite settings. API keys are held by the
system credential store through `keyring`, such as Windows Credential Locker
or Secret Service on Linux. Catalog backups contain references to the keys.
Starting with 0.8.5, new and replacement keys use **lexifluent AI profiles**.
Existing keys under **yt-whisper-subs AI profiles** still work. Reading or
testing a profile leaves its key in place. To update the label, re-enter
the key in **Edit profile…** and save. This does not change the separate
**OpenAI · .env** source.

After moving to another account or machine, edit the profile and re-enter
its key in the local credential store. The desktop launcher supports Windows and Linux. Direct CLI invocations continue to use their CLI options and
environment credentials.

### Language Pairs

Open the **language pair selector** beside the desktop tabs and choose
**Add language pair…**. Pick the language you want to learn and the reference
language you already understand. The dialog starts with your current reference
language and waits for you to choose the learning language. For example,
**Spanish · French** transcribes Spanish videos and produces French subtitles
and vocabulary meanings. Word quizzes and sentence translations work in both
directions inside that pair.
Choose another pair from the same menu at any time. The app remembers the last
selection and keeps each opened pair's position when you switch back.

Lexifluent requests YouTube titles in the learning language. For example,
**German · Italian** requests German titles even with an Italian interface.
YouTube may fall back to another language when a translation or locale is
unavailable. When you open an existing non-English learning catalog after
upgrading, Lexifluent schedules a channel check even if the previous check
was recent. Saved titles remain visible until each channel finishes. Use
**Check now** to retry a failed check. Only titles in the scan range refresh.
The channel trace reports the requested YouTube locale and how many existing
titles changed, excluding new videos. Local scans keep those titles even when
older downloads contain English metadata.

Each pair owns its channel subscriptions, downloaded files, subtitle and chapter
yields, download queue, watch history, vocabulary and review schedule, practice
rounds, drafts, and activity. You can track the same channel in two pairs and
set different download and notification preferences. Work already started keeps
its original pair. Opened pairs continue their channel checks during the session
and share one video-processing slot. The selected pair owns the tray and new
standby practice preparation.
Other pairs load when you select them.

The existing Dutch–English data stays at the original output root. Other pairs
have independent SQLite catalogs and media under
`<output root>/language-pairs/<learning>-<reference>/`. The app stores the pair
list and last selection in `<output root>/library/language-pairs.json`. This layout
also isolates cached subtitle and chapter files when the same video appears in
multiple pairs. Standalone CLI runs use a separate cache keyed by source language
and Whisper task. With no reference track configured, standalone chapter titles
and word glosses use the subtitle text's language. Each opened catalog gets the
same startup backup policy.

Every pair stores exercises, grades and preferences under the same
language-role names. Bilingual fields are `learning_text`, `reference_text`,
`learning_forms`, `reference_forms` and `reference_translation`. Practice directions are
`to_reference` (read the learning language, answer in the reference language),
`to_learning` (the reverse), `dictation` and `sound_alike`, so tracks read, for
example, `sentence:to_learning`. AI providers receive exactly these names for every
pair, preceded by the pair's actual language names. Only the Dutch–English
verb transformations keep English-specific field names such as `source_english`.

When a title-based YouTube download is renamed to its video ID, Lexifluent
moves the course's reference subtitles, backups, and translation checkpoints
alongside the primary subtitles.

On the first visit to **Practice** in each language pair, the tab shows
**Opening Practice…** while loading the exercise controls. The word quiz then
reports when it checks saved exercises and vocabulary, waits for background
preparation, or loads a prepared round. If there are no eligible words, it
explains how to get started. If the page cannot open, the tab shows the error and **Try again**.
The activity log includes technical details for troubleshooting.

Additional pairs support subtitles, bilingual chapters, clickable vocabulary,
word quizzes, sentence translation, word and phrase ordering, reading
comprehension, and practice history. Sound quizzes, dictation, narrated
comprehension, and read-aloud use the learning language with a compatible voice.
For **English · Italian**, Italian → English translation presents Italian and
expects English. Dictation reads English and reveals its Italian translation
with the correction. Sentence generation and its independent review check the
language of each side. Lexifluent rebuilds older prepared sentence rounds under
these checks and keeps submitted answers in the catalog. Activity and
comprehension history use the selected pair for direction labels. Vocabulary
coverage counts saved words in the current learning language. Chapter titles,
subtitle glosses, and dictation feedback follow the course languages. Dictation
uses reference-language feedback when a translation catalog is available for
that language and otherwise uses interface wording. The supplied Dutch verb
curricula are available in Dutch–English.
The subtitle pipeline uses the selected Whisper language for transcription and
OpenAI for non-English reference subtitles. Word capture and sentence ordering
are tuned for text with spaces between words.

### Light and Dark Mode

Select the **sun** beside the language pair to switch to light mode, or the
**moon** to switch back to dark. Dark is the default. The switch takes effect
immediately and is remembered across language pairs and restarts.

### Interface Font Size

In **Settings → Interface font size**, choose a size from **5 to 20 pt** and
select **Save**. Press **Ctrl++** or **Ctrl+=** to increase the size by 1 pt,
or **Ctrl+-** to decrease it. The same actions are in the **View** menu, and
each shortcut saves the new size immediately. The setting is shared across
language pairs and survives a restart. Choose **10 pt** for the default size.

In **Settings → Exercise scale**, choose **25% to 125%** and select **Save**.
Choose a lower percentage to fit more of each question, its answer choices,
and feedback on a smaller screen. The setting scales exercise text relative to
the interface font size and adjusts spacing around the controls. It applies
immediately across language pairs and is remembered after a restart. Navigation
and progress use **Interface font size**. Choose **100%** for the standard
exercise size.

With the default 10 pt interface and 100% exercise scale, prompts use 14 pt
and choices, passages, typed answers and corrections use 12 pt. On a small
screen, try **85%** first. Exercise text stops shrinking at 8 pt (or the
interface size if you chose a smaller one). Lower percentages still reduce
padding. Multiple-choice answers wrap to the available width, including
when you drag the divider in reading practice.

### Interface Languages

Choose **English**, **Nederlands**, **Français**, **Italiano**, **Deutsch**, or
**Español** under **Settings → Interface language**. English is the
default. German and Spanish are available from version **0.7.3**.
Language names always appear in their own language so the selector remains
recognizable. Save to switch the interface in open windows without restarting.
Existing messages and exercise content stay as displayed. The interface setting and automatic startup
preference apply across pairs. Exercise languages follow the selected pair.

The interface choice covers library menus, filters, table headings, dialogs,
notifications, vocabulary tools, practice navigation, exercise controls,
comprehension options, correction states, and progress/activity labels. Native
Qt buttons and calendar controls use Qt's matching translation catalog. Month
and weekday names and formatted numeric metrics follow the selected language
without changing the process-wide locale used by background tools. Navigation
wraps longer captions and Settings wraps long form rows.

Video jobs use the interface language selected when they start, including
download percentages, transcription checks and subtitle ranges, translation
batches, and chapter counts. Channel checks, metadata updates, backups, file
removal, and practice preparation also use translated progress messages.
File paths, video titles, and raw errors from external tools retain their original text.

This is an **interface language**, independent of the course languages.
Vocabulary, translation directions, dictation, passages, saved answers, and
model-generated teaching feedback keep their original content. In English, the
former **Leesbegrip / Luisterbegrip** destinations read **Reading comprehension /
Listening comprehension**; Dutch
still uses their Dutch names. Video titles, subtitle/chapter content, voice
preset names, model-supplied voice terminology, and raw external tool diagnostics
also retain their source text. Changing the interface does not regenerate any
exercise, translation, narration, or subtitle.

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

### Automatic Database Backups

Add future schema changes as new steps in `library_schema.py`. Changes to the
fresh-install schema also need a migration for catalogs already in use.
The migration tests open a frozen catalog from a shipped release and compare
its upgraded structure with a fresh catalog. Schema 3 adds the practice
preparation failure reason to existing catalogs and preserves their rounds,
answers, and preparation state. Schema 5 renames the original Dutch–English
names (`dutch`, `english`, `nl_en`, `en_nl`, `listen_nl`, `sound_nl`) to the
language roles described under [Language Pairs](#language-pairs). It renames
columns, rebuilds `CHECK` constraints, and rewrites stored JSON documents,
directions, track names and settings keys in every catalog, whichever release
created it. `legacy_roles.py` is the only module that still knows the old names.
The app-wide `library/resource-usage.sqlite3` and `library/ai-routing.sqlite3`
ledgers rename their recorded tasks the first time the new version opens them.
The app tracks the schema independently in each SQLite catalog. On first
opening an older schema, it takes a verified snapshot of committed data,
applies the pending migrations in one SQLite transaction, and checks foreign
keys before committing. A failed upgrade rolls back and reports the catalog
path and the snapshot path if one was created. Catalogs from a newer schema
require a newer app version.

Pre-upgrade snapshots are named `catalog-before-vN-*.sqlite3` and stay alongside
the daily snapshots until you remove them. Use the restore steps below to open
a pre-upgrade snapshot with the previous app version.

Every library startup, including a quiet tray launch, schedules one
database backup on its own background worker. The window opens without waiting
for the copy, and channel checks, downloads, and playback keep their own workers.
Backups live in `<output root>/library/backups`, beside `catalog.sqlite3`; custom
output roots use their own backup folder. The catalog contains subscriptions,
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

To restore a snapshot, quit the library and any CLI process using that output
root. Preserve the current catalog and any `catalog.sqlite3-wal` and
`catalog.sqlite3-shm` companions elsewhere, then copy the chosen snapshot to
`library/catalog.sqlite3` with no old WAL/SHM files alongside it. Reopen the library.

Run the isolated backup and background-startup checks:

```powershell
python -m unittest tests.test_library_backup -v
```

### Adding a Single Video

The **YouTube Library** sidebar has two blue buttons, **＋ Add video** and
**＋ Track channel**. Choose **＋ Add video** or use **Video → Add video…**.
Paste a YouTube video link or its 11-character ID
and select **OK**. Watch links, `youtu.be` shares, Shorts, live links and embeds
work. A watch link from a playlist adds only the selected video. The app
doesn't subscribe to its channel or fetch the playlist.

Leave **Download and generate subtitles now** unchecked to save the video
for later. Check it to queue the usual subtitle pipeline as soon as the video
is added. Lookups wait behind active work. The app reuses existing catalog
entries or saved metadata when available. Adding the same video again keeps
one entry, its watch history and any existing download or queued job.

Find these videos under **Added videos** or **All videos**. They survive
channel history limits, publication cutoffs and untracking. To take a video
off the list, right-click its row and choose **Remove from Added videos**.
This keeps files and history intact. Videos still tracked by a channel or
with downloads, history or pending jobs remain in **All videos**.

### Channel Groups

Channels that matter most can be moved to the starred **Pinned** shelf at the
top of the sidebar. Select a channel and use **Channel → Pin selected channel**,
press **Alt+P**, or right-click the row and choose **Pin to quick access**.
Pinned channels are shown only in that shelf, so they are not duplicated in the
**Other channels** list. The most recently pinned channel appears first; unpinned
channels remain alphabetical. Pin state is durable SQLite subscription data and
survives restarts. The same context menu also exposes automatic-download and
stop-tracking controls.

Click **Pinned** to see the combined video list from all pinned channels, or
**Other channels** to see videos from tracked channels that are not pinned.
The count beside each heading is the number of channels in that group; add the
two counts for the total tracked channels. **All videos** includes the whole
catalog, including videos from channels that are not tracked.

Search, sorting, smart views, and their counts apply within either combined
scope, just as they do for an individual channel. **Clear** keeps the selected
channel group. Both lists follow pin changes and catalog refreshes; if the
selected group becomes empty, the sidebar returns to **All videos**.

### New-Video Tray Notifications

After a manual or scheduled channel check discovers new videos from **Pinned**
channels, one nonmodal balloon appears beside the tray icon. It lists each
channel and all its new video titles; large batches scroll instead of cutting
off titles. The balloon appears without taking focus away from your current
application. If Windows cannot provide the icon's position, it uses a corner
of the library window's monitor.

All channels in a check are collected before notification delivery starts,
and the default **30-second** grouping interval also combines nearby completed
checks. The interval starts with the first completed batch and is not extended
by more arrivals. When the batch is ready, its titles join any open practice
reminder in the same balloon. Later batches extend a visible list of new titles.
Duplicate video IDs appear once. Initial subscription history, repeat
checks with no discoveries, and videos already known through archived metadata
remain quiet. Pinning an existing channel does not announce its existing rows.
Current pin and subscription membership are checked again before delivery.

Notifications describe catalog additions, independently of automatic downloads
or subtitle generation. The grouping timer starts after discovery without
waiting for auto-downloads to finish; a failed or cancelled download does not
erase the discovery. If a channel
check is cancelled or fails after earlier channels were saved, those committed
discoveries still form one batch. The old separate auto-download-attempt tray
message has been removed.

Dismiss with **×**, or press **Escape** when the balloon has keyboard focus.
The video list expires after **20 seconds** by default. Hovering pauses that
timer, and leaving gives you the full reading time again. A practice reminder
stays visible in the balloon when the video list expires. Click a title to
restore the library, clear search and smart-view filters, and select that video
in **Pinned**. This does not start playback or a download. **Open library**
opens the Pinned list, and **Settings…** opens the **Settings** tab.

Under **Settings → Pinned-channel notifications**, configure:

- **Notify me about new videos** turns video alerts on or off. Turning it off
  clears the video list and its queued titles.
- **Group arrivals for** supports `0`–`3,600` seconds. A value of `0` delivers
  as soon as all channels in the check have been scanned.
- **Dismiss after** sets the video list timeout from `0`–`600` seconds.
  A value of `0` means **Until dismissed**.
- **Only while hidden or minimized** consumes new-video batches while the
  library is visible.

Changes take effect on Save and persist per output root in SQLite. Pending
balloons are session-scoped. These are application-owned Qt balloons,
so Windows notification-center history and Focus Assist do not manage them.

In **Settings**, Save and Cancel stay visible as you scroll. As in **AI providers**,
the message beside Save shows unsaved changes, confirms a successful save,
reports an error or tells you when nothing changed.

### Daily Practice Reminder

Once you have eligible saved Dutch words or have started a verb or grammar round, the tray
balloon shows **Time for practice** to remind
you when you have not submitted a practice answer for at least **24 hours** and
have not answered on the current local calendar day. A late session at **23:55**
keeps the reminder quiet until at least **23:55 the following day**, including
after an app restart; midnight does not reset practice credit. Vocabulary,
typed verb, translation, grammar, dictation and comprehension submissions share this rule. The activity calendar and streaks still
use the actual local answer dates. The reminder checks shortly after startup
and once per minute while the library is open or
in the system tray, including after waking from sleep. Opening Practice alone
does not count; one submitted answer, correct or wrong, stops that day's reminder.
The reminder waits while the Practice tab is visible in the foreground, a
modal dialog is open, or a video is open in mpv from the library. Starting
playback hides an existing reminder without snoozing it. Pausing mpv keeps
it hidden. After playback ends, the reminder returns if still due.
New video alerts keep their usual schedule. When videos are being grouped, a newly
due reminder joins them when the grouping timer finishes.

**Snooze 12h** postpones the reminder by the configured number of real hours
and leaves any new videos visible. Closing the entire balloon with **×** or
**Escape** also snoozes a displayed reminder. Opening a destination from the
balloon closes it and snoozes any reminder it showed. Submit an answer to earn
practice credit. The reminder stays visible until acted on or until you
practice. The catalog saves the snooze deadline across restarts and midnight.
When that deadline arrives, the reminder can reappear if you're still due for
practice. A change to the snooze duration takes effect on the next snooze.
Opening the Practice tab or using a practice action in the tray also snoozes a visible reminder.
**Practice now**, the reminder text and its chart open or resume **Full practice**.
In a combined balloon, the video titles still open their videos and
**Activity & calendar** opens the activity page.

When your last answer was two or more local calendar days ago, the balloon says
how many days it has been. With no recorded answers, it invites your first
practice without inventing an inactivity start date. The **last 7 days** chart
shows questions answered, including zero days, with weekday/date labels and
separate colors for vocabulary Dutch → English, vocabulary English → Dutch, verbs,
sentence translations, dictation and comprehension. The balloon's chart covers
the seven days ending today. Reading and listening comprehension counts appear
separately in the Activity calendar's selected-day details.

Under **Settings → Daily practice reminder**, enable/disable reminders
independently of pinned-channel notifications and set **Snooze for** from **1–72
hours**, default **12**. Disabling the reminder removes its section immediately.
The reminder uses local SQLite history.
They cannot appear while the library process is fully quit; the existing
**Start quietly in the system tray when I sign in** option can keep the library available in the tray.

### Responsiveness And Derived-State Safety

Channel selection no longer queries SQLite or resets and resorts thousands of
table rows. The complete current catalog lives in one Qt source model and the
selected channel or channel group is applied by its proxy as an in-memory scope.
Stable YouTube IDs have an O(1) row index for pipeline/playback updates and
selection restore; facet counts classify each matching row once instead of
evaluating every view strategy repeatedly. Cell painting formats only the
requested field and never opens or parses a file. Pipeline progress updates do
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

### Smart Views And Search

The compact **Show** shelf above the table answers common library questions
without opening dialogs or combining contradictory dropdowns:

- **All** shows every video within the selected channel or channel group.
- **On device** shows every downloaded, playable video.
- **Available** shows videos without a local download, including removed entries.
- **Removed** shows entries whose video and yields were deliberately removed.
- **Pipeline** shows videos waiting in the FIFO or currently moving through an
  active processing stage. Retry cooldowns appear on their rows and in the
  pipeline footer. When a retry comes due, the video rejoins the ready queue.
- **Unwatched** shows current or previous downloads with no observed playback position.
- **Continue** shows videos that were started but have not been marked watched.
- **Watched** shows videos marked manually, past the configured percentage
  threshold, or completed through mpv end-of-file.
- **Issues** isolates videos whose latest download or subtitle processing
  attempt failed, whose media file vanished, or whose required Dutch/English
  SRT files are missing, unreadable, empty, or contain no valid cues.

The number on every chip is calculated from the current channel and search
scope, but independently of the selected chip. This makes the shelf a small
faceted overview as well as navigation: while searching one channel, it still
shows how many matching results are downloaded, unfinished, or in need of
attention. Empty inactive views become unavailable rather than leading to a
surprising blank table.

These contextual counts replace the older four-card Videos, Downloaded,
Available, and Channels summary row, reclaiming vertical space for the catalog.
The sidebar shows separate channel counts for **Pinned** and **Other channels**.

Only one smart view can be active, so availability and viewing-state filters
cannot contradict each other. Channel selection remains in the sidebar and
free-text search remains in the top bar; all three scopes compose. **Clear** or
**Ctrl+Shift+F** resets search and the smart view without leaving the selected
channel or channel group. **Ctrl+F** focuses search. The chosen smart view is
remembered across application launches.

Every table header divider can be dragged to resize its column, and every
header can be dragged left or right to change the visual order. Qt's native
header state is saved in the library database shortly after each change and
again when the app exits, then restored on the next launch. Choose **View →
Reset column layout** to return to the shipped order and readable default
widths. Sorting remains available by clicking any header.

Use **Details** beside the video filters or **View → Details** to show or hide
the selected video's description and chapters. The panel starts collapsed when
there is too little space for the standard panel and six rows. It adapts as you
resize until you choose a state. That choice survives selection changes and
restarts. **View → Reset video inspector size** restores automatic visibility
and the default split.

For a longer read, right-click a video and choose **Expand description**, even
with Details closed. The same button is beside the title in the panel. The
resizable reader shows the full title and description. Press **Esc** or **Close**
to return to the list.

The divider between the video table and selected-video inspector can also be
dragged vertically. Its position is saved in the same SQLite settings source
and restored on the next launch. Long descriptions scroll inside the inspector
instead of changing its height.

### Pipeline Progress And Diagnostics

[![Pipeline filter with an active subtitle translation, two waiting videos, and the live activity trace](docs/screenshots/video-pipeline.png)](docs/screenshots/video-pipeline.png)

The first table column is both a status display and an eMule/BitTorrent-style
segmented progress bar. Its colored sections represent preparation, video
download, audio extraction, speech-to-text, English translation, AI chapter
planning, and final file work. The label above the bar changes through
**Queued**, **Preparing**,
**Downloading**, **Extracting audio**, **Speech-to-text**, **Translating**,
**Checking transcription** (within speech-to-text), **Creating chapters**,
**Finalizing**, and **Ready to play**. Available, live,
upcoming, post-live, unknown-live-state, and failed rows use the same column, so
status is not split across unrelated UI elements. A table refresh keeps only
active or paused in-memory pipeline labels; completed labels are rebuilt from
the current catalog and local file state.

yt-dlp supplies the video download percentage. While local Whisper works, the
row and status bar show model loading or download, the percentage of audio
frames decoded for speech-to-text or audio translation, and the check for
missing speech in subtitle gaps. The frame percentage advances at the end of
each window of up to about 30 seconds of audio. Between those updates, the
second line shows encoder layers, decoder steps, or word alignment. If the
subprocess is quiet, the line shows how long ago it last reported activity.
Once Whisper has processed some audio, the same line shows an approximate
number of minutes left for the main Whisper pass, based on the speed of
completed audio. The estimate updates as windows finish and can change with
speech density and decoding retries.

Hosted Whisper reports which audio clip it is processing, and OpenAI subtitle
translation reports completed chunks. The right-hand percentage measures the
weighted progress of the whole pipeline. Skipped or reused stages advance
immediately. A failed run preserves the position reached in red, and hovering
over the cell shows its diagnostic label.

The status bar mirrors the current fine-grained stage without being overwritten
by noisy subprocess lines. Those lines still flow, timestamped, into the
optional activity trace. This gives the normal view a calm answer to “what is
it doing now?” and the trace a precise answer to “what exactly happened?”.

Download, Repair, Resume, and manual chapter-generation requests are admitted
while another library operation is active. Waiting rows say **Queued · next**,
**Queued · #2**, and so on; the status-bar footer shows the active and waiting
counts. Duplicate requests for the same video are ignored. The FIFO advances
after success, failure, or cancellation, while the single worker still prevents
yt-dlp, Whisper, ffmpeg, and OpenAI stages from competing with one another.
Select another row and click its process action, or simply double-click another
remote video, to add it. SQLite records each request before dispatch, including
eligible automatic downloads discovered during a channel check. Ready jobs run
in request order across restarts.

Catalog pruning protects pending, running, paused, and interrupted jobs, including
when history is trimmed or a channel is untracked. Recovery checks the recorded
owner's PID and process creation time. If a surviving pipeline child still holds
the output lock, the library checks again every five seconds until it can safely
recover the job.

Only one native-library instance may open a given output root. A second launch
reports that the library is already open before scanning or changing its
catalog. GUI children, direct CLI processing, and yield removal share a separate
OS write lock for that root. Competing writers report that the root is in use;
an OS lock is released automatically after process exit or a crash, without
deleting lock files. CLI playback releases pipeline ownership before launching
mpv so playing a completed video does not block another pipeline.

The counted **Pipeline** smart-view chip filters the table to the active video
and every waiting FIFO entry. Its count follows the current search and selected
channel, enters immediately when work is queued, and disappears when that work
finishes, fails, is cancelled, or is paused.

The GUI child process opts into these structured events with a private
environment variable. A direct `lexifluent_cli.py` run does not enable that
protocol, so its established command-line interaction and output remain
unchanged.

### Pause, Resume, And Crash Recovery

While a video pipeline is active, the toolbar exposes **Pause** and **Cancel**.
Pause (or **Ctrl+Shift+P**) suspends the GUI-owned CLI process and its full child
tree, including yt-dlp, ffmpeg, Whisper, or the currently active Python request.
The amber bar retains the exact reached overall position and the button changes
to **Resume**. Playback remains independent and can still be started while the
pipeline is paused. Cancel remains available from the paused state.

Pipeline kind, stage, label, and overall fraction are checkpointed in SQLite at
phase changes and whole percentage points. **Quit** stops the child and keeps
the active and waiting requests. After Quit, a crash, or a restart, the library
picks them up automatically. Closing to the tray lets the current job continue.
On Windows, shutdown terminates the owned launcher and its descendants directly,
including tools that still hold the pipeline's output pipe open.

Failed attempts stay scheduled across restarts. The first retry waits one minute,
then the delay doubles up to one hour. Later ready jobs can run during that wait.
Select the row and choose **Resume** to try immediately. The activity trace and
run logs retain failure details.

On resume, yt-dlp continues its `.part` file. Completed media, audio, subtitles,
review batches, and translation chunks are reused where available. An interruption
inside Whisper restarts speech-to-text from the saved audio. A chapter refresh
also reuses a valid plan already written for that request.

**Cancel** drops the active request. **Video → Cancel selected queued pipeline**
drops a waiting request or scheduled retry. Both keep the files already produced
so the job can be requested again. Removing a video's yields clears its pending
request.

### Watched Progress And Completion

The **Watched** column is a compact progress bar for downloaded videos opened
from the desktop library. While mpv is running, the app samples its playback
position and duration every five seconds. SQLite retains the furthest observed
position, so rewinding or replaying a video never moves the bar backward.
The bar and saved completion remain visible after the download and yields are removed.

In **Settings**, **Watched threshold** controls the percentage
required for automatic completion, from 1% to 100% in 0.1% steps. It defaults
to 95% and is saved per library output root. Saving applies immediately to
existing progress and active playback sessions. Lowering the threshold can
mark previously unfinished entries watched; raising it keeps already watched
entries watched. At 100%, normal automatic completion requires mpv end-of-file.

Once the furthest observed position exceeds that percentage of the known
duration, the app marks the video **Watched**, writes a separate completion
timestamp, and adds a checkmark and green styling. The percentage and bar fill always reflect the
furthest recorded position: a video stopped at 98% shows green **✓ 98%**.
Whole percentages are rounded, capped at 99% until the full duration is reached;
100% is reserved for the end. Without a known duration, a completed video shows
**✓ Watched** without a percentage. Exactly the threshold remains unfinished.
An mpv `end-file` event with reason `eof` also marks the video watched, even
without a known duration. Closing or stopping playback flushes the last position and applies
the same threshold. The actual position is retained rather than rounded up to
the duration, and watched status survives rewinding, replaying, and restarts.
Existing saved progress above the configured threshold qualifies immediately
when loaded, without replaying the video. Seeking past the threshold counts
too; progress tracks the furthest reached position rather than second-by-second viewing coverage.

Select a video and click the **✓ (Mark as watched)** button beside Play, choose
**Video → Mark as watched**, or right-click its table row and choose **Mark as watched**. This
works for downloaded, removed, and remote entries, including while another
pipeline or playback is running. It records a persistent completion timestamp
without downloading files or inventing a playback position: an entry observed
at 20% remains **✓ 20%**, and one never played remains **✓ 0%** when duration
is known. Marked entries join the Watched filter immediately, and their status
survives restart, removal, redownload, and later playback. The action is disabled
for entries already watched.

Tracking uses a unique local JSON IPC endpoint for each mpv process. When you
double-click an unfinished download or choose **Play**, Lexifluent passes its
saved catalog timestamp to mpv. This works with progress recorded before the
update and on installations where mpv has never saved its own playback
position. Chapter and vocabulary jumps use their requested timestamp. When
there is no catalog resume point, mpv can still use its own watch-later
bookmark. Your mpv configuration stays in place.

### Existing Downloads And Metadata Backfill

On startup the library scans `videos\` by exact YouTube ID. Both
`youtube_id.mkv` and old `Title [youtube_id].mkv` forms are recognized. A matching
`metadata\youtube_id.info.json` is ingested without network access. Older files
without sidecars appear immediately with their best offline title and download
time, then receive full remote metadata through a separate paced queue. The app
attempts at most one video lookup per minute, pauses the queue while a channel
check or subtitle-pipeline task is active, and waits 24 hours before retrying a
failed lookup. Any failure also pauses other ready work for 15 minutes, which
keeps a broad YouTube refusal from cascading across the backlog. When every
item is cooling down, the timer sleeps until the exact earliest retry instead
of polling every 15 minutes. Untouched rows always run before retries, so one
unavailable video cannot block the backlog. This avoids request bursts while
steadily restoring missing publication times. The status-bar footer reports
ready items as **queued**, cooling-down items as **deferred**, and shows the
earliest retry time when no work is currently eligible. The activity trace
records each saved, deferred, and queue-paused lookup.

Ordinary manual lookups of blocked streams share the persisted one-minute
global spacing. An explicit double-click bypasses that wait but updates the
shared request clock, postponing subsequent background metadata work. An empty
footer means the metadata lookup queue has no work, not that every live status
is current.

A missing description alone does not place a historical row in this queue.
Doing so would turn every dated legacy row into a separate YouTube request.
Recent descriptions instead arrive through the channel's existing Atom request,
while downloaded-video sidecars continue to provide complete durable metadata.

Full metadata is written to its durable sidecar before an entry is removed by
the publication-date cutoff. Later channel checks consult those sidecars before
admitting flat, undated YouTube rows, so an old video is resolved once and does
not return to the metadata queue every twelve hours. Startup reconciliation also
applies existing sidecars to catalog rows and removes entries they prove are
outside the configured retention window without another network request.

When old and new info JSON files both exist, `metadata\` wins over the legacy
copy beside the video. Sidecars restore stable fields but never restore an old
live claim over a newer channel observation.

Filesystem creation time is used as the best available historical download
time. It is distinct from YouTube publication time and is shown in a separate
column.

### Channel Subscription Checks

**Check now** and scheduled checks update the video list, filter counts, and
channel warnings after each individual channel finishes. Newly discovered
videos appear while the remaining channels are still scanning, before any
automatic downloads begin. Search, channel scope, sorting, the selected video,
and the browsing position are preserved; if you are at the top, new uploads
appear there normally. Cancelling a check keeps every result already saved.

The channel currently being checked has a rotating blue indicator, a blue
title, and a **Checking…** label beneath its title. This also covers the
first lookup after tracking a channel. The indicator starts when that channel's
lookup actually begins, stays visible while browsing other channels or changing
pin state, and clears on completion, failure, or cancellation. Waiting channels
keep their normal appearance; automatic downloads do not leave a channel marked
as still being checked.

Track a channel with an `@handle` or a `/channel/`, `/c/`, or `/user/` URL. The
service checks the channel's Videos and Streams tabs with yt-dlp's flat
playlist mode and deduplicates them by video ID. A normal check requests only
the newest 50 entries from each section. If that slice contains no already-known
ID, the request expands geometrically up to 500 entries so a long offline gap is
less likely to hide uploads. YouTube's Atom feed supplies exact publication
timestamps and descriptions for its latest entries in the same request. These
values fill only fields omitted by the flat listing, preserving richer yt-dlp
values when present. Remaining rows without a flat timestamp are progressively
hydrated with full per-video metadata.

Shorts are deliberately excluded from subscriptions. An absent Videos or
Streams tab is a valid empty section. Channel identity comes from either
available tab; if neither supplies it, one metadata-only lookup of the main
channel page resolves the official title and ID without importing home-page
videos or Shorts. A channel with no public long-form videos can therefore
display its proper title with an empty catalog. Missing identity is a visible
lookup failure, never a successful URL-titled baseline. Genuine extraction or
network failures preserve old rows rather than risking destructive
synchronization.

Tracking is visible immediately: the app first persists and selects a compact
handle-based placeholder in the sidebar, then queues resolution of the official
channel title and initial history. You can therefore enter several channels
while a download, Whisper transcription, translation, or earlier channel lookup
is running; every placeholder appears at once. The actual work uses one shared
single-worker queue and starts later in entry order, so expensive operations do
not compete for CPU, GPU, disk, or network resources. The activity trace marks
waiting entries as **Channel queued** and records when each really starts.
Metadata hydration is low priority, schedules only one item at a time, and does
not add its entire backlog to the queue.

Configure both controls in **Settings**. **Recent history** is a
per-section count, so the default retains at most roughly 100 deduplicated
remote entries per channel. **Published since** is optional; choose a date such
as `2026-04-01` to discard older untouched remote listings. Saving a cutoff
immediately removes eligible rows already known to be older. Each later
successful channel refresh also removes untouched remote listings outside its
complete bounded snapshot, including old rows whose date was never available.
A partial refresh never prunes. Individually added videos and entries with
pending jobs, download, watch or deliberate removal history are exempt from
both retention controls, even with no local file.
Retention never deletes subtitle, chapter, or metadata files.

The default interval is twelve hours and can be changed in **Settings**.
The schedule is persisted in SQLite, so reopening the app performs
an overdue check. Checks run only while the application process is open; closing
the window keeps it in the system tray by default. Choose **lexifluent → Quit** to
stop checks completely. To reopen the same library and active language pair,
choose **Restart** just above **Quit** in the **lexifluent** menu or right-click
the tray icon and choose **Restart**. This closes playback and stops workers
as Quit does, then opens a visible window. Save unfinished edits first.

The bottom-right status bar quietly shows **Last check** beside **Next check**,
using local dates and times. The last completed all-channel run is saved across
restarts; an unfinished or cancelled run keeps the previous timestamp. Before
the first completed run it says **Last check: never**. Hover over the times for
the full last-check date, including seconds and timezone.

These scheduled flat listings are also the normal path for updating a stream
from live or upcoming to finished; there is no extra background per-video
live-status poll. If a fresh listing omits a previously active status, the row
becomes uncertain rather than retaining the old claim.

Ordinary uploads whose Videos-tab listing omits `live_status` show **Available**;
that omission is normal and does not identify a stream. Entries on the Streams
tab, or videos previously observed live/upcoming/processing, remain blocked
when their current status is missing. They show **Availability unconfirmed**;
the tooltip explains that double-clicking checks the current status. A
publication date alone does not confirm a stream's
availability. Channel refreshes clear the old false upload warnings when no
prior stream observation or explicit status probe was recorded; rows with such
evidence remain conservative until YouTube supplies a ready status.

Channel checks only discover catalog entries; they never launch a burst of
per-video metadata requests. Metadata enrichment has its own one-item timer and
runs only while the application process is open.

Browser cookies can be configured in the same dialog using values such as
`firefox`, `chrome`, or `edge`. They are forwarded to both channel discovery and
the existing download pipeline. Supplying or changing a non-empty browser-cookie
source immediately releases deferred metadata lookups, so an age-gated video
does not remain in its old 24-hour cooldown after credentials become available.

### Safe Automatic Downloads

Automatic download is a per-channel policy. The first successful channel check
is always a baseline: it makes the existing back catalog browseable but never
downloads it. If automatic download is enabled, only video IDs absent from the
catalog and discovered by later checks are candidates. Active, upcoming,
post-live, and uncertain streams wait without a download attempt. Ordinary
uploads with no stream marker are eligible even when yt-dlp omits their status.
Download eligibility uses the resolved catalog state, including prior stream
observations, rather than only the newest incomplete listing. Pending stream
auto-download eligibility is stored in SQLite, so a later scheduled channel
listing can release them when YouTube explicitly reports `was_live` or
`not_live`. Disabling automatic download clears those pending entries. No
additional channel checks are scheduled for this transition.

Double-clicking a blocked remote stream checks its current status immediately,
regardless of the channel observation's cooldown, the per-video 15-minute
cooldown, or the shared one-minute lookup timer. This override applies only to
an explicit row double-click; the Download button, background metadata queue,
and automatic channel checks remain paced. The forced check updates both stored
timers so later background work waits normally. Live, upcoming, and unknown
streams remain blocked. A `post_live` response still means YouTube is processing
the replay, but an explicit double-click can attempt its download if YouTube
reports a duration. Before transcription, the CLI checks that the local media
lasts at least 98% of that reported duration. A short or unreadable file is kept
for inspection and shown as a failed row; a later explicit retry checks the
status again and redownloads that short file once. A complete cached file needs
only one local duration probe and no repeat media download. The Download button
and automatic downloads still wait for `was_live` or `not_live`.

An automatic or manual library download is not a second media implementation.
It executes the existing CLI with the video's canonical URL, the shared output
root, and `--no-play`. The normal video download, Whisper transcription, OpenAI
translation, bilingual chapter generation, subtitle compaction, archival,
metadata, logging, reuse, and error
behavior therefore remain single-sourced.

Double-clicking a remote-only row starts that pipeline immediately; there is no
extra confirmation dialog after the deliberate double-click. Repeating this on
other rows queues them immediately instead of rejecting the action. Double-click
the same row again while it is queued, processing, or paused to request playback
as soon as its pipeline succeeds. The status bar confirms **Will play when
processing finishes**. Further double-clicks keep that one request; changing
selection or filters does not change the playback target. Failure, cancellation,
or quitting clears the request, and requests do not survive an app restart. During
active heavy work the header exposes **Cancel**; **Video → Cancel current operation**
and **Ctrl+Shift+X** are equivalent. Cancellation terminates the isolated child
process tree, so yt-dlp, ffmpeg, Whisper, or an in-flight API-stage parent cannot
be orphaned. It is rendered as an amber **Cancelled** state rather than a red
operational failure. Work already queued behind it remains queued.

A downloaded media file is not sufficient proof of pipeline completion. Dutch
and English sidecar/archive pairs must contain parseable SRT cues without a long
consecutive same-phrase loop, and stage completion is emitted only after its
durable outputs validate. Damaged, hallucinated, or incomplete rows expose
**Repair**, which reuses the media and valid prior yields while rerunning only
what is missing. Replacing primary subtitles also regenerates dependent English
subtitles and chapters, so downstream files cannot remain based on rejected
speech recognition.

An external repair clears a saved pipeline error only after the local yields
change and the subtitles and chapter plan validate. An unchanged older valid
yield cannot hide a failed rerun.

Click **Remove…** beside **Play** in the top toolbar, use **Video → Remove
download and yields…**, or press **Shift+Delete** to show a confirmation with
the exact file manifest. The toolbar button stays visible and is enabled only
for a selected downloaded video while no library operation is active. All
three controls share the same removal action. Removal enumerates only immediate
files in the managed `videos`, `audio`, `metadata`, `subtitles`, `chapters`, and
`logs` folders whose name has the selected 11-character ID plus its required
delimiter. It rejects paths outside those folders and unlinks one explicit path
at a time—never a recursive command or wildcard. After every yield is removed,
the catalog entry is marked **Video + yields removed** and appears in the
**Removed** filter. Its last download date remains in the Downloaded column;
the inspector and tooltips show the removal date. Watched progress stays visible
and continues to participate in the Watched, Continue, and Unwatched filters.
Removed entries also remain Available for an explicit download.

To reclaim space from multiple videos, choose **Remove filtered downloads…**
from the filter bar's **...** menu or the **Video** menu. The filter chips stay
on one row at their natural widths. When a narrow window cannot fit them all,
Qt's toolbar overflow menu exposes the remaining filters. The result count,
Clear control, and cleanup menu stay on the same row at the right.
For watched downloads, select **Watched** first. The action combines the current smart filter, channel
scope, and search; it includes every matching row, even outside the visible
viewport, and needs no row selection. With **All** and no channel/search
restriction, it applies to the entire library. Matching videos with only
leftover generated files are also eligible; entries with no managed files
are omitted.

Inspection runs in the background and captures the matching IDs when clicked.
The confirmation shows video/file counts, an estimated total file size, and
the exact titles and paths in **Show Details**; **Cancel** is the default.
Changing the filters during inspection cannot expand that captured selection.
Playing videos, queued work, and active, paused, or interrupted pipeline jobs
are skipped, and protection is checked again before removal. The batch holds
the same pipeline writer lock as single-video removal and CLI processing.
If extra files appear before execution, it stops before deleting anything and
requires a fresh preview. Folder junctions and directory symlinks are rejected.
Cancellation or a file error preserves completed removals and reconciles the
catalog without claiming incomplete removals succeeded. Both removal actions
preserve catalog entries and download/watch history.

Download, watch, and removal history survives the publication-date cutoff,
bounded channel-history pruning, and unsubscription. Those operations prune
only untouched remote listings. Removal clears pending automatic downloads and
interrupted pipeline checkpoints so routine channel checks do not undo the
removal. Downloading again restores the normal local state while retaining the
previous removal date and watched progress.

Existing local downloads seed durable history when the updated catalog opens.
An externally missing file is not falsely labelled as deliberately removed;
its known download/watch history is still preserved. Entries already deleted
from an older catalog cannot be reconstructed without a backup or other evidence.

### Shared Playback

Double-clicking a completed downloaded row or choosing Play invokes
`playback.play_video` with the same English-first sidecar discovery, colors,
positions, primary font scale, secondary ASS conversion, and mpv options as the
CLI. Double-clicking a remote-only row starts its download directly. mpv runs in a
background worker so the Qt window remains responsive while playback is open;
mpv itself remains a normal visible and switchable Windows application.
Playback uses a dedicated worker lane, so a downloaded video opens immediately
while another video is downloading, running Whisper, translating, or generating
chapters. Those expensive operations remain serialized one at a time. Playback
progress updates its table row without replacing the active pipeline stage in
the status bar.
Explicit application shutdown sends launch-scoped IPC Quit commands to every
library-owned mpv window before Qt exits; unrelated mpv processes are untouched.
Library-launched playback enables one ephemeral IPC endpoint for watched progress
and interactive word capture. CLI playback uses the same word-capture script and
launch-scoped IPC, without recording library watched progress.
When only a Dutch SRT exists, that sole track is explicitly enabled as `sid=1`
and receives the normal primary styling, overriding an mpv subtitles-off
preference for that launch. Invalid SRT files are not passed to mpv.

When a chapter plan exists, both GUI and CLI playback add its derived
`--chapters-file` only to that mpv launch. The GUI inspector shows the primary
title and English title together. If that same library video is already playing,
double-clicking a chapter sends an exact absolute seek over its existing
launch-scoped IPC connection. A click made while the named pipe is still opening
is queued safely. If no matching player is active, the normal background action
opens mpv with `--start` at the chapter's trusted local timestamp. A player for a
different video is never moved. None of this edits mpv config, and mpv's normal
chapter keys/menu can navigate the same plan.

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

To switch models, choose **Local Whisper** under **Transcription**, pick a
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

- Word corrections normally replace one exact, lowercase word with one close word,
  only when the original is clearly wrong in context and the replacement sounds
  nearly identical. Doubt means keep the original. The local validator measures
  spelling distance after removing a compound's internal space or hyphen. It
  allows at most three letter edits and a ratio of three edits per seven letters
  of the longer form. The second check still judges pronunciation and context.
  For example, `ex-fro` can become `ex-vrouw`, and `middelig gebruik` can become
  `middelengebruik` when the surrounding context makes the error clear.
  Each span stays within one cue and covers at most two neighboring words.
  A single internal space or hyphen can be repaired in a compound. Each word
  must have at least three letters in total. General phrase replacements and
  spans containing other punctuation are rejected.
  Each cue can carry one lexical repair. If the same one-word recognition error
  repeats within a cue, each proposed occurrence is verified at its own word
  index. The batch and transcript limits allow one corrected cue per started
  group of 100 words. Suspiciously dense batches are rejected. The prompt asks
  the reviewer to consider regional vocabulary, such as Surinamese Dutch
  `pinaren` (to go without) for `binaren` when the context supports that reading.
  It excludes guesses about personal or place names, substitutions that change the
  named entity, and edits to numbers, quantities, pronouns, negation and modal
  verbs. Local guards protect capitalized source words and common Dutch/English negation,
  pronouns, number words and modals. A lowercase misrecognition can become one
  initially capitalized word with at most one letter change, as in
  `warewet` or `ware wet` → `Warenwet`. For a named title, the verifier must
  find clear evidence in nearby cues that the correction refers to the same
  entity. A case-only change stays in the formatting pass.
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
- Punctuation and capitalization are checked separately. These edits must
  preserve every word and number, word order, apostrophe, hyphen and whitespace
  boundary. Numeric punctuation cannot change. Each cue permits four punctuation
  character edits, rising to one per four words in longer cues, up to eight.
  Ordinary words cannot become all-caps. Sentence
  boundaries may continue across cues, so a cue end alone is no reason to add
  a period. These changes do not consume the rare-word correction allowance.
- No grammar cleanup, paraphrasing, additions, deletions, translation or factual
  correction is allowed. Clear malformed words are checked even when the
  surrounding spoken grammar is rough; that surrounding grammar stays as spoken.
  The verifier defaults to rejecting doubtful changes. A proposed compound
  correction must resolve the complete compound instead of leaving a partial fix.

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
Unfinished reviews from an older policy restart their audit using the stored
original text. Completed older reviews remain cached until explicitly requested
again. Logs give specific reasons for locally rejected word edits and record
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

This is a text-only quality filter, not audio verification. It deliberately
misses ambiguous, capitalized, very short or more distantly spelled word
confusions. Similar spelling alone cannot prove similar pronunciation or the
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

## mpv Playback

By default the script opens `mpv` after producing or verifying yields.

Playback command shape:

```text
mpv --sub-auto=no --script=<project>/lexifluent/mpv_scripts/seek.lua --script-opts-append=lexifluent_seek-seconds=1.5 --sub-file=<primary> --sub-file=<secondary> <video>
```

Both the CLI and desktop library load the project-local `seek.lua` script on
every launch, including playback without subtitles. **Left** seeks backward
and **Right** seeks forward by the configured step, defaulting to `1.5` seconds.
Seeking is exact rather than snapping to nearby keyframes; holding either key
repeats the same step.
These two bindings override the corresponding user bindings only in this
project's player processes. Other keys and persistent mpv configuration are
unchanged.

Set **Settings → Default mpv speed** to a percentage from 25% to 200% and save.
For example, 80% plays videos at 0.8× normal speed. The library remembers this
per output root for new mpv windows, including vocabulary playback. Use `[`
and `]` to adjust the current session without changing the saved default.
The CLI and standalone mpv keep their own speed settings.

Set **Settings → mpv seek step** to change the library's step in
seconds. It is saved per output root and applies to newly opened players,
including playback from vocabulary occurrences; reopen a video after saving.
The CLI uses `--mpv-seek-seconds`, independently of the library's saved value:

```powershell
uv run --no-sync python lexifluent_cli.py --mpv-seek-seconds 2.5 --video-file "C:\path\to\video.mkv"
```

Both controls accept finite values from `0.05` to `3600` seconds. The selected
value is passed only to that mpv process through a script option; no global mpv
configuration is written.

Word-enabled CLI playback and the desktop library insert a unique
`--input-ipc-server=lexifluent-<random-id>` option before the video. It is
launch-scoped and does not alter persistent mpv configuration. The word script
is loaded explicitly with `--script`; it is not installed globally in mpv.

If dual subtitles are enabled and at least two subtitle files exist, the script
does more:

- The primary subtitle remains the original `.srt` file.
- The secondary subtitle is converted to a temporary `.ass` file.
- `mpv` is launched with `--sid=1` and `--secondary-sid=2`.
- `--sub-color`, `--sub-font-size`, and `--sub-pos` style the primary subtitle.
- The generated ASS file styles the secondary subtitle with its own color,
  position, and font size.
- Lexifluent checks whether mpv accepts `--secondary-sub-ass-override=no`
  before using it to preserve the secondary ASS styling. Older players such
  as Lubuntu 24.04's mpv 0.37.0 load both tracks with their default handling
  of secondary subtitle styles.
- Clickable subtitles also work on mpv 0.37. Lexifluent escapes overlay text
  locally when the player lacks `escape-ass` and sends only the JSON payload
  for each word click.

The default arrangement is:

- primary subtitles at position `100` with color `#FFE066`,
- secondary subtitles at position `8` with color `#66D9EF`.

Position values are mpv-style percentages. In this script:

- lower values place ASS subtitles near the top,
- higher values place subtitles near the bottom,
- middle values use center alignment.

The `.ass` file is temporary and exists only for playback. It is not a persistent
yield. Persistent subtitle yields remain `.srt`.

The reason for using ASS only for the secondary track is practical: mpv can show
two subtitle tracks at once, but styling the secondary track differently is much
easier when the secondary track carries its own ASS style. Keeping the primary
track as native SRT preserves more of mpv's normal primary-subtitle behavior.

Disable dual display and load subtitles as selectable tracks:

```powershell
uv run --no-sync python lexifluent_cli.py --no-dual-subs "https://www.youtube.com/watch?v=VIDEO_ID"
```

Customize colors:

```powershell
uv run --no-sync python lexifluent_cli.py `
  --dual-sub-primary-color "#FFE066" `
  --dual-sub-secondary-color "#66D9EF" `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

Customize sizes:

```powershell
uv run --no-sync python lexifluent_cli.py `
  --dual-sub-font-size 90 `
  --dual-sub-primary-font-size 54 `
  --dual-sub-secondary-font-size 90 `
  "https://www.youtube.com/watch?v=VIDEO_ID"
```

### Clickable Subtitle Words And Vocabulary

Launch a video from the library or project CLI and click a word in either
prepared subtitle track to save it. This works with mpv 0.37 on Lubuntu
and 0.41 on Windows. Hovering underlines the word. You can click immediately,
even before the highlight appears. Each word has its own mouse area so clicks
outside the words remain available to mpv.
A click assigns a color, and the underline stays after the local
database commits the selection. Vocabulary history records the playback
position at the time of each click. When you reopen a video, previously saved
words start green and underlined.
Repeated intentional clicks are all recorded, including double-clicks. Transport
replays are idempotent and do not create accidental duplicates. Clicking does
not pause playback.

This is an in-player Lua OSD, with no separate overlay application or browser.
mpv still loads and times the subtitle tracks. When the displayed text differs
from the prepared cue, the script can match it by timing. It measures word
rectangles through mpv/libass and handles clicks inside the same window.
Lexifluent gives mpv and its word script the same resolved subtitle filenames.
This keeps the learning track interactive when Windows gives the temporary
ASS file a short path such as `ADMINI~1`.
Unsupported tracks continue using mpv's native display. Clicks outside words
retain normal mpv behavior.
`v` and `Alt+v` toggle the primary and secondary display; `Ctrl+Shift+v` switches
between clickable and normal subtitles. Full ASS effects are not reproduced:
the interactive renderer uses plain text, centered word wrapping, the configured
colors and font sizes, and the existing top/bottom subtitle positions.
Renderer measurements are cached and rebuilt when text, font, or window size
changes. mpv's `compute_bounds` API is experimental, so keeping the tested mpv
version is advisable when investigating layout problems.

The mpv feedback shows `x/y · ...` after the local save, where `x` is the number
of clicks on that word and `y` is the number of distinct videos. When ready,
`...` becomes the contextual translation in bold, in the same color as the
clicked word. A brief context or grammar explanation appears on a muted line
underneath. Each translation stays visible for at least six seconds after it is
ready and until the next subtitle
cue appears. A gap between cues keeps the feedback visible. Click several
words to see their translations stacked in click order in the center of the
video. Clicking the same occurrence again updates its row and its click count.
The feedback follows the clicked subtitle's font and scales when the window is
resized. Colors rotate as you click new words. The matching reference word or
phrase takes the same color when the lookup identifies it. If two selections
share a reference word, a segmented underline shows both colors.
Translation uses the existing `.env` OpenAI key
and the configured subtitle translation model/reasoning defaults. CLI
`--openai-translation-model`, `--openai-reasoning-effort`, and `--openai-env-file`
also apply to word lookups. A lookup sends only the selected word and exact
source span, its subtitle sentence, up to two neighboring cues on either side,
and numbered tokens from the overlapping reference subtitles. The lookup
returns the token numbers to highlight when the reference has a clear match.
The source language is authoritative. Reference-language selections receive a
plain-language gloss in that language.
Results include the meaning here, source dictionary form, dictionary meaning,
part of speech, a short grammatical note, an applicable expression or separable
verb, and an ambiguity flag. Requests use strict structured output and
`store=false`. Word lookups require internet access and incur normal API costs.

Saving and translation use separate background lanes, independent of the heavy
video pipeline. Every selection is committed before mpv acknowledges it;
translation failures never remove captured events. A lookup has a 30-second
network timeout. Failed lookups remain visible for manual retry, while pending
or interrupted work resumes when the library next opens or CLI playback starts.
An interrupted in-flight lease can take up to two minutes to expire. A database
lease prevents GUI and CLI processes from translating the same context concurrently. Cached
results include sentence/span/context, language, model, reasoning, and prompt
version in their identity; a spelling alone is never a translation-cache key.

Choose the **Vocabulary** tab (`Ctrl+Shift+W`) to search captured words,
inspect **Clicks**, practice **Mistakes** and **Videos** separately, optionally group inflections by
their dictionary form, and see every occurrence with its local click date,
source video, original sentence, and contextual translation. Double-click an
occurrence or choose **Play occurrence** to seek/open its video at the cue start.
**Open source** opens the original video URL or local input file. Use
**Retry failed lookups / enrichment** after restoring internet access or credentials.
The tab refreshes while visible and catches up on background work when you
return. **Ctrl+F** focuses the vocabulary search.

Vocabulary lives in `<output root>/library/catalog.sqlite3`, including CLI
captures. Four related tables separate durable source references (`vocab_sources`),
case/Unicode-normalized word identities (`vocab_words`), contextual requests and
translations (`vocab_lookups`), and independently timestamped click events
(`vocab_clicks`). Foreign keys, unique transport event IDs, transactions, and
indexes protect consistency. Counts are derived from events rather than stored
as mutable counters. Source snapshots and sentences survive download removal,
subscription pruning, and subtitle regeneration. The records store both the
subtitle cue interval and playback position when clicked; exact spoken word
onset is not inferred from sentence-level SRT timing.

### Ready Rounds and Background Preparation

The library keeps ready content for **twelve top-level practice destinations**:
Word quiz · Dutch → English, Word quiz · English → Dutch, Sound alike, Verbs · Dutch
transformations, Verb forms, Sentences · Dutch → English, Sentences · English → Dutch,
Word order, Phrase and clause order, Listening · Dutch dictation, **Leesbegrip** and **Luisterbegrip**.
Each has its own round options, preparation ownership and resumable session.
Switching direction does not end the other direction's round, replace its
choices, or lose a typed draft. Progress and Activity remain in the separate
Tracking group. The direction dropdowns have been removed from round options.

When you open an exercise already being prepared in this app, the status line
shows **Background**, elapsed **MM:SS** since that job began and its latest
stage. Otherwise the clock starts when the panel begins waiting, including
time in the queue. **Validated questions 4/10 · 40%** means four of the
ten requested questions have passed review. This includes reusable approvals
and unanswered questions carried into Full Practice. Counts advance by checked
batch. Rejected drafts and retries add no credit. Reading and listening
comprehension validate the entire passage together, so all multiple-choice and
open questions count at once. Grammar selects prechecked gaps locally and shows
the count against the requested size alongside the first question.

Sound alike, dictation and listening comprehension keep the question count
visible while showing a separate audio count and percentage per voice, including
reused clips. A round with 100% of its questions validated can still be
waiting for audio. Piper reports each recording, even inside a batch.
**Recording 9/10 · 80% complete** means eight recordings are ready and the
ninth is in progress. Sound alike shows the word positions being checked
without revealing the answers. Opening a round or restarting it while another
job owns that exercise in this app shows the ongoing job’s progress. Before a
worker starts, only the wait time and waiting message are available.

While the library is open or in the tray, preparation starts as soon as the
selected language pair opens. Reading and listening passages can be prepared
even before you save vocabulary. Word and sentence exercises based on personal
vocabulary start when suitable words are available. The library runs up to
**four background jobs concurrently** and fills unopened destinations before
making another round for a mode you can already resume.
It checks for missing stock in the worker pool every five seconds and after
practice activity or a job finishes. One check runs at a time, with repeated
requests combined into one follow-up. Catalog reads and audio-file verification
can proceed while the quiz shows its result. Each exercise keeps its saved
round size. Word quizzes and sentence exercises also honor older shared
preferences. Without a saved size, the exercise screen and background preparation
use the same 3- or 5-question default. Resuming a round keeps its original length.
Preparation uses the selected AI text profile, including Workers
AI when configured. Saving a different text profile retries failed preparation
without waiting for the earlier provider's cooldown.
Starting or restarting Full practice wakes these workers immediately and gives
unopened modes of that run priority in sequence order. Grammar assembles its
rounds locally when opened.

An untouched ready round is consumed before anything else is prepared for that
destination. Once you submit the first answer, background preparation can build
**one standby round** while you continue the current round, including while
sentence corrections are queued. Standby rounds are ordered relational plans,
separate from active sessions and answer history: preparing one cannot stop your
current round, expose questions, or count as practice. There is no growing queue
of unused rounds. Restarting preserves checked stock and saved word-choice order.
Starting the next round consumes its standby plan atomically with session creation.
For both listening modes, ordinary prefetch checks the recordings for the
round you can resume first. A fresh Full practice round gives its own
recordings priority.

Workers AI follows the same round length as other providers, including on a
fresh install. If only one of five questions passes review, it stays cached for
retry. A previously prepared one-question standby round can only open when the
selected length is one. If too few distinct targets are eligible, add vocabulary,
enable early review for saved words or choose a smaller round in that mode.

Question-based standby selection uses the same adaptive probabilities, due/new balance and
filters as ordinary preparation. A standalone spare prefers other eligible targets
and excludes questions assigned to the active round. Full practice can reuse
questions from the round it is preparing to replace.
Shared word and grammar statistics continue to update as corrections arrive;
the one-spare limit avoids a stale backlog of future rounds. Future-due skills
wait unless early practice was explicitly enabled.

Questions from stopped rounds or changed settings remain cached. When a round
size changes, eligible, never-shown approvals fill the new round first. Due
dates, current filters and the model policy still apply. Reordering providers
or adding a backup keeps approved questions and passages eligible when every
model in their saved order is still selected. Removing a model excludes work
that might have come from it. The prompt version and reasoning setting must
still match. The adaptive selector
ranks targets within the available stock and fills any shortfall from eligible
targets.
Background work reuses checked questions. When a Word quiz review is due
and only the dictionary question has been prepared and shown, background
preparation can request a second variant to practise an inflection. The
original stays available if generation fails. Sentence stock is reusable
across random mixed-context and companion-word plans. Changed source lookups and explicit context/target
restrictions still apply. Reported or outdated-policy questions cannot be served
from a standby plan.

Reading and listening comprehension can reuse an unopened, checked passage if
it has at least the requested number of multiple-choice and open questions and
the other passage settings match. The new round uses exactly the requested mix
of those questions and keeps any cached narration.

The configured round size is the **actual number of questions** in all modes.
For word, verb, translation and dictation rounds, preparation initially attempts only that many distinct targets, retains approved
questions, and requests only missing replacements after rejection. The shared
builder caps draft attempts at twice the requested count, without generating an
extra reserve upfront. Quality-audit repairs reuse the same drafts. Failure to
assemble a full round preserves current progress and all approved cache entries.
Incomplete, never-shown active rounds are returned to cache during startup;
shown or answered rounds retain their history.

Automatic entry from the sidebar or Full practice loads a saved or prepared
round. If you reach a destination while its round is still being prepared, the
page joins background work and opens as soon as the cache is ready. You can
continue in another mode while it finishes. Preparation shares a **SQLite lease
per destination**. Leases renew on real work, reclaim
dead owners using PID and birth time, and can only be released by the current
owner. After a first incomplete checked round or a temporary provider failure,
background preparation gets one quick automatic retry with its approved
exercises intact. If you already opened the mode, it keeps waiting for that
retry. Persistent errors use bounded exponential background backoff, starting
at two minutes and capped at thirty minutes. Authentication and quota errors
use the normal cooldown immediately. Explicit retries can run sooner.
All-caught-up states are healthy and checked again after a minute. Cancellation
preserves paid approvals and does not impose a failure cooldown after restart.

The first fill, changed settings, insufficient eligible targets or an unavailable
model can still require preparation. An untouched or in-progress round always
remains resumable while background work is pending or has failed.

### Shared Vocabulary Learning Across Practice Modes

Vocabulary choices, sentence translation, verb word-choice corrections and open
comprehension answers can provide evidence about word meaning. Words have **one shared FSRS review state per Dutch vocabulary identity
and translation direction**. The word quiz and sentence vocabulary selection read
that state and use the same NumPy selection implementation. A success in one can
defer the word in the other; a failure brings it back through the same **Again**
update used by a wrong quiz choice. Sentence correctness, verb conjugation and
specific grammatical forms retain their own diagnostic history and review states.

When a typed sentence, verb or comprehension answer reveals a lexical mistake, its correction
adds the **intended Dutch dictionary word and base English meaning** to Vocabulary.
If a different genuine word was used, that concept receives its **own correct
meaning**, too. For example, **zekerder** for **veiliger** records **veilig ↔ safe**
and **zeker ↔ sure/certain**, linked by the original confusion. Both receive failed
English → Dutch word reviews. Reverse translation works similarly while retaining
separate directional skills. Repeated mistakes remain separate timestamped events;
existing dictionary identities are reused. Typos and uncertain identities do not
manufacture another dictionary word. Pure article, agreement, tense and word-order
problems remain in the relevant grammar metrics.

Saved targets are assessed independently: correctly translated targets can receive
shared successes even when the target's inflection is wrong or an unrelated
supporting word fails. Future-due words are
not repeatedly upgraded by incidental grammar retries unless early practice was
requested. A correct Dutch synonym earns sentence credit while the saved lexeme
remains to practise. Multiple mistakes involving one word in the same answer
produce one shared review, with failure taking priority over incidental success.

Starting with version `0.6.48`, startup recalculates the affected review cards
from saved evidence. Dictation outcomes, passage choices and form-only failures
are removed from meaning failures. Vocabulary-only verb failures are removed
from grammar reviews. Submitted answers, feedback and activity history are retained.

The common probability uses a Beta-smoothed failure estimate **p=(f+1)/(n+3)**,
shared review counts, FSRS forgetting probability and bounded click/video/mistake
frequency evidence. Due words take priority, with one slot in five reserved for
new words when available; sampling is without replacement and future-due skills
wait unless early review is enabled. Unused approved cached questions still take
precedence within those eligibility rules. Verb transformations use the same
lexical difficulty factor for their dictionary verb alongside their own tense,
subject, structure and formation difficulty, with the same due/new/early-review
philosophy. Meaning recall and particular conjugations remain separately measurable.

**Vocabulary** includes the new entries, with separate click, mistake and video
counts. Practice occurrences show the typed confusion, correction, meaning and
timestamp, and offer no video playback. Feedback lists the concepts entering
review. **Progress → Vocabulary** combines quiz outcomes and transferred lexical
observations; its round history retains actual quiz rounds. **Activity**, calendar
and reminder credit still count each submitted exercise once, even when it
reviews several word skills.

Lexical metadata accompanies the existing correction request. Malformed spans can
receive bounded focused vocabulary repair without repeating the full grade.
Separated Dutch verbs and English phrasal verbs use exact multi-span evidence.
Historical graded answers can be enriched once from saved feedback, preserving
grades and activity timestamps. Existing target-word assessments enter the common
review ledger on catalog initialization.

`vocab_enrichments`, `vocab_errors` and `vocab_error_words` retain source presentation
foreign keys, both roles, model policy and evidence. `word_transfers` retains
cross-mode outcomes, directional skills, scheduler settings and before/after FSRS
logs. Quiz presentations retain their original records. `practice_states` is the
common rebuildable cache; sentence-word/form and verb-target caches retain their
specific responsibilities. Reporting an exercise excludes its vocabulary events
and rebuilds shared skills from all remaining valid modes, preserving the evidence.

```powershell
python -m unittest tests.test_shared_learning tests.test_practice tests.test_sentence_practice tests.test_verbs -v
```

### Compound Components And Vocabulary Accretion

Version `0.6.5` covers every vocabulary entry point:

| Source | Vocabulary added |
| --- | --- |
| Subtitle clicks in library- or CLI-launched mpv | The captured word plus verified constituents of its resolved Dutch dictionary form. |
| Sentence translation, either direction | The intended and genuinely confused dictionary concepts from lexical mistakes, plus their compound constituents. |
| Verb transformations | The same lexical import, including supporting words, followed by compound expansion. |
| Word quiz, either direction | The intended concept and the genuine Dutch dictionary word represented by the **selected wrong choice**, with its own correct meaning. Unselected distractors are not imported. |
| Listening dictation | Intended words and genuine different words written instead of the spoken script, including supporting words outside the saved targets. A real synonym still differs from what was spoken. |
| Reading/listening comprehension | Independently verified intended and genuinely confused dictionary concepts from open-answer lexical mistakes; imported compounds enter the same constituent audit queue. |
| Existing vocabulary and historical failed quiz/listening answers | A resumable background backfill uses saved lookups, answers and feedback; it never reruns question generation or grading. |

Saving a Dutch diminutive such as **hamertje** keeps the clicked word and
can also add **hamer** (hammer) as a separate practice word. Vocabulary shows
the verified base alongside the diminutive. The ending **-tje** never becomes
a word. The background check also revisits eligible saved diminutives on
startup, including earlier results that found no compound. It can use the
configured practice provider and its quota. A matching ending alone is
insufficient. Uncertain bases stay out of Vocabulary.

For example, **kinderwagen** can add **kind** and **wagen**; the linking **-er-**
is explained but is not a vocabulary word. Nested compounds retain the relations
to their immediate parents. Analyses distinguish actual compound constituents,
dictionary forms, stem changes and linking elements; affixes, arbitrary matching
substrings and doubtful historical decompositions are excluded. Each proposed
split must reconstruct its whole dictionary form and pass an independent
linguistic check. Multiword expressions and ambiguous lookups are not blindly split.

Components enter as **new, unassessed words**, retaining any existing review state.
Failing a whole compound does not establish a failure on any constituent.
Verified word-quiz confusions can produce shared failed word reviews in the
tested direction; an original target already assessed by that answer receives
only one failure. Dictation can discover words with their verified meanings
without assessing those meanings. Typos and invented forms do not manufacture a confused word;
pure grammar errors do not add lexical mistakes. Every source remains linked to
its immutable answer or parent lookup. Reporting a question removes its additions
from eligibility and rebuilds affected reviews while preserving independent sources.
Vocabulary activity/reminder credit continues to count the submitted answer once.

Enrichment runs in its own background lane, independently of click saving,
contextual translation, and immediate local listening feedback. One request
batches up to 12 discovery tasks; a second request checks only positive proposals.
Morphology is shared across occurrences of the same lemma and meaning, and
mistake analyses return compound information for imported words in the same request.
Already checked morphology and roots assigned elsewhere in a batch are not
requested again. Both positive and negative findings are cached; repeated identical
confusions reuse the result while retaining separate dated review events.
Model/reasoning policy is preserved with each leased job across restarts.

Generated proposals are checkpointed **before verification**. Failures do not
automatically repeat paid requests; **Vocabulary → Retry failed lookups / enrichment**
retries only the unfinished stage. Closing practice leaves enrichment durable,
and reopening the library resumes it. The first launch after upgrading also
checks existing saved vocabulary in bounded batches. **Vocabulary** displays
separate component-source counts, parent links, and pending/failed enrichment
counts; derived components have no fabricated clicks, mistakes or video playback.

Version `0.6.7` checkpoints each structurally valid discovery independently.
One malformed split no longer fails the other words in its batch. Rejected
structures retain the exact proposal and local rejection for a focused repair;
retrying does not regenerate already completed items. Maintenance workers can
scope claims and retries to compounds without processing unrelated answer jobs.

Reviewed cleanup uses `repair_vocabulary` for established spelling or dictionary-form
corrections, preserving word IDs, review state and original evidence in a repair
journal. Only entries with no trustworthy single-word correction use
`remove_vocabulary`: their source links are archived in `vocab_exclusions`, they
disappear from active vocabulary, and cached exercises using them are retired.
Answered exercises and their timestamps are preserved. Automatic imports respect
these exclusions. Valid constituents can be independently retained in
`vocab_retained_components` when their original parent entry was erroneous.
Take a consistent SQLite backup before a maintenance sweep and retain a dated
report of corrections, removals and supporting evidence.

`vocab_audits`, `vocab_audit_sources` and `vocab_additions` retain cached analyses,
verification checkpoints, native source foreign keys and intended/confused/component
roles. These sources feed vocabulary eligibility and, where the exercise
assessed meaning, the shared review ledger.

```powershell
python -m unittest tests.test_vocabulary_accretion -v
```

### Full Practice

Open the **Practice** tab and choose **Full practice** at the top,
or click the practice reminder. The session visits one round of each mode in
the order shown in Practice:

1. Word quiz, Dutch → English
2. Word quiz, English → Dutch
3. Sound alike (listen and choose)
4. Verb transformations
5. Verb forms
6. Sentence translation, Dutch → English
7. Sentence translation, English → Dutch
8. Word order
9. Phrase and clause order
10. Grammar practice
11. Dutch dictation
12. Reading comprehension
13. Listening comprehension

The first word quiz asks for the reference-language meaning of a word in the
learning language. The second asks for the learning-language word from its
reference-language meaning. For English with Italian as the reference language,
the first quiz shows English prompts with Italian choices, and the second shows
Italian prompts with English choices. Resuming Full practice checks the saved
round against the current mode and prepares a replacement if the round points
to a different mode. Earlier answers stay in your practice history.

**Restart full practice** returns to the first mode and queues preparation for
the rest of the run right away. You can practise the first round while the
library prepares and caches later rounds and their listening audio in the
background. Opening a mode directly from the sidebar uses the same prepared
round. For example, an Italian speaker learning English can use the Italian →
English quiz while the app prepares later English exercises.

The status bar shows live provider requests for background exercise preparation,
including Word order generation and review. It gives priority to the selected
exercise and shows the exercise name, request number, provider, model, connection
stage and elapsed time. Hover over the bar to see concurrent requests. For
example, **(+2)** means two other jobs are reporting activity. The exercise
panel keeps its own question count and total preparation time. Cached rounds
and local processing can run without a provider request.

Each round starts at question one with its configured length. For
example, if you submitted five answers in a 15-question English → Dutch Word
quiz, the background refill carries over its ten eligible unanswered prompts and
fills five slots with fresh prompts for other words. It uses unseen, checked
prompts when available and generates any still missing. The completed plan is
cached with the source round's progress and the selected options. Earlier submissions
still count toward activity, statistics and review, and pending corrections
can finish. Reading and listening comprehension use a complete passage with the
configured mix of questions. If there are too few eligible questions, adjust
the round options or skip that mode.

Continue past the final feedback to move on. Modes with queued corrections give
you time to review them before the handoff. If a mode
has nothing due, is waiting on preparation or simply needs a break, **Skip mode**
moves forward and keeps its draft and submitted answers. The header shows your
place in the sequence and its final counts of completed and skipped modes.

**Pause full practice**, selecting another tab, or closing the window saves the
sequence position. **Resume full practice** and **Practice now** return you to
that position and keep the round you opened in that run. A blue chevron in the
sidebar points to the mode that Full practice will resume. The marker
advances with the sequence and disappears when the sequence ends. Submissions
go through their usual grading, vocabulary review, activity and reminder rules.

### Optional Pronunciation

Choose **Read aloud** beside the practice menu to hear the current text in the
learning language. **Listen slowly** (`Alt+L`) plays the same prompt or feedback
at a slower speed. Both buttons become available together so hidden answers
stay hidden. Preparing both speeds can use additional cloud speech quota.
Turn on **Auto-read** (**Auto-read Dutch** for Dutch) to hear
it as you work through an exercise.
The preference is shared across word quizzes, verb exercises, sentence
translation, and reading comprehension. When translating into your reference
language, it reads the prompt. When translating into your learning language, it
waits until the
answer is shown in the feedback. Verb transformations read both the original
sentence and the checked model answer. Verb forms reads the displayed answer
after submission. Sentence translation into the learning language reads the
checked model answer. The green feedback sentence shows the
exact wording used for audio. When your individualized correction differs,
it appears underneath with its own label.

Reading comprehension can read its current question or, with **Read passage
aloud**, the entire passage. Use **▶ Slower** beside it for the full passage at reduced speed. **Stop** interrupts playback. Moving to another
question or practice mode cancels speech for the previous one. The library
prepares and caches recordings with the selected **Voice** in the background
for resumable and standby rounds, including passages and checked answers.
With **Auto-read** on, an opened round finishes any missing audio before
showing its first question. This also applies when resuming a cold round or
opening it with another voice. **Read aloud** and feedback play only cached
audio. If a clip is missing, **Speech unavailable** appears and replay remains
available once the recording is ready. Turning autoplay off lets you practise
with text while audio prepares in the background. The same preset also
supplies dictation and listening comprehension.

### Sound alike

Under **Words → Sound alike**, listen to a word from your saved vocabulary and
choose among three words in the learning language. In Dutch, you might hear *kaart* and choose
from *kaars*, *vaart* and *kaart*. **Replay word** repeats it in your selected
practice voice. **Listen slowly** (`Alt+L`) plays a separately recorded slower
version of the same word. Both speeds are cached before the round starts.
Existing rounds with only normal audio need to prepare the slower recording once,
which can use speech quota with a cloud voice. Once you answer, the correct word and its saved reference-language
meaning appear together. The round uses the word quiz’s length and early-review
controls, with its own saved settings. Its listening results have their own
review dates and accuracy series. They count toward daily listening activity.

The practice model proposes two real, similar-sounding words and independently
reviews the three choices. Where eSpeak supports the learning language, a local
pronunciation check rejects identical pronunciations and choices too far apart in sound. Background preparation
caches approved choices and the selected voice’s target recordings.
Sound alike is third in the default Full practice order, so it can start in
the first four background jobs while you work on the first quiz. An available
voice and enough eligible single words are required. The scheduler rechecks
recordings for unopened rounds after a voice change or a missing file.
If too few choices pass review, approved questions stay cached across retries,
but the round waits for the full requested count.

Sound alike prioritizes built-in, checked contrasts for Dutch–English and
German–Italian alongside unused approved questions. For example, **Stil**,
**Stahl** and **Stall** form a German group with Italian feedback. Each of the
33 German groups works in all three directions. With enough eligible terms
and an installed local Piper voice, a full round can be prepared without any
cloud requests, even after a free text quota runs out. The same due dates,
round size and review settings still apply. Cloud voices may use speech quota.

For uncovered words, the configured model can use nearby spellings from
the local word frequency list as suggestions. Generated choices still go
through pronunciation checks where supported and independent AI review.
Translation-only prompt revisions now leave the sound quiz cache version
unchanged. Older incompatible or flagged questions stay excluded.

### Adaptive Vocabulary Practice

Choose the **Practice** tab (`Ctrl+Shift+R`), then choose **Word quiz** for the
saved-vocabulary exercise.
The navigation exposes both Word quiz directions, Dutch verb transformations, Verb forms,
Sound alike, both Sentences directions, Word order, Phrase and clause order,
Grammar practice, Dutch dictation, Leesbegrip and Luisterbegrip as **thirteen buttons in the Practice
sidebar**, alongside the separate **Tracking** group for Progress and Activity.
The **Today** column shows a grey ring before the first submission, a half-filled
amber ring once you submit an answer, one green check after your first completed
round, and a green double check after two or more completed rounds in that mode.
Opening a question, preparing a round, and skipping a mode leave the daily mark
as it was. Ending a partial round keeps its submitted activity. Completion marks
stay visible for the rest of the day, including while you start another round.
The marks reset at local midnight while the saved Full practice position persists.
Hover over a mode to read its status.
Each page remains one click away; tray shortcuts and native page
navigation select the same grouped controls.
Question content scrolls independently while the main Next and Report actions
stay available at the bottom. By default the word quiz keeps a stable block of
three choices.
It opens directly on your saved question, or automatically prepares the
first question using your saved settings. No **Start round** or **Resume round**
click is required. **Word quiz** is a learning exercise with feedback, rather
than a timed exam or a proficiency score. Choose direction with its top-level
button. Use **Round options** to choose a length of **1–50 distinct terms**
(default 5), and optional early review. **New round** applies those settings;
it replaces an unfinished round while retaining its answer history. Occasional
setup and **End this round** live in that popover instead of the question path.
In **English → Dutch**, turn on **Type answers instead of choosing** in **Round
options**, then choose **New round**. This option is also available for other
language pairs in the direction that asks for a word in your learning language.
Type the requested form of the saved word and press Enter or **Check answer**.
The app checks the form locally, ignoring capitalization and extra whitespace
while keeping spelling and accents significant. The typed draft resumes with the
round, and the answer uses the same vocabulary schedule and activity history
as the multiple-choice quiz. The selected format applies to the whole round.

**Word quiz** asks about a word on its own. The original subtitle stays in
**Vocabulary**. A short label can specify the meaning or grammar needed to
answer. For example, *walked* with **past plural** asks for *liepen*. Typed
recall checks the requested word and form, so a different synonym can still
be marked wrong. In multiple-choice rounds, `1`, `2`, and `3` choose an answer.

The first question for a saved lookup in each direction uses its dictionary
form and gloss when available. For example, clicking *liep* can teach
*lopen* (to walk). If the dictionary pair is incomplete, the saved word and
translation must pass the same standalone review. Later variants can ask
about plurals, conjugations, adjective endings or degrees of comparison.
Feedback for an inflection includes its dictionary entry, such as *huis*
(house) after *huizen* (houses). All variants share the saved word’s review
schedule for that direction.

In German → Italian, all three choices must be Italian. Lexifluent names
the required language in both generation and review. For pairs with two
large offline wordfreq dictionaries, it also checks each choice locally.
For example, *kaufen* among Italian answers triggers a retry even if the
provider would approve it. Resuming an older round skips invalid unanswered
cards without grading them. This frequency check is conservative. Short,
rare and shared words still depend on provider review.

Each button shows one gloss so lists of equivalent translations cannot give
away the answer. Feedback keeps the full translation. Only translated,
unambiguous selections in the learning language qualify. Reference-language
clicks remain available in Vocabulary.

One click highlights your choice in blue while the answer saves, then reveals the
green/red result. The same cue appears on comprehension choices. After reading
the feedback, click an answer again, click the question/feedback area, or use **Continue →**,
**Space**, or **Enter** to move on. Correct/wrong highlights remain clickable;
numeric answer shortcuts turn off during feedback. A short guard using the
system double-click interval prevents double-clicks from skipping feedback or
answering the next word accidentally, and held continuation keys do not repeat.
The answer targets retain their positions after answering. The compact verdict
uses the correct answer in the current direction; **Why this answer?** expands
the explanation and next-review date. Feedback does not advance automatically.

At the configured round boundary, a concise result card offers **Another round**.
If nothing is due, **You're all caught up** offers a deliberate, one-round
**Practice early** action without changing your saved early-review preference.
No saved vocabulary, unapproved questions, and preparation failures have separate
inline states with a clear retry/resume action. The options popover remains
available for changing round length and early review. Use the other top-level
direction button to switch practice. Typing in round options cannot answer or continue a question.

The practice model proposes two plausible incorrect choices and explains
the differences. A separate review checks the exact prompt, cue and displayed
choices. It checks the form and translation, rejects clues that reveal the
answer, and rejects alternatives that also fit an ordinary reading of the
visible question. The reverse prompt must also work without answer buttons.
Review can still miss a mistake. **Report question** works before or after an
answer: it quarantines that question, excludes all its uses from grading, and
rebuilds the affected word's schedule from the remaining valid answers. Original
answer evidence is retained. Unseen planned uses of that question are excluded too.
The reported question's choices and explanation are hidden, and one continuation
moves past it without treating it as a mistake.

Question generation and its separate quality review use **`gpt-6-luna` with
`medium` reasoning**, sharing the existing `.env` key. Practice has its own
`DEFAULT_PRACTICE_MODEL` and `DEFAULT_PRACTICE_REASONING` defaults in `cfg.py`.
The model receives the word, gloss, part of speech and any prior quiz forms.
The original line, surrounding subtitles and lookup note stay out of both
generation and review. Requests use validated strict structured output and
`store=false`. Preparation runs in the background in batches of at most six
terms, with a 90-second timeout per request and no automatic HTTP retries. It
requires internet and incurs normal API costs. There are two requests per new
batch, one for generation and one for independent review. Repeated practice
builds a pool of up to three variants for each lookup, direction and
generation policy (model, reasoning, prompt version). The quiz rotates
the least-used variant and reshuffles button order. If a new variant
cannot be generated, existing approved cached content can still be used offline.
Automatic opening prioritizes existing approved choices rather than waiting to
replenish variants; only uncached terms need generation in that path. Explicitly
starting another round can replenish the rotating pool as before. Initial
uncached preparation still shows an inline loading state and can take time.
An uncached term cannot silently fall back to an unchecked question or content
from another model/reasoning policy. Previously generated questions and answer
history remain stored. A quiz already in progress before 0.7.83 keeps its
original sentence because its choices were reviewed with that sentence.
Choose **Round options → New round** to switch immediately. New rounds
require questions reviewed under the standalone policy.

Spacing uses the maintained [FSRS Python library](https://github.com/open-spaced-repetition/py-fsrs)
with its default parameters and 90% target retention, deterministic intervals,
and separate state for each captured word **and direction**. Mistakes receive
**Again**; correct but uncertain answers (**I'm unsure / guessing**) receive
**Hard**; other correct answers receive **Good**. Response speed never upgrades
or downgrades a rating, and there is no automatic **Easy** grade for multiple-choice
recognition. Due reviews are weighted by shared failures and estimated recall, with one slot in five
reserved for new terms while any remain. Frequently clicked new words,
especially across videos, are introduced first. Successful words move farther into the
future; failed words return sooner. Future reviews stay out of ordinary rounds
unless **Include words not due yet** is enabled. Model predictions are estimates
for these shared word skills, not measured language fluency. FSRS uses its
standard parameters; this release does not fit personalized model weights.

Answers are committed immediately. Switch to **YouTube Library** or press
**Escape** to leave the current question in place. Returning to **Practice**
restores the same choices without counting another presentation.
**Round options → End this round** stores partial results without treating
unanswered questions as failures. Preparation can finish while you browse the
catalog, and a ready question waits until you return. Cancelling preparation
waits cooperatively for the current API call. A failed replacement preparation
preserves the old round and offers **Resume round**. Already approved question
content remains cached for the next attempt.

Opening **Activity** directly never starts generation or counts a question. If
you switch to statistics during preparation, the ready round waits until the
Word quiz page is visible before recording its first presentation. The round
page scrolls for long explanations and smaller windows.

**Tracking → Progress → Overall** charts the **Daily practice score** on a 0–100%
scale using saved graded answers from all available practice types. Overall is the
default view when you first open Progress. Each answer
earns full credit when correct, zero for a binary mistake, or the type's usual
partial credit for sentence translation, dictation, ordering, and comprehension.
The score averages credit within each type, then averages the types with grades
that day. For example, an 80% word quiz and a 60% dictation yield 70%, even with
different numbers of answers.

Hover a point to see which types contributed, their scores, and how many
answers were graded. Days with no graded answers have gaps. Pending, skipped,
and reported answers are excluded. A grade that arrives later updates the
local day the answer was submitted. The mix of exercises and their difficulty
can vary from day to day, so use the breakdown when comparing scores.

**Progress → Vocabulary** shows daily accuracy separately by direction and for Sound alike,
cumulative distinct words encountered, actual presentation and answer counts,
correct/incorrect totals, median response time, due reviews, and a study-day
streak. Hover an accuracy or score point for its percentage and sample size,
for example `20/44 correct (45.5%)`. Coverage tooltips also show the share of
the current saved Dutch vocabulary that had appeared in practice by that date.
The sortable per-word table keeps the two directions separate and includes the
next review date.
The **Rounds** table retains completed, stopped, and resumable round results,
including direction, actual presentations, correct/wrong totals, accuracy,
answer time, and start date.

The **Activity** tab shows effort separately from accuracy: a zero-filled weekly
bar chart, weekly/all-time answer totals, active-day counts, distinct words,
current/longest study streaks, and a browsable monthly calendar. Hover a bar in
Activity or in the practice reminder for the day's answer counts and its
accuracy among graded answers. The daily checked-answer charts also include
the corresponding accuracy or comprehension score on hover. Each calendar
tile shows that day's answer count; stronger teal indicates more answers.
Select a date by mouse or keyboard to show its Monday–Sunday week and weekly
totals. A yellow outline marks the selected day in the chart, including days
with zero answers. The details list questions answered, distinct words, both
vocabulary and sentence direction counts labeled with the selected course's
languages, verb submissions where available, and valid-answer accuracy.
Browse earlier months with the native calendar controls or use **Today** to
return to the current week.
The page scrolls on smaller screens and refreshes its local date after midnight.
Open it from **Tracking → Activity** in Practice, **Practice activity…** in the
tray, or **Activity & calendar** in the reminder. All paths select the Activity
page inside the main window.

Activity counts actual submitted choices, typed verb answers and sentence translations, including wrong answers and answers
to questions reported later. Reporting an unanswered question, merely showing
one, or planning an unused round adds nothing. Reported questions still do not
affect accuracy or scheduling. Habit streaks use these submitted-answer days
consistently in Activity and Progress. Answer dates, not initial presentation
dates, determine each day's activity. Charts count answers rather than elapsed
window time, which can include interruptions.
**Established** means at least three valid correct answers, a correct latest
answer, and FSRS stability of at least 21 days; it is a descriptive threshold,
not proof of mastery. Accuracy can fall when practice selects harder words.
Dates use local time; timestamps are stored as UTC instants. Timings describe
the current display segment (reset on resume), can include interruptions, and
do not affect scheduling. Cumulative coverage carries forward on inactive days;
daily accuracy is plotted only on days with graded answers.

Practice shares `<output root>/library/catalog.sqlite3`. `practice_questions`
holds approved variants, source-lookup references, model/prompt provenance, and
quality verdicts. `practice_sessions` holds round options and exact serialized
scheduler parameters. `practice_presentations` stores the ordered choices actually
shown, display/answer timestamps, selected answer, correctness, uncertainty,
elapsed milliseconds, rating, estimated recall, due date, and before/after FSRS
state plus its review log. `practice_states` is a rebuildable per-word/direction
schedule cache. Counts are derived from presentation history, not mutable counters.
Foreign keys and transactions bind answers to their scheduling updates; repeat
activation is idempotent. Immutable JSON snapshots preserve the exact linguistic
content, option order, and external scheduler state inside otherwise relational
records. Analytics use Polars; charts render natively with Qt painting, without
requiring QtCharts, a browser, or a server. The native launcher installs Pydantic,
FSRS, NumPy, Polars, and RapidFuzz into its managed environment automatically. These feature
modules load on demand so library startup and the CLI stay lean.

Run the deterministic practice tests (no OpenAI calls):

```powershell
python -m unittest tests.test_practice tests.test_library_practice tests.test_practice_flow tests.test_practice_activity tests.test_practice_reminders -v
```

They exercise independent directions, due/new selection, lapse/uncertainty
ratings, cached offline rounds, semantic rejection, atomic/idempotent answers,
reporting and schedule replay, interruption/resume, native buttons, and multi-day
analytics. Generation uses the existing Responses client and follows
[OpenAI's structured output contract](https://developers.openai.com/api/docs/guides/structured-outputs).
Cache-policy tests also verify that replacing a model or changing reasoning generates fresh
questions without losing prior answers or silently falling back to another policy.

### Verb Forms

Open **Practice → Verbs → Verb forms**. Each exercise shows a Dutch infinitive,
a subject, and a tense. Use the verb form from a statement that starts with
that subject, then type just the verb words. For **opbellen**, **jij**, and
**present**, enter **belt op**.
For **zich vergissen**, **ik**, and **present perfect**, enter **heb me vergist**.
Include any auxiliary, separable particle, or reflexive pronoun. Press **Enter**
or **Check verb form** to see the correction and explanation, then **Continue**.

**Verb round options** sets the length, subject, tense focus, verb source, and
whether to include forms that are not due yet. The eight indicative tenses include
the simple and perfect conditionals. Forms use the same saved vocabulary and
starter verbs as Verb transformations, with their own questions, active round,
and spaced reviews. The practice model generates the accepted forms and
explanations, then independently audits them before play. Submission is graded
locally against the checked forms and alternatives. Case, surrounding or repeated
spaces, and final periods, exclamation marks and question marks are ignored.

### Verb Transformation Practice

Open **Practice → Verbs → Verb transformations**. The first sentence appears automatically
after checked content is ready. Read the original Dutch sentence and the
requested subject, tense/mood and situation, type the **whole transformed Dutch
sentence**, then press **Enter** or **Submit & next**. Your answer is saved and the
next exercise opens while correction runs in the background. **Shift+Enter**
inserts a line break. Capitalization, ordinary
sentence punctuation and extra spaces do not count as mistakes; verb spelling
does.

The question list on the left uses the same markers as sentence translation.
Amber **…** means queued, blue **↻** means checking, green **✓** means correct,
red **✕** means to revisit, and orange **!** means retry. A **•** marks unread
feedback. Hover for details or select an earlier answer to review it. Drafts
are saved as you move between exercises and tabs.

After the last answer, the round opens the first unread correction or waits
for one to arrive. Feedback shows the corrected sentence in green and explains
specific mistakes with the original text and its replacement. Use **Next
correction →**, **Enter**, or a click in the card background to continue to
**Round reviewed**. In Full practice, continuing past the last correction
opens the next mode.

Use **Show translation** or **Alt+E** to reveal/hide the original sentence's meaning
without submitting an answer or losing the draft/focus. The requested transformed
answer and its English meaning stay hidden until submission. Feedback shows the
corrected Dutch sentence **and its English translation**, so a change of subject,
tense or situation is clear in both languages. Meanings are generated and audited
with new questions, so revealing one is immediate and needs no additional request.
An already-saved question without a source meaning gets background translation
on its first reveal, cached separately without rewriting the original exercise;
a failure offers **Retry translation** and leaves the answer untouched.

**Verb round options** configures **1–50 exercises** (default **3**), an adaptive
mixed syllabus or a particular tense/mood, a subject, a sentence situation, and
optional early review. Its **Verbs** selector offers **My vocabulary + starter
verbs** (default), **My vocabulary only**, or **Starter verbs only**.
**New verb round** applies the filters; impossible
combinations produce an inline explanation. **Conditionals** and **Subjunctives**
are separate focus groups, each including present/simple and perfect/past forms
where Dutch actually has them. The window remembers whether you last practised
vocabulary, verbs or sentences; Activity remains directly accessible without starting a round.
An unfinished round resumes automatically, including drafts and unread corrections.
Background checks continue while you use other parts of the app. **End this verb
round** saves partial results and lets submitted corrections finish.

New rounds incorporate verbs from **saved Dutch vocabulary**, retaining the
**36 curated starter verbs**. Ready, unambiguous word translations supply their
dictionary infinitive and part of speech: clicked **liep** and **gelopen** both
map to **lopen**, while complete separable/reflexive infinitives are retained.
Nouns, adjective-only readings, ambiguous translations and other source languages
are excluded. New or mixed-tag verb occurrences receive structured extraction and
an independent contextual audit of infinitive, conjugation family and passive
eligibility. Known, unambiguous dictionary lemmas reuse existing lexical facts.
One repair is allowed for failed audits; unconfirmed mappings are held out and
can be checked again after a day or when their source/model policy changes.
Incomplete dictionary metadata is handled per lookup. The other proposals
still receive their independent audit and are saved before the repair.
The library checks newly translated vocabulary in the background in up to two
parallel batches, even when a complete standby round is already cached.
Round preparation reuses checked mappings and consumes matching standby stock.
A round can start with the checked verbs already available. If the chosen
source and filters leave too few eligible targets, opening a new round checks
only as many additional batches as needed to find enough.

Each accepted lookup links to one deduplicated verb, preserving the clicked
occurrence and its original video/context references. Repeated clicks and
distinct-video evidence boost that verb's priority without creating duplicate
review targets. Existing rounds retain their original questions; choose **New
verb round** to apply newly imported words or a changed source filter. Sentences
are fresh exercises using those infinitives, rather than copies of subtitle cues.
The starter set covers regular, strong, irregular, separable, reflexive and modal
constructions and remains usable without captured vocabulary. Grammar targets include:

- Present, simple past, present perfect, past perfect, future and future perfect.
- Conditional (`zou/zouden + infinitive`) and conditional perfect
  (`zou/zouden + perfect infinitive`), including hypothetical `als` situations.
- Present subjunctive (**aanvoegende wijs / conjunctief**) in established formal
  wishes and expressions, and the formal past subjunctive **ware** of **zijn**.
- Imperatives addressed to singular/plural you, person/number changes, polite
  **u**, **jij** inversion, negatives, **omdat** clauses and compatible passives.
- Auxiliary choice, participles, modal double infinitives, separable particles,
  reflexives and the verb spelling required by each transformation.

Dutch subjunctives mostly survive in fixed or formal expressions; this feature
does not invent an Italian-style productive subjunctive paradigm. Formal/archaic
contexts are labelled and explained, following
[Taaladvies's description of the Dutch subjunctive](https://taaladvies.net/termen-aanvoegende-wijs/).
Passive targets are restricted to transitive verbs; commands and subjunctives
have their own allowed subject/structure combinations. Rare formal moods and
future perfect receive less weight in mixed practice, but remain directly
selectable. Selection balances tense families so large indicative paradigms do
not crowd out the much smaller subjunctive syllabus.

Generation, independent quality auditing and non-exact answer correction use the
existing **`gpt-6-luna` / `medium`** practice policy and `.env` credentials.
New content is generated in batches of up to **four** targets and independently
audited. Rejected targets are replaced or refined with their rejection reason,
within the shared round preparation guard; unchecked content is never playable.
A round becomes playable only when it has the requested number of distinct
targets. Approved questions are cached by target/model/reasoning/prompt version.
The normal opening path reuses approved content; explicit new rounds can build
a rotating pool of up to three variants per target/policy. Requests have a **90-second timeout**,
no automatic HTTP retries, strict JSON schemas and **`store=false`**. New batches
need two requests; replacement batches need their own generation and audit.
An exact match to a
checked answer or alternative, after harmless text normalization, is graded
locally; other answers need a remote correction request. Valid Dutch alternatives,
including verb-cluster variation and appropriate
[prepositional-phrase extraposition](https://e-ans.ivdnt.org/topics/pid/ans2107020201lingtopic),
are accepted rather than requiring literal equality with one example sentence.
Generation sends the selected verb and local grammar requirements; correction
additionally sends that exercise and your submitted sentence. Lexical import
checks send only the relevant saved Dutch occurrences, linguistic context and
dictionary evidence, in batches of at most **12**, with separate extraction and
audit calls. Neither path sends video paths, source URLs or past learning history.

Every **first submitted attempt and its correction job are committed together**
before grading starts. Verb transformations have their own correction worker.
Pending submissions survive restart and count toward daily effort. A failed or
uncertain check offers **Retry correction** for the same saved sentence.
**Report exercise /
correction** works before or after answering: it quarantines all uses of that
question, removes their grading influence, and rebuilds the exact target's
schedule from remaining valid reviews. Original sentences, submissions and
correction evidence remain available. AI review is a quality filter rather than
a guarantee; reporting remains available for disputed linguistic judgments.

Adaptation combines FSRS at **90% target retention** for each
**verb × tense/mood × subject × structure** with independently assessed error
rates for those four dimensions. An incorrect grammar target receives **Again**,
and a demonstrated correct transformation receives **Good**, even when a
separate word-choice mistake makes the sentence incorrect. If a word choice
leaves the target's grammar unassessable, the affected grammar dimension and
review card receive no rating for that answer. Typing speed does not affect mastery. Due reviews take priority,
with one slot in five reserved for new targets while available. Future reviews
wait unless early practice is enabled, and are used after due/new targets.
The marginal error estimate uses a Beta prior, `(failures + 1)/(assessments + 3)`;
weak dimensions and lower estimated retention increase sampling weight. Thus
agreement trouble can increase practice with that subject across different verbs
without automatically recording a tense failure. Selection avoids repeating an
exact target within a round and varies verbs when the eligible pool permits.
Captured verbs receive three times the base weight plus a bounded boost from
repeated clicks and distinct videos, within the same due/new review policy.
These are learning estimates, not a fluency score or a fitted personal model.

The main **Progress** page contains **Vocabulary**, **Verbs** and **Sentences** statistics.
Opening Progress selects the most recently used practice mode automatically; each view
can also be opened without starting exercises or spending API requests.
**Progress → Verbs** shows separate daily accuracy and checked-answer series for
full sentences and verb forms, independently assessed tense/mood, subject,
structure and verb accuracy for sentence transformations,
per-verb exposure/submission/success totals, vocabulary/starter origin, saved-click
and video counts, error-type frequencies, exact mistake
history and round results. Tables sort numerically and retain full hover text.
Multiple errors in one answer remain distinct; only assessed valid answers enter
accuracy denominators. **Activity** and its calendar combine both vocabulary
directions with purple **Verbs** and orange **Sentences** series, separate distinct-word/verb counts and
one shared study streak. A submitted verb answer also completes today's reminder,
even if correction is pending; users practising only verbs receive reminders once
they have started a verb round.

Verb practice shares the existing catalog SQLite database. Its tables include `verb_lemmas`,
`verb_targets`, `verb_questions`, `verb_sessions`, `verb_presentations`,
`verb_assessments`, `verb_errors`, rebuildable `verb_states`, `verb_vocab_links`,
`verb_source_translations`, `verb_checks`, `verb_drafts`, and `verb_feedback_views`.
Lookup links retain source-update stamps, local
versus model-audited provenance, extraction/quality evidence and exact model policy.
Stale or newly ambiguous lookups cannot keep feeding new rounds. Unique target
keys, foreign keys, immutable question/grade snapshots, first-display/submission/
grading timestamps, elapsed time, provider/prompt provenance and before/after
FSRS state/review logs make the history auditable. Corrections, individual error
rows, axis assessments and schedule changes commit in one transaction. NumPy
handles weighted selection; Polars derives metrics; native Qt renders the UI.

Run the deterministic verb and integration tests without API calls:

```powershell
python -m unittest tests.test_verbs tests.test_verb_vocabulary tests.test_library_verbs tests.test_practice_activity tests.test_practice_reminders -v
```

They cover constrained mood/voice/person combinations, weak-form preference,
due/new/early selection, independent strict generation/audit/grading contracts,
exact alternatives, pending-answer recovery, idempotency, specific error axes,
reporting with schedule replay, typed Enter/Continue gestures, read-only analytics,
shared reminders/calendar accounting and native progress rendering.
Vocabulary integration tests additionally cover inflected-form deduplication,
separable/reflexive mappings, source filters, captured-verb weighting, noun and
ambiguity exclusion, cached audits, bounded repair and cooldown, stale-lookup
races, immediate English help, scoped keyboard input, delayed-help isolation,
transformed-sentence English and the main Progress statistics entry point.

### Whole-Sentence Translation Practice

Open the **Practice** tab and choose **Sentences · English →
Dutch** or **Sentences · Dutch → English** button. The first question appears automatically.
Translate the complete English sentence into Dutch, then press **Enter** or
**Submit & next**. Your first attempt is saved immediately and the next question
opens while correction runs in the background. The library footer shows the
answer ID and request number (#22.2 means the second HTTP request for answer 22),
provider, model and elapsed minutes and seconds for each correction request.
Waiting for headers includes connection setup. Reading a response means headers
arrived and the body is pending. The timer measures waiting time and cannot
confirm that the model is generating tokens. Direction comes from the selected
top-level page; **Sentence round options** selects 1–50 sentences (default 3), a
maximum of 1–3 saved words per sentence (default 2), a life context and optional early review.
Preferences apply to the next round; **New sentence round** prepares and checks
replacement content before ending an unfinished round. Switching back to the
library or pressing **Escape** keeps the current round and draft available.
Submitted corrections continue while you browse the catalog or another exercise.
The most recently used exercise direction opens when you first visit Practice
after restarting the app.

A narrow question overview stays on the left: **○** unanswered, amber **…**
queued, blue **↻** checking, green **✓** correct, red **✕** to revisit, orange
**!** needing a retry, and **−** reported. Hover a marker for its full status;
click a previously visited question to restore its exact answer and correction.
A bold result with **•** means its correction has not been viewed; the dot clears
when feedback is displayed on the active Sentences page in the focused window.
Opening a pending answer, viewing statistics, or receiving a correction on a
hidden tab, in a minimized window, or behind another application does not mark it
consulted. The first-view timestamp persists across app restarts without adding
practice activity or changing learning scores.

Clicking the feedback page, its highlighted source text, or **Next question /
Next correction** walks forward through the session's questions and answers in
order, including later answers already reviewed. The end panel appears only
after the last available answer, then directs you to any remaining unseen
feedback. Unvisited later questions remain disabled until reached while writing.
Drafts autosave and survive moving between questions, tabs and app restarts;
submitted first attempts stay read-only. After the final submission, the first
available unseen correction opens automatically. If none is ready, a waiting
summary shows the current results and outstanding count, then opens new feedback
when it arrives. It does not interrupt another answer you are already reviewing.
Once all corrections have been viewed, **Round reviewed** shows correct,
to-revisit and submitted counts. Failed checks have a distinct retry state.
The sidebar remains available throughout. Reopening restores unseen feedback in
the selected direction ahead of never-opened prepared stock; an explicit new
round and an already-started writing round retain priority. Results never replace
what you are typing.

Sentence translation, dictation, ordering and comprehension use the same
dictionary-first word selection for new material. Their writers receive
lexical entries without the original subtitle or lookup note. Each exercise
supplies its own situation. Subtitle lookup still uses the original scene to
resolve the word’s meaning.

Practise saved vocabulary and write correct Dutch across
home, shopping, work, travel, food, appointments, social life, hobbies and public
life. Saved words are the **learning targets**, not a whitelist: the generator
freely adds ordinary supporting vocabulary for natural meaningful sentences.
Captured inflections are adapted to different persons and tenses, conditionals,
plurals, adjective endings, comparatives, superlatives and other suitable forms.
Morphology follows the word's actual restrictions; requests never justify an
invented form. Mixed contexts balance variety with areas where mistakes recur.
Specific context selection is also available. Each question has a distinct saved
anchor word. For each extra word allowed by the limit, the writer gets up to five
eligible companions to choose from and uses only those that fit naturally.
Only the words selected for the sentence are assessed. With a small eligible
vocabulary, reduce the round size or enable early review to fill the round.

Generation and a separate quality audit use the configured **Practice**
providers and structured responses. Audits check naturalness, saved senses,
matching bilingual meaning and evidence for each form. Duplicate form tags
count once. If a provider labels a word both **base** and **singular**, only
**singular** goes to review. Where the part of speech is unknown, the writer
chooses the form freely. Lexifluent can swap reversed form labels when every
fragment is present on the other side. The reviewer still checks both
languages, each word and its features. Conflicting singular and plural tags
prevent approval.
The audit also aligns exact phrases across
both sentences, including supporting details outside the saved targets such as
where an action happens or what it applies to. Local checks reject approvals
with missing or invented phrase evidence. Natural paraphrases and split Dutch
constructions can pass. This uses the existing audit request.
Every question has its own required named
audit-response slot, with identifiers bound locally instead of asking the model
to copy them. Overlapping target words cannot merge the verdicts. An incomplete
audit response gets one bounded **audit-only retry** of the same drafts, without
regenerating them or treating missing decisions as approvals. Local defects such
as a form annotation absent from its sentence become specific rejections too;
valid questions in the batch stay approved while only missing questions need
bounded replacement or content repair.
Checked content is cached under the exact source lookups and model/prompt policy.
New translation and dictation rounds use the current audit policy, including
rounds prepared in the background. Previously opened rounds and their feedback
remain available.
Fresh-context slots prefer approved **never-shown** cached content. Already-used
sentences return through the limited due-review slots, rather than bypassing the
variety quota through a full variant pool. Historical variants remain stored with
their answer evidence; new checked contexts are prepared when unused stock for a
selected target is exhausted. Only the source sentence is
shown before submission; there is no translation-reveal shortcut for this mode.

Corrections cover the **whole sentence**, including supporting words, meaning,
negation, word order, spelling, articles, agreement and inflection. Feedback
shows the corrected sentence, its meaning back in the source language, concrete
error spans with explanations, and the practised Dutch forms and English meanings.
The actual mistaken words or phrases in your answer, and the corresponding words
in the **original question**, stand out in bold amber with a warm background and
underline. Hover either text to see its specific
correction and explanation just below the pointer. This reuses saved grammar and
vocabulary evidence, including supporting-word confusions; no hover API call is
made. The green corrected form uses a larger **18 pt** heading, above **12 pt**
explanation text. Duplicate dictionary notes are folded into their contextual
correction, including a word already contained in a fuller corrected phrase.
Distinct grammatical explanations remain available under one corrected-form
heading. Source alignment uses saved bilingual vocabulary spans plus exact
`source_forms` returned inside the existing correction response for grammar and
supporting-word errors. Those spans must occur in the original source sentence
before grading can commit. Existing feedback can reuse its saved target-word and
lexical evidence without regrading. Repeated evidence is highlighted at each
whole-word occurrence. Missing text remains explained in the feedback rather than
falsely marking a valid word; genuinely global errors need no fabricated source
span. Source highlights and hover translations remain hidden on fresh questions.

When a Dutch translation correction identifies a definite article, adjective
ending, or fixed preposition mistake, choose **Practise this grammar…** beside
the feedback to open the corresponding topic in [Grammar practice](#dutch-grammar-practice).

Valid synonyms and natural alternative phrasing are accepted. In English → Dutch,
using a different valid Dutch synonym earns sentence credit but does not certify
recall of the saved lexeme; that word stays eligible for vocabulary review.
English synonyms in Dutch → English can demonstrate comprehension normally.
An exact match with the audited example is graded locally. Other answers
receive per-word assessment. The grader ignores suggested alternatives in
older exercises. Before awarding full credit, a separate request compares
the submitted translation with the source, without seeing the example answer
or the first verdict. It must account for both whole sentences, including
details such as time and place. This uses additional provider quota and can
use the same model. The same check applies when the grader proposes a
correction that differs from the approved translation. An incomplete
alignment gets one review-only retry.

The grader validates the complete response **before** enriching vocabulary or
committing feedback. A malformed or contradictory response receives at most one
repair request with the rejected proposal and the specific validation reason.
For example, an error cannot simultaneously fail a target whose meaning and
tested forms were assessed as correct. The grader must account for every
saved word and its features. If the provider swaps the two audited sentences
exactly, Lexifluent restores the requested answer language. It can also use
the approved pair when every target meaning failed, both feedback fields
repeat the same text, a correction quotes the entire prompt and there are
no vocabulary additions. A copied source
sentence cannot serve as the translation when the audited texts differ.
Persistent disagreement, uncertainty and unresolved provider failures leave
the saved attempt pending for **Retry correction**. They do not lower your
score. New translation corrections record grading policy version 9.

The first typed attempt and its queue entry commit **together before correction
starts**. One application-owned worker corrects queued sentences in submission
order, avoiding a burst of simultaneous requests. SQLite ownership leases prevent
duplicate in-flight checks and recover crashed workers on restart. Failed checks
retain an explicit **Retry correction** action; there is no automatic paid retry
loop, invented failure, or second submitted attempt. Application startup resumes
queued work even before practice is opened. Closing the app preserves unfinished
jobs; opening a new round or explicitly ending a round leaves submitted corrections
eligible to finish. Learning caches replay original submission order if an older
failed correction is retried after later answers. Held Enter and double clicks
cannot submit the next question accidentally. **Report exercise** quarantines a
disputed pair even during correction; a late response cannot restore its grading
influence. Submitted effort and original evidence remain available.

Adaptive selection shares its word/direction FSRS state with vocabulary practice,
while each sentence has its own review state for complete meaning and grammar.
Detailed word/form observations retain a separate diagnostic cache. A global word-order error can
bring the sentence back without failing correctly translated vocabulary. Correct
future-due words do not gain extra scheduled successes merely because a grammar
review repeats them, unless early review was requested. Per-word meaning
failures from shared word reviews, click frequency, practice mistakes and
distinct-video counts influence the same weighted selection as the word quiz. Due words get
priority, with room for new words; mastered future-due targets wait. Observed form
and context errors bias subsequent exercise plans toward weaker areas.

Exact **whole-sentence replays** have a separate, smaller quota: at most one slot
in five when other eligible anchors are available (two in a ten-sentence round).
The remaining questions use the same shared adaptive word selection, revisiting
weak vocabulary in varied contexts as well as introducing new words. A new round
does not require entirely unseen vocabulary. When the eligible pool is small,
additional due sentence reviews can fill the requested length without inventing
unavailable targets or making unnecessary generation calls. Review sentences also
honour the configured target-word count and life-context filter.

Fresh generation receives up to three previously shown **reference pairs** for
each selected anchor word, including examples where it was a companion target.
The generator and existing independent audit reject near-copies or minor word
swaps instead of a fresh use of the concept. Typed answers, grading results and
private video metadata are excluded from these novelty examples. Approved unused
stock still takes priority and stays cached; this does not invalidate paid content.
The updated mix applies when preparing a new round; in-progress answers retain
their saved questions and history.

**Progress → Sentences** shows a **partial sentence score** alongside whole-sentence
accuracy. Partial credit is also visible on each corrected answer, in the new
**Sentences** history table, and in the round and life-context tables. Its daily
chart has separate series for English → Dutch and Dutch → English, with the
average score and checked-answer count available on hover.

The partial score measures how much of your wording survives its **minimal
correction**, across the entire answer including supporting words. One changed
word in ten earns 90%, even when the full sentence is not yet correct. Missing
words, extra words, spelling/inflection changes and word-order edits reduce the
score. Accepted synonyms or paraphrases earn full credit because the comparison
uses your own accepted correction, rather than requiring the stored example.
Capitalization, harmless sentence punctuation and extra spaces follow the same
normalization as grading.

The deterministic calculation is `100 × (1 − d / max(n, m))`, where `d` is the
minimum number of word insertions, deletions and substitutions, and `n`/`m` are
the answer/correction word counts. RapidFuzz calculates this normalized
[Levenshtein similarity](https://rapidfuzz.github.io/RapidFuzz/Usage/distance/Levenshtein.html).
This is a word-edit progress measure: a short meaning-changing error can still
receive a high partial score, while whole-sentence correctness records the
meaning error. Daily, overall, context and round averages give each graded
sentence equal weight. Pending, uncertain and reported answers are excluded;
missing observations appear as **—**, not invented zero scores or empty days.
Existing saved answers receive scores immediately from their immutable answer
and correction text, without migration, regrading, or additional API usage.
Scores are derived rather than stored in a second mutable metrics cache.

The page also contains whole-sentence accuracy and checked-sentence charts,
saved-word exposure/meaning/form/target-use counts and due dates, grammatical-form
accuracy, life-context accuracy, detailed mistakes and round history. Unassessable
forms are excluded from denominators. For an exact model answer, writing in the
reference language earns meaning credit, while adjective-ending production is
assessed when writing in the learning language. Opening Progress or Activity is
read-only and does not generate or expose questions. **Activity** and the calendar add an orange
**Sentences** series, count one submission per translated sentence and include all
its distinct saved targets. A submitted answer quiets the shared reminder even
when correction is pending, preserving the 24-hour spacing rule.

Fifteen relational tables share the existing SQLite catalog: `sentence_questions`,
`sentence_question_words`, `sentence_sessions`, `sentence_presentations`,
`sentence_assessments`, `sentence_forms`, `sentence_errors`, `sentence_error_words`,
rebuildable `sentence_states` and `sentence_question_states`, plus durable
`sentence_checks`, `sentence_drafts`, `sentence_feedback_views`, and the ordered
standby-plan tables `sentence_stock` and `sentence_stock_questions`. Foreign keys link
targets to their original vocabulary lookups and captured-video context. Immutable
bilingual snapshots, quality verdicts, first-display/submission/grading timestamps,
elapsed time, exact model/prompt policy, serialized scheduler parameters and
before/after states/review logs retain the evidence. Correction, normalized word/
form/error assessments and both scheduling levels commit in one transaction.
Reporting rebuilds word states from remaining valid history. NumPy handles
probabilities; Polars derives metrics. Verb and sentence modes share native typed
input and preparation controls; sentences add an asynchronous navigation strategy
while verbs retain their existing correction/continue flow.

Run the deterministic sentence and native integration checks without API calls:

```powershell
python -m unittest tests.test_sentence_practice tests.test_sentence_grading tests.test_sentence_scores tests.test_sentence_variety tests.test_sentence_queue tests.test_sentence_review tests.test_library_sentences tests.test_library_verbs tests.test_practice_activity tests.test_practice_reminders -v
```

### Word Capture Verification

The regular tests cover Unicode token spans, repeated events and video counts,
contextual cache isolation, leases, retries, nonblocking saves, shutdown draining,
structured response validation, and the Vocabulary tab. Run the
opt-in real-mpv test with synthetic media and a fake translation provider:

```powershell
$env:LEXIFLUENT_TEST_MPV = "1"
python -m unittest tests.test_vocabulary_mpv -v
```

It validates actual Lua rendering, hover and clicks on formatted learning
cues, double-click capture,
outside-click rejection, resizing, fullscreen, seeking, subtitle visibility keys,
IPC acknowledgements, SQLite writes, and restoration of native subtitles.
It also holds translations open to verify independent pending rows and checks
that completed glosses retain their counts and share a color with the selected
and matching reference words. The timing checks cover a paused cue, a subtitle
gap, and a switch to another cue before and after the six-second minimum.
Windows named-pipe access must be available
to both test processes. The transport uses overlapped reads/writes so replies
and seeks remain responsive even while a paused player emits no events.

### Dutch Grammar Practice

Open **Practice → Sentences → Grammar practice** in a Dutch learning catalog.
You can start with the built-in exercises before saving vocabulary or submitting
a translation. **Round options** lets you mix topics or focus on definite
articles, adjective endings, or fixed prepositions. Set a maximum of 1–20 gaps.
The round can be shorter when fewer gaps are eligible. Choose **Resume round**
after selecting a topic to return to its saved prompt and draft, or **New round**
to replace that topic's round. Mixed and focused rounds can be paused separately.

Type the missing form and press Enter. Feedback shows the completed Dutch
sentence, a brief explanation and the gap's next FSRS review date. The selector
rotates examples, favors due reviews and uses recurring mistakes from recent
Dutch translation corrections to prioritize topics and known expressions such
as *wachten op*. The shortcut in sentence feedback opens that topic and starts
with the matching expression when preparing a new round. Use **Practice early**
when caught up, or opt into early reviews in the round settings.

**Tracking → Progress → Grammar practice** shows answers, accuracy, new
exercises and reviews due by topic. The mode also appears in **Full practice**,
the daily completion markers, Overall progress, and the Activity calendar.

### Word Order and Phrase and Clause Order

**Practice → Sentences → Word order** uses short blocks for the position of
individual words and short phrases. It carries over Sentence builder's
existing rounds, drafts and history. **Phrase and clause order** instead uses
four to seven intact multiword units, such as a subject phrase, a time phrase or
a whole subordinate clause. It practises larger sentence structures, including
fronted clauses, embedded clauses and coordination.

The generator requests 5–10 solution tiles for Word order and 4–7 for
Phrase and clause order, plus exactly the selected number of extra blocks.
The reference text must translate the sentence. Newly generated exercises
are rejected locally if the translation just copies the original, even
with different case or punctuation. German clauses with *weil*, *obwohl*
or *sodass* also need a comma in the sentence. German phrase rounds check
for an article left on the previous tile, as in *Heute weht ein | starker Wind*.
The independent solver knows
how many blocks to leave out and must identify the distractors itself.
Both modes check the shuffled
blocks independently before saving. From 0.8.30, new rounds in both modes
skip questions prepared under the older review rules. Rounds already in
progress and recorded scores keep their original answers and grading.

Read the reference-language prompt, then click the learning-language blocks in order. Drag a block
before or after another, or click to return it to the bank. With the keyboard,
press Space on a block to move it between lists and Ctrl+Left or Ctrl+Right to
reorder a selected block. Blocks stay lowercase while you solve, and the
correction shows the original capitalization. Each mode has its own **Round
options**, drafts, standby and progress. Options include round length, extra
blocks and early vocabulary review.

When you request one to three distractors, the writer can supply one spare
to replace a duplicate. The exercise still has exactly the requested number.
A malformed draft can get a focused repair for the same word and pattern
within the round’s existing limit of two draft attempts per requested item.

An independent solver reconstructs the sentence from shuffled block text
without seeing the writer’s order. Each question has a separate response
slot restricted to its own bank and the required number of blocks.
Lexifluent maps the returned text to block IDs locally. The solver must
reproduce the writer’s full sentence before another request checks grammar
and aligns the two languages. That check costs additional provider quota.
Each proposed alternative needs its own approval. If another set of blocks
also works, the exercise is ambiguous and gets rejected. Every accepted
order must use each required block exactly once. **Check answer** grades
locally. For a wrong
answer, the dark, color-outlined blocks move along curved paths within **Your
sentence**, starting in your submitted order. Extra blocks move out and
missing blocks slide in. Replay the movement or scrub through it with the
slider. Select **Arrow diagram** to compare the two orders with colored arrows.
Feedback explains the construction and why each selected
extra block is unsuitable. The shared read-aloud controls can play the displayed
model sentence after checking.

New questions use the Word quiz's English-to-Dutch vocabulary selector, including
its review dates and error weights. If the round length changes, both modes reuse
eligible, unseen questions that match the other settings before generating the
missing questions. Previous progress is shown when the previous round is resumed.
Results track word order separately and make
difficult constructions more likely in later rounds. The two mode tabs under
**Tracking → Progress** show exact accuracy, partial credit based on the longest
correctly ordered block sequence, and results by construction. Each submission
counts toward Activity and the practice reminder. The same preparer serves a
standby round and Full Practice.

### Reading And Listening Comprehension

Choose **Practice → Passages → Reading comprehension** or **Listening comprehension**
(**Leesbegrip** or **Luisterbegrip** in Dutch). Passages, questions, answers,
explanations and writing corrections use the learning language. The controls
follow the library language. Both modes use the **Practice** provider order.

**Round options** (**Ronde-opties** in Dutch) shows the question mix for the
displayed round above the settings for the next text. A resumed round keeps its
original questions and submitted answers. Select **Prepare new text** to apply
the settings to a new round. Each mode has its own settings:

- Text type: varied, story, explicitly fictional news article, or reflective essay.
- Language level: A1, A2, B1, B2 (default), or C1.
- Paragraphs: 2–10, with 5 by default. A1 aims for 15–30 words per paragraph,
  A2 for 25–45, and B1 through C1 for 45–85.
- Choose 0–20 multiple-choice questions (default 2), each with four answer choices.
- Choose 0–15 open questions (default 1), answered in the learning language. The combined total must be 1–30.
- Maximum words from your vocabulary: 0–20 (default 8). With a maximum of 5,
  the writer receives up to 25 eligible candidates and can use any 0–5 that fit.
- Optional early review. Luisterbegrip's **Stem** selector and **Stemmen instellen…** sit beside its playback controls and apply to the current passage.

A1 uses short sentences about everyday situations and questions about explicit
details. A2 adds simple sequencing and reasons. Independent review checks whether
the passage and questions suit the selected beginner level. Select **Prepare new
text** in **Round options** to start a passage at the new level.

The requested counts are exact. Each question has a required slot for its
type, including during repairs. The writer first creates one passage, then
writes up to three questions per request. A default round takes two writing
requests before review. Five multiple-choice and three open questions take
four. A timeout or rate limit during writing preserves the passage and
saved questions. A malformed batch gets one retry. If only question five
cites a nonexistent sentence, Lexifluent saves four and six and requests
five again. Retrying with the same options and provider configuration fills
only empty slots, even after restart.
The draft stays unavailable for practice until the entire set passes review.
The writer cites sentence numbers and Lexifluent copies the original
text into the evidence. Optional vocabulary tags without matching
forms in the text are dropped. Lexifluent shuffles the supported choice among
three distractors and flags answers that stand out by length. A repeated
prompt or the same answer tied to the same supporting sentence triggers
repair of the later question. The other questions stay in place.

Independent review has a required response slot for each question. It solves every choice
question without the proposed answer key, checking that exactly one option is
supported and the other plausible answers are wrong for a concrete reason.
It flags open questions whose scoring criteria demand an unrequested detail,
repeat a given fact or would deny the example answer full credit. For
example, asking which object someone used should not require restating
why they used it. From 0.8.30, fresh rounds use the new review rules. A
partly written passage from the previous policy can finish under the new
review. Existing sessions and recorded grades retain their original rubric.
Questions cover detail, inference, cause, argument, tone and reference; weak
question skills help guide future composition. Every question retains exact
supporting quotes and paragraph references. Evidence and counts are checked
locally as well. A bad quote or an answer revealed by another question triggers
a focused repair and a fresh review of the entire set. If a question is valid
but only mentions a tagged word, review removes that tag without changing the
question or recording a vocabulary assessment for it.
Preparation can try up to three drafts, with one focused question repair per
draft. Replacements retain the selected level, genre, paragraph count and
question mix. After an unsuccessful beginner draft, the next one has no saved
vocabulary requirement. The final attempt can also omit saved words at higher
levels. An incomplete audit is retried once on the same draft. If it remains
incomplete, **Try again** rechecks the saved text and **Resume previous round**
returns to the earlier round when one is available.
This is a quality safeguard, not a guarantee that an LLM can never make a mistake;
**Tekst of vraag melden** excludes a problematic passage from scores and shared
review while preserving actual submitted activity.

The shared FSRS/error-weighted word selector proposes up to five eligible
candidates per allowed target, capped at 50 candidates per passage. The writer
chooses those that fit the requested level and records the forms actually used.
The writer uses recent approved titles to vary the context. Reading and
listening do not deliberately reuse a passage already exposed in either mode.
Multiple-choice answers contribute to passage comprehension scores. Open answers
can contribute a word review when the response demonstrates a specific word's
meaning. Real lexical mistakes
in an open answer independently verify and add both the intended dictionary
concept and any genuine inappropriate learning-language word with its own correct reference-language
meaning. These receive the same shared failed word review as a wrong word-quiz
answer. Verified compounds enter the existing component-discovery pipeline.

Choice answers are graded locally. Open answers are saved first and corrected in
the application's durable background queue, so you can continue immediately.
Partial comprehension is the proportion of fixed content criteria met; accurate
paraphrases are accepted and grammar is tracked separately. A 50% content answer
therefore shows real progress even when the whole answer is not yet correct.
The grader must return the exact rubric keys and the selected word IDs.
An incomplete or malformed assessment gets one repair attempt. An explicitly
uncertain assessment stays pending for the learner to retry.
Pending or failed corrections have no fabricated zero score. If the grader
repeats an incomplete answer unchanged, feedback shows the reviewed example
instead. A language failure with no recorded error or verified vocabulary
correction is excluded from writing accuracy. Corrections retain localized
hover annotations, rubric points, explanations and supporting evidence.
Independent dictionary-check failures retain the semantic
grade proposal, so retrying does not repeat the completed grading request.

The question list in sentence translation, dictation, verb practice and reading
and listening comprehension adjusts to the rendered numbers and status symbols,
including bold unseen feedback, and reserves space for the scrollbar.
The narrow rail shows unanswered, queued, checking, failed, correct/wrong and
unseen-correction states. Revisit earlier questions without changing submitted
answers. After the last submission, unseen corrections are offered first; clicking
through an old correction walks the next question rather than skipping to the end.
Unsubmitted drafts and review positions survive closing the window.

Leesbegrip displays the passage alongside independently scrolling questions.
Luisterbegrip uses the same local speech strategies and presets as dictation,
preparing both normal and slower clips for **one selected narrator at a time**.
Select **Voice** in the Practice header to hear the **same passage** through a different
preset without starting a new round or losing a draft. Cached voices switch
directly. Choosing an uncached voice starts preparation and shows progress,
then plays from the current fragment. The selected voice is saved for all
practice modes. **Configure voices…** in the same header opens the preset editor.
Saving new sound parameters refreshes that voice's recordings.
Obsolete or cancelled voice jobs cannot change the new selection or its status.
Paragraph navigation, replay, restart and stop do not generate new text. Bounded
fragments preserve every word and avoid an oversized expressive-speech job.
The transcript stays absent from the browser until all answers are submitted and
you explicitly choose **Transcript bekijken**. Feedback is also withheld until
then so an early explanation cannot reveal a later answer. Navigating away stops
narration. When a passage opens with missing recordings, preparation starts in
the background. Pressing Listen during that work queues playback on the same
job. Audio recovery uses the existing passage and keeps your current draft.

Preparation uses the existing two-worker scheduler and per-destination leases,
keeping one unexposed spare after answering begins. If the passage settings
change, it can warm a matching round while the previous one remains resumable.
The app saves generated text before auditing it and approved text before preparing
speech. After a network failure, restart, narrator change or missing WAV, the app
can resume at the unfinished stage. Reading text becomes usable while its optional read-aloud clips prepare
separately. Changing a narrator reuses approved content. Actual question exposure, answers, feedback consultation,
word assessments and played fragments have separate relational records.
Shared text-pool reservation is serialized across the two comprehension modes;
speech synthesis occurs after that reservation, allowing reading to prepare while
a listening passage's narrator is still rendering.

**Tracking → Progress → Leesbegrip / Luisterbegrip** shows partial comprehension
trends, graded questions per day, whole-answer results, open-answer language
accuracy, skills, shared vocabulary evidence, confusions and round history.
**Activity**, its calendar, streaks and reminders count each submitted question
once, including pending corrections; replaying a recording adds no answer credit.

```powershell
python -m unittest tests.test_comprehension tests.test_comprehension_writing tests.test_library_comprehension -v
```

### Listening Practice

Choose **Practice → Dictation** (**Dutch dictation** for Dutch). A prepared round
opens on its first question and plays speech in your learning language. Type the
complete sentence, then press Enter or **Submit & next**. The spoken sentence,
saved-word clues and reference translation are concealed until feedback. Submission
uses the existing durable asynchronous correction queue: you can continue with
the next question, return through the question rail, and review unseen feedback
after finishing. Closing practice preserves unfinished drafts and queued work.
The main Submit/Next controls stay visible while question content and long
corrections scroll, including in the other typed practice modes.

**Listen again** (`Alt+P`) replays the cached recording; **Listen slowly**
(`Alt+L`) uses separately synthesized slower speech without lowering its pitch.
**Stop**, changing question, leaving the page or closing practice stops playback.
Hover a highlighted transcription mistake to see the spoken word or phrase
and its meaning in the pair's reference language. The full spoken sentence
appears in green with its translation below.
Hover meanings reuse saved bilingual evidence. When a phrase has no saved
equivalent, feedback looks it up in the background and caches it for review.
Round options control the actual sentence count (1–50, default 3), maximum saved
targets per sentence (1–3, default 2), life context and early practice. As with
translation, the anchor is required and the writer chooses suitable companions.

Sentence construction and independent quality review use the same configured
practice model as translation exercises (default `gpt-6-luna`, medium reasoning).
Saved vocabulary supplies adaptive learning targets, rather than a restrictive
list of permissible words. Subjects, tenses and other inflections vary, and
ordinary supporting vocabulary is included naturally. Dictation uses its own
per-word transcription cards, with weak-word weighting and a bounded
exact-sentence review quota. Correctly heard targets retain credit when an
unrelated supporting word is missed. Its sentence, form and context history
supports future dictation practice.

Dictation grading is local and deterministic against the **actual spoken
script**, so it needs no correction-model request. Its bounded local correction
worker runs separately from the single translation API lane, so an earlier
slow translation cannot delay listening feedback. Both lanes recover submitted
work on application startup. Capitalization, sentence
punctuation and extra whitespace are ignored. Spelling, missing/extra words and
word order count; a synonym can be a good translation but is not the word spoken.
Word-level edit similarity gives partial credit even when the complete sentence
is wrong. The reference translation comes from the already audited bilingual pair.
Saved-target credit measures transcription and updates dictation review dates.
The local grader does not guess new dictionary entries for unknown misheard words. Failed
dictations then enter the separate cached vocabulary-enrichment lane described
above, which can verify and import genuine intended/confused dictionary words
without delaying feedback or rerunning the local grade. These discoveries enter
Vocabulary without meaning-review credit.

The cached **Qwen3-TTS-12Hz-1.7B-VoiceDesign** checkpoint was investigated, but
Dutch is absent from its [official supported language list](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign).
The default engine is [Piper](https://github.com/OHF-Voice/piper1-gpl), with the
[Dutch Netherlands Ronnie voice](https://huggingface.co/rhasspy/piper-voices/blob/main/nl/nl_NL/ronnie/medium/MODEL_CARD),
for Dutch and pinned voices for 26 other languages, including English, French,
German, Italian, Polish, Portuguese, Spanish, and Mandarin. Speech runs on the
CPU, leaving the GPU available for Whisper. The Piper extra pins **1.7.0**. On Windows, uv may install individual
dictionary files as symlinks; eSpeak's native file-size check can treat them as
empty and report `Wrong version of espeak-ng-data ... got 0x0` even when the
package and data versions match. The worker resolves `phondata` itself and uses
the real containing data directory, preserving the complete matching dictionary
set without copying files or reinstalling the voice. Resolving only the package
directory does not resolve these individual file links. Synthesis runs in a hidden, cancellable child process,
loading the voice once per batch, so a native runtime error cannot terminate the
library. Piper needs no reference recording. The additional Zonos engine supports
local reference recordings; neither engine needs a speech server or cloud TTS request.

The first listening preparation downloads the chosen voice into the catalog's
`library/practice-audio/voices/` directory, about **63 MB** for Dutch Ronnie. The upstream
revision is pinned; the weights are checked against the published LFS SHA-256 and
configuration/model card against their published Git blob identities. Later
speech synthesis works offline. Sentence generation still needs the configured
practice API whenever approved unused stock is insufficient.

#### Cloud voice setup

1. Add a named Speechify or Cartesia profile in **AI providers** and click
   **Save**. Accounts can be reused
   across language pairs and their keys are stored in the system credential store.
2. In **Practice → Configure voices…**, add a voice, select its cloud engine and
   API profile, and paste the voice ID from the provider. The voice uses the
   learning language by default. You can specify a supported locale such as
   `es-MX` for Spanish. [Speechify voice and language guide](https://docs.speechify.ai/build/guides/text-to-speech/language-support) ·
   [Cartesia voice library](https://docs.cartesia.ai/api-reference/voices/list)
3. Preview a sentence in the learning language, save, then select that preset
   from the Practice header's **Voice** menu. The active preset is saved per
   language pair. If Piper has no bundled voice for the learning language,
   uncheck its default preset and enable a compatible voice.

Cloud synthesis sends the text to be spoken to the selected provider. You can
keep Piper and Zonos available in the same menu. With both local and cloud
choices enabled, dictation prepares only the selected preset and renders the
other choices when selected. Both speeds are saved as WAVs and can replay
from the cache without another request. Provider quotas follow the account's plan.

#### Voice presets and expression

[![Practice voice editor with Piper and Zonos presets, expression controls, and preview playback](docs/screenshots/practice-voices.png)](docs/screenshots/practice-voices.png)

Open **Configure voices…** in the Practice header, even before a round is ready.
The voice picker expands into free space beside the playback controls and
Full practice. On narrower windows these groups move onto separate rows.
Speech status takes up space only while a message is visible.
Presets have names, enable checkboxes, duplication, removal and ordering controls.
Enable the voices you want to compare, then select one from the shared **Voice**
menu. In dictation and listening comprehension, switching voices replays the
current sentence or passage fragment. **Listen slowly** uses the same preset's
slower take. The first enabled preset supplies the initial choice and the fallback
if the selected preset is removed or disabled. At least one preset must remain enabled.

Piper is initially enabled. Two editable Zonos starters, **Zonos · clear** and
**Zonos · conversational**, are initially unchecked. Select a preset to edit its
engine, speaker, pace and volume. For Zonos the editor exposes all **27 published
speaker presets** and **65 steering directions**, grouped into character, pitch,
accents, voice texture, recording character, delivery, expressiveness, hesitation,
mood/clarity, emotions and emphasis. Strength sliders have synchronized percentage
entries (including fractional percentages), plain-language poles and individual/group neutral resets.
**Overall expression** scales the complete mix without erasing its individual
sliders, independently from speaking pace and playback volume. Zero removes the
style adjustments; 100% applies the full mix. The published per-direction doses
are starting points, and combining many strong directions can make the model skip
words or run without reaching its end token. Try 25–50% overall expression and
preview both speeds if a mix becomes unstable. Quick starting
styles include Neutral, Clear, Conversational, Lively, Calm and Whisper; these
replace expression settings while retaining the selected speaker. Advanced controls
include speaker guidance, output headroom and a reproducible variation seed, plus
**New variation**. Only controls supported by the pinned model bundle are exposed;
it has no temporal steering-release metadata, so release/fade controls are omitted.

**Preview** and **Preview slowly** audition a separate editable sample;
they never reveal the hidden question or count as practice. Previews are cached
by text and audible settings. You can keep adjusting settings during generation;
a completed take plays only if it still matches the visible settings. **Save**
persists the set; **Cancel** discards unsaved preset edits. Closing the dialog stops
its audio and cancels its owned preparation. Optional local reference audio can
replace a built-in speaker, enabling a Dutch reference voice without uploading it.
Use a clean, single-speaker recording; FFmpeg must be available for decoding it.
The **Reference speaker** dropdown labels the reference recording's language.
For a natural accent, choose a speaker or recording in the learning language.
For Dutch, a local Dutch recording or **Piper · Dutch Ronnie** supplies a native
voice. Choosing a local reference recording
disables the built-in speaker selector until the reference field is cleared.
Reference content is hashed, so replacing a file changes that preset's audio identity.

#### Shared ZONOS3-Mini installation

[ZONOS3-Mini](https://github.com/Zyphra/ZONOS3-Mini) is an optional local engine.
The native runtime is MIT-licensed and the published model is Apache-2.0-licensed.
The integration uses the full native ggml implementation, since the separate HF
Python wrapper does not expose the published steering controls. **Install / repair
Zonos** builds the official pinned source locally and verifies each downloaded
model/voice file against its upstream LFS SHA-256 or Git blob identity. There is
no third-party executable download. Installation is optional and does not add
build tools to ordinary library startup dependencies.

On Windows, building needs Visual Studio 2022 C++ Build Tools and Rust/Cargo.
The installer prepares CMake, Ninja and the Hugging Face download client in the
managed environment. The compiled CPU runtime subsequently runs without a Python
speech environment and leaves the GPU available for Whisper. Source revision
`96d9e0ec1e39083ed336ac78f24e3dbc93721c0f` and model revision
`d2d142a86b1e6aeb4252679673c86ecd86177bf8` pin the executable recipe, voices and
control catalogue together. The selected inference files are the quantized
backbone, decoder, speaker encoder and steering bundle, plus published voice assets.
The 86 verified inference/voice files occupy about **1.10 GiB**; the compiled
executable is about 18 MB, with source and build files using additional space.

Everything reusable lives under the **user cache**, independently from this checkout:

- `~/.cache/zonos3-mini/source/` and `build/`: official source and compiled runtime;
  on Windows the executable is `build/Release/zonos3-cli.exe`.
- `~/.cache/huggingface/hub/models--Zyphra--ZONOS3-Mini/`: pinned model/voice files
  in the standard HF cache, available to other applications.
- `~/.cache/zonos3-mini/install.json`: runtime location and canonical model paths
  for other apps; native workers use real blob paths rather than Windows file links.
- `~/.cache/zonos3-mini/previews/`: reusable sample recordings.

**Open shared model folder** opens the install location. Installation is also
available from the managed Python:

```powershell
.\.venv\Scripts\python.exe -m lexifluent.zonos_install
```

Normal and slow WAVs for the selected voice are prepared before a listening round
is published as ready, including its single bounded background standby. When all
enabled presets use local engines, dictation also prepares the other enabled voices.
Approved text survives
speech-download or synthesis failures and is reused on retry. Recordings are
content-addressed by exact spoken text and all audible settings under
`<output root>/library/practice-audio/sentences/`; opaque filenames do not reveal
the script. Files are atomically published and hash-checked before playback.
Deleted or damaged audio is repaired in a background worker without losing the
current draft or generating another sentence. An interactive retry prepares only
the selected voice and current question, so an unrelated experimental voice cannot
block playback. Saving voice configuration schedules preparation for the current
round. Switching voice or question while a
failed render finishes honours the latest playback request.
Adding or adjusting voices warms the current round's existing sentences and the
bounded standby round. It does not request replacement exercises. Renaming or
reordering presets reuses their audio, as do distinct preset labels with identical
settings. Disabled presets incur no preparation. Shared cache ownership prevents
foreground recovery and background readiness from rendering the same missing audio
concurrently. Strong or unusual styles may need a milder setting if the model
cannot finish a recording; the answer and approved text remain saved.
Normal and slow speech must both finish before that question's voice is marked
ready. A successful native process exit that reports no speech end token is
rejected, and the UI identifies the preset and affected speed with a suggestion
to lower Overall expression. Truncated/runaway recordings are never published as
ready audio. Equivalent audible mixes share their content identity: for example,
halving each slider reuses the same audio as setting Overall expression to 50%.

**Progress → Listening** shows partial transcription scores, whole-sentence
accuracy, daily trends, saved targets, forms, contexts, mistakes and rounds.
It also shows pre-answer listen/slow-listen counts for checked answers and
accuracy after one normal listen. `listening_assets` stores each recording recipe
and its voice/settings/hash provenance once; `listening_audio` links immutable
`sentence_questions` to those shared assets, so repairing a recording updates all
its question references together, retaining multiple profiles per question and
old profiles for historical events. `listening_plays` relates
timestamped playback starts to `sentence_presentations`, retaining whether
each occurred before answering and the exact recording actually played. Listening is a distinct `dictation` sentence skill;
the transactional schema upgrade preserves existing translations, drafts, queued
corrections and foreign keys. Metrics are derived from events. Only submitting an
answer contributes to daily reminders, seven-day bars and calendar activity;
preparation and replay do not inflate effort. Dictation and translation use
independent word review priorities.

```powershell
python -m unittest tests.test_listening tests.test_listening_voices tests.test_library_listening tests.test_practice_ready -v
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
| `--out-dir DIR` | `~/Videos/yt-whisper-subs` | Base for media, subtitles, chapters, metadata, logs, and library state. You can also pass a matching catalog or standalone run directory directly. |
| `--language LANGUAGE` | `nl` | Whisper language code, or `auto`. |
| `--reference-language CODE` | Automatic English for Dutch | Set a reference language for an explicit `--language`. OpenAI translates subtitle text. Whisper audio translation supports English output. |
| `--task transcribe|translate` | `transcribe` | Primary Whisper task. |

For example, `python lexifluent_cli.py VIDEO_URL --language es --reference-language fr --chapters`
uses the Spanish–French catalog under `language-pairs/es-fr`. Add the same pair
from the desktop selector to open that catalog. To pass an additional pair's
directory directly, supply both language flags with matching codes. The
Dutch–English catalog uses the base directory.

Non-Dutch transcriptions without a reference language and all primary Whisper
translations use `standalone/<language>-<task>/` under the base directory.
For example, `--language es` uses `standalone/es-transcribe/`, and
`--language auto --task translate` uses `standalone/auto-translate/`. When
passing a standalone run directory directly, use matching language and task
options. Additional pairs and standalone runs keep the sidecars for external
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
| `--video-resolution HEIGHT` | `1080` | Try this height, next lower preset, higher, then remaining lower; choices: `0` (best available), `360`, `480`, `720`, `1080`, `1440`, `2160`, `4320`. |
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

## Software Engineering Decisions

### Desktop and command-line launchers

The package entry point and `lexifluent.pyw` start the installed desktop app
through `library_bootstrap.py`. The desktop app uses `lexifluent_cli.py` to run
subtitle jobs from its scratch directory. The CLI delegates the pipeline to
separate modules for media, subtitle processing, translation, and playback.

The split is intentionally responsibility-oriented:

- `cli.py` owns argument parsing.
- `opts.py` owns option-derived policy decisions.
- `cfg.py` is the single source of truth for defaults.
- `proc.py` owns subprocess execution, stdio setup, tool checks, CUDA probing,
  and the script-local `.venv`.
- `runlog.py` owns timestamped run logging.
- `youtube.py` owns YouTube ID extraction, cache lookup, migration, and yt-dlp
  downloads.
- `media.py` owns local video paths and audio extraction.
- `whisper_local.py` owns Whisper execution and model-cache validation.
- `whisper_gaps.py` owns bounded uncovered-audio retries, confidence filtering,
  and insertion without replacing existing speech.
- `transcription_review.py` owns conservative primary word/punctuation/case
  proposals, local edit limits, independent verification and resumable auditing.
- `transcription_audio.py` checks specific subtitle hypotheses against short
  local Whisper decodes with surrounding words as anchors.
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
- `output_lock.py` owns OS-enforced output-root ownership for library instances
  and pipeline writers.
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
| `lexifluent.youtube` | Exact YouTube ID cache lookup, yield migration, and yt-dlp invocation. |
| `lexifluent.media` | Local video path validation and ffmpeg audio extraction. |
| `lexifluent.whisper_local` | Whisper CLI execution and model-cache cleanup. |
| `lexifluent.srt` | `SubtitleCue`, SRT parsing/rendering, file-yield validation, cue compaction, and gap extension. |
| `lexifluent.openai_client` | `.env` loading, Responses API requests, retries, response text extraction, JSON cleanup, and shared usage reporting. |
| `lexifluent.openai_translate` | `OpenAISrtTranslator`, chunk objects, checkpoint persistence, prompts, repair requests, validation, and English SRT rendering. |
| `lexifluent.transcription_review` | Sparse primary word/punctuation/case correction, exact-span edits, verification, original-source audit and batch checkpoints. |
| `lexifluent.transcription_audio` | Short local audio retries and confident matching of proposed words in their cue. |
| `lexifluent.whisper_gaps` | Bounded internal audio-gap retries with the same Whisper policy, confidence filtering and preservation of existing cues. |
| `lexifluent.openai_chapters` | Transcript windowing, stateless bilingual chapter prompting, structured validation/repair, and trusted timestamp mapping. |
| `lexifluent.chapters` | Versioned chapter JSON, validation, atomic persistence, and derived mpv FFmetadata rendering. |
| `lexifluent.subtitle_files` | `SubtitlePair` sidecar/archive hydration, syncing, backups, timing alignment, and finalization. |
| `lexifluent.playback` | ASS secondary subtitles, launch-scoped mpv policy, and thread-safe ownership of the active library player. |
| `lexifluent.mpv_ipc` | Launch-scoped duplex IPC, queued seeks, script messages, paced progress, and EOF handling. |
| `lexifluent.mpv_pipe` | Cancellable overlapped Windows pipe reads/writes without reader/writer stalls. |
| `lexifluent.vocabulary` | Source snapshots, Unicode token spans, occurrence context, and structured word meanings. |
| `lexifluent.vocabulary_db` | Relational click history, context caches, leased requests, and derived word/video counts. |
| `lexifluent.vocabulary_translate` | Strict contextual English glosses through the existing OpenAI client. |
| `lexifluent.vocabulary_accretion`, `vocabulary_accretion_worker` | Batched lexical discovery, exact compound structure checks, independent positive-proposal verification and resumable background execution. |
| `lexifluent.vocabulary_accretion_db`, `vocabulary_accretion_schema` | Cached audit stages, source validity, derived-word provenance, transferred quiz failures and unassessed dictation discoveries. |
| `lexifluent.vocabulary_cleanup` | Reviewed spelling repairs, reversible exclusions, independently retained constituents and retirement of affected cached teaching material. |
| `lexifluent.listening_tts` / `listening_synth` | Verified Dutch voice assets, content-addressed speech cache and isolated batch synthesis. |
| `lexifluent.listening_voices` / `zonos_speech` / `zonos_install` | Named sound presets, full native Zonos steering strategy and shared verified source/model installation. |
| `lexifluent.library_voice_config` / `library_voice_controls` | Native preset management, local previews, calibrated expression sliders and quick starting styles. |
| `lexifluent.listening_grade` / `listening_db` | Local dictation alignment, relational audio provenance and timestamped replay assistance. |
| `lexifluent.library_listening` | Native concealed listening card, normal/slow replay and background audio recovery. |
| `lexifluent.comprehension`, `comprehension_generate`, `comprehension_service` | Grounded long-form Dutch passage contracts, blind independent question audits, shared adaptive vocabulary and checkpointed open grading. |
| `lexifluent.comprehension_schema`, `comprehension_db`, `comprehension_review_db`, `comprehension_stats` | Relational passage stock, immutable answers, partial content credit, lexical evidence and Polars trends. |
| `lexifluent.comprehension_audio`, `library_comprehension_audio` | Cached bounded narration, sequential playback, paragraph navigation and asynchronous speech repair. |
| `lexifluent.library_comprehension`, `library_comprehension_view`, `library_comprehension_controls`, `library_comprehension_progress` | Native reading/listening destinations, concealed transcripts, mixed questions, review rail, options and analytics. |
| `lexifluent.correction_queue`, `library_checks` | Shared durable leases and independent correction lanes for verb transformations, remote translation, local dictation and open comprehension. |
| `lexifluent.library_queued_writing`, `written_review_db` | Shared submit-and-advance flow, correction sidebar, saved drafts and unread review for verb transformations, translations and dictation. |
| `lexifluent.vocabulary_worker` | Independent durable-save and translation lanes with restart recovery. |
| `lexifluent.vocabulary_playback` | Launch-bound word selection validation and Lua/SQLite acknowledgements. |
| `lexifluent.library_vocabulary` | Native searchable vocabulary, grouping, complete occurrence history, and replay. |
| `lexifluent.playback_progress` | Typed playback updates, configurable watched policy, worker-signal encoding that preserves completion, and observed-position fraction math. |
| `lexifluent.pipeline` | `PipelineRunner`, yield directory/path objects, skip logic, generation routing, and playback handoff. |
| `lexifluent.pipeline_progress` | Opt-in structured phase protocol, stage weights, overall progress math, and yt-dlp/Whisper percentage recognition. |
| `lexifluent.library_pipeline` | Controlled CLI pipeline launch, process-tree pause/resume, trace forwarding, and durable progress checkpointing. |
| `lexifluent.app` | Top-level CLI, logging, error handling, and pipeline wiring. |
| `lexifluent.library_types` | Compositional channel, video metadata, local media, playback, and catalog records. |
| `lexifluent.i18n`, `library_locale` | Gettext interface catalogs, named/plural messages, locale formatting and native Qt translations. |
| `lexifluent.library_practice_labels` | Localized presentation of stable practice status and grammar/error codes. |
| `tools/update_translations.py`, `lexifluent/locales/` | Extracted English message template, editable translations, validation and compiled runtime catalogs. |
| `lexifluent.library_db` | Thread-safe SQLite subscriptions, complete-snapshot retention, metadata, settings, local downloads, and playback state. |
| `lexifluent.library_schema` | Startup catalog tables, indexes, and schema changes. |
| `lexifluent.legacy_roles` | One-time upgrade of Dutch–English-named fields, directions, settings and ledger tasks to language roles. |
| `lexifluent.library_backup` | Verified online catalog snapshots, ten-file rotation, partial cleanup, and an independent cancellable startup worker. |
| `lexifluent.library_media_db` | Individual video additions, batched local-file reconciliation and durable sidecar metadata updates. |
| `lexifluent.library_job_db` | SQLite queue, ownership, progress checkpoints, and retry deadlines for library pipelines. |
| `lexifluent.yield_files` | Atomic staged yield replacement and durable dependency-marker paths. |
| `lexifluent.output_lock` | Nonblocking OS locks for a single library instance and shared CLI/GUI pipeline writes. |
| `lexifluent.library_artifacts` | On-demand metadata sidecars and file-stamped SRT-health/parsed-chapter caches for I/O-free Qt painting. |
| `lexifluent.library_feed` | Bounded adaptive yt-dlp Videos/Streams discovery, Atom timestamps, and full metadata lookup. |
| `lexifluent.library_service` | Local scanning, retention policy, bounded metadata hydration, channel checks, safe auto-download, and playback orchestration. |
| `lexifluent.library_channel_service` | Bounded channel-snapshot merging, live transitions, and automatic-download eligibility. |
| `lexifluent.library_channels` | Sidebar subscription presentation and transient per-channel check animation. |
| `lexifluent.library_notifications` | Pinned-discovery aggregation, reminder scheduling, and tray balloon actions. |
| `lexifluent.library_balloon` | Shared native balloon, scrollable video list, hover timer, and monitor-aware placement. |
| `lexifluent.library_practice_reminders` | Daily eligibility, persisted snooze deadlines, reminder settings, and the inline practice section. |
| `lexifluent.practice_activity` | Shared submitted-answer/day accounting, zero-filled rolling week, and habit streaks. |
| `lexifluent.library_practice_activity` | Shared weekly bar chart and a native calendar with selected-day details. |
| `lexifluent.library_practice_controls` | Round-options popover, answer targets, and guarded mouse/keyboard continuation. |
| `lexifluent.library_practice`, `library_word_quiz` | Top-level direction pages and independent, resumable word-quiz controllers. |
| `lexifluent.grammar_practice`, `grammar_db`, `library_grammar` | Dutch gap selection, independent review cards, and native rounds and topic progress. |
| `lexifluent.practice_tracks`, `practice_stock` | Shared destination identity and ordered relational standby plans without exposure or answer-history side effects. |
| `lexifluent.practice_sequence`, `library_practice_sequence` | Shared Full practice position, pending modes and guided navigation. |
| `lexifluent.library_practice_ready`, `practice_ready` | Four background workers, per-direction leases, live progress, atomic standby consumption and bounded failure backoff. |
| `lexifluent.practice_ai` | Shared strict Responses transport, language-role instructions for every pair, and dedicated practice model policy. |
| `lexifluent.verb_practice`, `verb_syllabus` | Typed transformation contracts, constrained Dutch syllabus and error-aware NumPy selection. |
| `lexifluent.verb_generate`, `verb_service` | Independent linguistic generation/audit, bounded repairs, durable correction orchestration and approved-answer fast path. |
| `lexifluent.verb_schema`, `verb_db`, `verb_stats` | Relational typed history, first-attempt transactions, schedule replay and Polars diagnostics. |
| `lexifluent.sentence_score` | Shared local word-edit partial credit from immutable answer/correction text, including historical answers. |
| `lexifluent.verb_catalog_db`, `verb_vocabulary` | Deduplicated vocabulary-to-verb links, contextual lexical audits and incremental import policy. |
| `lexifluent.library_verbs`, `library_verb_controls`, `library_verb_progress` | Native sentence input/correction, verb options and inspectable learning trends. |
| `lexifluent.library_model` | Indexed sortable Qt table, in-memory channel/search/smart-view proxy, single-pass facets, and completion-aware watched presentation. |
| `lexifluent.library_progress` | Native pipeline and watched progress-bar rendering. |
| `lexifluent.library_layout` | Default, persisted, and resettable table-column and video-inspector geometry. |
| `lexifluent.library_widgets` | Native smart-filter shelf, dialogs, scroll-bounded bilingual chapter inspector, selected-video details, and activity trace. |
| `lexifluent.library_settings` / `lexifluent.library_ai_settings` | Settings and AI providers tabs, including profile editing and the cloud provider guide. |
| `lexifluent.library_ai_routes` / `lexifluent.library_ai_models` | Task orders, inline provider tests and model selection. |
| `lexifluent.ai_health` / `lexifluent.ai_quota` | Recent text request outcomes, adaptive selection, recovery and quota boundaries. |
| `lexifluent.library_resources` / `lexifluent.library_resource_charts` | Native resource dashboard, sortable breakdowns, and usage charts. |
| `lexifluent.resource_storage` / `lexifluent.resource_usage` | Live file inventory and shared daily counters for measured transfers and provider-reported usage. |
| `lexifluent.library_chapter_actions` | GUI chapter generation, live-player seeking, and timestamp-aware playback fallback. |
| `lexifluent.library_window_actions`, `library_window_menus` | Selection, settings, download/repair actions, and translated menu/tray construction. |
| `lexifluent.library_removal_actions` | Selected/filtered scope capture, shared exact-file confirmation, and cleanup worker dispatch. |
| `lexifluent.library_removal` | Locked removal batches, pending/playback protection, durable history, and cancellation-safe reconciliation. |
| `lexifluent.library_yields` | Single-pass exact yield inventory, validated manifests, and non-recursive individual-file removal. |
| `lexifluent.task_cancel` | Qt-independent task controls for cooperative pause/resume, cancellation, and active process hooks. |
| `lexifluent.library_workers` | Background Qt task signalling with pause/resume, per-channel catalog updates, and distinct completion, failure, and cancellation outcomes. |
| `lexifluent.library_video_queue` | Visible duplicate-safe FIFO admission for selected video pipelines above the single worker lane. |
| `lexifluent.library_window_support` | Serialized controllable heavy-work scheduling, recovery UI, independent playback, metadata pacing, tray, and shutdown. |
| `lexifluent.library_theme` | Application palette, Fusion style, shared stylesheet, and font scaling. |
| `lexifluent.library_gui` | Main native window, catalog layout, and widget wiring. |
| `lexifluent.library_workspaces` | Tab routing, lazy loading, and Practice opening feedback and retry. |
| `lexifluent.library_bootstrap` / `library_app` | Interruptible managed Qt runtime bootstrap and desktop entry point. |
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
- `LibraryDb` composes cohesive SQL mixins, retaining one catalog and transaction boundary.

## Future Codex Maintenance Notes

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
7. Keep video and subtitle yields under `~/Videos/yt-whisper-subs` by default.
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
22. Persist new channel placeholders before network discovery, allow multiple
    additions while busy, and serialize their lookups with video work.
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
29. Ignore Shorts in subscriptions and treat absent Videos/Streams tabs as valid
    empty sections; resolve channel identity independently before saving a snapshot.
30. Do not establish the automatic-download baseline from a partial channel
    refresh; surface the warning and retry safely.
31. Keep visible mpv playback independent from the serialized heavy-work lane,
    while retaining live watched progress and pipeline status.
32. A completed stage must correspond to usable durable yields; missing, empty,
    corrupt, and cue-less SRT files remain repairable Issues.
33. Cancel only the active heavy task and its isolated child process tree; do
    not stop independent playback or discard already queued channel work.
34. Remove selected or filtered videos' yields only through exact inspected
    manifests, one non-recursive unlink at a time. Freeze filter matches before
    preview, protect pending work and players in batches, and record completed
    removals before reconciliation; keep catalog rows, dates, and watched progress
    permanently, including after partial cancellation or failure.
35. Derive changing live status from scheduled flat channel listings or an
    explicitly requested full lookup; only an explicit row double-click may
    bypass lookup cooldowns. Keep sidecars for durable metadata rather than
    current stream state.
36. Reconcile external file edits from debounced directory notifications while
    heavy work is idle, without periodic filesystem scans.
37. Persist dependent-yield invalidation before upstream regeneration; keep
    old files unavailable until validated replacements complete.
38. Never overwrite a usable subtitle archive from a damaged sidecar, and
    stage durable replacements so a failed write preserves the previous file.
39. Reuse audio only with successful extraction/validation evidence matching
    the current source and cached audio revisions.
40. Preserve unfinished pipeline jobs through every catalog pruning path and
    recover only work whose process owner is gone.
41. Enforce one native-library instance and one yield writer per output root;
    release write ownership before independent playback.
42. Notify only post-baseline discoveries from currently pinned subscriptions;
    batch all channels before downloads and retain committed results on cancellation.

When changing the project, useful verification commands are:

```powershell
python -m compileall .\lexifluent_cli.py .\lexifluent .\tests
python -m unittest discover -s tests
python -m py_compile .\lexifluent_cli.py
uv run --no-sync python lexifluent_cli.py --help
uv run --no-sync python -m lexifluent --help
uv run --no-sync python lexifluent.pyw --help
```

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
channel additions queued during active video work; per-channel activity feedback and refreshes before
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
one-pass directory inventory, junction rejection, and partial-batch cancellation
and file-error reconciliation; and active process-tree cancellation.
Notification tests cover grouped worker delivery on the GUI thread before
auto-downloads, baseline/archive/repeat suppression, cancellation after commit,
fixed-delay ID deduplication, current pin membership, immediate deactivation,
hidden-only delivery, dismissal and hover timers, exact title navigation,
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
Practice-flow tests cover automatic start/resume, stable answer positions,
double-click and held-key guards, card/answer/keyboard continuation, explanations
and reports, settings-entry isolation, round completion, healthy empty states,
one-round early review, cached opening without variant replenishment, safe
replacement failure, cancellation on close, and no hidden exposures on analytics.
The progress tests additionally cover protocol round trips, opt-in CLI behavior,
phase weighting, tool percentage recognition, GUI-child scoping, and terminal
failure reporting.
Bootstrap tests cover normal managed-GUI exit propagation and Ctrl+C cleanup;
startup checks cover selective archive reads and local scanning after window creation;
native Windows startup tests check actual window visibility and tray restoration
when Qt's visibility state disagrees with Windows;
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
.\.venv\Scripts\python.exe -m unittest tests.test_transcription_review tests.test_openai_translate tests.test_translation_review -v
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
python -c "import argparse; from lexifluent import opts; args=argparse.Namespace(compact_subs='reference', reference_translation_provider='openai', compact_primary_for_openai_translation=True); print(opts.should_compact_subtitles(args, is_reference=False)); print(opts.should_compact_subtitles(args, is_reference=True))"
```

Expected output:

```text
True
False
```

For a real API smoke test, use a tiny SRT and the `.env` file. Keep it tiny to
avoid unnecessary cost.

## Troubleshooting

### Check exercise generation on Cloudflare Workers AI

The live battery generates small, independently checked rounds with synthetic
vocabulary. It covers both word quiz directions, typed recall, Sound alike,
verb transformations and forms, both sentence translation directions,
dictation, word and phrase ordering, and reading and listening comprehension.
It also tests mixed and focused Dutch grammar rounds locally. The battery uses
temporary catalogs and silent audio fixtures for the listening exercises. It
prints the actual number of checked exercises for rounds that can open with
fewer items, and checks the built-in Sound alike recovery without a text request.
Live requests use the quota of the saved Cloudflare profile.

Use the command below from a Linux or Debian WSL checkout with Lexifluent
installed and the saved profile available to the system credential store.

```sh
LEXIFLUENT_LIVE_CLOUDFLARE_DB="$HOME/Videos/yt-whisper-subs/library/catalog.sqlite3" \
  .venv/bin/python -u -m unittest -v tests.test_exercise_generation
```

Set `LEXIFLUENT_LIVE_CLOUDFLARE_DB` to the main `library/catalog.sqlite3` under
your configured output root if it differs. On Windows, set the same variable
with `$env:LEXIFLUENT_LIVE_CLOUDFLARE_DB` and run the test with
`.venv\Scripts\python.exe`. Without this variable, the test suite runs only
the local grammar cases from this battery.

### Windows cannot find uv after installation

Double-click **repair-uv.cmd** in the extracted Lexifluent folder. Close all
terminal windows and reopen Windows Terminal from Start. If necessary, sign
out of Windows and back in. The optional check `uv --version` works in both
PowerShell and Command Prompt.

Starting with 0.7.37, the Windows installer and repair action add the local
uv folder (`%USERPROFILE%\.local\bin`) to the current user's PATH when using
that copy of uv. They preserve existing entries and do not change the system
PATH. If uv is already provided elsewhere, such as by WinGet, they reuse it.

### Windows installation or startup fails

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

### mpv exits with a Windows CPU error

Windows reports `3221225501` (`0xC000001D`) when a program executes an illegal
CPU instruction. An older Intel or AMD PC can run the standard x86_64 build
of mpv. The x86_64-v3 build requires newer instructions, including AVX2.

Quit Lexifluent from the tray. In a Git checkout, run **update.cmd** to get
version 0.7.76 or later. If mpv was skipped in setup, run **install-tools.cmd**
and select **mpv**. This installs the standard build automatically on x86-64
without AVX2. Reopen Lexifluent and play the same downloaded video.

If playback still crashes, the error shows the exact player path. Check the
`mpv.exe` Application Error in Windows Event Viewer for the faulting module.

### Linux installation or startup fails

Open `${XDG_STATE_HOME:-$HOME/.local/state}/lexifluent/logs`. The latest
installer transcript is `install.log`, and the latest failed app launch
is `startup.log`. For a desktop check that leaves your library closed, run
`sh ./launch.sh --check-startup` in the project folder from your graphical
session. If Qt reports a missing library, rerun `sh ./install.sh --install-tools`
or install the equivalent libraries from your distribution. If Qt cannot
connect to the display under WSL, check that WSLg is running and open the
launcher from a WSL terminal.

### The terminal prompt does not return after closing the library window

Closing the main window hides the library in the system tray by default so
scheduled channel checks continue. That is a running application, so a terminal
launcher correctly remains attached. Select the **Quit** power button to the
right of the language pair, choose **lexifluent → Quit**, or use **Quit** from
the tray menu. To make the window's close button exit the app, disable
**Keep checking when the window is closed** in Settings. From a terminal,
**Ctrl+C** is also supported: version `0.2.5` and newer terminate the managed
`pythonw.exe` child, avoid leaving an orphan tray process, and return exit code
`130` to the shell.

### `OPENAI_API_KEY is not set`

Create `.env` beside the script or set the environment variable:

```dotenv
OPENAI_API_KEY=sk-...
```

If using a custom env file:

```powershell
uv run --no-sync python lexifluent_cli.py --openai-env-file C:\path\to\.env <source>
```

### OpenAI returns a model error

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

### Subtitle semantic review still failed for a chunk

This means the final review still had a substantive finding after correction.
Retry the same video normally. Keep the provider, language pair, and source
subtitles the same to reuse checked chunks and resume any separately saved
Workers AI draft from the partial translation file.
The run log under `logs` in the output directory gives each blocked chunk's
local cue numbers and the reviewer's reason.

### OpenAI connection reset or timeout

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

### CUDA is not visible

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

### Whisper prints no transcript lines

In the desktop app, the video row and status bar show Whisper's current work
even before the first window finishes. On a slow CPU, that window can take
minutes. The activity trace records the raw frame, layer, and decoder counts
for diagnosis. The standalone CLI run log reports when a subprocess has been
quiet for a long period, which can occur while CUDA initializes or the model
loads. In the CLI, press Ctrl-C once to terminate a run if the heartbeat
repeats for a long time with no GPU or CPU activity.

### Whisper reports `UnicodeEncodeError`

Whisper prints recognized text while transcribing. The wrapper forces UTF-8 mode
for Python subprocesses so characters outside the Windows console code page do
not abort Whisper before it writes the `.srt` file. Re-run the same command with
the fixed version; if a partial temporary subtitle directory remains under
`subtitles\whisper-*`, it can be ignored because the next run creates a fresh
temporary directory.

### yt-dlp warns about JavaScript runtimes, HTTP 403, or unavailable formats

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

### yt-dlp download output is noisy

The script defaults to:

```text
--download-progress-delta 1
```

Increase it:

```powershell
uv run --no-sync python lexifluent_cli.py --download-progress-delta 5 <source>
```

### A repeated run plays the wrong video

This should not happen for supported YouTube URL shapes because cache lookup is
by exact video ID. If it happens, inspect filenames under:

```text
~/Videos/yt-whisper-subs/videos
```

The final video filename should end with:

```text
VIDEO_ID.mkv
```

Unsupported URL shapes may not yield a video ID, in which case no cache hit is
used.

### Regenerate the reference subtitles only

Avoid `--force` if you do not want to redownload the URL video or rerun
Whisper. Use `--force-reference` instead:

```powershell
uv run --no-sync python lexifluent_cli.py --force-reference "https://www.youtube.com/watch?v=VIDEO_ID"
```

The script should reuse the video and primary subtitles, then regenerate
English with the selected Dutch-to-English provider.

### I want chapters for an existing download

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

### `mpv` does not auto-detect subtitles

The script writes sidecar subtitles beside the video specifically for
auto-detection:

```text
VIDEO_ID.srt
VIDEO_ID.en.srt
```

However, when the script launches `mpv`, it passes subtitle files explicitly and
uses `--sub-auto=no`. That prevents mpv from adding extra auto-detected tracks
on top of the ones the script selected.

### mpv audio plays but no video window appears

Current releases launch mpv with the visible-application child policy. Its
console remains suppressed on Windows, while the video window must appear in
the taskbar and Alt+Tab switcher. Background tools use the separate hidden
policy. If audio plays without a window, confirm that the running package is
version `0.2.4` or newer and restart the library so it loads the updated process
policy.

### What are `.ass` files?

ASS is Advanced SubStation Alpha, a subtitle format with styling. The script
creates a temporary ASS file for the secondary subtitle track so it can have a
different color, position, and font size. These temporary files are not the
authoritative subtitle yields.

## License

This repository is licensed under the GNU General Public License version 3. See
[LICENSE](LICENSE).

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
