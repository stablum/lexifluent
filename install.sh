#!/bin/sh
# Install from a Linux checkout and register the desktop launcher.
set -eu
cd "$(dirname "$0")"

uv_bin="$HOME/.local/bin"
export PATH="$uv_bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
    if ! command -v curl >/dev/null 2>&1; then
        printf '%s\n' 'Install curl or uv, then rerun this script.' >&2
        exit 1
    fi
    uv_setup=$(mktemp)
    trap 'rm -f -- "$uv_setup"' EXIT
    curl --fail --silent --show-error --location https://astral.sh/uv/0.13.13/install.sh --output "$uv_setup"
    UV_UNMANAGED_INSTALL="$uv_bin" sh "$uv_setup"
    rm -f -- "$uv_setup"
    trap - EXIT
fi

exec uv run --no-project --python 3.14 python -m tools.install --desktop "$@"
