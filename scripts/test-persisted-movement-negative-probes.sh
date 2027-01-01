#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/miazcore-movement-negatives.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp"/{.scratch/learning-client,infra/azerothcore,scripts,target/debug,bin}
cp "$root/scripts/persisted-movement-negative-probes.sh" "$root/scripts/host-platform.sh" "$tmp/scripts/"

# Exercise the real orchestration without Docker, Metal, or a built client.
cat >"$tmp/infra/azerothcore/realm" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
case "$1" in
    reset-state)
        if [[ "$2" != --yes || "${MIAZCORE_REALM_LOCK_HELD:-0}" != 1 || ! -d .scratch/learning-client/.realm-test.lock ]]; then
            echo 'offline realm refused a reset without the probe-owned lock' >&2
            exit 75
        fi
        printf 'reset-state\n' >> realm-resets
        ;;
    health|stop-worldserver|start-worldserver) ;;
    *) exit 64 ;;
esac
EOF
cat >"$tmp/scripts/compositor-proof.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
cat >"${1%.*}.json" <<'JSON'
{"phase":"PersistedMovementRejected","movement_proof":null,"submitted_pose":{},"entry_anchor":{},"failure_context":"movement proof requires a submitted stopped pose at least two metres from entry"}
JSON
EOF
cat >"$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF
cat >"$tmp/target/debug/learning_client" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'reconnecting\n' >"${2%.*}.stage"
for _ in {1..250}; do
    if [[ -f "${2%.*}.ack" ]]; then
        echo 'movement proof failed before fresh reconnect comparison: world connection unavailable'
        exit 1
    fi
    sleep 0.02
done
exit 2
EOF
chmod +x "$tmp/infra/azerothcore/realm" "$tmp/scripts/compositor-proof.sh" "$tmp/bin/cargo" "$tmp/target/debug/learning_client"

MIAZCORE_REALM_LOCK_HELD=0 MIAZCORE_PROOF_OUTPUT_DIR="$tmp/proof output" PATH="$tmp/bin:$PATH" \
    bash "$tmp/scripts/persisted-movement-negative-probes.sh"
diff -u <(printf 'reset-state\nreset-state\n') "$tmp/realm-resets"
[[ ! -e "$tmp/.scratch/learning-client/.realm-test.lock" ]]
[[ ! -e "$tmp/artifacts" ]]
[[ -f "$tmp/proof output/persisted-movement-short-negative.json" ]]
rg -q '"phase": "ReconnectUnavailableRejected"' "$tmp/proof output/persisted-movement-reconnect-unavailable.json"
echo 'Persisted Movement negative probes performed both resets under their own lock'
