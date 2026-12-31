# Language pairs

Each learner can have a separate profile, even when everyone studies the same languages. Back to the [README](../README.md).

## Create or switch profiles

Open the **language pair selector** beside the desktop tabs and choose
**Add language pair or profile…**. Pick the language you want to learn and
check the reference language you already understand. The dialog starts with
your current reference language. Enter a name if you like and select
**Create profile**. Choosing the same languages again creates a separate
profile. To return to an existing one, choose its entry in the selector.
Lexifluent remembers your last selection and keeps each open profile's
position when you switch back.

An unnamed profile appears as **Dutch · English** until you add another
profile for those languages. Two unnamed profiles appear as
**Dutch · English (1)** and **Dutch · English (2)**. Choose **Rename current
profile…** to give the second one a name like **Dutch · English — Alex**,
or clear the name to restore automatic numbering. Numbers stay with the
profile, and also distinguish people who enter the same name.

Each profile has its own subscriptions, downloads, subtitles, chapters,
download queue, watch history, vocabulary, review schedule, practice rounds,
drafts and activity. You can follow the same channel in two profiles with
different download and notification preferences. Already started work stays
with its original profile. Open profiles continue their channel checks and
share one video-processing slot. The selected profile controls the tray and
new standby practice preparation. Other profiles load when you select them.

Anyone using the app can switch profiles. Interface preferences and
[AI providers](ai-providers.md) are shared. See
[Data, catalogs, and backups](data-and-backups.md#language-pair-catalogs)
for catalog locations and how upgrades preserve existing profiles.

## Learning and reference languages

For example, **Spanish · French** transcribes Spanish videos and produces
French subtitles and vocabulary meanings. Word quizzes and sentence
translations work in both directions inside that pair.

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

When a title-based YouTube download is renamed to its video ID, Lexifluent
moves the course's reference subtitles, backups, and translation checkpoints
alongside the primary subtitles.

On the first visit to **Practice** in each profile, the tab shows
**Opening Practice…** while loading the exercise controls. The word quiz then
reports when it checks saved exercises and vocabulary, waits for background
preparation, or loads a prepared round. If there are no eligible words, it
explains how to get started. If the page cannot open, the tab
[explains the problem](library.md#when-something-goes-wrong) and offers **Try again**.

Additional pairs support subtitles, bilingual chapters, clickable vocabulary,
word quizzes, sentence translation, word and phrase ordering, grammar, reading
comprehension, and practice history. [Grammar topics](practice.md#grammar-practice)
depend on the learning language. Sound quizzes, word and sentence dictation, narrated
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
OpenAI for non-English reference subtitles. The AI check of new subtitles corrects
[words and names](subtitle-pipeline.md#conservative-transcription-review) in every
language that writes spaces between words. Word capture and sentence ordering
are tuned for text with spaces between words.
