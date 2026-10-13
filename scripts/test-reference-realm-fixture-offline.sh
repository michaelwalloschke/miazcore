#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/miazcore-realm-fixture-offline.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT

realm="$tmp/infra/azerothcore/realm"
mkdir -p "$(dirname -- "$realm")" "$tmp/bin" "$tmp/infra/azerothcore/secrets" "$tmp/.scratch/learning-client"
cp "$root/infra/azerothcore/realm" "$realm"
for name in database-password database-root-password fixture-account fixture-password \
    fixture-pair-a-account fixture-pair-a-password fixture-pair-b-account fixture-pair-b-password; do
    printf 'not-a-secret\n' >"$tmp/infra/azerothcore/secrets/$name"
    chmod 600 "$tmp/infra/azerothcore/secrets/$name"
done

cat >"$tmp/bin/docker" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"$MIAZCORE_TEST_DOCKER_LOG"
if [[ "$*" == *"acore_characters"* ]]; then
    printf '%s\n' "${MIAZCORE_TEST_OFFLINE_RESULT:-1}"
fi
EOF
chmod +x "$tmp/bin/docker"

export PATH="$tmp/bin:$PATH"
export MIAZCORE_TEST_DOCKER_LOG="$tmp/docker.log"
export MIAZCORE_LOGOUT_SETTLEMENT_TIMEOUT_SECONDS=1

"$realm" wait-fixture-offline pair-b
rg -q 'MIAZPAIRB' "$MIAZCORE_TEST_DOCKER_LOG"
rg -q 'Miazpairb' "$MIAZCORE_TEST_DOCKER_LOG"
rg -q 'online=0 AND c.transguid=0' "$MIAZCORE_TEST_DOCKER_LOG"
if rg -q 'position_[xyz]|trans_[xyz]' "$MIAZCORE_TEST_DOCKER_LOG"; then
    echo 'fixture-offline check must not use persisted position' >&2
    exit 1
fi

export MIAZCORE_TEST_OFFLINE_RESULT=0
if "$realm" wait-fixture-offline pair-b >/dev/null 2>&1; then
    echo 'online fixture was incorrectly accepted as offline' >&2
    exit 1
fi

echo 'Reference Realm fixture-offline contract passed'
