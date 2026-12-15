#!/bin/sh
# Bootstrap the Linux installer and keep a transcript, including failures before Python starts.
if [ -z "${BASH_VERSION:-}" ]; then
    exec bash "$0" "$@"
fi
set -euo pipefail
cd -- "$(dirname -- "$0")"
. ./tools/linux-env.sh

if [[ $(id -u) == 0 ]]; then
    printf '%s\n' 'Run Lexifluent setup as your desktop user. The package manager will request sudo if needed.' >&2
    exit 1
fi

setup() (
    set -e
    printf 'Lexifluent setup | %s | %s\n' "$(date -Is)" "$PWD"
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
