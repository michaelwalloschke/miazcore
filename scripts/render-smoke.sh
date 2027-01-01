#!/usr/bin/env bash
set -euo pipefail

miazcore_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
miazcore_output_dir="${1:-${MIAZCORE_PROOF_OUTPUT_DIR:-$miazcore_root/artifacts/render-smoke}}"
miazcore_image="$miazcore_output_dir/offline-diagnostic-world.png"
miazcore_sidecar="$miazcore_output_dir/offline-diagnostic-world.json"
miazcore_log="$miazcore_output_dir/renderer.log"

mkdir -p "$miazcore_output_dir"
rm -f "$miazcore_image" "$miazcore_sidecar" "$miazcore_log" "${miazcore_image%.*}.ready"

cd "$miazcore_root"
scripts/compositor-proof.sh "$miazcore_image" --external-proof-output "$miazcore_log"

rg -q 'rendered proof saved' "$miazcore_log"

python3 - "$miazcore_sidecar" <<'PY'
import json
import pathlib
import sys

sidecar = json.loads(pathlib.Path(sys.argv[1]).read_text())
expected = {
    "schema": "miazcore.render-proof.v1",
    "phase": "Offline",
    "network": "disabled",
    "realm_id": 1,
    "client_build": 12340,
    "character": "Miaztest",
    "submitted_pose": None,
    "realm_observed_pose": None,
}
for key, value in expected.items():
    if sidecar.get(key) != value:
        raise SystemExit(
            f"render smoke failed: sidecar {key!r} is {sidecar.get(key)!r}"
        )
if sidecar["rendered_pose"] != {
    "space": "offline-display",
    "east": 2.4,
    "north": -1.6,
    "elevation": 0.0,
}:
    raise SystemExit("render smoke failed: scripted Rendered Pose is wrong")

print("render smoke: screenshot and semantic sidecar passed")
PY

if rg -n -i '(password|session[_ -]?key|raw packet|credential)' "$miazcore_sidecar"; then
  echo "render smoke failed: secret-bearing vocabulary in sidecar" >&2
  exit 1
fi

sha256sum "$miazcore_image" "$miazcore_sidecar"
