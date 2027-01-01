# Defaults

Reference table of the default settings. Back to the [README](../README.md).

## Important Defaults

These defaults describe the original Dutch–English language pair. Operational
defaults live in `cfg.py` and the feature modules or preference types that own them.

Each exercise's defaults, such as its number of questions, are the field defaults of
the options model in that exercise's module: `RoundOptions` in `practice.py`, and
`Options` in `sentence_practice.py`, `word_order.py`, `grammar_practice.py`,
`comprehension.py`, `verb_practice.py`, `verb_forms.py` and `verb_tables.py`. They
apply to every learner profile that has not saved its own
[Exercise settings](practice.md#exercise-settings) for that exercise.

| Area | Default |
| --- | --- |
| Interface font size | 10 pt by default, adjustable from 5 to 20 pt in Settings |
| Exercise scale | 100% by default, adjustable from 25% to 200% in [Exercise settings](practice.md#exercise-settings) |
| Library/practice interface language | English by default. Dutch, French, Italian, German and Spanish are also available in Settings. Changes apply when you save. |
| Output root | `~/Videos/lexifluent`, or an [existing older folder](data-and-backups.md#output-root) |
| Pipeline scratch directory | `.tmp` under the configured output root |
| Managed virtual environment | `.venv` beside the script |
| Whisper language | `nl` |
| Primary Whisper model | `turbo` |
| Library AI providers | Local Whisper and OpenAI from the environment. Text jobs adapt to recent performance within the default or per-task provider order. Transcription uses local Whisper until its [own order](ai-providers.md#transcription-order) lists an account. Speech synthesis stays independent. |
| Whisper anti-loop decoding | previous-text conditioning off; word timestamps and hallucination silence skipping on |
| Whisper gap recovery | one extra decode for up to 8 internal gaps of 8–30 seconds; only confident speech inside those gaps is inserted |
| English translation provider | `openai` |
| OpenAI translation model | `gpt-6-luna` |
| OpenAI reasoning effort | `medium` |
| Primary transcription review | enabled for new `transcribe` output; configurable provider order for transcription review; up to 40 cues per batch (6 on Workers AI), plus 3 neighbors per side; explicit cue coverage and independent verification; up to 20 lines with a broken word [heard again](subtitle-pipeline.md#hearing-unclear-lines-again) per video with local CUDA Whisper, 6 on a processor |
| Subtitle semantic review | configurable provider order for translation review, shared reasoning effort; batches of up to `40` cues, up to `2` standard corrections, then focused repair and fresh retranslation for persistent Workers AI findings |
| Practice question generation and quality review | `gpt-6-luna`, reasoning `medium` |
| Verb transformations and diagnostic correction | same dedicated practice model, 3 exercises, configurable 1–50 |
| Verb forms | infinitive, subject and indicative tense, 5 exercises, configurable 1–50, checked forms graded locally |
| Conjugation table | infinitive and indicative tense, all seven persons, 3 tables, configurable 1–50, checked forms graded locally |
| Verb sources | saved Dutch vocabulary plus 36 starter verbs; captured verbs receive extra priority |
| Verb sentence meanings | Show translation / Alt+E reveals the source meaning; feedback includes the corrected sentence's translation |
| Word quizzes, Sound alike and Word dictation | 7 questions in each word quiz, 5 in the other two, configurable 1–50. The reverse quiz offers three choices by default and optional typed recall for the same saved words and review schedule. Word dictation is always typed. |
| Sentence translations | Both directions, English → Dutch by default. Round size 1–50 (default 3). Maximum 1–3 saved targets per sentence (default 2). |
| Grammar practice | Mixed or focused rounds with up to 7 gaps by default (configurable 1–20), local feedback and independent spaced review. Built-in gaps for Dutch, AI-written gaps for other languages. |
| Sentence generation, audit and correction | same dedicated `gpt-6-luna` / `medium` practice model; varied life contexts and word forms |
| Word order and Phrase and clause order | 5 questions each, configurable 1–30, with 3 extra blocks per question, configurable 0–4 |
| Ready practice rounds | up to fourteen prepared destinations with four background workers and one bounded standby per mode. Grammar rounds are assembled locally on entry from built-in or stored gaps. |
| Listening | Dictation in the learning language, 3 questions, configurable 1–50. The transcript and reference translation stay hidden until feedback. |
| Practice voice | one saved preset per language pair for dictation, listening comprehension, and read-aloud. Choose local Piper or ZONOS3-Mini, or cloud-based Speechify or Cartesia. |
| Optional pronunciation | **Read aloud** and **Listen slowly** in text-based exercises. **Auto-read** is off initially and remembered across practice modes. |
| Slowdown factor for Listen slowly | 1.6 by default, adjustable from 1.1 to 2.5 in Exercise settings for each language pair. See [slow listening](comprehension-and-listening.md#slow-listening). |
| Comprehension | Reading and listening in the learning language at A1, A2, B1, B2 (default), or C1. Each passage defaults to 2 paragraphs, 2 multiple-choice questions and 2 open questions. |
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
| Run logs | timestamped under `logs` in the output root |
| Device | Installed Whisper runtime (CUDA by default) |
| Python version for uv venv | `3.14` |
| Local Whisper CUDA extra | PyTorch CUDA 13.0 wheels |
| Downloaded video container | `mkv` |
| Preferred video resolution | `720p`; configurable in Settings and the CLI |
| Resolution preference order | `720p` → `480p` → higher than `720p` → remaining lower resolutions |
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
| Word translation | on-demand contextual OpenAI lookup; English meaning and [complete dictionary term](library.md#complete-terms) |
| Vocabulary persistence | every intentional click, including repeats; same catalog SQLite file |
| Library watched rule | configurable threshold, default more than `95%`; confirmed mpv end-of-file or manual marking also completes |
| Library smart view | counted Pipeline filter plus remembered browsing views; search and channel remain independent |
| Channel quick access | clickable Pinned and Other channels groups; right-click or `Alt+P` to pin |
| Pinned-channel notifications | enabled; scrollable video list in the shared tray balloon |
| Notification grouping delay | `30` seconds after channel discovery; adjustable from `0` to `3,600` |
| New-video list timeout | `20` seconds, paused while hovering; `0` keeps the list visible until dismissed |
| Notification visibility | only while no Lexifluent window is in front and no video is open in mpv; optional hidden/minimized only |
| Daily practice reminders | enabled once eligible Dutch vocabulary exists or a verb or grammar round has been started; quiet for at least 24 hours after any submitted answer and throughout its local calendar day |
| Practice reminder snooze | `12` hours; configurable from `1` to `72` hours; persisted across restarts |
| Practice activity amount | submitted vocabulary, verb, translation, grammar, dictation and comprehension answers, including mistakes and pending corrections; seven-day bars and monthly calendar |
| Exercise correction retries | [automatic after provider faults](ai-providers.md#when-a-correction-fails), at most four |
| Library column layout | resizable, reorderable, and remembered across launches |
| Library inspector layout | automatic on first use, then remembers visibility and divider position |
| Library execution queue | visible FIFO; one download and one processed video at a time, [side by side](library.md#pipeline-progress-and-diagnostics) |
| Channel checks and added links | at most `2` lookups at a time, [beside video work](library.md#channel-subscription-checks) |
| Library cancellation | **Cancel** or `Ctrl+Shift+X` for the selected running video, otherwise the processed one; **Stop check** for a channel check |
| Library pause/resume | process-tree suspension; `Ctrl+Shift+P`, for the same video as Cancel |
| Library pipeline recovery | durable queue and progress checkpoints; automatic resume on launch and retry backoff from one minute to one hour |
| Library yield removal | selected video or captured filter matches; available while other videos are processed; confirmed exact manifests; individual non-recursive unlinks; durable Removed state |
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
