# Language pairs

Learning any language against any reference language, and what each pair keeps separately. Back to the [README](../README.md).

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

Each pair's catalog location and the language-role names used in stored
data are described in [Data, catalogs, and backups](data-and-backups.md#language-pair-catalogs).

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
