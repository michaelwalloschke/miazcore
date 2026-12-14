#!/usr/bin/env bash
set -euo pipefail

miazcore_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$miazcore_root"
export PYTHONDONTWRITEBYTECODE=1

cargo fmt --all -- --check
cargo check --locked --workspace --all-targets
cargo clippy --locked --workspace --all-targets -- -D warnings
cargo test --locked --workspace
cargo metadata --locked --no-deps --format-version 1 | scripts/check_dependency_boundaries.py
scripts/test-acceptance-evidence.sh
python3 scripts/test-shared-host-replication-evidence.py
for script in infra/azerothcore/realm scripts/*.sh; do
  bash -n "$script"
done
python3 - scripts/*.py <<'PY'
from pathlib import Path
import sys

for filename in sys.argv[1:]:
    compile(Path(filename).read_bytes(), filename, "exec", dont_inherit=True)
PY
scripts/test-placement-probe-contract.sh
scripts/test-placement-probe-behavior.sh
scripts/test-role-reversed-replication-proof.sh
scripts/test-reference-realm-fixture-offline.sh
scripts/test-persisted-movement-negative-probes.sh
python3 -B scripts/test-peer-reentry-measurement.py
scripts/test-peer-reentry-measurement.sh
CC_x86_64_pc_windows_msvc=clang \
  RUSTC="$(rustup which rustc)" \
  cargo check --locked --workspace --all-targets --target x86_64-pc-windows-msvc
