#!/usr/bin/env bash
set -euo pipefail

miazcore_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
lock_dir="$miazcore_root/.scratch/learning-client/.realm-test.lock"

if ! mkdir "$lock_dir" 2>/dev/null; then
    echo "MovementReady gate is already owned by another process" >&2
    exit 75
fi
cleanup() {
    rmdir "$lock_dir"
}
trap cleanup EXIT INT TERM

cd "$miazcore_root"
MIAZCORE_REALM_LOCK_HELD=1 ./infra/azerothcore/realm reset-state --yes
./infra/azerothcore/realm health
cargo run --locked -p client_session --example reach_movement_ready
./infra/azerothcore/realm wait-character-offline
./infra/azerothcore/realm health
