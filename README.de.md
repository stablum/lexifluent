# lexifluent

[English](README.md) · [Nederlands](README.nl.md) · [Français](README.fr.md) · [Italiano](README.it.md) · **Deutsch** · [Español](README.es.md)

<img src="logo.png" width="96" alt="Lexifluent-Logo">

Lexifluent ist eine Desktop-App für Windows und Linux, mit der du Sprachen mit
YouTube und lokalen Videos lernst. Sie erstellt zweisprachige Untertitel für
die Videos deiner Wahl, speichert angeklickte Wörter in deinem Wortschatz und
macht daraus Übungen mit zeitlich verteilter Wiederholung – alles in einem
Fenster.

- **YouTube-Bibliothek** – folge Kanälen oder füge einzelne Videos hinzu.
  Lexifluent lädt sie herunter, transkribiert die Sprache mit Whisper, lokal
  oder in der Cloud, prüft und übersetzt die Untertitel und ergänzt
  zweisprachige Kapitel.
- **Anklickbare Untertitel** – schau Videos in mpv mit beiden Untertitelspuren
  und klicke auf ein Wort, um es mit seiner Bedeutung im Zusammenhang zu
  speichern.
- **Üben** – Wort- und Hörquiz, Wort- und Satzdiktate, Verbformen, Konjugationstabellen
  und Verbtransformationen, Satzübersetzung, Wort- und Satzgliedstellung, Grammatik sowie Lese- und
  Hörverstehen, mit verteilter Wiederholung, die sich an dich anpasst. Auf
  einer Seite findest du die [Einstellungen aller
  Übungen](docs/practice.md#exercise-settings).
- **Sprachpaare und Lernprofile** – wechsle ohne Neustart zwischen Sprachen
  oder Lernenden. Wer dasselbe Sprachpaar lernt, kann trotzdem einen eigenen
  Lernfortschritt führen.
- **KI-Anbieter und Stimmen nach Wahl** – OpenAI, ein Claude-Abo, OpenRouter,
  Groq, Cloudflare Workers AI und weitere, dazu lokale Stimmen von Piper oder
  ZONOS3-Mini oder Cloud-Stimmen von Speechify und Cartesia.
- **Einstellungen, KI-Anbieter und Ressourcen** – richte die App und ihre
  Anbieter ein und behalte Speicherplatz, Netzwerkverkehr und KI-Nutzung im
  Blick.
- **Oberfläche in sechs Sprachen** – Englisch, Niederländisch, Französisch,
  Italienisch, Deutsch und Spanisch.

`lexifluent_cli.py` führt dieselbe Untertitelverarbeitung im Terminal aus, für
eine YouTube-URL oder eine lokale Videodatei; die Desktop-App nutzt sie ebenso
für Downloads und Reparaturen. Siehe [Befehlszeile](docs/cli.md).

## Screenshots

Diese Bilder zeigen Lexifluent unter Windows mit englischer Oberfläche, einer
Beispielbibliothek und Übungsdaten für Niederländisch–Englisch. Klicke auf ein
Bild, um es in voller Größe zu öffnen. Siehe auch [Fortschritt der
Verarbeitung](docs/library.md#pipeline-progress-and-diagnostics) und
[Stimmvorgaben](docs/comprehension-and-listening.md#voice-presets-and-expression),
oder springe direkt zum [Schnellstart](#schnellstart).

### YouTube-Bibliothek

Durchsuche angeheftete Kanäle, filtere nach Download- oder Wiedergabestatus und
springe zu zweisprachigen Kapiteln im ausgewählten Video.

[![YouTube-Bibliothek mit den Hauptregisterkarten, der Auswahl des Sprachpaars, angehefteten Kanälen, Wiedergabefortschritt und zweisprachigen Kapiteln](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Anklickbare Untertitel in mpv

Klicke in einer der beiden Untertitelspuren auf ein Wort, um es als
vollständigen Begriff im Wortschatz zu speichern: Aus *voorop* in *laten we dat
voorop stellen* wird *vooropstellen*. Das gespeicherte Wort *liep* ist grün und
unterstrichen. mpv zeigt die Bedeutung *walked* und zählt einen Klick in einem
Video. Wenn du mehrere Wörter anklickst, verbindet jede Farbe ein ausgewähltes
Wort mit seiner Bedeutung und der passenden Stelle im übersetzten Untertitel.

[![mpv mit niederländischen und englischen Untertiteln über einer Marktszene, das angeklickte Wort liep ist hervorgehoben und seine englische Bedeutung wird angezeigt](docs/screenshots/mpv-clickable-subtitles.jpg)](docs/screenshots/mpv-clickable-subtitles.jpg)

### Wortschatz und Fortschritt

Sieh dir gespeicherte Wörter im Zusammenhang an, verfolge deine Tageswertung
über alle Übungsarten und wähle im Aktivitätskalender ein Datum aus.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Gespeicherter Wortschatz</strong><br>
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Registerkarte Wortschatz mit vollständigen Begriffen wie vooropstellen, den jeweils angeklickten Formen und dem Untertitelsatz eines ausgewählten Klicks"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Übungsaktivität</strong><br>
      <a href="docs/screenshots/practice-activity.png"><img src="docs/screenshots/practice-activity.png" alt="Antworten pro Woche, Aktivitätskalender des Monats und Details zu einem ausgewählten Tag"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Fortschritt beim Wortschatz</strong><br>
      <a href="docs/screenshots/vocabulary-progress.png"><img src="docs/screenshots/vocabulary-progress.png" alt="Tägliche Trefferquote im Wortquiz, Abdeckung des Wortschatzes und nächster Wiederholungstermin für jedes Wort"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Fortschritt beim Üben</strong><br>
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Gesamtwertung der Übungen pro Tag mit geglätteter Trendlinie und Registerkarten für den genauen Fortschritt je Übungsart"></a>
    </td>
  </tr>
</table>

### Übungen

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Wortquiz · Niederländisch → Englisch</strong><br>
      <a href="docs/screenshots/word-quiz.png"><img src="docs/screenshots/word-quiz.png" alt="Der niederländische Plural huizen, drei englische Antworten zur Auswahl und die Auflösung mit huis und house"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Wortquiz · Englisch → Niederländisch</strong><br>
      <a href="docs/screenshots/reverse-word-quiz.png"><img src="docs/screenshots/reverse-word-quiz.png" alt="Das englische Wort houses als Aufgabe, ein Hinweis auf den Plural und drei niederländische Antworten zur Auswahl"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ähnlich klingende Wörter</strong><br>
      <a href="docs/screenshots/sound-quiz.png"><img src="docs/screenshots/sound-quiz.png" alt="Eine Höraufgabe, die sich erneut abspielen lässt, mit drei ähnlich klingenden niederländischen Wörtern"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Diktat</strong><br>
      <a href="docs/screenshots/dutch-dictation.png"><img src="docs/screenshots/dutch-dictation.png" alt="Ein niederländisches Diktat mit normaler und langsamer Wiedergabe, gemeinsamer Stimmauswahl und einer angefangenen Mitschrift"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Verbtransformationen</strong><br>
      <a href="docs/screenshots/verb-transformations.png"><img src="docs/screenshots/verb-transformations.png" alt="Ein umgeformter niederländischer Satz mit einem Hinweis zur Kongruenz und der korrigierten Verbendung"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Verbformen</strong><br>
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="Eine einzelne niederländische Verbform zu einem vorgegebenen Subjekt und Tempus mit der akzeptierten Lösung und der Bedeutung des Verbs"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Satzübersetzung · Englisch → Niederländisch</strong><br>
      <a href="docs/screenshots/sentence-translation.png"><img src="docs/screenshots/sentence-translation.png" alt="Ein englischer Satz und eine niederländische Antwort, in der die genaue Fehlerstelle hervorgehoben ist, mit dem korrigierten Satz"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Satzübersetzung · Niederländisch → Englisch</strong><br>
      <a href="docs/screenshots/sentence-translation-into-english.png"><img src="docs/screenshots/sentence-translation-into-english.png" alt="Ein niederländischer Satz und eine angefangene englische Übersetzung"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Wortstellung</strong><br>
      <a href="docs/screenshots/word-order.png"><img src="docs/screenshots/word-order.png" alt="Eine teilweise zusammengesetzte niederländische Übersetzung und die verfügbaren Wortblöcke"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Satzglied- und Teilsatzstellung</strong><br>
      <a href="docs/screenshots/phrase-order.png"><img src="docs/screenshots/phrase-order.png" alt="Eine angefangene niederländische Übersetzung aus längeren Blöcken mit Satzgliedern und Teilsätzen"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Leseverstehen</strong><br>
      <a href="docs/screenshots/reading-comprehension.png"><img src="docs/screenshots/reading-comprehension.png" alt="Ein niederländischer Artikel neben einer Multiple-Choice-Frage zum Text"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Hörverstehen</strong><br>
      <a href="docs/screenshots/listening-comprehension.png"><img src="docs/screenshots/listening-comprehension.png" alt="Bedienelemente für den vorgelesenen Text und eine offene Frage, während der Text verborgen bleibt"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Grammatik üben</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="Ein niederländischer Satz mit einer Lücke für den Artikel, dazu der vollständige Satz, seine Übersetzung, eine Erklärung und der nächste Wiederholungstermin"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Kompletttraining</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Ein laufendes geführtes Training mit der aktuellen Übungsart, Tagesmarkierungen in der Seitenleiste und Schaltflächen zum Überspringen und Pausieren"></a>
    </td>
  </tr>
</table>

Lege auf einer Seite die Anzahl der Fragen, die Themen und die Niveaus aller
Übungen fest.

[![Die Registerkarte Übungseinstellungen mit den gemeinsamen Einstellungen über einem Optionsblock für jede Übung](docs/screenshots/exercise-settings.png)](docs/screenshots/exercise-settings.png)

### Benachrichtigungen im Infobereich

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>Kombinierte Benachrichtigung</strong><br>
      <a href="docs/screenshots/notification-combined.png"><img src="docs/screenshots/notification-combined.png" alt="Eine Sprechblase mit gruppierten Titeln neuer Videos und einer fälligen Übungserinnerung"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Neue Videos</strong><br>
      <a href="docs/screenshots/notification-videos.png"><img src="docs/screenshots/notification-videos.png" alt="Drei neue Videos, gruppiert unter zwei angehefteten Kanälen"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Übungserinnerung</strong><br>
      <a href="docs/screenshots/notification-practice.png"><img src="docs/screenshots/notification-practice.png" alt="Tägliche Übungserinnerung mit der Aktivität von sieben Tagen und Schaltflächen zum Verschieben und Üben"></a>
    </td>
  </tr>
</table>

### Einstellungen, Anbieter und Ressourcen

Richte die App und ihre KI-Anbieter ein, sieh dir den Ressourcenverbrauch an
oder wähle ein Sprachpaar und auf Wunsch einen Namen für das Lernprofil.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Einstellungen</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Einstellungen für Schriftgröße, Wiedergabe, Downloads, Hintergrundbetrieb und Erinnerungen auf der Registerkarte Einstellungen"></a>
    </td>
    <td width="50%" valign="top">
      <strong>KI-Anbieter</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Profiltests und die Reihenfolge der Anbieter für Text und Transkription"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ressourcen · Speicherplatz</strong><br>
      <a href="docs/screenshots/resources-disk.png"><img src="docs/screenshots/resources-disk.png" alt="Speicherplatz nach Dateityp und Sprachpaar mit einer Liste der größten Dateien"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Ressourcen · Netzwerk</strong><br>
      <a href="docs/screenshots/resources-network.png"><img src="docs/screenshots/resources-network.png" alt="Verlauf der Downloads und Uploads und übertragene Datenmenge je Dienst"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ressourcen · KI-Nutzung</strong><br>
      <a href="docs/screenshots/resources-ai.png"><img src="docs/screenshots/resources-ai.png" alt="Token-Verlauf nach Modell, dazu die Dauer der Transkriptionen und die Zeichenzahl der Sprachausgabe"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Sprachpaar oder Profil hinzufügen</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="Ein Profil Niederländisch–Englisch für Alex wird erstellt"></a>
    </td>
  </tr>
</table>

## Schnellstart

Ein einziger Befehl installiert Lexifluent. Er installiert Git, falls es fehlt,
klont dieses Repository in einen Ordner `lexifluent` in deinem Benutzerordner
und lässt dich optionale Komponenten auswählen, etwa Whisper für lokale
Transkription, Piper-Stimmen, FFmpeg und mpv.

**Windows** (64-Bit-Version von Windows 10, Version 1809 oder neuer): Öffne
**PowerShell** über das Startmenü und füge diese Zeile ein. Öffne danach
**lexifluent** über den Desktop oder das Startmenü.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

Ohne Terminal: Klicke mit der rechten Maustaste auf
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd),
speichere den Link als Datei und doppelklicke darauf.

**Linux und WSL**: Füge diese Zeile als normaler Benutzer in ein Terminal ein.
Öffne danach **lexifluent** über das Anwendungsmenü.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

**Chromebook**: Aktiviere die Linux-Entwicklungsumgebung und folge dann der
[Anleitung für Chromebooks](docs/install.md#chromebook) mit Intel, AMD oder
ARM64.

In einem Terminal öffnet `uv run --no-sync python -m lexifluent` die
Desktop-App (`lexifluent.pyw` unter Windows).

Wenn du bereits einen Klon oder ein entpacktes
[Quellcode-Archiv](https://github.com/stablum/lexifluent/tags) hast, führe
stattdessen in diesem Ordner **launch.cmd** oder `sh ./install.sh` aus.

**Updates**: Lexifluent sucht nach neuen Versionen und zeigt in der
Statusleiste an, wenn ein **Update verfügbar** ist. Bei einem Git-Klon klickst
du darauf, um die App zu aktualisieren und neu zu öffnen. Unter Windows kannst
du Lexifluent auch beenden und auf **update.cmd** doppelklicken.

**Erste Schritte**: Füge unter **KI-Anbieter** das Profil eines Textanbieters
für Übersetzung, Kapitel und Übungen hinzu. Füge danach in der
**YouTube-Bibliothek** einen Kanal oder ein einzelnes Video hinzu.

[Installieren, starten und aktualisieren](docs/install.md) beschreibt alle
Möglichkeiten, und [Fehlerbehebung](docs/troubleshooting.md) hilft, wenn die
Einrichtung fehlschlägt.

## Dokumentation

Die Dokumentationsseiten sind auf Englisch.

| Seite | Inhalt |
| --- | --- |
| [Installieren, starten und aktualisieren](docs/install.md) | Einrichtung unter Windows, Linux, Chromebook und WSL, optionale Komponenten, Updates, Start bei der Anmeldung |
| [Desktop-Bibliothek](docs/library.md) | Kanäle, einzelne Videos, Benachrichtigungen, Ressourcen, Darstellung, Sprachen der Oberfläche, Wiedergabe in mpv und anklickbare Wörter |
| [Übungen](docs/practice.md) | Wort- und Hörquiz, Verben, Satzübersetzung, Grammatik, Wortstellung, Kompletttraining |
| [Verstehen und Hören](docs/comprehension-and-listening.md) | Lese- und Hörverstehen, Diktat, Stimmen für die Übungen |
| [Sprachpaare](docs/language-pairs.md) | Lernprofile anlegen, benennen und wechseln |
| [KI-Anbieter](docs/ai-providers.md) | Anbieterprofile, Reihenfolge der Textanbieter, adaptives Routing, Profiltests |
| [Untertitelverarbeitung](docs/subtitle-pipeline.md) | Download, Transkription, Prüfung, Übersetzung, Kapitel und Kürzung der Untertitel |
| [Befehlszeile](docs/cli.md) | Beispiele für `lexifluent_cli.py` und alle Optionen |
| [Standardwerte](docs/defaults.md) | Übersichtstabelle der Standardeinstellungen |
| [Daten, Kataloge und Backups](docs/data-and-backups.md) | Speicherort der Daten, automatische Backups und Wiederherstellung, Schemamigrationen, Protokolle |
| [Fehlerbehebung](docs/troubleshooting.md) | Häufige Probleme und bekannte Einschränkungen |
| [Architektur](docs/architecture.md) | Entwurfsentscheidungen, Modulübersicht, Regeln für die Wartung |
| [Entwicklung](docs/development.md) | Tests, Übersetzungen der Oberfläche, Versionierung und Releases |

## Lizenz

Dieses Repository steht unter der GNU General Public License Version 3. Siehe
[LICENSE](LICENSE).

