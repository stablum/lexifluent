# Desktop library, playback, and vocabulary capture

The YouTube Library, channels, notifications, the Resources tab, appearance, mpv playback and clickable subtitle words. Back to the [README](../README.md).

## What The Desktop App Does

The desktop app supports this workflow:

1. Scan every existing ID-named or old title-with-ID video into a durable SQLite
   catalog.
2. Backfill old download titles, source channels, upload dates, duration, view
   count, description, and thumbnails from YouTube when metadata is missing.
3. [Add individual YouTube videos or track a channel](#adding-videos-and-channels)
   from one form. A tracked channel brings a bounded recent history of its
   long-form videos and streams.
4. Pin the most relevant subscriptions into a dedicated quick-access shelf.
5. Check channels every twelve hours while the app is open or in the system tray,
   [alongside downloads and transcriptions](#channel-subscription-checks).
6. Optionally run the unchanged one-video subtitle pipeline for videos first
   discovered after a channel's initial baseline check.
7. Double-click downloaded videos to open the same English-first dual-subtitle
   `mpv` view used by the CLI and resume unfinished videos from catalog progress.
8. Track furthest watched position and automatic watched status for library-launched
   playback without changing the user's mpv configuration.
9. Queue multiple selected videos for download, repair, resume, or chapter generation.
   The next video [downloads while the current one is processed](#pipeline-progress-and-diagnostics).
10. Generate bilingual chapters for new downloads, show them in the selected-video
   inspector, and double-click any chapter to open or seek mpv at that moment.
11. Cancel a running download, transcription or translation without stopping
   playback, a channel check, another video, or work that is still waiting.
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
    **Verb forms**, or a verb's whole table for one tense in **Conjugation table**,
    with the same verb pool and separate review schedules.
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
24. Practise **grammar** in every learning language, with gaps in sentences, spaced
    review and [topics that suit the language](practice.md#grammar-practice), such as
    articles, case forms or particles.

## Native YouTube Library

The desktop library uses Qt's Fusion style and opens in dark mode by default.
Use the [language pair selector](language-pairs.md#create-or-switch-profiles)
beside the tabs to switch learners. Use the [sun or moon button](#light-and-dark-mode) beside it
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
  files. Use **Storage scope** to inspect an individual learner profile, standalone CLI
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
- **Model performance** compares models for one **Task** at a time, including transcription.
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

In **[Exercise settings](practice.md#exercise-settings) → Exercise scale**, choose **25% to 200%**.
Choose a higher percentage for larger, easier-to-read exercises, or a lower one
to fit more of each question, its answer choices, and feedback on a smaller
screen. The setting scales exercise text relative to
the interface font size and adjusts spacing around the controls. It applies
immediately across language pairs and is remembered after a restart. Navigation
and progress use **Interface font size**. Choose **100%** for the standard
exercise size.

With the default 10 pt interface and 100% exercise scale, prompts use 14 pt
and choices, passages, typed answers and corrections use 12 pt. At 200%, these
sizes double to 28 pt and 24 pt, and longer exercises scroll. On a small
screen, try **85%** first. Exercise text stops shrinking at 8 pt (or the
interface size if you chose a smaller one). Lower percentages still reduce
padding. Multiple-choice answers wrap to the available width, including
when you drag the divider in reading practice.

The box for typed answers starts at two lines, or one for verb forms and
grammar gaps, and grows to six as you write. Longer answers scroll inside it.
After you submit, the box shrinks to fit your answer, which leaves more room
for the correction below it.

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
File paths and video titles retain their original text. Errors are
[explained in the interface language](#when-something-goes-wrong); their original
wording stays in the activity trace.

This is an **interface language**, independent of the course languages.
Vocabulary, translation directions, dictation, passages, saved answers, and
model-generated teaching feedback keep their original content. In English, the
former **Leesbegrip / Luisterbegrip** destinations read **Reading comprehension /
Listening comprehension**; Dutch
still uses their Dutch names. Video titles, subtitle/chapter content, voice
preset names, model-supplied voice terminology, and raw external tool diagnostics
also retain their source text. Changing the interface does not regenerate any
exercise, translation, narration, or subtitle.

### Adding Videos And Channels

Select the blue **＋ Add** button in the **YouTube Library** sidebar, paste an
address and select **OK**. **Video → Add video…** and **Channel → Track
channel…** open the same form. It recognizes what you pasted and says what
will happen before you confirm:

| Address | What it adds | Option |
| --- | --- | --- |
| A watch, `youtu.be`, Shorts, live or embed link, or an 11-character video ID | Only that video | **Download and generate subtitles now** |
| An `@handle`, or a link to any page of a channel (`/@handle`, `/channel/`, `/c/` or `/user/`) | A [channel subscription](#channel-subscription-checks) | **Automatically download future videos** |

The option starts unchecked, and is unchecked again when you replace a video
with a channel or the other way around. A watch link from a playlist adds only
the selected video. The app doesn't subscribe to its channel or fetch the
playlist. A link to a playlist itself isn't accepted.

For a single video, leave **Download and generate subtitles now** unchecked to
save it for later. Check it to queue the usual subtitle pipeline as soon as the video
is added. Looking up the address [doesn't wait for other
videos](#channel-subscription-checks). The app reuses existing catalog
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

New videos also stay quiet while you are already in Lexifluent or watching: when
one of its windows is in front, or a video is open in mpv from the library, even
if paused. This is checked when the videos are found and again when the balloon
is due. Skipped alerts are not shown later; the videos are in the library as usual.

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
- **Only while hidden or minimized** also skips new-video alerts while the
  library is on screen behind another application.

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
When videos are being grouped, a newly due reminder joins them when the grouping
timer finishes.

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

[![Pipeline filter with an active subtitle translation, two waiting videos, and the live activity trace](screenshots/video-pipeline.png)](screenshots/video-pipeline.png)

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

Hosted Whisper reports which audio clip it is processing. While every
[transcription account](ai-providers.md#transcription-order) is limited, it shows
when the next try is due. OpenAI subtitle translation reports completed chunks. The right-hand percentage measures the
weighted progress of the whole pipeline. Skipped or reused stages advance
immediately. A failed run preserves the position reached in red, and its label
[names the problem](#when-something-goes-wrong).

The status bar mirrors the current fine-grained stage without being overwritten
by noisy subprocess lines. Those lines still flow, timestamped, into the
optional activity trace. This gives the normal view a calm answer to “what is
it doing now?” and the trace a precise answer to “what exactly happened?”.
While one video is processed and another is downloaded, the status bar follows the
processed one. The download shows its progress in its own row.

Download, Repair, Resume, and manual chapter-generation requests are admitted
while other videos are being processed. Waiting rows say **Queued · next**,
**Queued · #2**, and so on; the status-bar footer shows the active and waiting
counts. Duplicate requests for the same video are ignored.

Downloading and processing each have their own place in the queue. As soon as one
video has been downloaded, the next one starts downloading, while the first goes on
to audio extraction, speech-to-text, translation and chapters. A downloaded video
says **Downloaded · waiting** until those steps are free. They handle one video at
a time, in the order of your requests, so that two videos never compete for Whisper,
ffmpeg or AI limits. Downloads don't overlap each other either. A repair or chapter
request for a video that is already on this device skips the download. All open
language pairs share these two places. After success, failure, or cancellation, the
next video moves up, and a failed download doesn't disturb the video being
processed. A [channel check](#channel-subscription-checks) doesn't hold up this
queue.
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
OS write lock for that root. A download holds a lock of its own, so that it can run
beside the processing of another video; a second download waits for it. Removal goes
without these locks only while the app itself downloads or processes another
video: every filename carries its video's ID, so the two
cannot touch the same ones. Competing writers report that the root is in use;
an OS lock is released automatically after process exit or a crash, without
deleting lock files. CLI playback releases pipeline ownership before launching
mpv so playing a completed video does not block another pipeline.

The counted **Pipeline** smart-view chip filters the table to the running videos
and every waiting FIFO entry. Its count follows the current search and selected
channel, enters immediately when work is queued, and disappears when that work
finishes, fails, is cancelled, or is paused.

The GUI child process opts into these structured events with a private
environment variable. A direct `lexifluent_cli.py` run does not enable that
protocol, so its established command-line interaction and output remain
unchanged.

### When Something Goes Wrong

Lexifluent explains a failure in everyday words on every tab. For a video, select
it to see a panel in its details with:

- what happened, such as **No internet connection** or **Disk is full**;
- what it means and what you can do about it;
- when Lexifluent tries again by itself, if a retry is scheduled;
- if Lexifluent can start the remedy, a button for it: **Try again now**,
  **Repair**, **Open Settings** or **Configure AI providers…**.

A failed row carries the same short name. While a retry is scheduled, the row
shows its time instead, unless waiting cannot help, such as for a video that is
only for signed-in viewers. Hovering over the row shows the full explanation. Missing or
damaged subtitles are explained in the same way, and so are channels marked
with **!** in the sidebar. The panel disappears during a new attempt. While it is
shown, it takes the place of the chapter list if the video has no chapters.

Tasks without a row of their own, such as adding a channel or opening the
player, show the explanation in a message box.

The other tabs work the same way:

- **Vocabulary** explains below the list why the selected word has no translation.
- **Practice** shows the panel above the question if a round, an answer or a
  correction fails. Your answer stays on screen or is saved, as the message says.
  The page's own button, such as **Try again** or **Retry correction**, repeats the
  step.
- Short messages, such as the one under a **Read aloud** button or after **Save** on
  a settings tab, name the problem and what you can do in one line.

**Technical details** opens the **Activity trace** tab at the original error. If
the error dates from before a restart, it is added to the trace first. For a
channel, right-click it and choose **Technical details**. Use that text to search
[Troubleshooting](troubleshooting.md) or to ask someone for help. An error that
Lexifluent does not recognize reads **Something went wrong** and has the same
button. The original text of the short messages is in the trace too. A message that
appears over a dialog or while the app starts holds the original text itself, under
**Show Details…**.

The trace leaves out what could give something away: the reply of an AI service to a
[profile test](ai-providers.md#testing-a-profile), because it may repeat your key, and
the part of a comprehension error that may quote the hidden passage.

### Pause, Resume, And Crash Recovery

While a video pipeline is active, the toolbar exposes **Pause** and **Cancel**.
If one video is downloaded while another is processed, select a row to choose which
of the two they act on. With any other row selected, they act on the processed video.
Their tooltip names the video.
Pause (or **Ctrl+Shift+P**) suspends the GUI-owned CLI process and its full child
tree, including yt-dlp, ffmpeg, Whisper, or the currently active Python request.
The amber bar retains the exact reached overall position and the button changes
to **Resume**. Playback remains independent and can still be started while the
pipeline is paused. Cancel remains available from the paused state.

Pipeline kind, stage, label, and overall fraction are checkpointed in SQLite at
phase changes and whole percentage points. **Quit** stops the child and keeps
the active and waiting requests. After Quit, a crash, or a restart, the library
picks them up automatically, and a video that was already downloaded continues
with its processing. Closing to the tray lets the current work continue.
On Windows, shutdown terminates the owned launcher and its descendants directly,
including tools that still hold the pipeline's output pipe open.

Failed attempts stay scheduled across restarts. Normally the first retry waits
one minute, then the delay doubles up to one hour. Later ready jobs can run during
that wait. Select the row and choose **Resume** to try immediately. During a
[YouTube pause](troubleshooting.md#youtube-suspects-a-robot), the queue and
video details show the later of the two deadlines. The activity trace and
run logs retain the [technical details](#when-something-goes-wrong).

On resume, yt-dlp continues its `.part` file. Completed media, audio, subtitles,
review batches, and translation chunks are reused where available. An interruption
inside Whisper restarts speech-to-text from the saved audio. A chapter refresh
also reuses a valid plan already written for that request.

**Cancel** drops that video's request. **Video → Cancel selected queued pipeline**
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
videos appear while the remaining channels are still scanning. Search, channel
scope, sorting, the selected video, and the browsing position are preserved; if
you are at the top, new uploads appear there normally.

Checks run alongside transcription and downloads. An automatic download can
start as soon as its own channel has been saved. The status bar keeps showing
the video's progress while the activity trace names each channel.

Scheduled checks start channels at least ten seconds apart. Once a channel has
a complete scan, Lexifluent compares the latest upload IDs and publication times
in its public Atom feed with that scan. If they match, it keeps the saved list.
A changed, empty or unavailable feed triggers a scan of both tabs. An unchanged
feed never removes videos or queues downloads.

Use **Check now** to scan both tabs even if the feed looks unchanged. The next
scheduled check also scans the tabs if the last complete scan is at least 24
hours old, a check failed, the history settings changed, or a known broadcast
is active, upcoming, processing or awaiting automatic download. This catches
changes the feed can miss, such as a replay becoming available. The first
check after upgrading establishes the comparison for each subscription.

During a check, **Check now** changes to **Stop check**. Stopping keeps every
result already saved and leaves downloads alone, just as **Cancel** stops only
the active video. After a stopped or failed scheduled check, the next one
follows a full check interval later. A [YouTube pause](troubleshooting.md#youtube-suspects-a-robot)
instead reschedules an interrupted check when the pause ends.

A channel that is being checked has a rotating blue indicator, a blue
title, and a **Checking…** label beneath its title. This also covers the
first lookup after tracking a channel. The indicator starts when that channel's
lookup actually begins, stays visible while browsing other channels or changing
pin state, and clears on completion, failure, or cancellation. Waiting channels
keep their normal appearance; automatic downloads do not leave a channel marked
as still being checked.

[Track a channel](#adding-videos-and-channels) from its handle or a link. The
service checks the channel's Videos and Streams tabs with yt-dlp's flat
playlist mode and deduplicates them by video ID. A full scan requests only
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
is running; every placeholder appears at once. At most two lookups run at the
same time, such as a check of all channels and one added link, which avoids large
bursts of requests to YouTube. Further links wait in entry order. The activity
trace marks them as **Channel queued** or **Video queued** and records when each
really starts. Metadata hydration is low priority, schedules only one item at a
time, and does not add its entire backlog to the queue.

Configure both controls in **Settings**. **Recent history** is a
per-section count, so the default retains at most roughly 100 deduplicated
remote entries per channel. **Published since** is optional; choose a date such
as `2026-04-01` to discard older untouched remote listings. Saving a cutoff
immediately removes eligible rows already known to be older. Each later
successful scan of both tabs also removes untouched remote listings outside its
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

Outside a [YouTube pause](troubleshooting.md#youtube-suspects-a-robot),
double-clicking a blocked remote stream requests a fresh status check,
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
root, and `--no-play`: once with [`--download-only`](cli.md#download-and-media), and
again for the remaining steps when it is the video's turn. The normal video download, Whisper transcription, OpenAI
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
or quitting clears the request, and requests do not survive an app restart. While
a video is processed the header exposes **Cancel**; **Video → Cancel current operation**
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
the exact file manifest. All three work for every selected video with files on this
device, including what a cancelled or failed download left behind, and also while
other videos are downloaded or transcribed. They are disabled while the selected
video itself is being downloaded or processed: choose **Cancel** first. They are also disabled if
a video has at most a metadata sidecar, which discovery saves for videos you never
downloaded. Removing a queued video takes it out of the queue, and the next queued
video starts once a removal has finished. Removal enumerates only immediate
files in the managed `videos`, `audio`, `metadata`, `subtitles`, `chapters`, and
`logs` folders whose name has the selected 11-character ID plus its required
delimiter, or [an older title-based name](subtitle-pipeline.md#what-the-script-produces) that ends in
that ID, such as `Video title [youtube_id].en.srt`. If a title quotes another
video's ID, only the last bracketed ID counts. It rejects paths outside those folders and unlinks one explicit path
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
restriction, it applies to the entire library. It is available during other work too.
Matching videos with only
leftover generated files are also eligible; entries with no managed files
are omitted.

Inspection runs in the background and captures the matching IDs when clicked.
The confirmation shows video/file counts, an estimated total file size, and
the exact titles and paths in **Show Details**; **Cancel** is the default.
Changing the filters during inspection cannot expand that captured selection.
Playing videos, queued work, and active, paused, or interrupted pipeline jobs
are skipped, and protection is checked again before removal. The batch follows
the same write-lock rule as single-video removal.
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
chapters. Playback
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
prepared subtitle track to save it. Tested versions include mpv 0.35.1 on
Debian 12, 0.37 on Lubuntu and 0.41 on Windows. Hovering underlines the word. You can click immediately,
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
clicked word, and the counts cover the [complete term](#complete-terms). If the
term is more than the clicked word, the feedback names it and all its parts take
the color: a click on **voorop** in *laten we dat voorop stellen* shows
`1/1 · vooropstellen · make clear` and also marks **stellen**. A brief context or grammar explanation appears on a muted line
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
also apply to word lookups. A lookup sends only the selected word and its
position, the numbered words of its subtitle sentence, up to two neighboring cues
on either side, and numbered tokens from the overlapping reference subtitles. The
lookup returns the numbers of the words that form the term, and of those to
highlight when the reference has a clear match.
The source language is authoritative. Reference-language selections receive a
plain-language gloss in that language.
Results include the meaning here, the dictionary form and its meaning, a fixed
expression with its own meaning if there is one, part of speech, a short
grammatical note, and an ambiguity flag. Requests use strict structured output and
`store=false`. Word lookups require internet access and incur normal API costs.

#### Complete Terms

Vocabulary is saved as complete dictionary terms, not as the pieces that happen
to be separated by spaces in a subtitle. The clicked word stays in the history of
its term.

| Clicked | Saved term |
| --- | --- |
| **voorop** or **stellen** in *laten we dat voorop stellen* | **vooropstellen**, whichever half you click |
| **me** in *ik schaam me* | **zich schamen**, with its reflexive pronoun |
| **up** in *she gave it up* | **give up**, with its particle |
| **op** in *we wachten op de trein* | **wachten op**, with its fixed preposition |
| **dusver** in *tot dusver* | **dusver** and **tot dusver** |
| **deden** in *mijn schouders deden pijn* | **doen** and **pijn doen** |
| **liep** in *ik liep naar huis* | **lopen** |
| **trok** in *hij trok een vuurwapen* | **trekken**, because the object is not fixed |

A piece that only completes a larger unit, such as a particle, always becomes
that unit. A word with its own meaning is saved by itself. If it is also part of
an idiom or another fixed expression, that expression becomes a second entry with
its own meaning and [practice schedule](practice.md#adaptive-vocabulary-practice).
Such a click counts for both terms, but once in the total above the table.
A verb with an ordinary object, subject or place is not an expression: you can
also draw *een mes* or *een zwaard*, and **trekken** keeps its meaning. Since
version 0.9.30 the lookup is told to test this by swapping the noun. The rule
applies to new clicks, and expressions saved earlier are not looked up again.
Until its translation is ready, and if it fails, a click is listed under its spelling.

The punctuation of the sentence never becomes part of a term: a click on **sjouwen?**
saves **sjouwen**, and the feedback in mpv names it that way. This also holds for
terms from the vocabulary provider and for words saved from practice mistakes.
Marks that belong to the word stay, as in **'s avonds**, **zo'n** and **d.w.z.**, also when you click
only the **'s**.
Curly and straight apostrophes count as the same letter, so *foto’s* and *foto's* are
one term. Terms saved earlier with such marks are cleaned when the library first
opens with version 0.9.51, and keep their clicks and reviews.

Entries saved before version 0.9.23 are regrouped when the library first opens.
Those that belong to a larger term had no meaning for it, or only one for the clicked
piece, so the background lane asks for them once more, one at a time while no new lookup is waiting. This sends
the same subtitle context to your vocabulary provider and has its normal cost.
The earlier entry stays in use until a clear answer arrives. After a failure the
lane pauses for 30 minutes and leaves that entry for the next day.

#### Saving And Translation

Saving and translation use separate background lanes, independent of the heavy
video pipeline. Every selection is committed before mpv acknowledges it;
translation failures never remove captured events. A lookup has a 30-second
network timeout. Failed lookups remain visible for manual retry, while pending
or interrupted work resumes when the library next opens or CLI playback starts.
An interrupted in-flight lease can take up to two minutes to expire. A database
lease prevents GUI and CLI processes from translating the same context concurrently. Cached
results include sentence/span/context, language, model, reasoning, and prompt
version in their identity; a spelling alone is never a translation-cache key.

Choose the **Vocabulary** tab (`Ctrl+Shift+W`) to search your terms by dictionary
form, clicked form or meaning, inspect **Clicks**, practice **Mistakes** and **Videos**
separately, and see every occurrence with its local click date,
source video, original sentence, and contextual translation. Each
[complete term](#complete-terms) has one row, and **Clicked as** lists the other
forms you clicked, such as **liep** for **lopen**. Double-click an
occurrence or choose **Play occurrence** to seek/open its video at the cue start.
**Open source** opens the original video URL or local input file. Use
**Retry failed lookups / enrichment** after restoring internet access or credentials.
The tab refreshes while visible and catches up on background work when you
return. **Ctrl+F** focuses the vocabulary search. Columns initially adapt to
the system font and translated headings. Drag a heading divider to adjust
the width for the rest of the session.

Vocabulary lives in `<output root>/library/catalog.sqlite3`, including CLI
captures. Four related tables separate durable source references (`vocab_sources`),
complete terms normalized for case, spacing, apostrophe style and Unicode (`vocab_words`), contextual requests and
translations (`vocab_lookups`), and independently timestamped click events
(`vocab_clicks`). Foreign keys, unique transport event IDs, transactions, and
indexes protect consistency. Counts are derived from events rather than stored
as mutable counters. Source snapshots and sentences survive download removal,
subscription pruning, and subtitle regeneration. The records store both the
subtitle cue interval and playback position when clicked; exact spoken word
onset is not inferred from sentence-level SRT timing.
