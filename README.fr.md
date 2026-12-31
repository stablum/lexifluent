# lexifluent

[English](README.md) · [Nederlands](README.nl.md) · **Français** · [Italiano](README.it.md) · [Deutsch](README.de.md) · [Español](README.es.md)

<img src="logo.png" width="96" alt="Logo de Lexifluent">

Lexifluent est une application de bureau pour Windows et Linux qui permet
d’apprendre des langues avec YouTube et des vidéos locales. Elle crée des
sous-titres bilingues pour les vidéos de votre choix, enregistre les mots sur
lesquels vous cliquez dans votre vocabulaire et en tire des exercices de
répétition espacée, le tout dans une seule fenêtre.

- **Bibliothèque YouTube** – suivez des chaînes ou ajoutez des vidéos une à
  une. Lexifluent les télécharge, transcrit la parole avec Whisper, en local ou
  dans le cloud, vérifie et traduit les sous-titres, puis ajoute des chapitres
  bilingues.
- **Sous-titres cliquables** – regardez la vidéo dans mpv avec les deux pistes
  de sous-titres et cliquez sur un mot pour l’enregistrer avec son sens en
  contexte.
- **Entraînement** – quiz de vocabulaire et d’écoute, dictées de mots et de phrases, formes
  verbales, tableaux de conjugaison, transformations de verbes, traduction de phrases, ordre des mots et des
  groupes de mots, grammaire, compréhension écrite et orale, avec une
  répétition espacée qui s’adapte à vous. Une seule page réunit les [paramètres
  de tous les exercices](docs/practice.md#exercise-settings).
- **Paires de langues et profils d’apprentissage** – changez de langue ou
  d’apprenant sans redémarrer. Les personnes qui étudient la même paire peuvent
  suivre leur progression séparément.
- **Fournisseurs d’IA et voix au choix** – OpenAI, un abonnement Claude,
  OpenRouter, Groq, Cloudflare Workers AI et d’autres, avec des voix locales
  Piper ou ZONOS3-Mini, ou des voix Speechify et Cartesia dans le cloud.
- **Paramètres, Fournisseurs d’IA et Ressources** – configurez l’application et
  ses fournisseurs, et consultez le stockage, les transferts réseau et
  l’utilisation de l’IA.
- **Interface en six langues** – anglais, néerlandais, français, italien,
  allemand et espagnol.

`lexifluent_cli.py` exécute le même traitement des sous-titres depuis un
terminal, pour une URL YouTube ou un fichier vidéo local ; l’application de
bureau utilise ce même traitement pour les téléchargements et les réparations.
Voir [Ligne de commande](docs/cli.md).

## Captures d’écran

Ces captures montrent Lexifluent sous Windows, avec l’interface en anglais, une
bibliothèque de vidéos d’exemple et des exercices néerlandais–anglais. Cliquez
sur une image pour l’ouvrir en taille réelle. Voir aussi la [progression du
traitement](docs/library.md#pipeline-progress-and-diagnostics) et les
[préréglages de
voix](docs/comprehension-and-listening.md#voice-presets-and-expression), ou
passez directement au [Démarrage rapide](#démarrage-rapide).

### Bibliothèque YouTube

Parcourez les chaînes épinglées, filtrez les vidéos selon leur état de
téléchargement ou de visionnage et accédez aux chapitres bilingues de la vidéo
sélectionnée.

[![Bibliothèque YouTube avec ses onglets principaux, le sélecteur de paire de langues, les chaînes épinglées, la progression du visionnage et les chapitres bilingues](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Sous-titres cliquables dans mpv

Cliquez sur un mot dans l’une des deux pistes de sous-titres pour l’enregistrer
dans Vocabulaire sous sa forme complète : *voorop* dans *laten we dat voorop
stellen* devient *vooropstellen*. Le mot enregistré *liep* est en vert et
souligné. mpv affiche son sens, *walked*, et indique un clic dans une vidéo.
Lorsque vous cliquez sur plusieurs mots, chaque couleur relie un mot
sélectionné, son sens et le texte correspondant dans le sous-titre traduit.

[![mpv affichant des sous-titres néerlandais et anglais sur une scène de marché, avec le mot cliqué liep mis en évidence et son sens en anglais](docs/screenshots/mpv-clickable-subtitles.jpg)](docs/screenshots/mpv-clickable-subtitles.jpg)

### Vocabulaire et progression

Revoyez les mots enregistrés dans leur contexte, suivez votre score quotidien
pour tous les types d’exercices et choisissez une date dans le calendrier
d’activité.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Vocabulaire enregistré</strong><br>
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Onglet Vocabulaire avec des termes complets comme vooropstellen, les formes cliquées pour chacun et la phrase du sous-titre correspondant au clic sélectionné"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Activité d’entraînement</strong><br>
      <a href="docs/screenshots/practice-activity.png"><img src="docs/screenshots/practice-activity.png" alt="Nombre de réponses par semaine, calendrier d’activité du mois et détail du jour sélectionné"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Progression du vocabulaire</strong><br>
      <a href="docs/screenshots/vocabulary-progress.png"><img src="docs/screenshots/vocabulary-progress.png" alt="Précision quotidienne au quiz de vocabulaire, couverture du vocabulaire et date de la prochaine révision de chaque mot"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Progression de l’entraînement</strong><br>
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Score global d’entraînement jour par jour avec une courbe de tendance lissée, et des onglets pour la progression détaillée par type d’exercice"></a>
    </td>
  </tr>
</table>

### Exercices

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Quiz de vocabulaire · néerlandais → anglais</strong><br>
      <a href="docs/screenshots/word-quiz.png"><img src="docs/screenshots/word-quiz.png" alt="Le pluriel néerlandais huizen, trois choix en anglais et la correction montrant huis et house"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Quiz de vocabulaire · anglais → néerlandais</strong><br>
      <a href="docs/screenshots/reverse-word-quiz.png"><img src="docs/screenshots/reverse-word-quiz.png" alt="Le mot anglais houses à traduire, une indication de pluriel et trois choix en néerlandais"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Mots proches à l’oreille</strong><br>
      <a href="docs/screenshots/sound-quiz.png"><img src="docs/screenshots/sound-quiz.png" alt="Un exercice d’écoute avec réécoute et trois mots néerlandais aux sonorités proches"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Dictée</strong><br>
      <a href="docs/screenshots/dutch-dictation.png"><img src="docs/screenshots/dutch-dictation.png" alt="Une dictée en néerlandais avec réécoute normale ou lente, un sélecteur de voix commun et une transcription en cours"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Transformations verbales</strong><br>
      <a href="docs/screenshots/verb-transformations.png"><img src="docs/screenshots/verb-transformations.png" alt="Une phrase néerlandaise réécrite, avec une remarque sur l’accord et la terminaison verbale corrigée"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Formes verbales</strong><br>
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="Une conjugaison néerlandaise isolée pour un sujet et un temps donnés, avec la forme acceptée et le sens du verbe"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Traduction de phrases · anglais → néerlandais</strong><br>
      <a href="docs/screenshots/sentence-translation.png"><img src="docs/screenshots/sentence-translation.png" alt="Une phrase en anglais et une réponse en néerlandais, avec l’erreur exacte mise en évidence et la phrase corrigée"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Traduction de phrases · néerlandais → anglais</strong><br>
      <a href="docs/screenshots/sentence-translation-into-english.png"><img src="docs/screenshots/sentence-translation-into-english.png" alt="Une phrase en néerlandais et une traduction anglaise en cours"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ordre des mots</strong><br>
      <a href="docs/screenshots/word-order.png"><img src="docs/screenshots/word-order.png" alt="Une traduction néerlandaise partiellement assemblée et les blocs de mots disponibles"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Ordre des groupes et des propositions</strong><br>
      <a href="docs/screenshots/phrase-order.png"><img src="docs/screenshots/phrase-order.png" alt="Une traduction néerlandaise en cours, avec des blocs plus longs formés de groupes de mots et de propositions"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Compréhension écrite</strong><br>
      <a href="docs/screenshots/reading-comprehension.png"><img src="docs/screenshots/reading-comprehension.png" alt="Un article en néerlandais à côté d’une question de compréhension à choix multiples"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Compréhension orale</strong><br>
      <a href="docs/screenshots/listening-comprehension.png"><img src="docs/screenshots/listening-comprehension.png" alt="Les commandes de lecture audio et une question ouverte, pendant que la transcription reste masquée"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Exercices de grammaire</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="Une phrase néerlandaise dont l’article manquait, avec la phrase complétée, sa traduction, une explication et la date de la prochaine révision"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Entraînement complet</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Un entraînement guidé en cours, avec l’exercice actuel, les repères du jour dans la barre latérale et les commandes pour passer ou mettre en pause"></a>
    </td>
  </tr>
</table>

Réglez sur une seule page le nombre de questions, les thèmes et les niveaux de
chaque exercice.

[![L’onglet Paramètres des exercices, avec les paramètres communs au-dessus d’un bloc d’options par exercice](docs/screenshots/exercise-settings.png)](docs/screenshots/exercise-settings.png)

### Bulles de notification

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>Notification combinée</strong><br>
      <a href="docs/screenshots/notification-combined.png"><img src="docs/screenshots/notification-combined.png" alt="Une bulle de notification avec les titres des nouvelles vidéos regroupés et un rappel d’entraînement"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Nouvelles vidéos</strong><br>
      <a href="docs/screenshots/notification-videos.png"><img src="docs/screenshots/notification-videos.png" alt="Trois nouvelles vidéos regroupées sous deux chaînes épinglées"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Rappel d’entraînement</strong><br>
      <a href="docs/screenshots/notification-practice.png"><img src="docs/screenshots/notification-practice.png" alt="Rappel quotidien d’entraînement avec sept jours d’activité et des boutons pour le reporter ou s’entraîner"></a>
    </td>
  </tr>
</table>

### Paramètres, fournisseurs et ressources

Configurez l’application et ses fournisseurs d’IA, consultez l’utilisation des
ressources ou choisissez une paire de langues et, si vous le souhaitez, un nom
d’apprenant.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Paramètres</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Préférences de taille de police, de lecture, de téléchargement, d’arrière-plan et de rappel dans l’onglet Paramètres"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Fournisseurs d’IA</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Tests des profils et ordre des fournisseurs pour le texte et la transcription"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ressources · Stockage</strong><br>
      <a href="docs/screenshots/resources-disk.png"><img src="docs/screenshots/resources-disk.png" alt="Stockage par type de fichier et par paire de langues, avec la liste des fichiers les plus volumineux"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Ressources · Réseau</strong><br>
      <a href="docs/screenshots/resources-network.png"><img src="docs/screenshots/resources-network.png" alt="Historique des téléchargements et des envois, et total des transferts par service"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Ressources · Utilisation de l’IA</strong><br>
      <a href="docs/screenshots/resources-ai.png"><img src="docs/screenshots/resources-ai.png" alt="Historique des tokens par modèle, avec la durée des transcriptions et le nombre de caractères de synthèse vocale"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Ajouter une paire de langues ou un profil</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="Création d’un profil néerlandais–anglais pour Alex"></a>
    </td>
  </tr>
</table>

## Démarrage rapide

Une seule commande installe Lexifluent. Elle installe Git s’il est absent,
clone ce dépôt dans un dossier `lexifluent` de votre dossier personnel et vous
laisse choisir des composants facultatifs comme Whisper en local, les voix
Piper, FFmpeg et mpv.

**Windows** (Windows 10 64 bits, version 1809 ou ultérieure) : ouvrez
**PowerShell** depuis le menu Démarrer et collez cette ligne. Ouvrez ensuite
**lexifluent** depuis le bureau ou le menu Démarrer.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

Sans terminal : faites un clic droit sur
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd),
enregistrez le lien sous forme de fichier, puis double-cliquez dessus.

**Linux et WSL** : collez cette ligne dans un terminal avec votre compte
utilisateur habituel. Ouvrez ensuite **lexifluent** depuis le menu des
applications.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

**Chromebook** : activez l’environnement de développement Linux, puis suivez le
[guide d’installation pour Chromebook](docs/install.md#chromebook) pour Intel,
AMD ou ARM64.

Depuis un terminal, `uv run --no-sync python -m lexifluent` ouvre l’application
de bureau (`lexifluent.pyw` sous Windows).

Si vous avez déjà un clone ou une [archive du code
source](https://github.com/stablum/lexifluent/tags) extraite, exécutez plutôt
**launch.cmd** ou `sh ./install.sh` dans ce dossier.

**Mises à jour** : Lexifluent recherche les nouvelles versions et signale dans
la barre d’état qu’une **mise à jour est disponible**. Si vous utilisez un
clone Git, cliquez sur ce message pour mettre à jour et rouvrir l’application.
Sous Windows, vous pouvez aussi quitter Lexifluent et double-cliquer sur
**update.cmd**.

**Premiers pas** : dans **Fournisseurs d’IA**, ajoutez un profil de fournisseur
de texte pour la traduction, les chapitres et les exercices. Ajoutez ensuite
une chaîne ou une vidéo dans la **Bibliothèque YouTube**.

[Installation, lancement et mise à jour](docs/install.md) présente toutes les
options, et [Dépannage](docs/troubleshooting.md) vous aide si l’installation
échoue.

## Documentation

Les pages de documentation sont en anglais.

| Page | Contenu |
| --- | --- |
| [Installation, lancement et mise à jour](docs/install.md) | Installation sous Windows, Linux, Chromebook et WSL, composants facultatifs, mises à jour, lancement à l’ouverture de session |
| [Bibliothèque de bureau](docs/library.md) | Chaînes, vidéos individuelles, notifications, Ressources, apparence, langues de l’interface, lecture dans mpv et mots cliquables |
| [Exercices](docs/practice.md) | Quiz de vocabulaire et d’écoute, verbes, traduction de phrases, grammaire, ordre des mots, Entraînement complet |
| [Compréhension et écoute](docs/comprehension-and-listening.md) | Compréhension écrite et orale, dictée, voix des exercices |
| [Paires de langues](docs/language-pairs.md) | Créer, nommer et changer de profil d’apprentissage |
| [Fournisseurs d’IA](docs/ai-providers.md) | Profils des fournisseurs, ordre des fournisseurs de texte, routage adaptatif, tests des profils |
| [Traitement des sous-titres](docs/subtitle-pipeline.md) | Téléchargement, transcription, vérification, traduction, chapitres et condensation des sous-titres |
| [Ligne de commande](docs/cli.md) | Exemples pour `lexifluent_cli.py` et toutes les options |
| [Valeurs par défaut](docs/defaults.md) | Tableau de référence des paramètres par défaut |
| [Données, catalogues et sauvegardes](docs/data-and-backups.md) | Emplacement des données, sauvegardes automatiques et restauration, migrations de schéma, journaux |
| [Dépannage](docs/troubleshooting.md) | Problèmes courants et limites connues |
| [Architecture](docs/architecture.md) | Choix de conception, plan des modules, règles à respecter pour la maintenance |
| [Développement](docs/development.md) | Tests, traductions de l’interface, gestion des versions et publications |

## Licence

Ce dépôt est distribué sous la licence publique générale GNU (GPL), version 3.
Voir [LICENSE](LICENSE).

