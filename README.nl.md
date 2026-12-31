# lexifluent

[English](README.md) · **Nederlands** · [Français](README.fr.md) · [Italiano](README.it.md) · [Deutsch](README.de.md) · [Español](README.es.md)

<img src="logo.png" width="96" alt="Logo van Lexifluent">

Lexifluent is een desktopapp voor Windows en Linux waarmee je talen leert met
YouTube en lokale video's. De app maakt tweetalige ondertitels bij de video's
die je kiest, bewaart de woorden die je aanklikt als woordenschat en maakt daar
oefeningen met gespreide herhaling van, allemaal in één venster.

- **YouTube-bibliotheek** – volg kanalen of voeg losse video's toe. Lexifluent
  downloadt ze, zet de spraak met Whisper om in tekst (lokaal of in de cloud),
  controleert en vertaalt de ondertitels en voegt tweetalige hoofdstukken toe.
- **Aanklikbare ondertitels** – kijk in mpv met beide ondertitelsporen en klik
  op een woord om het met zijn betekenis in de context op te slaan.
- **Oefenen** – woord- en klankquizzen, dictees van woorden en zinnen, werkwoordsvormen,
  vervoegingstabellen en werkwoordtransformaties, zinnen vertalen, woorden en zinsdelen ordenen,
  grammatica en lees- en luisterbegrip, met gespreide herhaling die zich aan
  jou aanpast. Eén pagina bevat de [instellingen van alle
  oefeningen](docs/practice.md#exercise-settings).
- **Talenparen en leerprofielen** – wissel van taal of van leerling zonder
  opnieuw te starten. Wie hetzelfde talenpaar leert, kan toch een eigen
  voortgang bijhouden.
- **Zelf AI-providers en stemmen kiezen** – OpenAI, een Claude-abonnement,
  OpenRouter, Groq, Cloudflare Workers AI en andere, met lokale stemmen van
  Piper of ZONOS3-Mini of cloudstemmen van Speechify en Cartesia.
- **Instellingen, AI-providers en Verbruik** – stel de app en de providers in
  en bekijk opslag, netwerkverkeer en AI-gebruik.
- **Interface in zes talen** – Engels, Nederlands, Frans, Italiaans, Duits en
  Spaans.

`lexifluent_cli.py` voert dezelfde ondertitelverwerking uit vanuit een
terminal, voor een YouTube-URL of een lokaal videobestand; de desktopapp
gebruikt die verwerking ook voor downloads en reparaties. Zie
[Opdrachtregel](docs/cli.md).

## Schermafbeeldingen

Deze afbeeldingen tonen Lexifluent op Windows met de interface in het Engels,
een voorbeeldbibliotheek met video's en oefenmateriaal Nederlands–Engels. Klik
op een afbeelding om die op volledige grootte te openen. Zie ook de [voortgang
van de verwerking](docs/library.md#pipeline-progress-and-diagnostics) en de
[steminstellingen](docs/comprehension-and-listening.md#voice-presets-and-expression),
of ga meteen naar [Snel aan de slag](#snel-aan-de-slag).

### YouTube-bibliotheek

Blader door vastgezette kanalen, filter op download- of kijkstatus en spring
naar tweetalige hoofdstukken in de gekozen video.

[![YouTube-bibliotheek met de hoofdtabbladen, de keuzelijst voor het talenpaar, vastgezette kanalen, kijkvoortgang en tweetalige hoofdstukken](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Aanklikbare ondertitels in mpv

Klik in een van beide ondertitelsporen op een woord om het als volledige term
in Woordenschat op te slaan: *voorop* in *laten we dat voorop stellen* wordt
*vooropstellen*. Het opgeslagen woord *liep* is groen en onderstreept. mpv
toont de betekenis *walked* en telt één klik in één video. Klik je op meerdere
woorden, dan verbindt elke kleur een gekozen woord met zijn betekenis en met de
bijbehorende tekst in de vertaalde ondertitel.

[![mpv met Nederlandse en Engelse ondertitels over een marktscène, met het aangeklikte woord liep gemarkeerd en de Engelse betekenis in beeld](docs/screenshots/mpv-clickable-subtitles.jpg)](docs/screenshots/mpv-clickable-subtitles.jpg)

### Woordenschat en voortgang

Bekijk opgeslagen woorden in hun context, volg je dagelijkse score voor alle
oefenvormen en kies een datum in de activiteitenkalender.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Opgeslagen woordenschat</strong><br>
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Tabblad Woordenschat met volledige termen zoals vooropstellen, de vormen die per term zijn aangeklikt en de ondertitelzin van een gekozen klik"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Oefenactiviteit</strong><br>
      <a href="docs/screenshots/practice-activity.png"><img src="docs/screenshots/practice-activity.png" alt="Aantal antwoorden per week, activiteitenkalender van de maand en de details van een gekozen dag"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Voortgang van de woordenschat</strong><br>
      <a href="docs/screenshots/vocabulary-progress.png"><img src="docs/screenshots/vocabulary-progress.png" alt="Dagelijkse nauwkeurigheid in de woordquiz, dekking van de woordenschat en het volgende herhaalmoment per woord"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Voortgang van het oefenen</strong><br>
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Totale oefenscore per dag met een vloeiende trendlijn, en tabbladen voor de voortgang per soort oefening"></a>
    </td>
  </tr>
</table>

### Oefeningen

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Woordquiz · Nederlands → Engels</strong><br>
      <a href="docs/screenshots/word-quiz.png"><img src="docs/screenshots/word-quiz.png" alt="Het Nederlandse meervoud huizen, drie Engelse keuzes en feedback met huis en house"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Woordquiz · Engels → Nederlands</strong><br>
      <a href="docs/screenshots/reverse-word-quiz.png"><img src="docs/screenshots/reverse-word-quiz.png" alt="De Engelse opgave houses, een aanwijzing voor het meervoud en drie Nederlandse keuzes"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Klankquiz</strong><br>
      <a href="docs/screenshots/sound-quiz.png"><img src="docs/screenshots/sound-quiz.png" alt="Een luisteropgave die je opnieuw kunt afspelen, met drie Nederlandse woorden die op elkaar lijken"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Dictee</strong><br>
      <a href="docs/screenshots/dutch-dictation.png"><img src="docs/screenshots/dutch-dictation.png" alt="Een Nederlands dictee met normaal en langzaam afspelen, een gedeelde stemkeuze en een voorlopige transcriptie"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Werkwoordtransformaties</strong><br>
      <a href="docs/screenshots/verb-transformations.png"><img src="docs/screenshots/verb-transformations.png" alt="Een herschreven Nederlandse zin met feedback over de congruentie en de verbeterde werkwoordsuitgang"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Werkwoordsvormen</strong><br>
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="Een losse Nederlandse vervoeging bij een gegeven onderwerp en tijd, met de goedgekeurde vorm en de betekenis van het werkwoord"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Zinnen vertalen · Engels → Nederlands</strong><br>
      <a href="docs/screenshots/sentence-translation.png"><img src="docs/screenshots/sentence-translation.png" alt="Een Engelse opgave en een Nederlands antwoord met de precieze fout gemarkeerd en de verbeterde zin"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Zinnen vertalen · Nederlands → Engels</strong><br>
      <a href="docs/screenshots/sentence-translation-into-english.png"><img src="docs/screenshots/sentence-translation-into-english.png" alt="Een Nederlandse opgave en een voorlopige Engelse vertaling"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Woordvolgorde</strong><br>
      <a href="docs/screenshots/word-order.png"><img src="docs/screenshots/word-order.png" alt="Een deels samengestelde Nederlandse vertaling en de beschikbare woordblokken"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Volgorde van zinsdelen en bijzinnen</strong><br>
      <a href="docs/screenshots/phrase-order.png"><img src="docs/screenshots/phrase-order.png" alt="Een Nederlandse vertaling in opbouw met langere blokken van zinsdelen en bijzinnen"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Leesbegrip</strong><br>
      <a href="docs/screenshots/reading-comprehension.png"><img src="docs/screenshots/reading-comprehension.png" alt="Een Nederlands artikel naast een meerkeuzevraag over de tekst"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Luisterbegrip</strong><br>
      <a href="docs/screenshots/listening-comprehension.png"><img src="docs/screenshots/listening-comprehension.png" alt="Bediening van de voorgelezen tekst en een open vraag, terwijl het transcript verborgen is"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Grammatica oefenen</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="Een Nederlandse zin waarin het lidwoord ontbrak, met de ingevulde zin, de vertaling, uitleg en het volgende herhaalmoment"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Volledige oefensessie</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Een begeleide oefensessie met de huidige oefenvorm, dagelijkse markeringen in de zijbalk en knoppen om over te slaan en te pauzeren"></a>
    </td>
  </tr>
</table>

Stel op één pagina het aantal vragen, de onderwerpen en de niveaus van elke
oefening in.

[![Het tabblad Oefeninstellingen met de gedeelde instellingen boven een blok met opties per oefening](docs/screenshots/exercise-settings.png)](docs/screenshots/exercise-settings.png)

### Meldingen in het systeemvak

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>Gecombineerde melding</strong><br>
      <a href="docs/screenshots/notification-combined.png"><img src="docs/screenshots/notification-combined.png" alt="Eén ballonmelding met gegroepeerde titels van nieuwe video's en een oefenherinnering"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Nieuwe video's</strong><br>
      <a href="docs/screenshots/notification-videos.png"><img src="docs/screenshots/notification-videos.png" alt="Drie nieuwe video's, gegroepeerd onder twee vastgezette kanalen"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Oefenherinnering</strong><br>
      <a href="docs/screenshots/notification-practice.png"><img src="docs/screenshots/notification-practice.png" alt="Dagelijkse oefenherinnering met zeven dagen activiteit en knoppen om uit te stellen of te oefenen"></a>
    </td>
  </tr>
</table>

### Instellingen, providers en verbruik

Stel de app en de AI-providers in, bekijk het verbruik of kies een talenpaar en
eventueel een naam voor de leerling.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Instellingen</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Voorkeuren voor lettergrootte, afspelen, downloads, achtergrondwerk en herinneringen op het tabblad Instellingen"></a>
    </td>
    <td width="50%" valign="top">
      <strong>AI-providers</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Profieltests en de volgorde van de providers voor tekst en transcriptie"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Verbruik · Schijfgebruik</strong><br>
      <a href="docs/screenshots/resources-disk.png"><img src="docs/screenshots/resources-disk.png" alt="Opslag per bestandstype en talenpaar, met een lijst van de grootste bestanden"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Verbruik · Netwerk</strong><br>
      <a href="docs/screenshots/resources-network.png"><img src="docs/screenshots/resources-network.png" alt="Verloop van downloads en uploads en de totale overdracht per dienst"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Verbruik · AI-gebruik</strong><br>
      <a href="docs/screenshots/resources-ai.png"><img src="docs/screenshots/resources-ai.png" alt="Tokenverbruik per model, met daarnaast de duur van transcripties en het aantal tekens voor spraak"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Talenpaar of profiel toevoegen</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="Een profiel Nederlands–Engels aanmaken voor Alex"></a>
    </td>
  </tr>
</table>

## Snel aan de slag

Je installeert Lexifluent met één opdracht. Die installeert Git als dat
ontbreekt, kloont deze repository naar een map `lexifluent` in je persoonlijke
map en laat je optionele onderdelen kiezen, zoals lokale Whisper,
Piper-stemmen, FFmpeg en mpv.

**Windows** (64-bits Windows 10 versie 1809 of nieuwer): open **PowerShell**
via het menu Start en plak deze regel. Open daarna **lexifluent** vanaf het
bureaublad of via het menu Start.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

Zonder terminal: klik met de rechtermuisknop op
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd),
sla de link op als bestand en dubbelklik erop.

**Linux en WSL**: plak deze regel in een terminal als gewone gebruiker. Open
daarna **lexifluent** via het programmamenu.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

**Chromebook**: schakel de Linux-ontwikkelomgeving in en volg daarna de
[installatiehandleiding voor Chromebook](docs/install.md#chromebook) voor
Intel, AMD of ARM64.

Vanuit een terminal opent `uv run --no-sync python -m lexifluent` de desktopapp
(`lexifluent.pyw` op Windows).

Heb je al een kloon of een uitgepakt
[broncodearchief](https://github.com/stablum/lexifluent/tags), voer dan in die
map **launch.cmd** of `sh ./install.sh` uit.

**Updates**: Lexifluent controleert op nieuwe versies en meldt in de statusbalk
dat er een **update beschikbaar** is. Werk je met een Git-kloon, klik dan op
die melding om de app bij te werken en opnieuw te openen. Op Windows kun je
Lexifluent ook afsluiten en op **update.cmd** dubbelklikken.

**Eerste stappen**: voeg bij **AI-providers** een profiel van een tekstprovider
toe voor vertalingen, hoofdstukken en oefeningen. Voeg daarna een kanaal of een
losse video toe in de **YouTube-bibliotheek**.

[Installeren, starten en bijwerken](docs/install.md) beschrijft alle
mogelijkheden en [Problemen oplossen](docs/troubleshooting.md) helpt als de
installatie mislukt.

## Documentatie

De documentatiepagina's zijn in het Engels.

| Pagina | Wat je er vindt |
| --- | --- |
| [Installeren, starten en bijwerken](docs/install.md) | Installatie op Windows, Linux, Chromebook en WSL, optionele onderdelen, updates, starten bij aanmelden |
| [Desktopbibliotheek](docs/library.md) | Kanalen, losse video's, meldingen, Verbruik, weergave, interfacetalen, afspelen in mpv en aanklikbare woorden |
| [Oefeningen](docs/practice.md) | Woord- en klankquizzen, werkwoorden, zinnen vertalen, grammatica, woordvolgorde, Volledige oefensessie |
| [Begrip en luisteren](docs/comprehension-and-listening.md) | Lees- en luisterbegrip, dictee, oefenstemmen |
| [Talenparen](docs/language-pairs.md) | Leerprofielen aanmaken, een naam geven en wisselen |
| [AI-providers](docs/ai-providers.md) | Providerprofielen, volgorde van tekstproviders, adaptieve routering, profieltests |
| [Ondertitelverwerking](docs/subtitle-pipeline.md) | Download, transcriptie, controle, vertaling, hoofdstukken en inkorten van ondertitels |
| [Opdrachtregel](docs/cli.md) | Voorbeelden voor `lexifluent_cli.py` en alle opties |
| [Standaardwaarden](docs/defaults.md) | Naslagtabel met de standaardinstellingen |
| [Gegevens, catalogi en back-ups](docs/data-and-backups.md) | Waar gegevens staan, automatische back-ups en herstel, schemamigraties, logboeken |
| [Problemen oplossen](docs/troubleshooting.md) | Veelvoorkomende problemen en bekende beperkingen |
| [Architectuur](docs/architecture.md) | Ontwerpkeuzes, overzicht van modules, regels voor onderhoud |
| [Ontwikkeling](docs/development.md) | Tests, vertalingen van de interface, versies en releases |

## Licentie

Deze repository valt onder de GNU General Public License versie 3. Zie
[LICENSE](LICENSE).

