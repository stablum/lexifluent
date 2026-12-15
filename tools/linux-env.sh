# Shared checkout launcher paths for setup and desktop startup.
case "${XDG_STATE_HOME:-}" in
    /*) lex_logs="$XDG_STATE_HOME/lexifluent/logs" ;;
    *) lex_logs="$HOME/.local/state/lexifluent/logs" ;;
esac
export PATH="$HOME/.local/bin:${PATH:-/usr/bin:/bin}"
