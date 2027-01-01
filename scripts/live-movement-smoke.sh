#!/usr/bin/env bash
set -euo pipefail

miazcore_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
miazcore_lock_dir="$miazcore_root/.scratch/learning-client/.realm-test.lock"
cd "$miazcore_root"

miazcore_image="artifacts/live-movement-smoke.png"
miazcore_log="artifacts/live-movement-smoke.log"
mkdir -p artifacts

if ! mkdir "$miazcore_lock_dir" 2>/dev/null; then
    echo "Live Movement smoke is already owned by another process" >&2
    exit 75
fi
cleanup() {
    rmdir "$miazcore_lock_dir"
}
trap cleanup EXIT INT TERM

MIAZCORE_REALM_LOCK_HELD=1 ./infra/azerothcore/realm reset-state --yes
./infra/azerothcore/realm health

scripts/compositor-proof.sh "$miazcore_image" --live-movement-external-proof-output "$miazcore_log"
rg -q 'rendered proof saved' "$miazcore_log"

python3 - "${miazcore_image%.*}.json" <<'PY'
import json, pathlib, sys

sidecar = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
if sidecar.get("phase") != "MovementReady":
    raise SystemExit("live movement smoke failed: session did not reach MovementReady")
if sidecar.get("movement_publication") != "bounded-ground":
    raise SystemExit("live movement smoke failed: bounded movement was not declared")
anchor = sidecar["entry_anchor"]
submitted = sidecar["submitted_pose"]
observed = sidecar["realm_observed_pose"]
if submitted == anchor:
    raise SystemExit("live movement smoke failed: no completed movement write was projected")
if observed != anchor:
    raise SystemExit("live movement smoke failed: realm-observed pose was relabelled")
predicted = sidecar.get("predicted_pose")
if predicted != submitted:
    raise SystemExit("live movement smoke failed: submitted pose is not the latest predicted pose")
if abs(submitted["east"] - anchor["east"]) > 5.0 or abs(submitted["north"] - anchor["north"]) > 5.0:
    raise SystemExit("live movement smoke failed: submitted pose exceeded the five-metre bounded envelope")
if abs(submitted["east"] - anchor["east"]) < 0.1 or abs(submitted["north"] - anchor["north"]) < 0.1:
    raise SystemExit("live movement smoke failed: proof did not show both movement directions")
print("live movement smoke passed: image and bounded client-written pose remain distinct from realm observation")
PY

if rg -n -i '(password|session[_ -]?key|raw packet|credential)' "${miazcore_image%.*}.json"; then
    echo "live movement smoke failed: secret-bearing vocabulary in sidecar" >&2
    exit 1
fi

./infra/azerothcore/realm wait-character-offline
./infra/azerothcore/realm health
