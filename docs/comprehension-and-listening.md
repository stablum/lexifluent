# Comprehension and listening

Reading and listening comprehension, dictation, and practice voices. Back to the [README](../README.md).

## Reading And Listening Comprehension

Choose **Practice → Passages → Reading comprehension** or **Listening comprehension**
(**Leesbegrip** or **Luisterbegrip** in Dutch). Passages, questions, answers,
explanations and writing corrections use the learning language. The controls
follow the library language. Both modes use the **Practice** provider order.

**Round options** (**Ronde-opties** in Dutch) shows the question mix for the
displayed round above the settings for the next text. A resumed round keeps its
original questions and submitted answers. Select **Prepare new text** to apply
the settings to a new round, or change them on the
[Exercise settings](practice.md#exercise-settings) tab. Each mode has its own settings:

- Text type: varied, story, explicitly fictional news article, or reflective essay.
- Language level: A1, A2, B1, B2 (default), or C1.
- Paragraphs: 2–10, with 2 by default. A1 aims for 15–30 words per paragraph,
  A2 for 25–45, and B1 through C1 for 45–85.
- Choose 0–20 multiple-choice questions (default 2), each with four answer choices.
- Choose 0–15 open questions (default 2), answered in the learning language. The combined total must be 1–30.
- Maximum words from your vocabulary: 0–20 (default 8). With a maximum of 5,
  the writer receives up to 25 eligible candidates and can use any 0–5 that fit.
- Optional early review. Luisterbegrip's **Stem** selector and **Stemmen instellen…** sit beside its playback controls and apply to the current passage.

A1 uses short sentences about everyday situations and questions about explicit
details. A2 adds simple sequencing and reasons. Independent review checks whether
the passage and questions suit the selected beginner level. Select **Prepare new
text** in **Round options** to start a passage at the new level.

The requested counts are exact. Each question has a required slot for its
type, including during repairs. The writer first creates one passage, then
writes up to three questions per request. A default round takes three writing
requests before review. Five multiple-choice and three open questions take
four. A timeout or rate limit during writing preserves the passage and
saved questions. Short provider limits are
[waited out](ai-providers.md#adaptive-text-routing). If preparation still
fails, the page says when the AI providers are busy, have reached their limits or
refused access. A malformed batch gets one retry. If only question five
cites a nonexistent sentence, Lexifluent saves four and six and requests
five again. Retrying with the same options and provider configuration fills
only empty slots, even after restart.
The draft stays unavailable for practice until the entire set passes review.
The writer cites sentence numbers and Lexifluent copies the original
text into the evidence. The numbers are private. The reviewer checks that
a listener can answer without them, and local checks catch common leaks
such as *Satz 5* or *sentence 3*. Optional vocabulary tags without matching
forms in the text are dropped. Lexifluent shuffles the supported choice among
three distractors and flags answers that stand out by length. A repeated
prompt or the same answer tied to the same supporting sentence triggers
repair of the later question. This includes longer answers that reuse the
same words in a different order, and a sample answer that already belongs to
another point of an open question. The other questions stay in place.

Each point of a newly written open question pairs a visible request with
a short sample answer. Lexifluent joins the requests into the displayed
question and uses the same answer parts for the model answer and scoring
criteria. For example, earning separate credit for an object and its purpose
requires asking about both. Equivalent wording still earns credit.

Independent review has a required response slot for each question. It solves every choice
question without the proposed answer key, checking that exactly one option is
supported and the other plausible answers are wrong for a concrete reason.
The reviewer also answers every point of an open question
itself before it judges the sample answer. A sample may contain extra details,
because your answer is graded by the question and the passage. For example,
asking which object someone used does not require restating why they used it. A sample that is true but replies to
something else is refused, such as *He could not open the door* for *Whom did
he need to open the door?*. The reviewer's own answer then guides the
rewrite. Weaker models sometimes refuse a sample although they gave much
the same answer to a question they approve. Lexifluent compares the words of
both answers and ignores such a refusal. Every point has its own place in the
reply, so a reviewer never has to name one. Up to 0.9.0, an invented name made
the review incomplete and repeated it. From 0.8.33, fresh rounds use the new review rules. A
partly written passage from the previous policy can finish under the new
review. Existing sessions and recorded grades retain their original rubric.
Questions cover detail, inference, cause, argument, tone and reference; weak
question skills help guide future composition. Every question retains exact
supporting quotes and paragraph references. Evidence and counts are checked
locally as well. A bad quote or an answer revealed by another question triggers
a focused repair and a fresh review of the entire set. If a question is valid
but only mentions a tagged word, review removes that tag without changing the
question or recording a vocabulary assessment for it.
Preparation can try up to three drafts. Each draft gets up to three focused
repairs for defects that the local checks find, and three more for objections of
the reviewer, because both often object to different things in turn. One repair covers everything that was flagged. It first makes small
exact corrections in the text and in the quotes taken from it, for example of a
typo, and then rewrites only the flagged questions. Reviewers sometimes report an
unclear question as a fault of the passage. The repair recognizes that and
rewrites the question instead. If the remark was a false alarm, the text stays as
it is. The entire set is then reviewed again, and nothing is published
without a review that finds no fault. A malformed text correction is requested
once more, preferably from another provider, and never discards the draft. Only
a story that small corrections cannot save, such as one above the selected
level, is replaced by a new draft. Replacements retain the selected
level, genre, paragraph count and question mix. After an unsuccessful beginner
draft, the next one has no saved vocabulary requirement. The final attempt can
also omit saved words at higher levels. An incomplete audit is retried once on the same draft. If it remains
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
Each criterion goes to the grader together with its own question. That question
and the passage decide whether your answer is right. The stored sample answer is
only a hint, so a right answer also counts when the sample misses the question.
The grader must return the exact rubric keys and the selected word IDs.
It receives each selected word's forms from the passage. A negative word
rating requires those forms in the learner's reply. A genuine lexical mix-up
can still be learned separately through dictionary verification. Lexifluent drops
optional dictionary proposals with unsupported text spans or duplicate
lemmas without repeating the content assessment. Remaining proposals
still need independent verification.
An incomplete or malformed assessment gets one repair attempt. An explicitly
uncertain assessment stays pending for the learner to retry. Provider faults are
[retried automatically](ai-providers.md#when-a-correction-fails).
Pending or failed corrections have no fabricated zero score. If the grader
repeats an incomplete answer unchanged, feedback shows the reviewed example
instead. To count against writing accuracy, a language failure needs a
specific grammar or spelling change, a reordering that keeps most of the
words or a verified vocabulary correction. A factual substitution alone leaves
writing accuracy unassessed. The language verdict always agrees with the
corrections listed below it. One listed grammar, spelling or word order mistake
is enough for **language errors corrected**, whatever the content score.
Corrections retain localized
hover annotations, rubric points, explanations and supporting evidence.
Independent dictionary-check failures retain the semantic
grade proposal, so retrying does not repeat the completed grading request.

The question list in sentence translation, dictation, verb practice and reading
and listening comprehension adjusts to the rendered numbers and status symbols,
including bold unseen feedback, and reserves space for the scrollbar.
The narrow rail shows unanswered, queued, checking, failed, correct/wrong and
unseen-correction states. Unseen corrections
[blink until you open them](practice.md#whole-sentence-translation-practice). Revisit
earlier questions without changing submitted answers. After the last submission,
unseen corrections are offered first; clicking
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
the background. **▶ Listen**, **▶ Slower**, **From the beginning** and the
paragraph menu are grayed out until the voice is ready or its preparation fails.
**Stop** stays available and cancels playback that was due to start.
Audio recovery uses the existing passage and keeps your current draft.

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

## Listening Practice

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
(`Alt+L`) uses separately synthesized slower speech without lowering its pitch,
at the pace set in [Slow listening](#slow-listening). Both are grayed out while
the sentence's recording is being prepared. If that fails, they become available
again so you can retry.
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
punctuation, quotation marks and extra whitespace are ignored. You can type a curly
apostrophe as a straight one, but not leave it out. Spelling, missing/extra words and
word order count; a synonym can be a good translation but is not the word spoken.
Word-level edit similarity gives partial credit even when the complete sentence
is wrong. The reference translation comes from the already audited bilingual pair.
Saved-target credit measures transcription and updates dictation review dates.
The local grader does not guess new dictionary entries for unknown misheard words. Failed
dictations then enter the separate cached vocabulary-enrichment lane described
in [Compound Components And Vocabulary Accretion](practice.md#compound-components-and-vocabulary-accretion), which can verify and import genuine intended/confused dictionary words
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

### Slow listening

**Exercise settings → Slowdown factor for Listen slowly** sets how long slow speech lasts
compared with normal speech, from 1.1 to 2.5. The default is 1.6. It applies to
every voice engine and is saved for each language pair.

- **Piper** is asked for that length directly. With 1.6, its slow takes were about
  1.4 to 1.5 times as long in local tests.
- **Zonos** uses its tempo control for factors up to 1.3 and an FFmpeg stretch for
  the rest. Its result varies more between sentences. Without FFmpeg it uses only
  the tempo control.
- **Cloud voices** have a slowest speed. For a voice at normal pace, Speechify gets
  no slower above 2.0 and Cartesia above about 1.7.

After a change, the app records the slow takes again for the rounds that are ready,
which can use cloud speech quota. Normal takes are kept, and so are the slow takes
of earlier factors, so returning to one of them normally needs no new recordings.

### Cloud voice setup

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

### Voice presets and expression

[![Practice voice editor with Piper and Zonos presets, expression controls, and preview playback](screenshots/practice-voices.png)](screenshots/practice-voices.png)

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

### Shared ZONOS3-Mini installation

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
