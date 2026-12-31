# lexifluent

[English](README.md) · [Nederlands](README.nl.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Deutsch](README.de.md) · **Español**

<img src="logo.png" width="96" alt="Logotipo de Lexifluent">

Lexifluent es una aplicación de escritorio para Windows y Linux con la que
puedes aprender idiomas con YouTube y con vídeos de tu ordenador. Crea
subtítulos bilingües para los vídeos que elijas, guarda en tu vocabulario las
palabras en las que haces clic y prepara con ellas ejercicios de repetición
espaciada, todo en una sola ventana.

- **Biblioteca de YouTube** – sigue canales o añade vídeos sueltos. Lexifluent
  los descarga, transcribe el audio con Whisper, en tu equipo o en la nube,
  revisa y traduce los subtítulos y añade capítulos bilingües.
- **Subtítulos interactivos** – mira los vídeos en mpv con las dos pistas de
  subtítulos y haz clic en una palabra para guardarla con su significado en
  contexto.
- **Práctica** – cuestionarios de vocabulario y de sonidos, dictados de palabras y de frases, formas
  verbales, tablas de conjugación, transformación de verbos, traducción de frases, orden de palabras y de grupos
  de palabras, gramática, comprensión lectora y auditiva, con una repetición
  espaciada que se adapta a ti. Una sola página reúne los [ajustes de todos los
  ejercicios](docs/practice.md#exercise-settings).
- **Pares de idiomas y perfiles de aprendizaje** – cambia de idioma o de
  estudiante sin reiniciar. Quienes estudian el mismo par de idiomas pueden
  llevar su progreso por separado.
- **Proveedores de IA y voces a tu elección** – OpenAI, una suscripción a
  Claude, OpenRouter, Groq, Cloudflare Workers AI y otros, con voces locales de
  Piper o ZONOS3-Mini, o voces en la nube de Speechify y Cartesia.
- **Ajustes, Proveedores de IA y Recursos** – configura la aplicación y sus
  proveedores, y consulta el almacenamiento, el tráfico de red y el uso de IA.
- **Interfaz en seis idiomas** – inglés, neerlandés, francés, italiano, alemán
  y español.

`lexifluent_cli.py` ejecuta el mismo procesamiento de subtítulos desde un
terminal, para una URL de YouTube o un archivo de vídeo local; la aplicación de
escritorio usa ese mismo procesamiento para las descargas y las reparaciones.
Consulta [Línea de comandos](docs/cli.md).

## Capturas de pantalla

Estas capturas muestran Lexifluent en Windows con la interfaz en inglés, una
biblioteca de vídeos de ejemplo y ejercicios de neerlandés–inglés. Haz clic en
una imagen para abrirla a tamaño completo. Consulta también el [progreso del
procesamiento](docs/library.md#pipeline-progress-and-diagnostics) y los
[estilos de voz
predefinidos](docs/comprehension-and-listening.md#voice-presets-and-expression),
o ve directamente a [Inicio rápido](#inicio-rápido).

### Biblioteca de YouTube

Explora los canales fijados, filtra por estado de descarga o de visualización y
salta a los capítulos bilingües del vídeo seleccionado.

[![Biblioteca de YouTube con las pestañas principales, el selector del par de idiomas, los canales fijados, el progreso de visualización y los capítulos bilingües](docs/screenshots/video-library.png)](docs/screenshots/video-library.png)

### Subtítulos interactivos en mpv

Haz clic en una palabra de cualquiera de las dos pistas de subtítulos para
guardarla en Vocabulario como término completo: *voorop* en *laten we dat
voorop stellen* se convierte en *vooropstellen*. La palabra guardada *liep*
aparece en verde y subrayada. mpv muestra el significado *walked* e indica un
clic en un vídeo. Si haces clic en varias palabras, cada color relaciona una
palabra seleccionada, su significado y el texto correspondiente del subtítulo
traducido.

[![mpv con subtítulos en neerlandés e inglés sobre una escena de mercado, con la palabra liep resaltada tras hacer clic y su significado en inglés](docs/screenshots/mpv-clickable-subtitles.jpg)](docs/screenshots/mpv-clickable-subtitles.jpg)

### Vocabulario y progreso

Repasa las palabras guardadas en su contexto, consulta tu puntuación diaria en
todos los tipos de ejercicio y elige una fecha en el calendario de actividad.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Vocabulario guardado</strong><br>
      <a href="docs/screenshots/saved-vocabulary.png"><img src="docs/screenshots/saved-vocabulary.png" alt="Pestaña Vocabulario con términos completos como vooropstellen, las formas en las que se hizo clic y la frase del subtítulo del clic seleccionado"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Actividad de práctica</strong><br>
      <a href="docs/screenshots/practice-activity.png"><img src="docs/screenshots/practice-activity.png" alt="Número de respuestas por semana, calendario mensual de actividad y desglose del día seleccionado"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Progreso del vocabulario</strong><br>
      <a href="docs/screenshots/vocabulary-progress.png"><img src="docs/screenshots/vocabulary-progress.png" alt="Tasa diaria de aciertos en el cuestionario de vocabulario, cobertura del vocabulario y fecha del próximo repaso de cada palabra"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Progreso de la práctica</strong><br>
      <a href="docs/screenshots/practice-progress.png"><img src="docs/screenshots/practice-progress.png" alt="Puntuación general de la práctica día a día con una línea de tendencia suavizada, y pestañas para el progreso detallado por tipo de ejercicio"></a>
    </td>
  </tr>
</table>

### Ejercicios

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Cuestionario de vocabulario · neerlandés → inglés</strong><br>
      <a href="docs/screenshots/word-quiz.png"><img src="docs/screenshots/word-quiz.png" alt="El plural neerlandés huizen, tres opciones en inglés y la corrección con huis y house"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Cuestionario de vocabulario · inglés → neerlandés</strong><br>
      <a href="docs/screenshots/reverse-word-quiz.png"><img src="docs/screenshots/reverse-word-quiz.png" alt="La palabra inglesa houses, una indicación de plural y tres opciones en neerlandés"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Palabras de sonido parecido</strong><br>
      <a href="docs/screenshots/sound-quiz.png"><img src="docs/screenshots/sound-quiz.png" alt="Un ejercicio de escucha que se puede repetir, con tres palabras neerlandesas de sonido parecido"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Dictado</strong><br>
      <a href="docs/screenshots/dutch-dictation.png"><img src="docs/screenshots/dutch-dictation.png" alt="Un dictado en neerlandés con reproducción normal y lenta, un selector de voz compartido y una transcripción a medio escribir"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Transformación de verbos</strong><br>
      <a href="docs/screenshots/verb-transformations.png"><img src="docs/screenshots/verb-transformations.png" alt="Una frase neerlandesa reescrita, con una nota sobre la concordancia y la terminación verbal corregida"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Formas verbales</strong><br>
      <a href="docs/screenshots/verb-forms.png"><img src="docs/screenshots/verb-forms.png" alt="Una conjugación neerlandesa suelta para un sujeto y un tiempo dados, con la forma aceptada y el significado del verbo"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Traducción de frases · inglés → neerlandés</strong><br>
      <a href="docs/screenshots/sentence-translation.png"><img src="docs/screenshots/sentence-translation.png" alt="Una frase en inglés y una respuesta en neerlandés, con el error exacto resaltado y la frase corregida"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Traducción de frases · neerlandés → inglés</strong><br>
      <a href="docs/screenshots/sentence-translation-into-english.png"><img src="docs/screenshots/sentence-translation-into-english.png" alt="Una frase en neerlandés y una traducción al inglés a medio escribir"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Orden de palabras</strong><br>
      <a href="docs/screenshots/word-order.png"><img src="docs/screenshots/word-order.png" alt="Una traducción al neerlandés montada en parte y los bloques de palabras disponibles"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Orden de grupos de palabras y oraciones</strong><br>
      <a href="docs/screenshots/phrase-order.png"><img src="docs/screenshots/phrase-order.png" alt="Una traducción al neerlandés en curso con bloques más largos de grupos de palabras y oraciones"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Comprensión lectora</strong><br>
      <a href="docs/screenshots/reading-comprehension.png"><img src="docs/screenshots/reading-comprehension.png" alt="Un artículo en neerlandés junto a una pregunta de comprensión de opción múltiple"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Comprensión auditiva</strong><br>
      <a href="docs/screenshots/listening-comprehension.png"><img src="docs/screenshots/listening-comprehension.png" alt="Los controles de la narración y una pregunta abierta, con la transcripción oculta"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Práctica de gramática</strong><br>
      <a href="docs/screenshots/dutch-grammar.png"><img src="docs/screenshots/dutch-grammar.png" alt="Una frase neerlandesa a la que le faltaba el artículo, con la frase completa, su traducción, una explicación y la fecha del próximo repaso"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Práctica completa</strong><br>
      <a href="docs/screenshots/full-practice.png"><img src="docs/screenshots/full-practice.png" alt="Una práctica guiada en curso, con el ejercicio actual, las marcas del día en la barra lateral y los controles para saltar y pausar"></a>
    </td>
  </tr>
</table>

Configura en una sola página el número de preguntas, los temas y los niveles de
cada ejercicio.

[![La pestaña Ajustes de los ejercicios, con los ajustes comunes encima de un bloque de opciones para cada ejercicio](docs/screenshots/exercise-settings.png)](docs/screenshots/exercise-settings.png)

### Notificaciones en la bandeja del sistema

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>Notificación combinada</strong><br>
      <a href="docs/screenshots/notification-combined.png"><img src="docs/screenshots/notification-combined.png" alt="Una sola notificación con los títulos de los vídeos nuevos agrupados y un recordatorio de práctica"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Vídeos nuevos</strong><br>
      <a href="docs/screenshots/notification-videos.png"><img src="docs/screenshots/notification-videos.png" alt="Tres vídeos nuevos agrupados en dos canales fijados"></a>
    </td>
    <td width="33%" valign="top">
      <strong>Recordatorio de práctica</strong><br>
      <a href="docs/screenshots/notification-practice.png"><img src="docs/screenshots/notification-practice.png" alt="Recordatorio diario de práctica con siete días de actividad y botones para posponer o practicar"></a>
    </td>
  </tr>
</table>

### Ajustes, proveedores y recursos

Configura la aplicación y sus proveedores de IA, consulta el uso de recursos o
elige un par de idiomas y, si quieres, un nombre de estudiante.

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Ajustes</strong><br>
      <a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" alt="Preferencias de tamaño de letra, reproducción, descargas, funcionamiento en segundo plano y recordatorios en la pestaña Ajustes"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Proveedores de IA</strong><br>
      <a href="docs/screenshots/ai-providers.png"><img src="docs/screenshots/ai-providers.png" alt="Pruebas de perfiles y orden de los proveedores para texto y transcripción"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Recursos · Uso de disco</strong><br>
      <a href="docs/screenshots/resources-disk.png"><img src="docs/screenshots/resources-disk.png" alt="Almacenamiento por tipo de archivo y par de idiomas, con la lista de los archivos más grandes"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Recursos · Red</strong><br>
      <a href="docs/screenshots/resources-network.png"><img src="docs/screenshots/resources-network.png" alt="Historial de descargas y subidas, y total transferido por servicio"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Recursos · Uso de IA</strong><br>
      <a href="docs/screenshots/resources-ai.png"><img src="docs/screenshots/resources-ai.png" alt="Historial de tokens por modelo, junto con la duración de las transcripciones y el número de caracteres de voz"></a>
    </td>
    <td width="50%" valign="top">
      <strong>Añadir un par de idiomas o un perfil</strong><br>
      <a href="docs/screenshots/language-pairs.png"><img src="docs/screenshots/language-pairs.png" alt="Creación de un perfil de neerlandés–inglés para Alex"></a>
    </td>
  </tr>
</table>

## Inicio rápido

Lexifluent se instala con un solo comando. Instala Git si falta, clona este
repositorio en una carpeta `lexifluent` dentro de tu carpeta personal y te
permite elegir componentes opcionales como Whisper en local, las voces de
Piper, FFmpeg y mpv.

**Windows** (Windows 10 de 64 bits, versión 1809 o posterior): abre
**PowerShell** desde el menú Inicio y pega esta línea. Después, abre
**lexifluent** desde el escritorio o el menú Inicio.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

Sin terminal: haz clic con el botón derecho en
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd),
guarda el enlace como archivo y haz doble clic en él.

**Linux y WSL**: pega esta línea en un terminal con tu usuario normal. Después,
abre **lexifluent** desde el menú de aplicaciones.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

**Chromebook**: activa el entorno de desarrollo de Linux y sigue la [guía de
instalación para Chromebook](docs/install.md#chromebook) para Intel, AMD o
ARM64.

Desde un terminal, `uv run --no-sync python -m lexifluent` abre la aplicación
de escritorio (`lexifluent.pyw` en Windows).

Si ya tienes un clon o un [archivo de código
fuente](https://github.com/stablum/lexifluent/tags) descomprimido, ejecuta en
esa carpeta **launch.cmd** o `sh ./install.sh`.

**Actualizaciones**: Lexifluent busca versiones nuevas y avisa en la barra de
estado cuando hay una **actualización disponible**. Si usas un clon de Git, haz
clic en el aviso para actualizar y volver a abrir la aplicación. En Windows
también puedes cerrar Lexifluent y hacer doble clic en **update.cmd**.

**Primeros pasos**: en **Proveedores de IA**, añade un perfil de proveedor de
texto para la traducción, los capítulos y los ejercicios. Después, añade un
canal o un vídeo suelto en la **Biblioteca de YouTube**.

[Instalación, inicio y actualización](docs/install.md) explica todas las
opciones, y [Solución de problemas](docs/troubleshooting.md) te ayuda si falla
la instalación.

## Documentación

Las páginas de documentación están en inglés.

| Página | Contenido |
| --- | --- |
| [Instalación, inicio y actualización](docs/install.md) | Instalación en Windows, Linux, Chromebook y WSL, componentes opcionales, actualizaciones, inicio al iniciar sesión |
| [Biblioteca de escritorio](docs/library.md) | Canales, vídeos sueltos, notificaciones, Recursos, apariencia, idiomas de la interfaz, reproducción en mpv y palabras interactivas |
| [Ejercicios](docs/practice.md) | Cuestionarios de vocabulario y de sonidos, verbos, traducción de frases, gramática, orden de palabras, Práctica completa |
| [Comprensión y escucha](docs/comprehension-and-listening.md) | Comprensión lectora y auditiva, dictado, voces para los ejercicios |
| [Pares de idiomas](docs/language-pairs.md) | Crear perfiles de aprendizaje, ponerles nombre y cambiar de uno a otro |
| [Proveedores de IA](docs/ai-providers.md) | Perfiles de proveedores, orden de proveedores de texto, enrutamiento adaptativo, pruebas de perfiles |
| [Procesamiento de subtítulos](docs/subtitle-pipeline.md) | Descarga, transcripción, revisión, traducción, capítulos y acortamiento de subtítulos |
| [Línea de comandos](docs/cli.md) | Ejemplos de `lexifluent_cli.py` y todas las opciones |
| [Valores predeterminados](docs/defaults.md) | Tabla de referencia de los ajustes predeterminados |
| [Datos, catálogos y copias de seguridad](docs/data-and-backups.md) | Dónde se guardan los datos, copias de seguridad automáticas y restauración, migraciones del esquema, registros |
| [Solución de problemas](docs/troubleshooting.md) | Problemas frecuentes y limitaciones conocidas |
| [Arquitectura](docs/architecture.md) | Decisiones de diseño, mapa de módulos, reglas para el mantenimiento |
| [Desarrollo](docs/development.md) | Pruebas, traducciones de la interfaz, versiones y publicaciones |

## Licencia

Este repositorio se distribuye bajo la GNU General Public License, versión 3.
Consulta [LICENSE](LICENSE).

