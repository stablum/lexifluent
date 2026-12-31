# lexifluent

[English](README.md) · [Nederlands](README.nl.md) · [Français](README.fr.md) · **Italiano** · [Deutsch](README.de.md) · [Español](README.es.md)

<img src="logo.png" width="96" alt="Logo di Lexifluent">

Lexifluent è un’applicazione desktop per Windows e Linux che ti fa imparare le
lingue con YouTube e con i video che hai sul computer. Crea sottotitoli
bilingui per i video che scegli, salva nel vocabolario le parole su cui fai
clic e ne ricava esercizi a ripetizione dilazionata, tutto in un’unica
finestra.

- **Raccolta YouTube** – segui i canali o aggiungi singoli video. Lexifluent li
  scarica, trascrive il parlato con Whisper, in locale o nel cloud, controlla e
  traduce i sottotitoli e aggiunge capitoli bilingui.
- **Sottotitoli cliccabili** – guarda i video in mpv con entrambe le tracce dei
  sottotitoli e fai clic su una parola per salvarla con il suo significato nel
  contesto.
- **Esercizi** – quiz di parole e di ascolto, dettati di parole e di frasi, forme verbali,
  tabelle di coniugazione, trasformazioni di verbi, traduzione di frasi, ordine delle parole e dei sintagmi, grammatica,
  comprensione scritta e orale, con una ripetizione dilazionata che si adatta a
  te. Un’unica pagina raccoglie le [impostazioni di tutti gli
  esercizi](docs/practice.md#exercise-settings).
- **Coppie di lingue e profili personali** – cambia lingua o studente senza
  riavviare. Chi studia la stessa coppia di lingue può tenere separati i propri
  progressi.
- **Provider IA e voci a tua scelta** – OpenAI, un abbonamento Claude,
  OpenRouter, Groq, Cloudflare Workers AI e altri, con le voci locali di Piper
  o ZONOS3-Mini oppure quelle nel cloud di Speechify e Cartesia.
- **Impostazioni, Provider IA e Risorse** – configura l’applicazione e i suoi
  provider e controlla lo spazio occupato, il traffico di rete e l’utilizzo
  dell’IA.
- **Interfaccia in sei lingue** – inglese, olandese, francese, italiano,
  tedesco e spagnolo.

`lexifluent_cli.py` esegue la stessa elaborazione dei sottotitoli da terminale,
per un URL di YouTube o un file video locale; l’applicazione desktop usa la
stessa elaborazione per i download e le riparazioni. Vedi [Riga di
comando](docs/cli.md).

## Schermate

Queste schermate mostrano Lexifluent su Windows con l’interfaccia in inglese,
una raccolta di video di esempio ed esercizi olandese–inglese. Fai clic su
un’immagine per aprirla a dimensione intera. Vedi anche l’[avanzamento
dell’elaborazione](docs/library.md#pipeline-progress-and-diagnostics) e gli
[stili di voce
predefiniti](docs/comprehension-and-listening.md#voice-presets-and-expression),
oppure vai subito alla [Guida rapida](#guida-rapida).

### Raccolta YouTube

Sfoglia i canali fissati, filtra i video in base allo stato di download o di
visione e raggiungi i capitoli bilingui del video selezionato.

[![Raccolta YouTube con le schede principali, il selettore della coppia di lingue, i canali fissati, l’avanzamento della visione e i capitoli bilingui](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Sottotitoli cliccabili in mpv

Fai clic su una parola in una delle due tracce dei sottotitoli per salvarla nel
Vocabolario come termine completo: *voorop* in *laten we dat voorop stellen*
diventa *vooropstellen*. La parola salvata *liep* è verde e sottolineata. mpv
mostra il significato *walked* e segnala un clic in un video. Quando fai clic
su più parole, ogni colore collega una parola selezionata, il suo significato e
il testo corrispondente nel sottotitolo tradotto.

[![mpv con sottotitoli in olandese e in inglese su una scena di mercato, con la parola liep evidenziata dopo il clic e il suo significato in inglese](docs/screenshots/mpv-clickable-subtitles.jpg)](docs/screenshots/mpv-clickable-subtitles.jpg)

### Vocabolario e progressi

Rivedi le parole salvate nel loro contesto, segui il punteggio giornaliero di
tutti i tipi di esercizio e scegli una data nel calendario delle attività.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Vocabolario salvato</strong><br>
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Scheda Vocabolario con termini completi come vooropstellen, le forme su cui è stato fatto clic e la frase del sottotitolo per il clic selezionato"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Attività degli esercizi</strong><br>
      <a href="docs/screenshots/practice-activity.png"><img src="docs/screenshots/practice-activity.png" alt="Numero di risposte per settimana, calendario mensile delle attività e dettaglio del giorno selezionato"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Progressi del vocabolario</strong><br>
      <a href="docs/screenshots/vocabulary-progress.png"><img src="docs/screenshots/vocabulary-progress.png" alt="Precisione giornaliera nel quiz di parole, copertura del vocabolario e data del prossimo ripasso di ogni parola"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Progressi negli esercizi</strong><br>
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Punteggio complessivo degli esercizi giorno per giorno con una linea di tendenza smussata, e schede per i progressi dettagliati di ogni tipo di esercizio"></a>
    </td>
  </tr>
</table>

### Esercizi

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Quiz di parole · olandese → inglese</strong><br>
      <a href="docs/screenshots/word-quiz.png"><img src="docs/screenshots/word-quiz.png" alt="Il plurale olandese huizen, tre opzioni in inglese e la correzione con huis e house"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Quiz di parole · inglese → olandese</strong><br>
      <a href="docs/screenshots/reverse-word-quiz.png"><img src="docs/screenshots/reverse-word-quiz.png" alt="La parola inglese houses da tradurre, un’indicazione del plurale e tre opzioni in olandese"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Parole dal suono simile</strong><br>
      <a href="docs/screenshots/sound-quiz.png"><img src="docs/screenshots/sound-quiz.png" alt="Un esercizio di ascolto con riascolto e tre parole olandesi dal suono simile"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Dettato</strong><br>
      <a href="docs/screenshots/dutch-dictation.png"><img src="docs/screenshots/dutch-dictation.png" alt="Un dettato in olandese con riascolto normale e lento, un selettore della voce condiviso e una trascrizione in corso"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Trasformazioni verbali</strong><br>
      <a href="docs/screenshots/verb-transformations.png"><img src="docs/screenshots/verb-transformations.png" alt="Una frase olandese riscritta, con una nota sulla concordanza e la desinenza verbale corretta"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Forme verbali</strong><br>
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="Una singola coniugazione olandese per un soggetto e un tempo dati, con la forma accettata e il significato del verbo"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Traduzione di frasi · inglese → olandese</strong><br>
      <a href="docs/screenshots/sentence-translation.png"><img src="docs/screenshots/sentence-translation.png" alt="Una frase in inglese e una risposta in olandese, con l’errore esatto evidenziato e la frase corretta"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Traduzione di frasi · olandese → inglese</strong><br>
      <a href="docs/screenshots/sentence-translation-into-english.png"><img src="docs/screenshots/sentence-translation-into-english.png" alt="Una frase in olandese e una traduzione inglese in corso"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ordine delle parole</strong><br>
      <a href="docs/screenshots/word-order.png"><img src="docs/screenshots/word-order.png" alt="Una traduzione olandese composta in parte e i blocchi di parole disponibili"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Ordine di sintagmi e proposizioni</strong><br>
      <a href="docs/screenshots/phrase-order.png"><img src="docs/screenshots/phrase-order.png" alt="Una traduzione olandese in corso con blocchi più lunghi, formati da sintagmi e proposizioni"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Comprensione scritta</strong><br>
      <a href="docs/screenshots/reading-comprehension.png"><img src="docs/screenshots/reading-comprehension.png" alt="Un articolo in olandese accanto a una domanda di comprensione a scelta multipla"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Comprensione orale</strong><br>
      <a href="docs/screenshots/listening-comprehension.png"><img src="docs/screenshots/listening-comprehension.png" alt="I comandi di ascolto e una domanda aperta, con la trascrizione nascosta"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Esercizi di grammatica</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="Una frase olandese in cui mancava l’articolo, con la frase completata, la traduzione, una spiegazione e la data del prossimo ripasso"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Allenamento completo</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Un allenamento guidato in corso, con l’esercizio attuale, gli indicatori giornalieri nella barra laterale e i comandi per saltare e mettere in pausa"></a>
    </td>
  </tr>
</table>

Imposta in un’unica pagina il numero di domande, gli argomenti e i livelli di
ogni esercizio.

[![La scheda Impostazioni degli esercizi, con le impostazioni comuni sopra un blocco di opzioni per ogni esercizio](docs/screenshots/exercise-settings.png)](docs/screenshots/exercise-settings.png)

### Notifiche nella barra delle applicazioni

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>Notifica combinata</strong><br>
      <a href="docs/screenshots/notification-combined.png"><img src="docs/screenshots/notification-combined.png" alt="Un’unica notifica con i titoli dei nuovi video raggruppati e un promemoria degli esercizi"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Nuovi video</strong><br>
      <a href="docs/screenshots/notification-videos.png"><img src="docs/screenshots/notification-videos.png" alt="Tre nuovi video raggruppati sotto due canali fissati"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Promemoria degli esercizi</strong><br>
      <a href="docs/screenshots/notification-practice.png"><img src="docs/screenshots/notification-practice.png" alt="Promemoria quotidiano degli esercizi con sette giorni di attività e i pulsanti per rinviare o esercitarsi"></a>
    </td>
  </tr>
</table>

### Impostazioni, provider e risorse

Configura l’applicazione e i suoi provider IA, controlla l’utilizzo delle
risorse oppure scegli una coppia di lingue e, se vuoi, il nome di chi studia.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Impostazioni</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Preferenze per dimensione dei caratteri, riproduzione, download, attività in background e promemoria nella scheda Impostazioni"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Provider IA</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Test dei profili e ordine dei provider per il testo e la trascrizione"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Risorse · Utilizzo del disco</strong><br>
      <a href="docs/screenshots/resources-disk.png"><img src="docs/screenshots/resources-disk.png" alt="Spazio occupato per tipo di file e coppia di lingue, con l’elenco dei file più grandi"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Risorse · Rete</strong><br>
      <a href="docs/screenshots/resources-network.png"><img src="docs/screenshots/resources-network.png" alt="Cronologia di download e upload e totale dei trasferimenti per servizio"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Risorse · Utilizzo dell’IA</strong><br>
      <a href="docs/screenshots/resources-ai.png"><img src="docs/screenshots/resources-ai.png" alt="Cronologia dei token per modello, con la durata delle trascrizioni e il numero di caratteri per la sintesi vocale"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Aggiungi una coppia di lingue o un profilo</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="Creazione di un profilo olandese–inglese per Alex"></a>
    </td>
  </tr>
</table>

## Guida rapida

Per installare Lexifluent basta un comando. Installa Git se manca, clona questo
repository in una cartella `lexifluent` nella tua cartella personale e ti
lascia scegliere componenti facoltativi come Whisper in locale, le voci Piper,
FFmpeg e mpv.

**Windows** (Windows 10 a 64 bit, versione 1809 o successiva): apri
**PowerShell** dal menu Start e incolla questa riga. Poi apri **lexifluent**
dal desktop o dal menu Start.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

Senza terminale: fai clic con il tasto destro su
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd),
salva il link come file e fai doppio clic sul file.

**Linux e WSL**: incolla questa riga in un terminale con il tuo utente normale.
Poi apri **lexifluent** dal menu delle applicazioni.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

**Chromebook**: attiva l’ambiente di sviluppo Linux, poi segui la [guida
all’installazione su Chromebook](docs/install.md#chromebook) per Intel, AMD o
ARM64.

Da un terminale, `uv run --no-sync python -m lexifluent` apre l’applicazione
desktop (`lexifluent.pyw` su Windows).

Se hai già un clone o un [archivio del codice
sorgente](https://github.com/stablum/lexifluent/tags) estratto, esegui invece
**launch.cmd** o `sh ./install.sh` in quella cartella.

**Aggiornamenti**: Lexifluent cerca le nuove versioni e segnala nella barra di
stato quando c’è un **aggiornamento disponibile**. Se usi un clone Git, fai
clic sull’avviso per aggiornare e riaprire l’applicazione. Su Windows puoi
anche chiudere Lexifluent e fare doppio clic su **update.cmd**.

**Primi passi**: in **Provider IA** aggiungi il profilo di un provider di testo
per la traduzione, i capitoli e gli esercizi. Poi aggiungi un canale o un
singolo video nella **Raccolta YouTube**.

[Installazione, avvio e aggiornamento](docs/install.md) descrive tutte le
opzioni e [Risoluzione dei problemi](docs/troubleshooting.md) ti aiuta se
l’installazione non riesce.

## Documentazione

Le pagine della documentazione sono in inglese.

| Pagina | Contenuto |
| --- | --- |
| [Installazione, avvio e aggiornamento](docs/install.md) | Installazione su Windows, Linux, Chromebook e WSL, componenti facoltativi, aggiornamenti, avvio all’accesso |
| [Raccolta desktop](docs/library.md) | Canali, singoli video, notifiche, Risorse, aspetto, lingue dell’interfaccia, riproduzione in mpv e parole cliccabili |
| [Esercizi](docs/practice.md) | Quiz di parole e di ascolto, verbi, traduzione di frasi, grammatica, ordine delle parole, Allenamento completo |
| [Comprensione e ascolto](docs/comprehension-and-listening.md) | Comprensione scritta e orale, dettato, voci per gli esercizi |
| [Coppie di lingue](docs/language-pairs.md) | Creare i profili personali, dare loro un nome e passare dall’uno all’altro |
| [Provider IA](docs/ai-providers.md) | Profili dei provider, ordine dei provider di testo, instradamento adattivo, test dei profili |
| [Elaborazione dei sottotitoli](docs/subtitle-pipeline.md) | Download, trascrizione, controllo, traduzione, capitoli e accorciamento dei sottotitoli |
| [Riga di comando](docs/cli.md) | Esempi per `lexifluent_cli.py` e tutte le opzioni |
| [Valori predefiniti](docs/defaults.md) | Tabella di riferimento delle impostazioni predefinite |
| [Dati, cataloghi e backup](docs/data-and-backups.md) | Dove si trovano i dati, backup automatici e ripristino, migrazioni dello schema, registri |
| [Risoluzione dei problemi](docs/troubleshooting.md) | Problemi comuni e limiti noti |
| [Architettura](docs/architecture.md) | Scelte di progettazione, mappa dei moduli, regole da rispettare nella manutenzione |
| [Sviluppo](docs/development.md) | Test, traduzioni dell’interfaccia, versioni e rilasci |

## Licenza

Questo repository è distribuito con la GNU General Public License versione 3.
Vedi [LICENSE](LICENSE).

