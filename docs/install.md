# Install, launch, and update

How to install Lexifluent on Windows, Linux, Chromebook and WSL, choose optional engines, and keep it up to date. Back to the [README](../README.md).

Both installers use [uv](https://docs.astral.sh/uv/getting-started/installation/)
to install Python and the locked base app. They can install uv into your
user directory when it is missing.

The base app includes the [Polars compatibility runtime](https://docs.pola.rs/user-guide/installation/#legacy-cpu)
so the desktop app can start on x86-64 CPUs without AVX2, including AMD FX processors.

## Install with one command

You need neither Git nor a copy of the project. On Windows, paste this line in
**PowerShell**, or save
[install.cmd](https://raw.githubusercontent.com/stablum/lexifluent/main/install.cmd)
with your browser's **Save link as** and double-click it. Windows may ask you to
confirm that you trust the downloaded file. If Windows or an antivirus blocks or
removes it, use the PowerShell line, which needs no downloaded file.

```powershell
irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1 | iex
```

On Linux, paste this line in a terminal, or download
[install.sh](https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh)
and run `sh install.sh`. A [Chromebook](#chromebook) needs one step before it.

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

An installer that has no project files beside it:

1. Installs Git if it is missing, with WinGet on Windows and with `apt-get`,
   `dnf` or `pacman` on Linux. On Windows, choose **Yes** in the permission
   dialog. If it stays hidden, click the flashing icon in the taskbar. Git is the
   only part of a new Windows installation that asks for administrator rights, so
   start the installer normally and not as administrator.
2. Clones the repository into `lexifluent` in your home folder. Keep this
   folder, because Lexifluent runs from it and updates it. To choose another
   place, set the `LEXIFLUENT_DIR` environment variable first.
3. Runs the installer in that folder, which opens the component menu for
   [Windows](#windows) or [Linux](#linux-and-wsl).

Run the same command again to repair an installation. It first updates the
existing folder with `git pull --ff-only`, and continues with the version already
there if that fails. Options skip the menu:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/stablum/lexifluent/main/install.ps1))) --install-tools
```

```sh
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh -s -- --install-tools
```

You can also clone the repository yourself, or extract the whole
[source archive](https://github.com/stablum/lexifluent/tags), into a folder you
want to keep and run the installer there. A source archive cannot update itself.

## Windows

Lexifluent requires 64-bit Windows 10 version 1809 (build 17763) or later.
In the project folder, double-click **launch.cmd** to open Lexifluent. If the
Python environment is missing, choose **Y** to install and launch it.

| Double-click | Purpose |
| --- | --- |
| **launch.cmd** | Open the desktop app directly, even when Windows cannot find uv. |
| **install.cmd** | Install or refresh the app and its desktop and Start menu shortcuts. |
| **install-whisper.cmd** | Install local Whisper with automatic GPU detection. |
| **install-tools.cmd** | Choose and install optional engines and Windows tools from an interactive menu. |
| **update.cmd** | Pull the latest main branch and refresh the selected components. |
| **repair-uv.cmd** | Check or install uv and repair its user PATH entry without reinstalling Lexifluent. |

Run `launch.cmd` from Command Prompt to open Lexifluent. The launcher returns
the prompt while Lexifluent runs in the background without a separate console.

Windows uses the multi-size `logo.ico` for the window, tray, taskbar, desktop
and Start menu. Each library window gives Explorer the icon path and a command
to reopen the same library. Normal updates refresh both shortcuts when **App
shortcuts** is enabled. Restart Lexifluent after updating to refresh the running
taskbar button. Lexifluent reapplies the icon after the window appears so
Explorer can recover if the library was busy loading.

After installation, double-click **lexifluent** on your desktop or open it
from the Start menu. The installer checks that Python and Qt can start before
creating the shortcuts. It keeps the terminal open if installation fails. The
log lives at `%LOCALAPPDATA%\lexifluent\logs\install.log`.

When Windows blocks creation of the default library in Videos, Lexifluent uses
`%LOCALAPPDATA%\lexifluent\data` for the new library and reuses it on later
launches. Use `--out-dir` to choose another folder explicitly.

To pass install options or run from an existing PowerShell terminal, use:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

Close Lexifluent, including its tray icon, and double-click **install-tools.cmd**.
Use **Up/Down** to move, **Space** to toggle a component, and **Left/Right**
to choose **Off**, **Auto**, **CPU**, or **CUDA** for Whisper. Choose
**Install selected** and press **Enter** to start setup. **Esc** cancels
before installation. Python and uv support the base app.

The menu starts with the existing Piper and Whisper settings. A fresh setup
selects Piper, FFmpeg, mpv, Deno, and **App shortcuts** for the desktop and Start
menu. Select ZONOS3-Mini to build its local voice engine if Visual Studio C++
Build Tools and Rust are already installed. Setting Piper or Whisper to **Off**
removes that Python engine from Lexifluent’s environment. Clearing a video tool
skips its installation and updates, leaving any existing copy in place.

To skip the menu and refresh all Windows video tools and the saved Python
engines, run `install.cmd --install-tools`. Windows setup checks the origin
of each tool separately, including uv.

- For missing FFmpeg or Deno, setup prefers Scoop, then WinGet from Microsoft's
  App Installer. The initial Python bootstrap can install uv directly.
- Existing tools are updated only through a recognized original package
  manager (Scoop, WinGet portable packages or Chocolatey). For uv installed by
  Lexifluent, the bootstrap checks its saved executable hash before updating
  an older version to the project's pinned version.
- Manual, held or unidentified tools are kept in place. Setup searches common
  installation folders and Windows registrations for missing commands. When
  it finds the executable, it adds its directory to the current user's PATH
  and makes it available immediately. It checks again after package updates.
  If a registration exists but the executable cannot be located, setup reports
  the incomplete installation and avoids installing a duplicate. Portable
  files in arbitrary unregistered folders cannot be detected reliably.
- When mpv is selected, setup checks the system player. If it is missing or
  setup cannot use it, Lexifluent installs the official Windows build for the
  CPU architecture. On x86-64 CPUs without AVX2, including AMD FX, setup selects
  the standard build directly. It verifies the archive's SHA-256 and plays a
  test frame before selecting the player in `%LOCALAPPDATA%\lexifluent\tools\mpv`.
  The desktop app and CLI open this copy by absolute path. **update.cmd** runs the same checks for
  selected components and refreshes the managed player when the pinned release
  changes. An interrupted or failed download leaves the previous selection in place.

If an older installer asked you to put mpv on PATH, close Lexifluent and
double-click **update.cmd** in your Git checkout. On version 0.7.39 or later,
**install.cmd** also repairs the paths of existing tools without requesting
package upgrades. Reopen any terminals that were already running to pick up
the new PATH. The desktop launcher reads the saved paths on startup.

To set up tools from the installed subtitle CLI without processing a video,
run `.\.venv\Scripts\python.exe lexifluent_cli.py --install-tools` in the
project directory. You can also supply a video to continue into the pipeline.

## Chromebook

Lexifluent runs as a Linux desktop app. In **Settings → About ChromeOS →
Developers**, select **Set up** next to **Linux development environment**.
If the option is missing, check [Google's Linux setup guide](https://support.google.com/chromebook/answer/9145439?hl=en).
Some models and managed devices cannot run Linux apps.

In the Linux **Terminal**, run `dpkg --print-architecture` and
`cat /etc/debian_version`. The processor and Debian release determine which
desktop packages can run.

| Linux architecture | Debian requirement |
| --- | --- |
| `amd64` (64-bit Intel or AMD) | Debian 12 or later |
| `arm64` (64-bit ARM) | Debian 13 or later |
| `armhf` or `i386` (32-bit) | Unsupported |

If Linux is too old, use a Linux upgrade offered by ChromeOS after
[backing up Linux files](https://support.google.com/chromebook/answer/9592813?hl=en).
If no suitable upgrade is available, this version cannot run in that environment.

For a first install, paste these commands into Terminal. They install Lexifluent
in **Linux files**, where the library belongs too. Setup checks the environment
before downloading Lexifluent's dependencies and explains how to move a copy
out of a ChromeOS shared folder.

```sh
sudo apt-get update && sudo apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/stablum/lexifluent/main/install.sh | sh
```

Press **Enter** to accept the [Linux defaults](#linux-and-wsl). On a Chromebook
with limited memory or storage, leave local Whisper off and add a hosted
provider to the **Transcription** order in **AI providers**. Hosted services can require an API
key and may charge for use.

Leave option **7** enabled to install the Lexifluent icon. Search for
**lexifluent** in the [ChromeOS Launcher](https://chromeos.dev/en/linux).
For quick access, right-click the icon and choose
[**Pin to shelf**](https://support.google.com/chromebook/answer/3113576).
ChromeOS keeps shortcuts in the Launcher and on the shelf instead of the desktop background.

To update an existing Git install and repair the icon, quit Lexifluent and run

```sh
cd ~/lexifluent && sh ./install.sh --update --desktop
```

You can also start the app with `sh ~/lexifluent/launch.sh`. To check the desktop and
practice audio device without opening your library, run
`sh ~/lexifluent/launch.sh --check-startup`. For logs and audio issues,
see [Linux troubleshooting](troubleshooting.md#linux-installation-or-startup-fails).

## Linux and WSL

The [one-command install](#install-with-one-command) starts this setup by itself.
To run it again, or in a clone or extracted archive of your own, open a terminal
in the project folder and run it as your desktop user.

```sh
sh ./install.sh
```

Press **Enter** for the recommended setup, type a component's number to change
it, or type **Q** to cancel. A fresh setup selects Piper for local voices,
Qt and keyring libraries, FFmpeg, mpv, YouTube download support, and both
desktop and application menu shortcuts. Whisper starts **Off**. Press **2** to cycle
through **Auto**, **CPU**, **CUDA**, and **Off**. **Auto** checks for a usable
NVIDIA GPU and falls back to CPU. You can rerun the menu to change your choices.
Select **ZONOS3-Mini** to build its local voice engine if you already have
C/C++ build tools and Rust installed.

On Debian, Ubuntu, Fedora, Arch, and derivatives using the same package
manager, setup reuses existing tools and asks for `sudo` when selected system
packages are missing. It installs Deno in `~/.local/bin` when needed for
YouTube and reuses a supported Deno or Node already on your PATH. If uv is
missing, setup uses curl or wget to install it for your account.

On other distributions, install FFmpeg (including `ffprobe`), mpv, a Secret
Service keyring such as GNOME Keyring, and the equivalent Qt runtime libraries
from your package manager. The [Qt requirements](https://doc.qt.io/qt-6/linux-requirements.html)
list the X11/XCB dependencies. The locked PySide6 wheels require glibc 2.34
or newer on x86-64 and 2.39 or newer on ARM64. Fedora's default
`ffmpeg-free` has fewer codecs. Setup reuses an existing full FFmpeg build.

Open **lexifluent** from the desktop or application menu, or run `sh ./launch.sh`
from the project folder. The launcher uses the installed Python environment
directly. With option **7** enabled, setup and updates refresh the shortcuts
and install the 256 × 256 logo in the user's `hicolor` icon theme. The shortcuts
point to that file, so the icon appears without signing out first. The window
and tray use the full-size `logo.png`.
To repair them after moving the folder or upgrading from a menu-only install,
run `sh ./install.sh --desktop` in the updated folder.

Setup prints the launcher paths and uses your configured Linux desktop folder,
including localized names. If the desktop folder is disabled or unavailable
(common in WSL), use the application menu. Some desktops hide icons in their
desktop settings.

Setup and updates also mark the desktop shortcut as trusted in LXQt, GNOME and
Xfce, so it opens without a question or warning badge. If a crash or power cut
damaged the desktop's stored file settings, setup waits about a minute for the
system to rebuild them and tries again. If your file manager still asks whether
to trust `lexifluent.desktop`, check that it points to your checkout and allow
launching.

When running `bash launch.sh` or `sh launch.sh` in a terminal, press **Ctrl+C**
to quit, including from the tray. The terminal reports shutdown progress,
identifies background workers still finishing, and returns exit code 130.
Cancelled practice tasks stop waiting for provider replies and retry delays.
A provider may still process and bill a request it already received.

The desktop app reserves separate workers for tasks that can run during
slow AI requests. Two utility workers handle settings saves, cached
pronunciation playback, model lists and voice installation. Two speech
workers handle synthesis, previews and recording repairs. These limits
apply across language windows. Cached playback and settings saves take
priority over queued utility work. Update checks have their own worker.

For unattended setup on a supported distribution, use
`sh ./install.sh --install-tools --yes` with passwordless sudo for missing
packages. Plain `sh ./install.sh` without a terminal refreshes the locked app
and saved Python engines. Add `--no-desktop` to skip shortcut registration.

For WSL, run setup inside the Linux distribution, keep the project under its
Linux home directory, and use WSLg for the window and audio. For hosted
providers, unlock the desktop keyring when saving your first API key. Create
a default keyring if prompted. The AI providers tab keeps your draft if
saving fails so you can retry after unlocking the keyring.

## First launch and updates

The desktop app checks GitHub version tags in the background shortly after
startup and once a day while it is open. Click the status bar (including the
installed version) to check immediately. Update checks run on a dedicated
worker so they can start even when practice preparation and corrections
occupy all shared workers. A newer stable version adds an
**Update available** action next to the installed version in the status bar.
In a Git checkout, select **Update available** to quit Lexifluent and start the
updater. It waits for the desktop and its tray icon to exit, shows installation
progress, and automatically reopens the same library after success. If setup
fails, its output stays visible. In a source archive, the notice opens these
instructions. Network failures during the background check are quiet.

On Linux and WSLg, the updater opens a progress window and installs the latest
stable tag on a clean `main` branch, using the existing Piper, Whisper and
shortcut selections. It saves installation output to `install.log` in the
[Linux logs folder](troubleshooting.md#linux-installation-or-startup-fails). In-app updates start
with 0.7.59 on Linux and 0.7.56 on Windows. To install these versions from an
earlier release, use the manual commands below and reopen the app once.

On Windows, quit Lexifluent (including its tray icon) and double-click
**update.cmd** in a Git checkout. It runs `git pull --ff-only origin main`
on main, then refreshes the app and selected Windows tools even when Git is
already up to date. It stops before installation if Git fails or tracked
files have local changes. Python packages follow the pulled `uv.lock`.
Updates reuse your saved Piper, Whisper, video tool, and shortcut selections.
After running **update.cmd** yourself, use **launch.cmd** to reopen the app.
If setup fails after pulling, retry with **install-tools.cmd**. For a first
update from a version without these scripts, use `git pull` once.

To update an existing Git checkout to the latest stable tag from a terminal,
quit Lexifluent from the **lexifluent** menu or tray, then run the installer
with `--update` from the project folder.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 --update
```

```sh
sh ./install.sh --update
```

The installer advances a clean main branch to the latest stable tag and syncs
the locked dependencies. If dependency installation is interrupted after the
source update, rerun the installer without `--update`. Installations from a
[source archive](https://github.com/stablum/lexifluent/tags) can extract the new
tag into a permanent folder and run the installer there with their preferred
local engine flags. Open the same library output root to keep using its data.

Version 0.7.16 makes `python -m lexifluent` open the desktop app. For terminal
subtitle jobs, use `python lexifluent_cli.py`. If Windows sign-in was configured
before this launcher change, save **Start quietly in the system tray when I
sign in** in Settings to refresh the registered command. The catalog and media
are still in the same [output root](data-and-backups.md#output-root).

In the **AI providers** tab, choose a hosted
transcription and text provider. Choose a cloud voice in **Practice →
Configure voices**. Run the same installer again after updating the checkout
or moving it. Add `--piper` or `--whisper` to install
local engines. Add `--no-desktop` to skip creating shortcuts.

### Loading screen

A loading screen appears before the large parts of the app load, which helps most on a
slow computer. It shows the version, the library folder, and five steps with what each one
is opening and how long it took: program modules, library, main window, videos and
channels, and background tasks. When an update has to upgrade the library, it names the
backup and each upgrade step. The screen uses your saved interface language, theme and
font size.

The progress bar counts completed steps. How much of the bar each step gets comes from the
previous launch on the same computer, and the text below the bar compares the time so far
with that launch. The first launch uses rough proportions. The first start after installing
or updating takes longer, and the screen says so.

Starting quietly in the tray shows no loading screen. If the app cannot open, the screen
closes and an error message takes its place.

The window first opens the saved catalog, then scans local downloads in the
background and refreshes the results. An overdue channel check and the
gently paced metadata queue then run in the background without freezing the
GUI. On Windows, background child operations run without opening or flashing a
terminal window. mpv remains a normal visible application with a taskbar icon
and Alt+Tab entry. Phase progress remains visible in the table and status bar,
while exact tool output and errors remain available in the activity trace and
run logs.

When this launcher is started from PowerShell, WezTerm, or another terminal, the
outer process remains attached until the managed GUI exits. Pressing **Ctrl+C**
now terminates that managed `pythonw.exe` process and immediately restores the
prompt with the conventional interrupted exit code `130`. Closing the window
can still hide it in the tray by design; use **lexifluent → Quit** or the tray
icon's persistent **Quit** action for a normal zero-code exit. Explicit shutdown
hides the icon immediately, cancels owned background work, and asks every
library-launched mpv session to close so worker threads cannot strand the process.

The managed GUI uses the visible-application launch policy: its console stays
suppressed, while Windows is allowed to show the library window. On Windows it
receives null standard input because keyboard input belongs to its own window;
this also avoids uv's **Making stdin inheritable failed** warning when launching
from a terminal. The tray's **Open lexifluent** action resets Qt's visibility before
restoring the window, recovering even when Windows hid it while Qt still
considered it visible. **Start quietly in the system tray** remains controlled
by the application's explicit startup flag.

In **Settings → Startup**, enable **Start quietly in the system tray when I
sign in** and click **Save**. This applies to your account across language
pairs and keeps your selected library folder. Clear the checkbox and save to
stop automatic launches. Opening the app yourself still shows the main window.

The same setting works on Windows and Linux desktops that support XDG
Autostart, including Lubuntu’s LXQt. No administrator access is needed.
At sign-in Lexifluent allows up to ten seconds for the tray to appear.
If no tray is available, the window opens so you can still reach the app.
Closing the window without a tray quits the app.

Use the same non-default output root as the CLI:

```powershell
uv run --no-sync python lexifluent.pyw --out-dir "D:\Videos\lexifluent"
```

## Dependency Management

`pyproject.toml` declares required packages and optional engines.
`uv.lock` pins the Windows and Linux resolutions. The launcher uses the
installed environment and leaves updates to the installer.

| Choice | What is installed |
| --- | --- |
| Base | Python 3.14, the Qt desktop app and CLI dependencies, yt-dlp and its EJS solver, and access to hosted transcription, text, and speech providers. |
| Piper | The Python voice engine and its CPU runtime. The app downloads and verifies the voice for your learning language on first use. |
| Whisper CPU | Local Whisper and CPU-only PyTorch. Whisper downloads the selected model on first use. |
| Whisper CUDA | Local Whisper and PyTorch's CUDA 13.0 build. Use a compatible NVIDIA GPU and driver. |
| ZONOS3-Mini | A native optional engine installed from **Practice → Configure voices**. Installation uses isolated, locked build tools and stores the native engine and weights in the user cache. |

For local transcription on Windows, close Lexifluent and double-click
**install-whisper.cmd** in the project folder. This runs `.\install.cmd --whisper`
from either PowerShell or Command Prompt. On Linux, run `./install.sh --whisper`.
Reopen Lexifluent after installation.

Automatic selection checks the default visible NVIDIA GPU and driver against
the locked PyTorch build (CUDA 13, compute capability 7.5 or newer). It selects
CPU if the check fails, including on AMD and Intel systems. After installing
CUDA it runs a small PyTorch calculation and switches to CPU if that fails.
Use `--whisper cpu` or `--whisper cuda` to skip detection and force a build.
Updates retain the selected build. CPU-only installs use CPU even if the
desktop had a saved CUDA preference.

When local Whisper is missing, the library row says **Whisper not installed**.
The [problem panel](library.md#when-something-goes-wrong) in the video's details
explains how to install Whisper or choose hosted transcription under
**AI providers**.

To add Piper and CPU Whisper, or replace CPU Whisper with the CUDA build:

```sh
uv run --no-project --python 3.14 python -m tools.install --piper --whisper cpu
uv run --no-project --python 3.14 python -m tools.install --whisper cuda
```

The installer saves the selected extras next to the environment in
`venv.install-options.json`. Run the same command with no flags after updating
the project to reinstall those choices from the new lockfile. Use `--no-piper`
or `--whisper none` to remove those runtimes. Choose Local Whisper in
**AI providers** and a local voice in **Practice → Configure voices**.
An existing environment without an installation receipt is inspected for Piper
and CPU or CUDA Whisper so those selections carry through the first update.

You can also use `uv sync --locked` directly and pass `--extra piper`,
`--extra whisper-cpu`, or `--extra whisper-cuda` yourself. Pass the desired
extras on each direct sync. Launch with `uv run --no-sync` to use the installed
environment. The CPU and CUDA Whisper extras are mutually exclusive.

FFmpeg, mpv, and the JavaScript runtime are system executables. The locked
yt-dlp build is updated through new lockfiles. When usable, the app selects
Deno or Node from `PATH` for YouTube's JavaScript challenges. Sound alike
uses its independent language audit when Piper's local phonemizer is absent, and
[Word dictation](practice.md#word-dictation) then shows the meaning with every question.
