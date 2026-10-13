#!/bin/bash
set -euo pipefail
printf '%s %s\n' "$1" "${2:-}" >>"$MIAZCORE_TEST_REALM_LOG"
if [[ "$1" == reset-state && -n "${MIAZCORE_RESET_COMPLETION_FILE:-}" ]]; then
    printf 'reset-complete\n' >"$MIAZCORE_RESET_COMPLETION_FILE"
fi
