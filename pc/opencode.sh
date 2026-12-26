#!/bin/bash
# OpenCode for the PC only. Neither reads nor changes the usual OpenCode configuration.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ -f "$here/.env" ]] || { echo "Create $here/.env first. See pc/README.md." >&2; exit 1; }
set -a
. "$here/.env"
set +a
: "${STRATA_URL:?}" "${STRATA_API_KEY:?}"
curl -fsS --max-time 10 -H @<(printf 'Authorization: Bearer %s' "$STRATA_API_KEY") "$STRATA_URL/models" >/dev/null ||
    { echo "The PC did not answer. Is it awake, on Tailscale and running pc/start.ps1?" >&2; exit 1; }
# This folder replaces ~/.config/opencode. A private server is needed because the shared
# background service of OpenCode 2.x keeps the usual configuration.
export OPENCODE_CONFIG_DIR="$here"
exec opencode --standalone "$@"
