#!/bin/sh
# Install Lexifluent on Linux and keep a transcript, including failures before Python starts.
set -eu
root=$(dirname -- "$0")

if [ "$(id -u)" = 0 ]; then
    printf '%s\n' 'Run Lexifluent setup as your desktop user. The package manager will request sudo if needed.' >&2
    exit 1
fi

# Clone the project when this script has no checkout around it, e.g. `curl <url> | sh`.
# Lexifluent updates itself through Git, so the clone stays as the installation folder.
# Keep this in plain sh, because a piped script cannot restart itself in bash.
install_clone() {
    dir=${LEXIFLUENT_DIR:-$HOME/lexifluent}
    if ! command -v git >/dev/null 2>&1; then
        printf '%s\n' 'Installing Git. Your password may be needed for sudo...'
        if command -v apt-get >/dev/null 2>&1; then
            sudo apt-get update
            sudo apt-get install -y git
        elif command -v dnf >/dev/null 2>&1; then
            sudo dnf install -y git
        elif command -v pacman >/dev/null 2>&1; then
            sudo pacman -S --needed --noconfirm git
        else
            printf '%s\n' 'Git is missing. Install it with your package manager and run this again.' >&2
            exit 1
        fi
    fi
    if [ -e "$dir/.git" ]; then
        printf 'Updating Lexifluent in %s\n' "$dir"
        git -C "$dir" pull --ff-only || printf '%s\n' 'Could not update it. Continuing with the version already there.' >&2
    elif [ ! -f "$dir/install.sh" ]; then
        printf 'Downloading Lexifluent to %s\n' "$dir"
        git clone https://github.com/stablum/lexifluent.git "$dir"
    fi
    # The pipe took the place of the keyboard, which the component menu needs.
    if [ ! -f "$0" ] && [ -t 1 ]; then
        exec </dev/tty
    fi
    exec bash "$dir/install.sh" "$@"
}

if [ ! -f "$root/tools/linux-env.sh" ]; then
    install_clone "$@"
fi
if [ -z "${BASH_VERSION:-}" ]; then
    exec bash "$root/install.sh" "$@"
fi
set -o pipefail
cd -- "$root"
. ./tools/linux-env.sh

# Check the locked Qt wheels before fetching uv or installing system packages.
check_linux() {
    local arch bits libc minor debian
    arch=$(uname -m)
    bits=$(getconf LONG_BIT 2>/dev/null || :)
    libc=$(getconf GNU_LIBC_VERSION 2>/dev/null || :)
    printf 'Linux runtime: %s %s\n' "$arch" "$libc"
    case "$arch:$bits" in
        x86_64:64|x86_64:) minor=34; debian=12 ;;
        aarch64:64|aarch64:) minor=39; debian=13 ;;
        *)
            printf '%s\n' 'Lexifluent requires 64-bit Linux on Intel/AMD (x86_64) or ARM (aarch64).' >&2
            return 1 ;;
    esac
    if [[ $libc =~ ^glibc\ 2\.([0-9]+) ]] && (( BASH_REMATCH[1] < minor )); then
        printf 'The Qt desktop on %s needs glibc 2.%s or later. Use Debian %s or newer on a Chromebook.\n' \
            "$arch" "$minor" "$debian" >&2
        return 1
    fi
    # ChromeOS shares do not provide the filesystem semantics needed by the venv.
    case "$(realpath -m -- "${UV_PROJECT_ENVIRONMENT:-.venv}")" in
        /mnt/chromeos/*)
            printf '%s\n' 'Copy the Lexifluent folder to Linux files in the Chromebook Files app, then run setup there.' >&2
            return 1 ;;
    esac
}

setup() (
    set -e
    printf 'Lexifluent setup | %s | %s\n' "$(date -Is)" "$PWD"
    check_linux
    if ! command -v uv >/dev/null 2>&1; then
        printf '%s\n' 'Downloading uv for your user account...'
        local uv_setup
        uv_setup=$(mktemp)
        trap 'rm -f -- "$uv_setup"' EXIT
        local url=https://astral.sh/uv/0.13.13/install.sh
        if command -v curl >/dev/null 2>&1; then
            curl --fail --silent --show-error --location "$url" --output "$uv_setup"
        elif command -v wget >/dev/null 2>&1; then
            wget -q "$url" -O "$uv_setup"
        else
            printf '%s\n' 'Install curl, wget or uv with your package manager and run ./install.sh again.' >&2
            exit 1
        fi
        UV_UNMANAGED_INSTALL="$HOME/.local/bin" sh "$uv_setup"
    fi
    uv --version
    uv run --no-project --python 3.14 python -u -m tools.install --linux-setup "$@"
)

if [[ $# == 0 && -t 0 && -t 1 ]]; then
    set -- --component-menu
fi

umask 077
mkdir -p -- "$lex_logs"
log=$(mktemp "$lex_logs/install-XXXXXX.log")
printf 'After setup, see %s/install.log for the transcript.\n' "$lex_logs"
trap 'status=$?; mv -f -- "$log" "$lex_logs/install.log"; exit "$status"' EXIT
set +e
setup "$@" 2>&1 | tee "$log"
status=$?
if (( status != 0 )); then
    printf 'Lexifluent setup failed (exit %s). See %s/install.log\n' "$status" "$lex_logs" >&2
fi
exit "$status"
