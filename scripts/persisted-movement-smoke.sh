#!/usr/bin/env bash
set -euo pipefail

miazcore_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
miazcore_lock_dir="$miazcore_root/.scratch/learning-client/.realm-test.lock"
cd "$miazcore_root"

miazcore_output_dir="${MIAZCORE_PROOF_OUTPUT_DIR:-artifacts}"
miazcore_image="$miazcore_output_dir/persisted-movement-smoke.png"
miazcore_log="$miazcore_output_dir/persisted-movement-smoke.log"
mkdir -p "$miazcore_output_dir"

if ! mkdir "$miazcore_lock_dir" 2>/dev/null; then
    echo "Persisted Movement smoke is already owned by another process" >&2
    exit 75
fi
cleanup() { rmdir "$miazcore_lock_dir"; }
trap cleanup EXIT INT TERM

MIAZCORE_REALM_LOCK_HELD=1 ./infra/azerothcore/realm reset-state --yes
./infra/azerothcore/realm health
scripts/compositor-proof.sh "$miazcore_image" --persisted-movement-external-proof-output "$miazcore_log"
rg -q 'rendered proof saved' "$miazcore_log"

python3 - "${miazcore_image%.*}.json" <<'PY'
import json, pathlib, sys

sidecar = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
if sidecar.get("phase") != "PersistedMovementCompared":
    raise SystemExit("persisted movement smoke failed: fresh comparison did not complete")
proof = sidecar.get("movement_proof")
if not proof or proof.get("source") != "fresh-reconnect-login-verify-world" or not proof.get("passed"):
    raise SystemExit("persisted movement smoke failed: reconnect is not the sole successful oracle")
if proof.get("expected", {}).get("map_id") != proof.get("observed", {}).get("map_id"):
    raise SystemExit("persisted movement smoke failed: reconnect map differs from submitted oracle")
if proof.get("delta_metres") is None or proof["delta_metres"] > proof.get("tolerance_metres", 0.25):
    raise SystemExit("persisted movement smoke failed: reconnect pose exceeds tolerance")
anchor, submitted = sidecar["entry_anchor"], sidecar["submitted_pose"]
distance = ((submitted["east"] - anchor["east"]) ** 2 + (submitted["north"] - anchor["north"]) ** 2) ** .5
if not 2 <= distance <= 4:
    raise SystemExit("persisted movement smoke failed: canonical move was not between two and four metres")
print("persisted movement smoke passed: image and fresh reconnect proof")
PY

if rg -n -i '(password|session[_ -]?key|raw packet|credential)' "${miazcore_image%.*}.json"; then
    echo "persisted movement smoke failed: secret-bearing vocabulary in sidecar" >&2
    exit 1
fi
./infra/azerothcore/realm wait-character-offline
./infra/azerothcore/realm health
