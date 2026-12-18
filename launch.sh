#!/bin/sh
# Open the installed desktop from a terminal or the application menu.
set -eu
cd -- "$(dirname -- "$0")"
. ./tools/linux-env.sh

venv=${UV_PROJECT_ENVIRONMENT:-.venv}
case "$venv" in
    /*) ;;
    *) venv="$PWD/$venv" ;;
esac
export UV_PROJECT_ENVIRONMENT="$venv" QT_FORCE_STDERR_LOGGING=1
python="$venv/bin/python"
if [ ! -x "$python" ] && [ -t 0 ] && [ -t 1 ]; then
    printf 'Lexifluent needs to be installed in this folder. Run setup now? [y/N] '
    read -r answer
    case "$answer" in
        y|Y|yes|YES)
            sh ./install.sh
            [ -x "$python" ] || exit 0
            ;;
        *) exit 0 ;;
    esac
fi

umask 077
mkdir -p -- "$lex_logs"
log=$(mktemp "$lex_logs/startup-XXXXXX.log")
printf '%s | %s\n' "$(date -Is)" "$python" > "$log"
status=0
if [ ! -x "$python" ]; then
    printf '%s\n' 'The installed Python is missing. Run ./install.sh from the Lexifluent folder.' >> "$log"
    status=1
else
    # Keep the original stderr on fd 3 for progress while Qt diagnostics stay in the log.
    trap ':' INT
    LEXIFLUENT_LINUX_LAUNCHER=1 "$python" -X faulthandler -m lexifluent "$@" 3>&2 >> "$log" 2>&1 || status=$?
    trap - INT
fi
if [ "$status" -eq 0 ]; then
    case " $* " in
        *' --check-startup '*|*' --help '*|*' -h '*) cat -- "$log" ;;
    esac
    rm -f -- "$log"
    exit 0
fi
if [ "$status" -eq 130 ]; then
    rm -f -- "$log"
    printf '%s\n' 'Lexifluent stopped (Ctrl+C).' >&2
    exit 130
fi
mv -f -- "$log" "$lex_logs/startup.log"
message="Could not open Lexifluent. See $lex_logs/startup.log"
printf '%s\n' "$message" >&2
if [ -t 2 ]; then
    cat -- "$lex_logs/startup.log" >&2
elif command -v notify-send >/dev/null 2>&1; then
    notify-send 'Lexifluent' "$message" || :
fi
exit "$status"
