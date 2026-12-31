# lexifluent

**English** · [Nederlands](README.nl.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Deutsch](README.de.md) · [Español](README.es.md)

<img src="logo.png" width="96" alt="Lexifluent logo">

Lexifluent is a Windows and Linux desktop app for learning languages with
YouTube and local videos. It turns the videos you choose into bilingual
subtitles, keeps the words you click as vocabulary, and builds spaced
practice from them, all in one window.

- **YouTube Library** – follow channels or add single videos. Lexifluent
  downloads them, transcribes the speech with local or hosted Whisper, reviews
  and translates the subtitles, and adds bilingual chapters.
- **Clickable subtitles** – watch in mpv with both subtitle tracks and click
  any word to save it with its meaning in context.
- **Practice** – word and sound quizzes, word and sentence dictation, verb forms, conjugation
  tables and verb transformations, sentence translation, word and phrase order,
  grammar, and reading and listening comprehension, with adaptive spaced review.
  One page holds the [settings of every exercise](docs/practice.md#exercise-settings).
- **Language pairs and learner profiles** – switch languages or learners
  without restarting. People studying the same pair can keep separate progress.
- **Your choice of AI providers and voices** – OpenAI, a Claude subscription,
  OpenRouter, Groq, Cloudflare Workers AI and others, with local Piper or
  ZONOS3-Mini voices or cloud Speechify and Cartesia voices.
- **Settings, AI providers and Resources** – configure the app and its
  providers, and inspect storage, network transfers and AI usage.
- **Interface in six languages** – English, Dutch, French, Italian, German
  and Spanish.

`lexifluent_cli.py` runs the same subtitle pipeline from a terminal for a
YouTube URL or a local video file; the desktop app uses the same pipeline for
downloads and repairs. See [Command line](docs/cli.md).

## Screenshots

These captures show Lexifluent on Windows with a sample video library and
Dutch–English practice data. Select any image to open it at full size.
See also [pipeline activity](docs/library.md#pipeline-progress-and-diagnostics) and
[voice presets](docs/comprehension-and-listening.md#voice-presets-and-expression), or jump to [Quick Start](#quick-start).

### YouTube library

Browse pinned channels, filter by download or watch status, and jump to
bilingual chapters in the selected video.

[![YouTube Library with its main tabs, language-pair selector, pinned channels, watch progress, and bilingual chapters](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Clickable subtitles in mpv

Click a word in either subtitle track to save it to Vocabulary as a complete
term: *voorop* in *laten we dat voorop stellen* becomes *vooropstellen*. The saved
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
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Vocabulary tab with complete terms such as vooropstellen, the forms clicked for each, and the subtitle sentence of a selected click"></a>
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
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Overall practice score plotted by day with a smoothed trend line, and tabs for detailed progress by exercise type"></a>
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
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="An isolated Dutch conjugation for a given subject and tense with the accepted form and the verb's meaning"></a>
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
      <strong>Grammar practice</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="A Dutch article gap with the completed sentence, its translation, an explanation, and the next review time"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Full practice</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Guided practice in progress with the current mode, daily sidebar markers, and skip and pause controls"></a>
    </td>
  </tr>
</table>

Set the number of questions, topics and levels of every exercise on one page.

[![The Exercise settings tab with the shared settings above a block of options for each exercise](docs/screenshots/exercise-settings.png)](docs/screenshots/exercise-settings.png)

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
a language pair and an optional learner name.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Settings</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Interface font size, playback, download, background, and reminder preferences in the Settings tab"></a>
    </td>
    <td width="50%" valign="top">
      <strong>AI providers</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Profile tests and the provider orders for text and transcription"></a>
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
      <strong>Add a language pair or profile</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="Creating a Dutch–English profile for Alex"></a>
    </td>
  </tr>
</table>

## Quick Start

One command installs Lexifluent. It installs Git if it is missing, clones this
repository into a `lexifluent` folder in your home folder, and lets you pick
optional engines and tools such as local Whisper, Piper voices, FFmpeg and mpv.

**Windows** (64-bit Windows 10 version 1809 or later): open **PowerShell** from
the Start menu and paste this line. Afterwards, open **lexifluent** from the
desktop or the Start menu.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

Without a terminal: right-click
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd),
save the link as a file and double-click it.

**Linux and WSL**: paste this line in a terminal as your normal user.
Afterwards, open **lexifluent** from the application menu.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

**Chromebook** — Enable the Linux development environment, then follow the
[Chromebook setup guide](docs/install.md#chromebook) for Intel, AMD or ARM64.

From a terminal, `uv run --no-sync python -m lexifluent` opens the desktop app
(`lexifluent.pyw` on Windows).

If you already have a clone or an extracted
[source archive](https://github.com/stablum/lexifluent/tags), run **launch.cmd**
or `sh ./install.sh` in that folder instead.

**Updates**: Lexifluent checks for new versions and shows **Update available**
in the status bar. In a Git checkout, click it to update and reopen the app.
On Windows you can also quit Lexifluent and double-click **update.cmd**.

**First steps**: in **AI providers**, add a text provider profile for
translation, chapters and exercises. Then add a channel or a single video in
**YouTube Library**.

[Install, launch, and update](docs/install.md) covers all options, and
[Troubleshooting](docs/troubleshooting.md) helps when setup fails.

## Documentation

| Page | What it covers |
| --- | --- |
| [Install, launch, and update](docs/install.md) | Windows, Linux, Chromebook and WSL setup, optional engines, updates, start at sign-in |
| [Desktop library](docs/library.md) | Channels, single videos, notifications, Resources, appearance, interface languages, mpv playback and clickable words |
| [Practice exercises](docs/practice.md) | Word and sound quizzes, verbs, sentence translation, grammar, word order, Full practice |
| [Comprehension and listening](docs/comprehension-and-listening.md) | Reading and listening comprehension, dictation, practice voices |
| [Language pairs](docs/language-pairs.md) | Creating, naming and switching learner profiles |
| [AI providers](docs/ai-providers.md) | Provider profiles, text provider orders, adaptive routing, profile tests |
| [Subtitle pipeline](docs/subtitle-pipeline.md) | Download, transcription, review, translation, chapters and compaction |
| [Command line](docs/cli.md) | `lexifluent_cli.py` examples and every option |
| [Defaults](docs/defaults.md) | Reference table of default settings |
| [Data, catalogs, and backups](docs/data-and-backups.md) | Where data lives, automatic backups and restore, schema migrations, ledgers |
| [Troubleshooting](docs/troubleshooting.md) | Common problems and known limitations |
| [Architecture](docs/architecture.md) | Design decisions, module map, maintenance invariants |
| [Development](docs/development.md) | Tests, interface translations, versioning and releases |

## License

This repository is licensed under the GNU General Public License version 3. See
[LICENSE](LICENSE).

