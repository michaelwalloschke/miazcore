#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
[[ "$#" == 4 ]] || { echo "usage: $0 <png> <json> <pair-a-pid> <pair-b-pid>" >&2; exit 64; }
command -v swift >/dev/null || { echo "macOS Pair capture requires Swift and ScreenCaptureKit" >&2; exit 64; }

png="$1" json="$2"
swift "$root/scripts/macos-pair-window-capture.swift" "$3" 'Miazcore — Diagnostic World — PAIR A' "$4" 'Miazcore — Diagnostic World — PAIR B' "$png" "$json"
python3 "$root/scripts/validate-compositor-png.py" "$png"
python3 - "$json" "$3" "$4" <<'PY'
import json, pathlib, sys
data=json.loads(pathlib.Path(sys.argv[1]).read_text())
windows=data.get("windows")
if data.get("schema") != "miazcore.pair-window-capture.v1" or data.get("backend") != "ScreenCaptureKit" or not isinstance(windows,list) or len(windows)!=2:
    raise SystemExit("invalid Pair capture metadata")
expected=[("pair-a",int(sys.argv[2]),"Miazcore — Diagnostic World — PAIR A"),("pair-b",int(sys.argv[3]),"Miazcore — Diagnostic World — PAIR B")]
if [(row.get("profile"),row.get("pid"),row.get("title")) for row in windows] != expected or len({row.get("window_id") for row in windows}) != 2:
    raise SystemExit("Pair capture does not bind two exact distinct windows")
PY
