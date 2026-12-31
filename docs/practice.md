# Practice exercises

Word and sound quizzes, verbs, sentence translation, grammar, word order, Full practice, the settings of every exercise and how practice rounds are prepared. Back to the [README](../README.md).

## Exercise Settings

The **Exercise settings** tab beside **Practice** shows the settings of every
exercise on one page, such as the number of questions, topics, language level
and early review. You can also open it with **Exercise settings…** in the
**lexifluent** menu. Each exercise has the same settings here as in the
**Round options** menu beside its questions, and a change in one place shows in
the other.

There is no Save button. A change is saved after a short pause in your clicks,
or at once when you leave the tab, and applies the next time you open the exercise:

- If the open round still has unanswered questions and you changed only the
  number of questions, [the round continues with the new
  number](#changing-the-number-of-questions).
- After any other change, such as a new topic, a new round with the new settings
  replaces the open one. Your answers stay saved, and corrections that are still
  running can finish.
- If you have answered every question, the round stays open so you can read its
  corrections. The next round uses the new settings.
- If the new round or the extra questions cannot be prepared, for example without
  an internet connection, you can resume the earlier round.
- If you restore the previous settings before you open the exercise, the open
  round stays.

Approved questions that still fit are [used again](#ready-rounds-and-background-preparation).
The app may need the AI provider for the rest.

**All exercises** at the top holds the settings that several exercises share:
[Exercise scale](library.md#interface-font-size), the
[slowdown factor for Listen slowly](comprehension-and-listening.md#slow-listening)
and [Auto-read](#optional-pronunciation). Exercise scale applies to every
language pair. Each language pair and learner profile has its own copy of all
other settings.

### Changing the number of questions

In every exercise except the reading and listening passages, an open round keeps
your place when only its number of questions changes:

- **More questions** are added after the last one. The app prepares them like
  those of a new round, and none of them repeats a word, verb form or gap that
  the round already asks.
- **Fewer questions** take effect at once, also without an internet connection.
  Unanswered questions are dropped from the end. If you have already answered
  that many questions, the round ends with your answers.

To use a new number right away, choose **Round options → Apply to this round**
beside the questions. The button is available when the number is the only change.
**New round** in the same menu always starts from zero.

## Ready Rounds and Background Preparation

The library keeps ready content for **fourteen top-level practice destinations**:
Word quiz · Dutch → English, Word quiz · English → Dutch, Sound alike, Word dictation, Verbs · Dutch
transformations, Verb forms, Conjugation table, Sentences · Dutch → English, Sentences · English → Dutch,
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
open questions count at once. Dutch grammar selects built-in gaps
locally and shows the count against the requested size alongside the first question.

Sound alike, Word dictation, dictation and listening comprehension keep the question count
visible while showing a separate audio count and percentage per voice, including
reused clips. A round with 100% of its questions validated can still be
waiting for audio. Piper reports each recording, even inside a batch.
**Recording 9/10 · 80% complete** means eight recordings are ready and the
ninth is in progress. Sound alike and Word dictation show the word positions being checked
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
round size. Word quizzes, Sound alike and sentence exercises also honor older shared
preferences. Without a saved size, the exercise screen and background preparation
both use the exercise's [default number of questions](defaults.md#important-defaults).
Preparation uses the selected AI text profile, including Workers
AI when configured. Saving a different text profile retries failed preparation
without waiting for the earlier provider's cooldown.
Starting or restarting Full practice wakes these workers immediately and gives
unopened modes of that run priority in sequence order. Grammar assembles its
rounds locally when opened, and the workers keep enough gaps in stock for
languages other than Dutch.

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

Questions from stopped rounds or changed settings remain cached. When you ask for
more questions, eligible, never-shown approvals are used first. Due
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

## Shared Vocabulary Learning Across Practice Modes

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

Lexical metadata accompanies the existing correction request. If a word note
misquotes what you typed, for example "aantwoord" for your "aantworten",
Lexifluent rereads the word from the graded mistake with the same correction.
Other malformed spans can receive bounded focused vocabulary repair without
repeating the full grade. A finished correction never depends on these notes: if
the repair fails too, or the provider stops answering, you still get the
correction with the notes that are sound, and only the faulty note is left out.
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

## Compound Components And Vocabulary Accretion

Version `0.6.5` covers every vocabulary entry point:

| Source | Vocabulary added |
| --- | --- |
| Subtitle clicks in library- or CLI-launched mpv | The [complete term](library.md#complete-terms) behind the clicked word, a fixed expression around it, and verified constituents of the resolved Dutch dictionary form. |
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
retries only the unfinished stage. If the catalog is temporarily unavailable, for
example while another process is writing to it, the lane tries again after
30 seconds. Closing practice leaves enrichment durable,
and reopening the library resumes it. The first launch after upgrading also
checks existing saved vocabulary in bounded batches. **Vocabulary** displays
separate component-source counts, parent links, and pending/failed enrichment
counts; derived components have no fabricated clicks, mistakes or video playback.

Version `0.6.7` checkpoints each structurally valid discovery independently.
One malformed split no longer fails the other words in its batch. Rejected
structures retain the exact proposal and local rejection for a focused repair;
retrying does not regenerate already completed items. Maintenance workers can
scope claims and retries to compounds without processing unrelated answer jobs.

Reviewed cleanup uses `db.vocab.repair` for established spelling or dictionary-form
corrections, preserving review state, and original evidence in a repair journal.
If the corrected term already exists, both histories and schedules are combined. Only entries with no trustworthy single-word correction, and
expressions that are merely a verb with an ordinary object, use
`db.remove_vocabulary`: their source links are archived in `vocab_exclusions`, they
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

## Full Practice

Open the **Practice** tab and choose **Full practice** at the top,
or click the practice reminder. The session visits one round of each mode in
the order shown in Practice:

1. Word quiz, Dutch → English
2. Word quiz, English → Dutch
3. Sound alike (listen and choose)
4. Word dictation (listen and type)
5. Verb transformations
6. Verb forms
7. Conjugation table
8. Sentence translation, Dutch → English
9. Sentence translation, English → Dutch
10. Word order
11. Phrase and clause order
12. Grammar practice
13. Dutch dictation
14. Reading comprehension
15. Listening comprehension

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

## Typing Answers

In every exercise with a written answer, you can just start typing: you do not
have to click the answer box first. Clicking the replay and voice controls or
the question text leaves the cursor where it was, so you can replay a sentence
halfway through writing it and carry on. After a click on anything else, such as
the question list, a reading passage or the sidebar, the next letter or
**Backspace** returns to the answer. **Space** does too once you have written
something. A saved draft continues at its end.

Controls you reach with **Tab** keep their own keys, so **Space** still presses
a button. Number boxes, open menus and shortcuts such as **Ctrl+C** in a passage
also work as usual, and submitted answers never change.

## Optional Pronunciation

Choose **Read aloud** beside the practice menu to hear the current text in the
learning language. **Listen slowly** (`Alt+L`) plays the same prompt or feedback
at a slower speed. Neither button is available while an answer is hidden.
Preparing both speeds can use additional cloud speech quota.
Turn on **Auto-read** to hear it as you work through an exercise.
The preference is shared across word quizzes, verb exercises, sentence
translation, and reading comprehension, and is also on the
[Exercise settings](#exercise-settings) tab. When translating into your reference
language, it reads the prompt. When translating into your learning language, it
waits until the answer is shown in the feedback. Verb transformations read both the original
sentence and the checked model answer. Verb forms reads the displayed answer
after submission. Conjugation table reads the corrected table with its subjects,
such as *ik loop, jij loopt*. Sentence translation into the learning language reads the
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
audio. **Read aloud**, **Listen slowly**, **Read passage aloud** and **▶ Slower**
are grayed out while their recording is being prepared, and each becomes
available as soon as its own clip is ready. Hover a grayed-out button to see
why. If a clip is missing and nothing is preparing it, for example after a voice
error, the buttons stay available and a click
[says what you can do](library.md#when-something-goes-wrong).
Turning autoplay off lets you practise
with text while audio prepares in the background. The same preset also
supplies dictation and listening comprehension.

## Sound alike

Under **Words → Sound alike**, listen to the dictionary form of a saved word and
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
pronunciation check rejects identical pronunciations and choices too far apart in sound.
The check reads phonemes from a temporary file so diagnostic messages from the
local speech engine cannot interfere with the result. Background preparation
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

## Word dictation

Under **Words → Word dictation**, listen to the dictionary form of a saved word
and type it. It asks for the same words as [Sound alike](#sound-alike), but there
are no choices to recognize: you have to know the spelling. **Replay word** and
**Listen slowly** (`Alt+L`) work as they do there. Press Enter or **Check answer**
to see the correct word with its saved reference-language meaning.

Capital letters, extra spaces and the style of an apostrophe (*foto’s* or *foto's*) do not matter. Spelling and accents do.

Some words sound exactly like another word, such as Dutch *hart* and *hard*. The
question then shows the saved meaning, for example **Meaning: heart**, so that you
know which one to write. The other spelling counts as wrong. The meaning is left
out when it would give the answer away, as with *land*. eSpeak finds these words
on your computer by comparing the saved word with common words that are spelled
almost the same. Words more than 100 times rarer than the saved word do not count:
*wij* appears without its meaning, but the much rarer *wei* appears with it. If
eSpeak is not available, every question shows the meaning, unless it would give
the answer away.

The app writes the questions itself, without an AI provider. A new round
only needs its recordings, and a cloud voice may use speech quota for them.
Word dictation has its own round options, review dates and accuracy series, because
spelling a word you hear is a different skill from recognizing it. Its answers
count toward daily listening activity.

## Adaptive Vocabulary Practice

Choose the **Practice** tab (`Ctrl+Shift+R`), then choose **Word quiz** for the
saved-vocabulary exercise.
The navigation exposes both Word quiz directions, Dutch verb transformations, Verb forms, Conjugation table,
Sound alike, Word dictation, both Sentences directions, Word order, Phrase and clause order,
Grammar practice, Dutch dictation, Leesbegrip and Luisterbegrip as **fifteen buttons in the Practice
sidebar**, alongside the separate **Tracking** group for Progress and Activity.
The **Today** column shows a grey ring before the first submission, a half-filled
amber ring once you submit an answer, one green check after your first completed
round, a green double check after the second, and a green triple check after three
or more completed rounds in that mode.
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
button. Use **Round options** or the [Exercise settings](#exercise-settings) tab
to choose a length of **1–50 distinct terms** (default 7), and optional early
review. **Apply to this round** changes only the
[number of questions](#changing-the-number-of-questions) of the open round.
**New round** applies all of the popover's settings;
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
the differences. From 0.8.33, new translation cards ask for a short example
and its translation in place of extra conjugation rules. A separate review
checks the exact prompt, cue, examples and displayed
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
partial credit for conjugation tables, sentence translation, dictation, ordering, and comprehension.
The score averages credit within each type, then averages the types with grades
that day. For example, an 80% word quiz and a 60% dictation yield 70%, even with
different numbers of answers.

Hover a point to see which types contributed, their scores, and how many
answers were graded. Days with no graded answers have gaps. Pending, skipped,
and reported answers are excluded. A grade that arrives later updates the
local day the answer was submitted. The mix of exercises and their difficulty
can vary from day to day, so use the breakdown when comparing scores.

The **Smoothed trend** estimates your level behind these daily ups and downs. It
appears from the second practice day, runs through days without practice, and shows
its value for each day on hover. Days with more answers and more practice types weigh more, so
100% on a single answer barely moves it. The curve uses the days before and after
each date (a Kalman filter followed by a backward smoothing pass), so new answers
can still adjust its recent part. It is only a reading aid: review
scheduling does not use it.

**Progress → Vocabulary** shows daily accuracy separately by direction, for Sound alike and for Word dictation,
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

## Verb Forms

Open **Practice → Verbs → Verb forms**. Each exercise shows a Dutch infinitive,
a subject, and a tense. Use the verb form from a statement that starts with
that subject, then type just the verb words. For **opbellen**, **jij**, and
**present**, enter **belt op**.
For **zich vergissen**, **ik**, and **present perfect**, enter **heb me vergist**.
Include any auxiliary, separable particle, or reflexive pronoun. Press **Enter**
or **Check verb form** to see the correction, the verb's English meaning and an
explanation, then **Continue**. The meaning, such as *opbellen — to call; to phone*, comes
from the starter list or from your saved vocabulary, and never appears before you answer.

**Verb round options** sets the length, subject, tense focus, verb source, and
whether to include forms that are not due yet. The eight indicative tenses include
the simple and perfect conditionals. Forms use the same saved vocabulary and
starter verbs as Verb transformations, with their own questions, active round,
and spaced reviews. The practice model generates the accepted forms and
explanations. Lexifluent checks the form of every suggestion and removes
repeats before independent review. For example, listing *vind* as its own
alternative no longer discards the other exercises in the batch. Submission is graded
locally against the checked forms and alternatives. Case, surrounding or repeated
spaces, and final periods, exclamation marks and question marks are ignored.

## Conjugation Table

Open **Practice → Verbs → Conjugation table**. Each exercise shows a Dutch infinitive
and a tense, and asks for the form of every person: **ik**, **jij**, **u**,
**hij / zij / het**, **wij**, **jullie** and **zij**. For **lopen** in the **present**,
enter **loop**, **loopt**, **loopt**, **loopt**, **lopen**, **lopen** and **lopen**.
As in [Verb forms](#verb-forms), type just the verb words, with any auxiliary, separable
particle or reflexive pronoun.

Press **Enter** or **↓** to go to the next person and **↑** to go back. In the last
row, **Enter** checks a complete table, or goes to the first empty row. To check a table
with empty rows, press **Check table**. Empty rows count as mistakes.

The correction colors each form green or red and shows the right form beside a
mistake. The verb's meaning appears below, as in [Verb forms](#verb-forms), with an
explanation of the pattern of the whole table. A table
counts as correct only when every form is right, and a table with a mistake comes
back sooner. The [daily practice score](#adaptive-vocabulary-practice) gives credit
for the share of right forms, such as 6 of 7.

**Verb round options** sets the number of tables, tense focus, verb source and early
review. Tables have their own questions, active round and spaced reviews, with one
schedule for each verb and tense. They use the same verbs, eight tenses, independent
review and local grading as Verb forms. Where more than one form is standard, such as
*hebt* and *heeft* for **u**, each is accepted.

## Verb Transformation Practice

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
Longer terms such as **wachten op** stay in the other exercises.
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
If a confident grade contains inconsistent diagnostics, the app can make one
repair request within the existing time budget. When the grader omits all
error details, it must substantiate each failed skill against the original
submission. Unsupported or uncertain results remain pending.
Pending submissions survive restart and count toward daily effort. A refused or
uncertain check offers **Retry correction** for the same saved sentence, and
provider faults are [retried automatically](ai-providers.md#when-a-correction-fails).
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
full sentences, verb forms and conjugation tables, independently assessed tense/mood, subject,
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
python -m unittest tests.test_verbs tests.test_verb_tables tests.test_verb_vocabulary tests.test_library_verbs tests.test_practice_activity tests.test_practice_reminders -v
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

## Whole-Sentence Translation Practice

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
The popover's settings apply to the next round; **New sentence round** prepares and checks
replacement content before ending an unfinished round. Switching back to the
library or pressing **Escape** keeps the current round and draft available.
Submitted corrections continue while you browse the catalog or another exercise.
The most recently used exercise direction opens when you first visit Practice
after restarting the app.

A narrow question overview stays on the left: **○** unanswered, amber **…**
queued or waiting for an automatic retry, blue **↻** checking, green **✓**
correct, red **✕** to revisit, orange **!** needing a retry, and **−** reported.
Hover a marker for its full status; click a previously visited question to
restore its exact answer and correction.
A violet **›** points at the question you have open.
A bold result with **•** means its correction has not been viewed. Its number and
symbol blink between bold and regular lettering, at the speed of the system's text
cursor, so feedback that arrives while you write is easy to notice. If cursor
blinking is turned off in the system settings, they stay bold instead. The dot and
the blinking stop when feedback is displayed on the active Sentences page in the
focused window.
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

When the correction of a translation into the learning language identifies a
mistake that has a grammar topic, such as an article, an ending, a verb form or a
preposition, choose **Practise this grammar…** beside the feedback to open that
topic in [Grammar practice](#grammar-practice).

Valid synonyms and natural alternative phrasing are accepted. The grader
compares your sentence with the source and does not see the stored translation,
because models tend to correct towards it. They get it only if their own
correction fails the review described below. If your answer differs from the
stored translation by only one or two words, the grader is pointed to your
words, for example to a wrong case ending. It sees the stored wording only if
that is another form of the same word, such as "der" for your "die", or if a
word is missing altogether. For a different word, such as "con" for your "in",
it is not told what the stored translation has. The grader explains each difference
first and then marks it as wrong or also right. Lexifluent derives the verdict
from that list. A synonym, another natural preposition or a different
construction costs nothing and stays in the corrected sentence. The grader has
to try again if its corrected sentence contains a change that it did not list,
or if an error only repeats the whole sentence without naming a mistake. If the
corrected sentence merely has another form of your word, such as "Lebens" for
"Leben", Lexifluent adds the missing note itself. A
saved word fails only if one of the listed mistakes concerns it.

In English → Dutch,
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
correction that differs from the approved translation. The reviewer matches
the words of both sentences and may say that a word has no counterpart. If a
word stays unmatched or was misquoted, Lexifluent keeps the review and asks
only about the open words, for example whether "oft" is expressed at all. It
also asks directly about a word that only the stored translation has, because a
reviewer can match "einen warmen Mantel" with "un cappotto" and overlook the
lost detail. A word that does not fit rejects the translation. An unreadable reply, or one
that leaves most words unmatched, gets one review-only retry, and so does a
rejection that cites words absent from the source. The review assesses the
submitted translation with the exercise prompt held fixed.

The grader validates the complete response **before** enriching vocabulary or
committing feedback. A malformed or contradictory response receives at most one
repair request with the rejected proposal and the specific validation reason.
For example, an error cannot simultaneously fail a target whose meaning and
tested forms were assessed as correct. The grader must account for every
saved word and its features. If it misquotes the wording that it corrects,
Lexifluent reads that wording from your answer. If its note has a slightly
different ending than its corrected sentence, the sentence counts. A source word quoted with
another ending is restored, and one that is still invented after the repair
loses its highlight without costing the verdict. If every target meaning was missed and the
grader replaces the entire reply with the approved answer, Lexifluent can
reconnect missing word IDs when the error cites the entire source sentence
or every target's exact source forms. When a word was entirely omitted and the grader cannot assess its
form, its individual inflections also remain unassessed. If the provider swaps the two audited sentences
exactly, Lexifluent restores the requested answer language. Each request names
the language that your answer has to be in. If a correction still comes back in
the other language, it is discarded and the repair starts again from your
answer. Lexifluent can also use
the approved pair when every target meaning failed, both feedback fields
repeat the same text, a correction quotes the entire prompt and there are
no vocabulary additions. A copied source
sentence cannot serve as the translation when the audited texts differ.
Persistent disagreement and uncertainty leave the saved attempt pending for
**Retry correction**, while provider faults are
[retried automatically](ai-providers.md#when-a-correction-fails). Neither lowers
your score. [Adaptive text routing](ai-providers.md#adaptive-text-routing) picks
the provider for the retry. New translation corrections record grading policy version 13.

The first typed attempt and its queue entry commit **together before correction
starts**. One application-owned worker corrects queued sentences in submission
order, avoiding a burst of simultaneous requests. SQLite ownership leases prevent
duplicate in-flight checks and recover crashed workers on restart. Automatic
retries are limited in number, and a failed check adds no invented failure or
second submitted attempt. Application startup resumes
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

## Word Capture Verification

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

## Grammar Practice

Open **Practice → Sentences → Grammar practice** in any language pair. You can
start before saving vocabulary or submitting a translation. **Round options**
lets you mix topics or focus on one, and sets 1–20 gaps. The topics depend on
the learning language:

| Topic | Offered for |
| --- | --- |
| Definite articles | Dutch |
| Articles | languages with articles, such as German, French and English |
| Adjective endings | languages whose adjectives agree with the noun |
| Case forms | languages with cases, such as German, Polish and Finnish |
| Verb forms | languages that inflect their verbs |
| Fixed prepositions | languages with prepositions |
| Particles and postpositions | for example Japanese, Korean, Hindi and Chinese |
| Counters and measure words | for example Japanese, Chinese, Thai and Vietnamese |
| Pronouns | every language except Dutch |

Choose **Resume round** after selecting a topic to return to its saved prompt
and draft, or **New round** to replace that topic's round. Mixed and focused
rounds can be paused separately.

Type the missing form and press Enter. Feedback shows the completed sentence, a
brief explanation and the gap's next FSRS review date. The selector rotates
examples, favors due reviews and uses recurring mistakes from recent corrections
of translations into the learning language to prioritize topics. The shortcut in
sentence feedback opens the topic of that mistake. Use **Practice early** when
caught up, or opt into early reviews in the round settings.

**Dutch** uses a built-in set of gaps, so it needs no AI provider. A round can be
shorter when fewer gaps are eligible. The set also recognizes known expressions
such as *wachten op*, and the shortcut starts with the one you missed. The
translation of the sentence appears only with the correction, below the completed
sentence. It is available when your reference language is English, French, Italian,
German or Spanish. Other reference languages show the correction without it.

**Every other language** gets its gaps from the AI provider for practice. One
request writes short sentences with a gap and a translation. You see the translation
above the gap before you answer, because the sentence alone may allow more than one
form. The request also receives recent grammar mistakes from your own translations, so
that new gaps can practise the same rules. A second request solves the gaps
without seeing the intended answers and writes the explanations. Lexifluent keeps
a gap only when this second request finds exactly the intended answer and reports
no problem with the sentence. It also rejects a translation that contains notes,
because those could give the answer away.

Approved gaps stay in the catalog and return for review like the Dutch ones. New
ones are written only when fewer new or due gaps are left than a round needs,
usually in the background after you finish a round. The first visit in a new
profile can therefore take a while. If too few gaps pass, the page says how many
did, and the next attempt continues from those.

**Tracking → Progress → Grammar practice** shows answers, accuracy, new
exercises and reviews due by topic. The mode also appears in **Full practice**,
the daily completion markers, Overall progress, and the Activity calendar.

## Word Order and Phrase and Clause Order

**Practice → Sentences → Word order** uses short blocks for the position of
individual words and short phrases. It carries over Sentence builder's
existing rounds, drafts and history. **Phrase and clause order** instead uses
four to seven intact multiword units, such as a subject phrase, a time phrase or
a whole subordinate clause. It practises larger sentence structures, including
fronted clauses, embedded clauses and coordination.

From 0.9.40, a block in Word order no longer joins words whose order is up to you. In *de
pan staat al op het fornuis*, *staat* and *al* are two blocks, so you decide
whether *al* comes before or after the verb. Only words with a fixed order share a
block: a noun with its article and adjectives, a short phrase such as *op het fornuis*, an adverb with
the word it modifies (*steeds later*), and *te* with its infinitive. The reviewer
rejects other groups. Exercises approved by earlier versions keep their blocks.

From 0.9.35, a subordinate clause can be one block, or two blocks cut right after
its subject, as in *dat de supermarkt | weer open is*. You then place the part with
the verb yourself. The reviewer rejects a cut elsewhere in the clause. In *omdat Noor
graag | een potje schaak speelt*, for example, *graag* belongs with the verb.

The generator requests 5–10 solution tiles for Word order and 4–7 for
Phrase and clause order, plus exactly the selected number of extra blocks.
[Commas](#commas-as-blocks) do not count towards these numbers.
The reference text must be a natural translation of the sentence. Newly generated exercises
are rejected locally if the translation just copies the original, even
with different case or punctuation. German clauses with *weil*, *obwohl*
or *sodass* also need a comma in the sentence. German phrase rounds check
for an article left on the previous tile, as in *Heute weht ein | starker Wind*.
The independent solver knows
how many blocks to leave out and must identify the distractors itself.
Both modes check the shuffled
blocks independently before saving. From 0.8.33, new rounds in both modes
skip questions prepared under the older review rules. Rounds already in
progress and recorded scores keep their original answers and grading.

Read the reference-language prompt, then click the learning-language blocks in order. To correct
your sentence, drag a block to another place. It follows the pointer, and the
other blocks move aside to show a dashed gap where it will land. You can also
drag an available block straight into the sentence, or drag or click a block to return
it to the bank. Press Esc during a drag to put the block back. With the keyboard,
press Space on a block to move it between lists and Ctrl+Left or Ctrl+Right to
reorder a selected block. Blocks stay lowercase while you solve, and the
correction shows the original capitalization. Each mode has its own **Round
options**, drafts, standby and progress. Options include round length, extra
blocks and early vocabulary review.

### Commas as blocks

From 0.9.32, a comma is a block of its own in both modes. In *ik blijf thuis, omdat
het regent*, the block *thuis* no longer shows that the clause ends there, so
you decide where the comma goes. An extra block never contains a comma. In a sentence
with two commas, it does not matter which of them you use first. A decimal
comma, as in *3,5 euro*, stays inside its block.

From 0.9.33, you can leave out a comma that is optional. *Ik blijf thuis omdat het
regent* is correct too, and the feedback shows the sentence with its comma. A comma
that the language requires still counts as a missing block, such as the one before *weil* in
German, or before a Dutch relative clause that only adds a detail: *krentenbollen, die
bovendien vers zijn*. An AI request [decides](#how-sentences-are-prepared-and-checked)
which of the two it is.

Exercises saved by earlier versions were converted, including unfinished rounds
and prepared questions. Their scores did not change.

### How sentences are prepared and checked

When you request one to three distractors, the writer can supply one spare
to replace a duplicate. The exercise still has exactly the requested number.
For phrase ordering, the writer supplies each block as a list of at least
two words, including distractors. The solver and learner receive the
joined phrases as indivisible blocks.
A malformed draft can get a focused repair for the same word and pattern
within the round’s existing limit of two draft attempts per requested item.
If a reviewer rejects one sentence, the writer can revise that word and
pattern using the rejection reason. Every revision goes through both
independent checks again.

Every word in a round gets its own sentence. The writer sees up to six
sentences of the round's other words and is asked for a different event.
Lexifluent then compares the sentences on your computer. If two share at
least 60% of their words, in any order, the second one is refused and the
writer gets one request for a new sentence with the same word. If that
fails, another word can take the slot, still within the draft limit. The
same comparison covers prepared questions and unfinished drafts from
earlier rounds. A prepared question that repeats another sentence is used
only if the AI request for a new one fails, e.g. while you are offline.

Word order and Phrase and clause order save locally checked drafts and
blind solutions separately from playable questions. After a provider outage
or restart, preparation first uses eligible unseen approvals, then resumes
unfinished reviews before requesting new drafts. A saved solution goes
straight to final review. Recovery handles one question per request so a
second timeout cannot undo a neighbour's approval. This can add requests
after an interruption. A malformed review gets one retry at the same
stage. Unfinished work never counts as a validated question. It can be
reused across round lengths when the vocabulary sense, mode, distractor
count, provider configuration and prompt version still match.

An independent solver reconstructs the sentence from shuffled block text
without seeing the writer’s order or its commas. Lexifluent puts each comma back if the
same blocks still come before it. If an order moves a block across a comma, the
comma may belong elsewhere, so that order is not stored. It is reviewed when you
build it, as described below. Each question has a separate response
slot restricted to its own bank and the required number of blocks.
Lexifluent maps the returned text to block IDs locally. The solver must
reproduce the writer’s full sentence before another request checks grammar
and aligns the two languages. The reviewer separately checks whether the
situation makes sense and whether the target form expresses the saved
word and meaning. From 0.9.34, it also checks that a native speaker would word
the translation that way. *Saffron, which remains scarce, therefore costs more* is
grammatical but stiff, and *Saffron remains scarce, so it costs more* is natural.
Any of these issues rejects the exercise, and the writer gets the reason for its
revision. Exercises approved by earlier versions stay in use. That check
costs additional provider quota.
Each proposed alternative needs its own approval. If another set of blocks
also works, the exercise is ambiguous and gets rejected. Every accepted
order must use each required block exactly once.

**Check answer** compares your sentence with the reviewed orders on your
computer, so most results appear at once. Preparation often reviews only one
order, although several can be right. If you used exactly the required words
in an order that was not reviewed, or if you moved or left out a comma, a short
AI request decides whether your sentence is correct too. For example, *Die Schwester
brachte damals den Kuchen* is as good as *Damals brachte die Schwester den Kuchen*. The request also covers the commas: *omdat het
regent, blijf ik thuis* is accepted, but a comma between a verb and its subject is
not. If no provider answers, a left-out comma counts as missing. The blocks stay locked while you
wait, for up to 45 seconds. An approval counts for that answer only and does
not change the exercise. If no provider answers, only the reviewed orders
count, and the feedback says that your order may be valid too.

For a wrong answer, the dark, color-outlined blocks move along curved paths within **Your
sentence**, starting in your submitted order. Extra blocks move out and
missing blocks slide in. Replay the movement or scrub through it with the
slider. Select **Arrow diagram** to compare the two orders with colored arrows.
Feedback explains the construction and why each selected
extra block is unsuitable. The shared read-aloud controls can play the displayed
model sentence after checking.

New questions use the Word quiz's English-to-Dutch vocabulary selector, including
its review dates and error weights. For a longer round, both modes reuse
eligible, unseen questions that match the other settings before generating the
missing questions. Previous progress is shown when the previous round is resumed.
Results track word order separately and make
difficult constructions more likely in later rounds. The two mode tabs under
**Tracking → Progress** show exact accuracy, partial credit based on the longest
correctly ordered block sequence, and results by construction. Each submission
counts toward Activity and the practice reminder. The same preparer serves a
standby round and Full Practice.
