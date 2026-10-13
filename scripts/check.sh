#!/usr/bin/env bash
set -euo pipefail

miazcore_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$miazcore_root"

cargo fmt --all -- --check
cargo check --locked --workspace --all-targets
cargo clippy --locked --workspace --all-targets -- -D warnings
cargo test --locked --workspace
cargo metadata --locked --no-deps --format-version 1 | scripts/check_dependency_boundaries.py
scripts/test-acceptance-evidence.sh
python3 scripts/test-shared-host-replication-evidence.py
bash -n infra/azerothcore/realm scripts/placement-probe.sh scripts/macos-pair-window-capture.sh scripts/role-reversed-replication-proof.sh scripts/test-role-reversed-replication-proof.sh scripts/test-reference-realm-fixture-offline.sh scripts/test-peer-reentry-measurement.sh
python3 -m py_compile scripts/role-reversed-replication-proof.py scripts/measure-peer-reentry.py scripts/test-peer-reentry-measurement.py
scripts/test-placement-probe-contract.sh
scripts/test-placement-probe-behavior.sh
scripts/test-role-reversed-replication-proof.sh
scripts/test-reference-realm-fixture-offline.sh
python3 scripts/test-peer-reentry-measurement.py
scripts/test-peer-reentry-measurement.sh
CC_x86_64_pc_windows_msvc=clang \
  RUSTC="$(rustup which rustc)" \
  cargo check --locked --workspace --all-targets --target x86_64-pc-windows-msvc
