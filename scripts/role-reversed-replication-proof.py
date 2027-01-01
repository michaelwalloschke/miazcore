#!/usr/bin/env python3
"""One bounded, role-reversed Shared-Host Multi-client Simulation attempt."""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
# The one exact-window capture backend and adapter accepted from each host.
CAPTURE_HOSTS = {
    "darwin": ("ScreenCaptureKit", ["scripts/macos-pair-window-capture.sh"]),
    "linux": ("Hyprland", ["scripts/hyprland-window-capture.py", "pair"]),
}
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PROFILES = ("pair-a", "pair-b")
TITLES = {"pair-a": "Miazcore — Diagnostic World — PAIR A", "pair-b": "Miazcore — Diagnostic World — PAIR B"}
COMMANDS = {"idle", "perform-role-turn", "show-projection-snap", "request-clean-shutdown"}
FIRST_UPDATE_NS = 331_000_000
STOP_UPDATE_NS = 508_000_000
REMOVAL_NS = 19_760_000_000


class ProofFailure(RuntimeError):
    pass


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def sha256(path: Path) -> str:
    if not path.is_file() or path.is_symlink() or path.stat().st_nlink != 1:
        raise ProofFailure("source is not an independent regular file")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str], *, phase: str, timeout: float | None = None, env: dict[str, str] | None = None) -> None:
    print(f"[role-proof] {phase}", flush=True)
    try:
        subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout, env=env)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise ProofFailure(f"{phase} failed") from error


def run_capture(command: list[str]) -> None:
    run(command, phase="two-window capture", timeout=60)


def canonical_reset(realm: str, phase: str, marker: Path, *, env: dict[str, str] | None = None) -> None:
    marker.unlink(missing_ok=True)
    child_env = {**(os.environ if env is None else env), "MIAZCORE_REALM_LOCK_HELD": "1", "MIAZCORE_RESET_COMPLETION_FILE": str(marker)}
    result = subprocess.run([realm, "reset-state", "--yes"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=child_env, check=False)
    if result.returncode == 0: return
    if marker.is_file() and marker.read_text() == "reset-complete\n":
        print(f"[role-proof] {phase} completed with canonical reset marker", flush=True)
        return
    raise ProofFailure(f"{phase} failed")


def strict_object(value: Any, keys: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        raise ProofFailure(f"malformed {label}")
    return value


def valid_pose(value: Any) -> dict[str, Any]:
    pose = strict_object(value, {"map_id", "east", "north", "elevation", "orientation"}, "pose")
    if type(pose["map_id"]) is not int or pose["map_id"] < 0 or any(type(pose[key]) not in (int, float) or not math.isfinite(pose[key]) for key in pose if key != "map_id"):
        raise ProofFailure("malformed pose")
    return pose


def distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    if a["map_id"] != b["map_id"]:
        raise ProofFailure("remote pose map mismatch")
    return sum((float(a[key]) - float(b[key])) ** 2 for key in ("east", "north", "elevation")) ** 0.5


def read_sidecar(path: Path, profile: str, attempt_id: str) -> dict[str, Any]:
    if path.is_symlink() or (path.is_file() and path.stat().st_nlink != 1):
        raise ProofFailure("sidecar is not an independent regular file")
    try:
        value = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ProofFailure("missing or malformed sidecar") from error
    sidecar = strict_object(value, {"schema", "attempt_id", "profile", "guid", "entry_anchor", "movement_ready", "events", "terminal"}, "sidecar")
    if sidecar["schema"] != "miazcore.shared-host-replication-sidecar.v1" or sidecar["attempt_id"] != attempt_id or sidecar["profile"] != profile:
        raise ProofFailure("sidecar identity drift")
    if sidecar["guid"] is not None and (not isinstance(sidecar["guid"], str) or not re.fullmatch(r"[0-9a-f]{16}", sidecar["guid"]) or int(sidecar["guid"], 16) == 0):
        raise ProofFailure("invalid sidecar guid")
    if sidecar["entry_anchor"] is not None:
        valid_pose(sidecar["entry_anchor"])
    if not isinstance(sidecar["movement_ready"], bool) or not isinstance(sidecar["events"], list):
        raise ProofFailure("malformed sidecar state")
    if sidecar["movement_ready"] and (not isinstance(sidecar["guid"], str) or sidecar["entry_anchor"] is None):
        raise ProofFailure("MovementReady sidecar lacks identity")
    terminal = strict_object(sidecar["terminal"], {"state", "failure_category", "acknowledged_revision", "command_result", "projection_snap_acknowledged"}, "terminal")
    if terminal["state"] not in {"active", "offline", "failed"} or terminal["command_result"] not in COMMANDS | {None}:
        raise ProofFailure("invalid sidecar terminal")
    sequences = []
    for event in sidecar["events"]:
        strict_object(event, {"sequence", "kind", "remote", "submitted"}, "sidecar event")
        if event["kind"] not in {"remote-created", "remote-updated", "remote-removed", "remote-faulted", "movement-submitted"} or not isinstance(event["sequence"], int):
            raise ProofFailure("invalid sidecar event")
        sequences.append(event["sequence"])
        if event["remote"] is not None:
            remote = strict_object(event["remote"], {"guid", "realm_observed_pose", "fault_category"}, "remote evidence")
            if not isinstance(remote["guid"], str) or (remote["realm_observed_pose"] is not None and not valid_pose(remote["realm_observed_pose"])):
                raise ProofFailure("invalid remote evidence")
        if event["submitted"] is not None:
            submitted = strict_object(event["submitted"], {"pose", "stopped"}, "submitted evidence")
            valid_pose(submitted["pose"])
            if not isinstance(submitted["stopped"], bool): raise ProofFailure("invalid submitted evidence")
    if sequences != sorted(set(sequences)):
        raise ProofFailure("reordered or duplicate sidecar events")
    return sidecar


def validate_remote_lifecycle(sidecar: dict[str, Any], peer_guid: str) -> None:
    created = removed = False
    for event in sidecar["events"]:
        remote = event["remote"]
        if remote is None: continue
        if remote["guid"] != peer_guid or event["kind"] == "remote-faulted":
            raise ProofFailure("unexpected or faulted Remote Avatar lifecycle")
        if event["kind"] == "remote-created":
            if created or removed: raise ProofFailure("invalid Remote Avatar create lifecycle")
            created = True
        elif event["kind"] == "remote-updated" and (not created or removed):
            raise ProofFailure("invalid Remote Avatar update lifecycle")
        elif event["kind"] == "remote-removed":
            if not created or removed: raise ProofFailure("invalid Remote Avatar removal lifecycle")
            removed = True


def event_after(sidecar: dict[str, Any], sequence: int, kind: str, guid: str | None = None) -> dict[str, Any] | None:
    for event in sidecar["events"]:
        if event["sequence"] <= sequence or event["kind"] != kind:
            continue
        if guid is None or (event["remote"] and event["remote"]["guid"] == guid): return event
    return None


def last_stopped_submission(sidecar: dict[str, Any]) -> dict[str, Any] | None:
    events = [event["submitted"] for event in sidecar["events"] if event["submitted"] and event["submitted"]["stopped"]]
    return events[-1] if events else None


def bind_capture(png: Path, metadata: Path, attempt_id: str, candidate_sha: str, processes: dict[str, subprocess.Popen[bytes]]) -> None:
    if not png.is_file() or png.is_symlink() or png.stat().st_nlink != 1 or png.stat().st_size < 100_000:
        raise ProofFailure("capture is missing or implausibly small")
    if any(process.poll() is not None for process in processes.values()):
        raise ProofFailure("capture client exited before acknowledgement")
    if metadata.is_symlink() or (metadata.is_file() and metadata.stat().st_nlink != 1):
        raise ProofFailure("capture metadata is not an independent regular file")
    try:
        value = json.loads(metadata.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ProofFailure("capture metadata is missing or malformed") from error
    capture = strict_object(value, {"schema", "backend", "windows"}, "capture metadata")
    if capture["schema"] != "miazcore.pair-window-capture.v1" or capture["backend"] != CAPTURE_HOSTS[sys.platform][0] or not isinstance(capture["windows"], list) or len(capture["windows"]) != 2:
        raise ProofFailure("capture metadata is not closed")
    expected = [(profile, processes[profile].pid, TITLES[profile]) for profile in PROFILES]
    records = []
    for window in capture["windows"]:
        record = strict_object(window, {"profile", "pid", "window_id", "title", "width", "height"}, "capture window")
        if not all(type(record[key]) is int and record[key] > 0 for key in ("pid", "window_id", "width", "height")) or record["width"] < 1024 or record["height"] < 720:
            raise ProofFailure("capture window identity is invalid")
        records.append((record["profile"], record["pid"], record["title"], record["window_id"]))
    if [record[:3] for record in records] != expected or len({record[3] for record in records}) != 2:
        raise ProofFailure("capture does not bind two exact Pair windows")
    width = sum(window["width"] for window in capture["windows"])
    height = max(window["height"] for window in capture["windows"])
    run([sys.executable, str(ROOT / "scripts/validate-compositor-png.py"), str(png), str(capture["windows"][0]["width"])], phase="capture pixel validation")
    if struct.unpack(">II", png.read_bytes()[16:24]) != (width, height):
        raise ProofFailure("capture image dimensions do not match Pair windows")
    if any(process.poll() is not None for process in processes.values()):
        raise ProofFailure("capture client exited before acknowledgement")
    atomic_json(metadata, {"schema": "miazcore.shared-host-replication-capture.v1", "attempt_id": attempt_id, "candidate_sha": candidate_sha, "backend": capture["backend"], "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "capture_sha256": sha256(png), "dimensions": {"width": sum(record["width"] for record in capture["windows"]), "height": max(record["height"] for record in capture["windows"])}, "windows": [{key: window[key] for key in ("profile", "pid", "window_id", "title")} for window in capture["windows"]]})


@dataclass
class Attempt:
    attempt_id: str
    runtime: Path
    attempt: Path
    diagnostics: list[dict[str, str]] = field(default_factory=list)
    commands: list[dict[str, Any]] = field(default_factory=list)
    processes: dict[str, subprocess.Popen[bytes]] = field(default_factory=dict)
    mutated: bool = False
    recovered: bool = False
    retain_lock: bool = False

    def note(self, phase: str, category: str) -> None:
        self.diagnostics.append({"phase": phase, "category": category})
        atomic_json(self.attempt / "diagnostics.json", {"schema": "miazcore.machine-diagnostics.v1", "attempt_id": self.attempt_id, "diagnostics": self.diagnostics})

    def sidecar(self, profile: str) -> Path:
        return self.runtime / profile / "sidecar.json"

    def command(self, profile: str) -> Path:
        return self.runtime / profile / "command.json"


def wait_for(predicate: Any, deadline_ns: int, message: str, *, absolute: bool = False) -> Any:
    end = deadline_ns if absolute else time.monotonic_ns() + deadline_ns
    while time.monotonic_ns() <= end:
        value = predicate()
        if value is not None:
            if time.monotonic_ns() <= end: return value
            break
        time.sleep(0.01)
    raise ProofFailure(message)


def check_review_children(attempt: Attempt) -> None:
    for profile, process in attempt.processes.items():
        sidecar = read_sidecar(attempt.sidecar(profile), profile, attempt.attempt_id)
        if sidecar["terminal"]["state"] == "failed" or any(event["kind"] == "remote-faulted" for event in sidecar["events"]):
            raise ProofFailure("review child fault")
        expected_offline = sidecar["terminal"]["state"] == "offline" and any(
            row["profile"] == profile and row["command"] == "request-clean-shutdown" and row.get("acknowledged") is True
            for row in attempt.commands
        )
        if process.poll() is not None and not expected_offline:
            raise ProofFailure("review child exited")
        if not sidecar["movement_ready"] and not expected_offline:
            raise ProofFailure("review child lost MovementReady")


def review(label: str, attempt: Attempt, *, automated: bool = False) -> None:
    check_review_children(attempt)
    if automated or os.environ.get("MIAZCORE_ROLE_PROOF_TEST_ADAPTER") == "1": return
    if not sys.stdin.isatty(): raise ProofFailure(f"{label} requires an interactive reviewer")
    timeout = int(os.environ.get("MIAZCORE_ROLE_PROOF_REVIEW_TIMEOUT_SECONDS", "600"))
    if timeout < 1: raise ProofFailure("manual review timeout is invalid")
    print(f"{label}: inspect the two Diagnostic World windows, type PASS to continue within {timeout}s: ", end="", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        check_review_children(attempt)
        ready = select.select([sys.stdin], [], [], min(.1, max(0, deadline - time.monotonic())))[0]
        check_review_children(attempt)
        if ready:
            if time.monotonic() >= deadline: break
            if sys.stdin.readline().strip() != "PASS":
                raise ProofFailure(f"{label} rejected")
            return
    raise ProofFailure(f"{label} timed out")


def write_command(attempt: Attempt, profile: str, revision: int, command: str) -> int:
    if profile not in PROFILES or command not in COMMANDS or revision < 1:
        raise ProofFailure("invalid parent command")
    atomic_json(attempt.command(profile), {"revision": revision, "command": command})
    watermark = time.monotonic_ns()
    attempt.commands.append({"profile": profile, "revision": revision, "command": command, "watermark_ns": watermark})
    return watermark


def wait_ack(attempt: Attempt, profile: str, revision: int, command: str, deadline_ns: int = 20_000_000_000, *, absolute: bool = False) -> dict[str, Any]:
    def accepted() -> dict[str, Any] | None:
        sidecar = read_sidecar(attempt.sidecar(profile), profile, attempt.attempt_id)
        terminal = sidecar["terminal"]
        if terminal["state"] == "failed": raise ProofFailure("client proof fault")
        if terminal["acknowledged_revision"] == revision and terminal["command_result"] == command: return sidecar
        return None
    value = wait_for(accepted, deadline_ns, "command acknowledgement timed out", absolute=absolute)
    next(row for row in attempt.commands if row["profile"] == profile and row["revision"] == revision)["acknowledged"] = True
    return value


def validate_ready(attempt: Attempt) -> tuple[dict[str, Any], dict[str, Any]]:
    def ready() -> tuple[dict[str, Any], dict[str, Any]] | None:
        a_path, b_path = (attempt.sidecar(profile) for profile in PROFILES)
        if not a_path.is_file() or not b_path.is_file(): return None
        a = read_sidecar(a_path, "pair-a", attempt.attempt_id)
        b = read_sidecar(b_path, "pair-b", attempt.attempt_id)
        if not a["movement_ready"] or not b["movement_ready"] or a["entry_anchor"] is None or b["entry_anchor"] is None: return None
        if a["guid"] == b["guid"] or a["entry_anchor"]["map_id"] != b["entry_anchor"]["map_id"]: raise ProofFailure("Pair readiness identity or map mismatch")
        validate_remote_lifecycle(a, b["guid"])
        validate_remote_lifecycle(b, a["guid"])
        if not event_after(a, 0, "remote-created", b["guid"]) or not event_after(b, 0, "remote-created", a["guid"]): return None
        return a, b
    return wait_for(ready, 60_000_000_000, "Pair readiness timed out")


def run_turn(attempt: Attempt, mover: str, observer: str, revision: int) -> dict[str, Any]:
    before = read_sidecar(attempt.sidecar(observer), observer, attempt.attempt_id)
    before_sequence = before["events"][-1]["sequence"] if before["events"] else 0
    watermark = write_command(attempt, mover, revision, "perform-role-turn")
    first_deadline = watermark + FIRST_UPDATE_NS
    terminal_deadline = watermark + STOP_UPDATE_NS
    first = wait_for(lambda: event_after(read_sidecar(attempt.sidecar(observer), observer, attempt.attempt_id), before_sequence, "remote-updated", read_sidecar(attempt.sidecar(mover), mover, attempt.attempt_id)["guid"]), first_deadline, "observer first update deadline exceeded", absolute=True)
    first_observed_ns = time.monotonic_ns()
    if first_observed_ns > first_deadline: raise ProofFailure("observer first update deadline exceeded")
    moved = wait_ack(attempt, mover, revision, "perform-role-turn", terminal_deadline, absolute=True)
    stopped = last_stopped_submission(moved)
    if stopped is None: raise ProofFailure("mover lacks stopped Submitted Pose")
    if moved["entry_anchor"] is None or not 2.0 <= distance(moved["entry_anchor"], stopped["pose"]) <= 4.0:
        raise ProofFailure("Replicated Move is outside its bounded distance")
    def matching_terminal() -> dict[str, Any] | None:
        observer_sidecar = read_sidecar(attempt.sidecar(observer), observer, attempt.attempt_id)
        for event in observer_sidecar["events"]:
            remote = event["remote"]
            if event["sequence"] > first["sequence"] and event["kind"] == "remote-updated" and remote and remote["guid"] == moved["guid"] and remote["realm_observed_pose"] and distance(remote["realm_observed_pose"], stopped["pose"]) <= 0.25:
                return event
        return None
    terminal = wait_for(matching_terminal, terminal_deadline, "observer terminal update deadline exceeded", absolute=True)
    terminal_observed_ns = time.monotonic_ns()
    if terminal_observed_ns > terminal_deadline: raise ProofFailure("observer terminal update deadline exceeded")
    observed = terminal["remote"]["realm_observed_pose"] if terminal["remote"] else None
    if observed is None or distance(observed, stopped["pose"]) > 0.25: raise ProofFailure("observer terminal pose mismatch")
    created = event_after(before, 0, "remote-created", moved["guid"])
    if created is None: raise ProofFailure("observer lacks Created waterline")
    return {"mover": mover, "observer": observer, "revision": revision, "created_sequence": created["sequence"], "watermark_ns": watermark, "first_observed_ns": first_observed_ns, "terminal_observed_ns": terminal_observed_ns, "first_sequence": first["sequence"], "terminal_sequence": terminal["sequence"], "submitted_pose": stopped["pose"], "realm_observed_pose": observed, "removal": None}


def reap(attempt: Attempt) -> bool:
    for process in attempt.processes.values():
        if process.poll() is None: process.terminate()
    end = time.monotonic() + 10
    while time.monotonic() < end and any(p.poll() is None for p in attempt.processes.values()): time.sleep(.05)
    for process in attempt.processes.values():
        if process.poll() is None: process.kill()
    try:
        return all(process.wait(timeout=2) is not None for process in attempt.processes.values())
    except subprocess.TimeoutExpired:
        return False


def request_failure_shutdown(attempt: Attempt) -> None:
    pending = []
    for profile, process in attempt.processes.items():
        if process.poll() is not None: continue
        try:
            sidecar = read_sidecar(attempt.sidecar(profile), profile, attempt.attempt_id)
            if sidecar["terminal"]["state"] != "active": continue
            revisions = [row["revision"] for row in attempt.commands if row["profile"] == profile]
            revision = max(revisions, default=0) + 1
            write_command(attempt, profile, revision, "request-clean-shutdown")
            pending.append((profile, revision))
        except (OSError, ProofFailure):
            continue
    deadline = time.monotonic_ns() + 1_000_000_000
    for profile, revision in pending:
        try:
            wait_ack(attempt, profile, revision, "request-clean-shutdown", deadline, absolute=True)
        except ProofFailure:
            attempt.note("cleanup", "clean-shutdown-not-acknowledged")


def recovery(attempt: Attempt) -> bool:
    if not attempt.mutated or attempt.recovered: return True
    attempt.recovered = True
    print("[role-proof] recovery reset and health", flush=True)
    try:
        canonical_reset(os.environ.get("MIAZCORE_ROLE_PROOF_REALM", str(ROOT / "infra/azerothcore/realm")), "recovery reset", attempt.runtime / "recovery-reset.marker")
        run([os.environ.get("MIAZCORE_ROLE_PROOF_REALM", str(ROOT / "infra/azerothcore/realm")), "health"], phase="recovery health")
        return True
    except ProofFailure: return False


def seal_attempt(directory: Path) -> None:
    for path in directory.rglob("*"):
        if path.is_file(): os.chmod(path, 0o400)
        elif path.is_dir(): os.chmod(path, 0o500)
    os.chmod(directory, 0o500)


def realm_image_identity() -> str:
    """Hash the exact images `realm` runs on this host."""
    images = [line.split("image:", 1)[1].strip() for line in (ROOT / "infra/azerothcore/compose.yaml").read_text().splitlines() if "image:" in line]
    if not images or any("@sha256:" not in image for image in images): raise ProofFailure("locked Realm image identity is unavailable")
    native_lock = ROOT / "infra/azerothcore/native-image.lock"
    if (platform.system(), platform.machine()) == ("Linux", "aarch64") and native_lock.is_file(): images.append(native_lock.read_text())
    return hashlib.sha256("\n".join(images).encode()).hexdigest()


def versions(candidate: str, *, rust_version: str | None = None) -> dict[str, Any]:
    if rust_version is None:
        rust_result = subprocess.run(["rustc", "--version"], capture_output=True, text=True, check=False)
        rust_version = rust_result.stdout.strip()
        if rust_result.returncode != 0 or not rust_version:
            raise ProofFailure("Rust version collection failed")
    pair = ROOT / "infra/azerothcore/fixtures"
    fixture_digest = hashlib.sha256((sha256(pair / "reference-pair-a-character.pdump.sha256") + sha256(pair / "reference-pair-b-character.pdump.sha256")).encode()).hexdigest()
    return {"schema": "miazcore.shared-host-replication-versions.v1", "candidate_sha": candidate, "host": {"os": sys.platform}, "rust": rust_version, "realm": {"image_identity": realm_image_identity(), "topology": ["127.0.0.1:3724", "127.0.0.1:8085"]}, "fixtures": {"pair_digest": fixture_digest}}


def main() -> int:
    test_adapter = os.environ.get("MIAZCORE_ROLE_PROOF_TEST_ADAPTER") == "1"
    controlled_overrides = ("MIAZCORE_ROLE_PROOF_ROOT", "MIAZCORE_ROLE_PROOF_REALM", "MIAZCORE_ROLE_PROOF_CARGO", "MIAZCORE_ROLE_PROOF_CLIENT", "MIAZCORE_ROLE_PROOF_CAPTURE")
    if not test_adapter and any(name in os.environ for name in controlled_overrides):
        raise ProofFailure("role-reversed proof does not accept caller-controlled adapters")
    if os.environ.get("MIAZCORE_ROLE_PROOF_ROOT"):
        global ROOT
        ROOT = Path(os.environ["MIAZCORE_ROLE_PROOF_ROOT"]).resolve()
    def interrupted(_: int, __: Any) -> None:
        raise ProofFailure("interrupted")
    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout:
        raise ProofFailure("role-reversed proof requires a clean checkout")
    candidate = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not SHA_RE.fullmatch(candidate): raise ProofFailure("candidate identity is unavailable")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    attempt_id = f"{stamp}-{candidate[:12]}"
    lock = ROOT / ".scratch/learning-client/.realm-test.lock"
    try: lock.mkdir()
    except FileExistsError: return 75
    runtime = ROOT / ".scratch/shared-host-replication/runtime" / attempt_id
    attempt_dir = ROOT / "artifacts/shared-host-replication/attempts" / attempt_id
    runtime.mkdir(parents=True, mode=0o700)
    attempt_dir.mkdir(parents=True, mode=0o700)
    os.chmod(runtime, 0o700)
    os.chmod(attempt_dir, 0o700)
    attempt = Attempt(attempt_id, runtime, attempt_dir)
    success = False
    try:
        print(f"[role-proof] attempt {attempt_id}", flush=True)
        (lock / "owner").write_text(f"script=scripts/role-reversed-replication-proof.py\npid={os.getpid()}\nrun={attempt_id}\n")
        (attempt_dir / "candidate_sha").write_text(candidate + "\n")
        version_record = versions(candidate)
        strict_object(version_record, {"schema", "candidate_sha", "host", "rust", "realm", "fixtures"}, "versions")
        atomic_json(attempt_dir / "versions.json", version_record)
        atomic_json(attempt_dir / "diagnostics.json", {"schema": "miazcore.machine-diagnostics.v1", "attempt_id": attempt_id, "diagnostics": []})
        for profile in PROFILES:
            directory = runtime / profile; directory.mkdir(mode=0o700)
            os.chmod(directory, 0o700)
            atomic_json(directory / "admission.json", {"schema": "miazcore.shared-host-proof-admission.v1", "attempt_id": attempt_id, "profile": profile})
        realm = os.environ.get("MIAZCORE_ROLE_PROOF_REALM", str(ROOT / "infra/azerothcore/realm"))
        run([realm, "preflight"], phase="preflight")
        attempt.mutated = True
        canonical_reset(realm, "initial reset", runtime / "initial-reset.marker")
        run([realm, "health"], phase="initial health")
        run([os.environ.get("MIAZCORE_ROLE_PROOF_CARGO", "cargo"), "build", "--locked", "-q", "-p", "learning_client"], phase="client build")
        client = os.environ.get("MIAZCORE_ROLE_PROOF_CLIENT", str(ROOT / "target/debug/learning_client"))
        for profile in PROFILES:
            log = (runtime / profile / "client.log").open("wb")
            process = subprocess.Popen(
                [client, "--fixture-profile", profile, "--shared-host-proof-dir", str(runtime / profile)],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            log.close()
            attempt.processes[profile] = process
        if len({process.pid for process in attempt.processes.values()}) != 2: raise ProofFailure("Pair child identity collision")
        print("[role-proof] waiting for both Pair clients to reach MovementReady", flush=True)
        validate_ready(attempt)
        review("ManualReadyReview", attempt)
        # Let both just-entered render/event loops settle before the measured
        # command watermark; turn deadlines themselves remain unchanged.
        time.sleep(2)
        turns = [run_turn(attempt, "pair-a", "pair-b", 1)]
        review("ManualAReview", attempt)
        turns.append(run_turn(attempt, "pair-b", "pair-a", 1))
        review("ManualBReview", attempt)
        write_command(attempt, "pair-a", 2, "show-projection-snap")
        snap = wait_ack(attempt, "pair-a", 2, "show-projection-snap")
        if not snap["terminal"]["projection_snap_acknowledged"]: raise ProofFailure("projection snap acknowledgement missing")
        review("ManualSnapReview", attempt)
        write_command(attempt, "pair-a", 3, "idle")
        wait_ack(attempt, "pair-a", 3, "idle")
        adapter, *mode = CAPTURE_HOSTS[sys.platform][1]
        capture = [os.environ["MIAZCORE_ROLE_PROOF_CAPTURE"]] if "MIAZCORE_ROLE_PROOF_CAPTURE" in os.environ else [str(ROOT / adapter), *mode]
        run_capture([*capture, str(attempt_dir / "capture.png"), str(attempt_dir / "capture.json"), str(attempt.processes["pair-a"].pid), str(attempt.processes["pair-b"].pid)])
        bind_capture(attempt_dir / "capture.png", attempt_dir / "capture.json", attempt_id, candidate, attempt.processes)
        write_command(attempt, "pair-b", 2, "request-clean-shutdown")
        wait_ack(attempt, "pair-b", 2, "request-clean-shutdown")
        removal_acknowledged_ns = time.monotonic_ns()
        removal = wait_for(lambda: event_after(read_sidecar(attempt.sidecar("pair-a"), "pair-a", attempt_id), 0, "remote-removed", read_sidecar(attempt.sidecar("pair-b"), "pair-b", attempt_id)["guid"]), removal_acknowledged_ns + REMOVAL_NS, "Pair B removal deadline exceeded", absolute=True)
        removal_observed_ns = time.monotonic_ns()
        if removal_observed_ns > removal_acknowledged_ns + REMOVAL_NS: raise ProofFailure("Pair B removal deadline exceeded")
        review("ManualRemovalReview", attempt)
        write_command(attempt, "pair-a", 4, "request-clean-shutdown")
        wait_ack(attempt, "pair-a", 4, "request-clean-shutdown")
        wait_for(lambda: all(read_sidecar(attempt.sidecar(profile), profile, attempt_id)["terminal"]["state"] == "offline" for profile in PROFILES) or None, 60_000_000_000, "Pair offline settlement timed out")
        final_a = read_sidecar(attempt.sidecar("pair-a"), "pair-a", attempt_id)
        final_b = read_sidecar(attempt.sidecar("pair-b"), "pair-b", attempt_id)
        validate_remote_lifecycle(final_a, final_b["guid"])
        validate_remote_lifecycle(final_b, final_a["guid"])
        turns[1]["removal"] = {"acknowledged_ns": removal_acknowledged_ns, "observed_ns": removal_observed_ns, "sequence": removal["sequence"]}
        atomic_json(attempt_dir / "commands.json", {"schema": "miazcore.shared-host-replication-commands.v1", "commands": attempt.commands})
        atomic_json(attempt_dir / "turns.json", {"schema": "miazcore.shared-host-replication-turns.v1", "attempt_id": attempt_id, "turns": turns})
        for profile in PROFILES:
            evidence_directory = attempt_dir / profile
            evidence_directory.mkdir(mode=0o700)
            shutil.copyfile(attempt.sidecar(profile), evidence_directory / "sidecar.json")
        run([realm, "wait-character-offline"], phase="offline settlement", timeout=60)
        canonical_reset(realm, "final reset", runtime / "final-reset.marker")
        run([realm, "health"], phase="final health")
        if not reap(attempt):
            attempt.retain_lock = True
            raise ProofFailure("child reap failed")
        attempt.processes.clear()
        atomic_json(attempt_dir / "machine-summary.json", {"schema": "miazcore.machine-summary.v1", "attempt_id": attempt_id, "machine_result": "PASS", "terminal_phase": "final-realm-health", "cleanup": "reaped", "final_realm_health": "passed"})
        paths = ["candidate_sha", "versions.json", "commands.json", "pair-a/sidecar.json", "pair-b/sidecar.json", "turns.json", "capture.png", "capture.json"]
        table = {path: sha256(attempt_dir / path) for path in sorted(paths)}
        atomic_json(attempt_dir / "machine-provenance.json", {"schema": "miazcore.shared-host-replication-machine-provenance.v1", "attempt_id": attempt_id, "candidate_sha": candidate, "realm": version_record["realm"], "machine_result": "PASS", "subject_files": table, "subject_files_sha256": hashlib.sha256(json.dumps(table, sort_keys=True).encode()).hexdigest()})
        atomic_json(attempt_dir / "attempt.json", {"schema": "miazcore.machine-attempt.v1", "attempt_id": attempt_id, "candidate_sha": candidate, "started_utc": stamp, "machine_result": "PASS"})
        seal_attempt(attempt_dir)
        success = True
        return 0
    except ProofFailure as error:
        print(f"[role-proof] failed: {str(error).replace(chr(10), ' ')[:96]}", file=sys.stderr, flush=True)
        attempt.note("child", str(error).replace("\n", " ")[:96])
        return 1
    finally:
        if not success: request_failure_shutdown(attempt)
        children_reaped = reap(attempt)
        if not children_reaped: attempt.retain_lock = True; attempt.note("cleanup", "child-reap-failed")
        if not success and attempt.mutated:
            try:
                run([os.environ.get("MIAZCORE_ROLE_PROOF_REALM", str(ROOT / "infra/azerothcore/realm")), "wait-character-offline"], phase="failure offline settlement", timeout=60)
            except ProofFailure:
                attempt.note("cleanup", "offline-settlement-failed")
        recovery_passed = success or recovery(attempt)
        if not recovery_passed: attempt.retain_lock = True; attempt.note("recovery", "failed")
        if not success:
            atomic_json(attempt_dir / "attempt.json", {"schema": "miazcore.machine-attempt.v1", "attempt_id": attempt_id, "candidate_sha": candidate, "started_utc": stamp, "machine_result": "FAIL"})
            atomic_json(attempt_dir / "machine-summary.json", {"schema": "miazcore.machine-summary.v1", "attempt_id": attempt_id, "machine_result": "FAIL", "terminal_phase": "machine-failed", "cleanup": "reaped" if children_reaped else "child-reap-failed", "recovery": "passed" if recovery_passed else "failed", "final_realm_health": "not-run"})
        if children_reaped: shutil.rmtree(runtime, ignore_errors=True)
        if not attempt.retain_lock:
            (lock / "owner").unlink(missing_ok=True)
            lock.rmdir()


if __name__ == "__main__":
    try: raise SystemExit(main())
    except ProofFailure as error: print(str(error), file=sys.stderr); raise SystemExit(1)
