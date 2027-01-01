#!/usr/bin/env python3
"""Three reset-scoped observations of clean Pair B peer re-entry."""
from __future__ import annotations

import importlib.util
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
SOURCE_ROOT = Path(__file__).resolve().parent.parent
ROOT = SOURCE_ROOT
ROLE_PATH = ROOT / "scripts/role-reversed-replication-proof.py"
SPEC = importlib.util.spec_from_file_location("role_reversed_replication_proof", ROLE_PATH)
assert SPEC and SPEC.loader
role = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = role
SPEC.loader.exec_module(role)

SAMPLES = 3
TEST_CHILD_ENV: dict[str, str] | None = None
READY_NS = 60_000_000_000
OFFLINE_NS = 60_000_000_000
CREATE_NS = 60_000_000_000
MOVE_DISTANCE = (2.0, 4.0)
ProofFailure = role.ProofFailure


def validate_sample_record(sample: dict[str, Any]) -> None:
    if set(sample) != {"schema", "sample", "sessions", "observations", "poses", "timings"} or sample["schema"] != "miazcore.peer-reentry-sample.v1":
        raise role.ProofFailure("malformed sample record")
    if type(sample["sample"]) is not int or not 1 <= sample["sample"] <= SAMPLES:
        raise role.ProofFailure("invalid sample number")
    sessions = sample["sessions"]
    if not isinstance(sessions, dict) or set(sessions) != {"pair-a", "pair-b-first", "pair-b-return"}:
        raise role.ProofFailure("malformed session identity set")
    pids: list[int] = []
    session_ids: list[str] = []
    for session in sessions.values():
        if not isinstance(session, dict) or set(session) != {"session_id", "pid", "guid"}:
            raise role.ProofFailure("malformed session identity")
        if not isinstance(session["session_id"], str) or not session["session_id"]:
            raise role.ProofFailure("missing session identity")
        if type(session["pid"]) is not int or session["pid"] < 1:
            raise role.ProofFailure("invalid process identity")
        if not isinstance(session["guid"], str) or re.fullmatch(r"[0-9a-f]{16}", session["guid"]) is None:
            raise role.ProofFailure("invalid fixture GUID")
        pids.append(session["pid"])
        session_ids.append(session["session_id"])
    if len(set(pids)) != 3 or len(set(session_ids)) != 3:
        raise role.ProofFailure("session process or session identity was reused")
    if sessions["pair-b-first"]["guid"] != sessions["pair-b-return"]["guid"]:
        raise role.ProofFailure("Pair B GUID changed across clean re-entry")
    if sessions["pair-a"]["guid"] == sessions["pair-b-first"]["guid"]:
        raise role.ProofFailure("fixture GUIDs are not distinct")

    expected_events = [
        "pair-b-first-movement-ready",
        "pair-b-first-clean-logout",
        "pair-b-first-offline",
        "pair-a-observed-first-removed",
        "realm-observed-pair-b-offline",
        "pair-b-return-process-started",
        "pair-b-return-movement-ready",
        "pair-a-observed-return-created",
        "pair-b-return-move-command",
        "pair-a-observed-first-return-update",
        "pair-a-observed-terminal-move",
        "pair-b-return-clean-logout",
        "pair-b-return-offline",
        "pair-a-observed-final-removed",
    ]
    observations = sample["observations"]
    if not isinstance(observations, list) or [row.get("event") for row in observations] != expected_events:
        raise role.ProofFailure("peer re-entry observations are incomplete or reordered")
    if any(type(row.get("monotonic_ns")) is not int or row["monotonic_ns"] < 0 for row in observations):
        raise role.ProofFailure("sample timing is invalid")
    if not observations[0]["monotonic_ns"] <= observations[1]["monotonic_ns"] <= observations[2]["monotonic_ns"]:
        raise role.ProofFailure("first Pair B logout order is invalid")
    if observations[3]["monotonic_ns"] > observations[4]["monotonic_ns"]:
        raise role.ProofFailure("Pair B Remote Avatar was removed after offline settlement")
    if observations[5]["monotonic_ns"] < max(observations[3]["monotonic_ns"], observations[4]["monotonic_ns"]):
        raise role.ProofFailure("second Pair B process started before both re-entry gates")
    if observations[6]["monotonic_ns"] < observations[5]["monotonic_ns"] or observations[7]["monotonic_ns"] < observations[5]["monotonic_ns"]:
        raise role.ProofFailure("Pair B return observations predate its new process")
    if observations[8]["monotonic_ns"] < max(observations[6]["monotonic_ns"], observations[7]["monotonic_ns"]):
        raise role.ProofFailure("bounded move began before re-entry was observed")
    if not observations[8]["monotonic_ns"] <= observations[9]["monotonic_ns"] <= observations[10]["monotonic_ns"]:
        raise role.ProofFailure("re-entry movement observations are reordered")
    if not observations[10]["monotonic_ns"] <= observations[11]["monotonic_ns"] <= observations[12]["monotonic_ns"] <= observations[13]["monotonic_ns"]:
        raise role.ProofFailure("final Pair B logout order is invalid")

    sequence_rows = (observations[3], observations[7], observations[9], observations[10], observations[13])
    sequences = [row.get("sequence") for row in sequence_rows]
    if any(type(sequence) is not int or sequence < 1 for sequence in sequences) or sequences != sorted(set(sequences)):
        raise role.ProofFailure("Realm-observed lifecycle sequences are invalid")

    poses = sample["poses"]
    if not isinstance(poses, dict) or set(poses) != {"return_entry_anchor", "return_created", "terminal_submitted", "terminal_observed"}:
        raise role.ProofFailure("malformed measured poses")
    for pose in poses.values():
        role.valid_pose(pose)
    if role.distance(poses["return_entry_anchor"], poses["return_created"]) > 0.25:
        raise role.ProofFailure("re-entry Created pose differs from fresh Entry Anchor")
    if role.distance(poses["terminal_submitted"], poses["terminal_observed"]) > 0.25:
        raise role.ProofFailure("terminal move was not Realm-observed within tolerance")

    timings = sample["timings"]
    if not isinstance(timings, dict) or set(timings) != {
        "movement_ready_to_created_ns",
        "first_update_after_move_command_ns",
        "terminal_update_after_move_command_ns",
        "first_to_terminal_update_ns",
    }:
        raise role.ProofFailure("malformed timing summary")
    expected_timings = {
        "movement_ready_to_created_ns": observations[7]["monotonic_ns"] - observations[6]["monotonic_ns"],
        "first_update_after_move_command_ns": observations[9]["monotonic_ns"] - observations[8]["monotonic_ns"],
        "terminal_update_after_move_command_ns": observations[10]["monotonic_ns"] - observations[8]["monotonic_ns"],
        "first_to_terminal_update_ns": observations[10]["monotonic_ns"] - observations[9]["monotonic_ns"],
    }
    if timings != expected_timings:
        raise role.ProofFailure("timing summary does not match monotonic observations")


class MeasurementAttempt(role.Attempt):
    def __init__(self, attempt_id: str, runtime: Path, attempt: Path) -> None:
        super().__init__(attempt_id, runtime, attempt)
        self.session_dirs: dict[str, Path] = {}
        self.all_session_dirs: dict[str, Path] = {}
        self.active_sessions: dict[str, str] = {}
        self.next_revisions: dict[str, int] = {}

    def sidecar(self, profile: str) -> Path:
        return self.session_dirs[profile] / "sidecar.json"

    def command(self, profile: str) -> Path:
        return self.session_dirs[profile] / "command.json"


def run_realm(realm: str, phase: str, *args: str, timeout: float | None = None) -> None:
    role.run([realm, *args], phase=phase, timeout=timeout, env=TEST_CHILD_ENV)


def reset_and_health(realm: str, phase: str, marker: Path) -> None:
    role.canonical_reset(realm, f"{phase} reset", marker, env=TEST_CHILD_ENV)
    run_realm(realm, f"{phase} health", "health")


def verify_candidate_tree(root: Path) -> None:
    for command in (["git", "diff", "--quiet"], ["git", "diff", "--cached", "--quiet"]):
        if subprocess.run(command, cwd=root, check=False).returncode != 0:
            raise role.ProofFailure("peer re-entry measurement requires a clean tracked checkout")
    untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=root, text=True).splitlines()
    unsafe = [path for path in untracked if not path.startswith((".scratch/", "artifacts/"))]
    if unsafe:
        raise role.ProofFailure("untracked source or configuration files are not allowed in the measurement checkout")


def wait_for(predicate: Any, deadline_ns: int, message: str, *, absolute: bool = False) -> tuple[Any, int]:
    end = deadline_ns if absolute else time.monotonic_ns() + deadline_ns
    while True:
        value = predicate()
        now = time.monotonic_ns()
        if value is not None:
            if now <= end:
                return value, now
            break
        if now > end:
            break
        time.sleep(0.01)
    raise role.ProofFailure(message)


def read_if_ready(attempt: MeasurementAttempt, profile: str) -> dict[str, Any] | None:
    path = attempt.sidecar(profile)
    if not path.is_file():
        return None
    return role.read_sidecar(path, profile, attempt.attempt_id)


def require_child(attempt: MeasurementAttempt, profile: str) -> dict[str, Any]:
    process = attempt.processes.get(profile)
    if process is None or process.poll() is not None:
        raise role.ProofFailure(f"{profile} process exited before the expected terminal state")
    current = read_if_ready(attempt, profile)
    if current is None:
        raise role.ProofFailure(f"{profile} sidecar disappeared")
    if current["terminal"]["state"] == "failed" or not current["movement_ready"]:
        raise role.ProofFailure(f"{profile} lost MovementReady or failed")
    return current


def wait_initial_pair(attempt: MeasurementAttempt) -> tuple[dict[str, Any], dict[str, Any], int]:
    pair_b_ready_seen: int | None = None

    def ready() -> tuple[dict[str, Any], dict[str, Any]] | None:
        nonlocal pair_b_ready_seen
        for profile, process in attempt.processes.items():
            if process.poll() is not None:
                raise role.ProofFailure(f"{profile} exited during initial entry")
        b = read_if_ready(attempt, "pair-b")
        if b is not None and b["movement_ready"] and pair_b_ready_seen is None:
            pair_b_ready_seen = time.monotonic_ns()
        a = read_if_ready(attempt, "pair-a")
        if a is None or b is None:
            return None
        if a["terminal"]["state"] == "failed" or b["terminal"]["state"] == "failed":
            raise role.ProofFailure("Fixture Pair entry failed")
        if not a["movement_ready"] or not b["movement_ready"]:
            return None
        if a["guid"] == b["guid"] or a["entry_anchor"]["map_id"] != b["entry_anchor"]["map_id"]:
            raise role.ProofFailure("Fixture Pair identity or map mismatch")
        reciprocal = role.event_after(a, 0, "remote-created", b["guid"]) and role.event_after(b, 0, "remote-created", a["guid"])
        if reciprocal:
            return a, b
        return None

    (a, b), ready_ns = wait_for(ready, READY_NS, "initial Fixture Pair readiness timed out")
    return a, b, pair_b_ready_seen or ready_ns


def wait_reentry_ready_and_created(attempt: MeasurementAttempt, removed_sequence: int, guid: str) -> tuple[dict[str, Any], dict[str, Any], int, int]:
    observed_ready: tuple[dict[str, Any], int] | None = None
    observed_created: tuple[dict[str, Any], int] | None = None

    def observe() -> tuple[dict[str, Any], dict[str, Any], int, int] | None:
        nonlocal observed_ready, observed_created
        a = require_child(attempt, "pair-a")
        if attempt.processes["pair-b"].poll() is not None:
            raise role.ProofFailure("Pair B return process exited during entry")
        b = read_if_ready(attempt, "pair-b")
        if b is not None and b["terminal"]["state"] == "failed":
            raise role.ProofFailure("Pair B return process failed during entry")
        created = role.event_after(a, removed_sequence, "remote-created", guid) if observed_created is None else None
        now = time.monotonic_ns()
        if observed_ready is None and b is not None and b["movement_ready"]:
            observed_ready = b, now
        if created is not None:
            observed_created = created, now
        if observed_ready is None or observed_created is None:
            return None
        ready, ready_ns = observed_ready
        created, created_ns = observed_created
        return ready, created, ready_ns, created_ns

    result, _ = wait_for(observe, CREATE_NS, "Pair B re-entry MovementReady/Created timed out")
    return result


def event_after(attempt: MeasurementAttempt, profile: str, sequence: int, kind: str, guid: str) -> dict[str, Any] | None:
    current = read_if_ready(attempt, profile)
    if current is None:
        return None
    return role.event_after(current, sequence, kind, guid)


def write_command(attempt: MeasurementAttempt, profile: str, session_id: str, command: str) -> tuple[int, int]:
    if command not in role.COMMANDS:
        raise role.ProofFailure("unsupported measurement command")
    revision = attempt.next_revisions.get(session_id, 0) + 1
    role.atomic_json(attempt.command(profile), {"revision": revision, "command": command})
    watermark = time.monotonic_ns()
    attempt.commands.append({"profile": profile, "session_id": session_id, "revision": revision, "command": command, "watermark_ns": watermark})
    attempt.next_revisions[session_id] = revision
    return revision, watermark


def wait_ack(attempt: MeasurementAttempt, profile: str, session_id: str, revision: int, command: str, deadline_ns: int = 20_000_000_000, *, absolute: bool = False) -> tuple[dict[str, Any], int]:
    def accepted() -> dict[str, Any] | None:
        current = read_if_ready(attempt, profile)
        if current is None:
            return None
        terminal = current["terminal"]
        if terminal["state"] == "failed":
            raise role.ProofFailure(f"{profile} proof control failed")
        if terminal["acknowledged_revision"] == revision and terminal["command_result"] == command:
            return current
        process = attempt.processes.get(profile)
        if process is None or process.poll() is not None:
            raise role.ProofFailure(f"{profile} exited before command acknowledgement")
        return None

    value, observed_ns = wait_for(accepted, deadline_ns, f"{profile} command acknowledgement timed out", absolute=absolute)
    row = next(row for row in reversed(attempt.commands) if row["session_id"] == session_id and row["revision"] == revision)
    row["acknowledged_ns"] = observed_ns
    return value, observed_ns


def offline_terminal(attempt: MeasurementAttempt, profile: str) -> tuple[dict[str, Any], int]:
    def offline() -> dict[str, Any] | None:
        current = read_if_ready(attempt, profile)
        if current is None:
            return None
        process = attempt.processes[profile]
        state = current["terminal"]["state"]
        if state == "failed":
            raise role.ProofFailure(f"{profile} failed during clean logout")
        if state == "offline" and process.poll() == 0:
            process.wait(timeout=0)
            return current
        if process.poll() is not None and state != "offline":
            raise role.ProofFailure(f"{profile} exited without terminal Offline evidence")
        return None

    return wait_for(offline, OFFLINE_NS, f"{profile} Offline settlement timed out")


def logout(attempt: MeasurementAttempt, profile: str, session_id: str) -> tuple[dict[str, Any], int, dict[str, Any], int]:
    revision, _ = write_command(attempt, profile, session_id, "request-clean-shutdown")
    acknowledged, acknowledged_ns = wait_ack(attempt, profile, session_id, revision, "request-clean-shutdown")
    terminal, offline_ns = offline_terminal(attempt, profile)
    return acknowledged, acknowledged_ns, terminal, offline_ns


def spawn(attempt: MeasurementAttempt, client: str, profile: str, session_id: str, directory: Path, *, test_adapter: bool = False) -> int:
    existing = attempt.processes.get(profile)
    if existing is not None and existing.poll() is None:
        raise role.ProofFailure(f"refusing to overlap {profile} processes")
    directory.mkdir(parents=True, mode=0o700)
    os.chmod(directory, 0o700)
    role.atomic_json(directory / "admission.json", {"schema": "miazcore.shared-host-proof-admission.v1", "attempt_id": attempt.attempt_id, "profile": profile})
    attempt.session_dirs[profile] = directory
    attempt.all_session_dirs[session_id] = directory
    attempt.active_sessions[profile] = session_id
    attempt.next_revisions[session_id] = 0
    command = [sys.executable, "-I", "-S", "-B", client] if test_adapter else [client]
    process = subprocess.Popen(
        [*command, "--fixture-profile", profile, "--shared-host-proof-dir", str(directory)],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=TEST_CHILD_ENV,
    )
    attempt.processes[profile] = process
    return process.pid


def run_turn(attempt: MeasurementAttempt, session_id: str, guid: str, entry_anchor: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    before = read_if_ready(attempt, "pair-a")
    if before is None:
        raise role.ProofFailure("Pair A observer sidecar is missing")
    before_sequence = before["events"][-1]["sequence"] if before["events"] else 0
    revision, watermark = write_command(attempt, "pair-b", session_id, "perform-role-turn")
    first_deadline = watermark + role.FIRST_UPDATE_NS
    terminal_deadline = watermark + role.STOP_UPDATE_NS
    require_child(attempt, "pair-a")
    first, first_ns = wait_for(
        lambda: event_after(attempt, "pair-a", before_sequence, "remote-updated", guid),
        first_deadline,
        "first re-entry movement update deadline exceeded",
        absolute=True,
    )
    submitted, _ = wait_ack(attempt, "pair-b", session_id, revision, "perform-role-turn", terminal_deadline, absolute=True)
    stopped = role.last_stopped_submission(submitted)
    if stopped is None or not MOVE_DISTANCE[0] <= role.distance(entry_anchor, stopped["pose"]) <= MOVE_DISTANCE[1]:
        raise role.ProofFailure("re-entry movement was not a bounded stopped submission")

    def terminal_update() -> dict[str, Any] | None:
        require_child(attempt, "pair-a")
        current = read_if_ready(attempt, "pair-a")
        if current is None:
            return None
        for event in current["events"]:
            remote = event["remote"]
            if event["sequence"] > first["sequence"] and event["kind"] == "remote-updated" and remote and remote["guid"] == guid and remote["realm_observed_pose"] and role.distance(remote["realm_observed_pose"], stopped["pose"]) <= 0.25:
                return event
        return None

    terminal, terminal_ns = wait_for(terminal_update, terminal_deadline, "terminal re-entry move deadline exceeded", absolute=True)
    observed = terminal["remote"]["realm_observed_pose"]
    if observed is None or role.distance(observed, stopped["pose"]) > 0.25:
        raise role.ProofFailure("terminal re-entry pose mismatch")
    return (
        {"watermark_ns": watermark, "first_observed_ns": first_ns, "first_sequence": first["sequence"], "terminal_observed_ns": terminal_ns, "terminal_sequence": terminal["sequence"], "submitted_pose": stopped["pose"], "realm_observed_pose": observed},
        submitted,
    )


def observation(event: str, timestamp: int, **details: Any) -> dict[str, Any]:
    return {"event": event, "monotonic_ns": timestamp, **details}


def persist_progress(attempt: MeasurementAttempt, sample_dir: Path, number: int, sessions: dict[str, Any], observations: list[dict[str, Any]], poses: dict[str, Any]) -> None:
    role.atomic_json(sample_dir / "progress.json", {"schema": "miazcore.peer-reentry-progress.v1", "attempt_id": attempt.attempt_id, "sample": number, "sessions": sessions, "observations": observations, "poses": poses})


def sample_once(realm: str, client: str, attempt: MeasurementAttempt, number: int, runtime_dir: Path, evidence_dir: Path, *, automated: bool) -> dict[str, Any]:
    sid_a, sid_b1, sid_b2 = f"sample-{number}-pair-a", f"sample-{number}-pair-b-first", f"sample-{number}-pair-b-return"
    sessions: dict[str, Any] = {}
    observations: list[dict[str, Any]] = []
    poses: dict[str, Any] = {}
    timing: dict[str, Any] = {}
    pids: dict[str, int] = {}
    progress = lambda: persist_progress(attempt, evidence_dir, number, sessions, observations, poses)

    pids["pair-a"] = spawn(attempt, client, "pair-a", sid_a, runtime_dir / sid_a / "pair-a", test_adapter=automated)
    pids["pair-b-first"] = spawn(attempt, client, "pair-b", sid_b1, runtime_dir / sid_b1 / "pair-b", test_adapter=automated)
    a, b1, b1_ready_ns = wait_initial_pair(attempt)
    pair_a_guid, pair_b_guid = a["guid"], b1["guid"]
    if pair_a_guid is None or pair_b_guid is None:
        raise role.ProofFailure("initial Fixture Pair identity is missing")
    sessions["pair-a"] = {"session_id": sid_a, "pid": pids["pair-a"], "guid": pair_a_guid}
    sessions["pair-b-first"] = {"session_id": sid_b1, "pid": pids["pair-b-first"], "guid": pair_b_guid}
    observations.append(observation("pair-b-first-movement-ready", b1_ready_ns))
    progress()

    a = read_if_ready(attempt, "pair-a")
    assert a
    removed_waterline = a["events"][-1]["sequence"] if a["events"] else 0
    _, first_logout_ns, _, first_offline_ns = logout(attempt, "pair-b", sid_b1)
    observations.append(observation("pair-b-first-clean-logout", first_logout_ns))
    observations.append(observation("pair-b-first-offline", first_offline_ns))
    progress()
    first_removed, first_removed_ns = wait_for(
        lambda: event_after(attempt, "pair-a", removed_waterline, "remote-removed", pair_b_guid),
        role.REMOVAL_NS,
        "first Pair B Remote Avatar removal deadline exceeded",
    )
    observations.append(observation("pair-a-observed-first-removed", first_removed_ns, sequence=first_removed["sequence"]))
    progress()
    run_realm(realm, "Pair B Realm offline settlement", "wait-fixture-offline", "pair-b", timeout=65)
    pair_b_offline_ns = time.monotonic_ns()
    observations.append(observation("realm-observed-pair-b-offline", pair_b_offline_ns))
    progress()
    require_child(attempt, "pair-a")
    if attempt.processes["pair-b"].poll() is None:
        raise role.ProofFailure("first Pair B process remained alive after Offline")
    attempt.processes["pair-b"].wait(timeout=0)

    pids["pair-b-return"] = spawn(attempt, client, "pair-b", sid_b2, runtime_dir / sid_b2 / "pair-b", test_adapter=automated)
    started_ns = time.monotonic_ns()
    sessions["pair-b-return"] = {"session_id": sid_b2, "pid": pids["pair-b-return"], "guid": pair_b_guid}
    observations.append(observation("pair-b-return-process-started", started_ns))
    progress()
    b2, created, ready_ns, created_ns = wait_reentry_ready_and_created(attempt, first_removed["sequence"], pair_b_guid)
    if b2["guid"] != pair_b_guid:
        raise role.ProofFailure("fresh Pair B process selected a different Realm Character")
    poses["return_entry_anchor"] = b2["entry_anchor"]
    if created["remote"] is None or created["remote"]["realm_observed_pose"] is None:
        raise role.ProofFailure("re-entry Created lacked Realm-observed pose")
    poses["return_created"] = created["remote"]["realm_observed_pose"]
    observations.append(observation("pair-b-return-movement-ready", ready_ns))
    observations.append(observation("pair-a-observed-return-created", created_ns, sequence=created["sequence"]))
    if role.distance(poses["return_entry_anchor"], poses["return_created"]) > 0.25:
        raise role.ProofFailure("re-entry Created does not match fresh Entry Anchor")
    progress()
    role.review(f"ManualReentryReturnedReview {number}/{SAMPLES} — verify Pair B's returned Remote Avatar Marker", attempt, automated=automated)

    turn, _ = run_turn(attempt, sid_b2, pair_b_guid, poses["return_entry_anchor"])
    observations.append(observation("pair-b-return-move-command", turn["watermark_ns"]))
    observations.append(observation("pair-a-observed-first-return-update", turn["first_observed_ns"], sequence=turn["first_sequence"]))
    observations.append(observation("pair-a-observed-terminal-move", turn["terminal_observed_ns"], sequence=turn["terminal_sequence"]))
    poses["terminal_submitted"] = turn["submitted_pose"]
    poses["terminal_observed"] = turn["realm_observed_pose"]
    timing.update({
        "movement_ready_to_created_ns": created_ns - ready_ns,
        "first_update_after_move_command_ns": turn["first_observed_ns"] - turn["watermark_ns"],
        "terminal_update_after_move_command_ns": turn["terminal_observed_ns"] - turn["watermark_ns"],
        "first_to_terminal_update_ns": turn["terminal_observed_ns"] - turn["first_observed_ns"],
    })
    progress()

    _, second_logout_ns, _, second_offline_ns = logout(attempt, "pair-b", sid_b2)
    observations.append(observation("pair-b-return-clean-logout", second_logout_ns))
    observations.append(observation("pair-b-return-offline", second_offline_ns))
    progress()
    final_removed, final_removed_ns = wait_for(
        lambda: event_after(attempt, "pair-a", turn["terminal_sequence"], "remote-removed", pair_b_guid),
        role.REMOVAL_NS,
        "final Pair B Remote Avatar removal deadline exceeded",
    )
    observations.append(observation("pair-a-observed-final-removed", final_removed_ns, sequence=final_removed["sequence"]))
    progress()
    run_realm(realm, "Pair B return Realm offline settlement", "wait-fixture-offline", "pair-b", timeout=65)
    require_child(attempt, "pair-a")
    logout(attempt, "pair-a", sid_a)
    run_realm(realm, "all fixture offline settlement", "wait-character-offline", timeout=65)

    record = {"schema": "miazcore.peer-reentry-sample.v1", "sample": number, "sessions": sessions, "observations": observations, "poses": poses, "timings": timing}
    validate_sample_record(record)
    role.atomic_json(evidence_dir / "sample.json", record)
    for session_name, sid, profile in (("pair-a", sid_a, "pair-a"), ("pair-b-first", sid_b1, "pair-b"), ("pair-b-return", sid_b2, "pair-b")):
        target = evidence_dir / f"{session_name}-sidecar.json"
        target.write_bytes((runtime_dir / sid / profile / "sidecar.json").read_bytes())
        os.chmod(target, 0o600)
    (evidence_dir / "progress.json").unlink(missing_ok=True)
    return record


def copy_partial_sidecars(attempt: MeasurementAttempt) -> None:
    partial = attempt.attempt / "partial-sidecars"
    for session_id, directory in attempt.all_session_dirs.items():
        sidecar = directory / "sidecar.json"
        if sidecar.is_file() and not sidecar.is_symlink():
            partial.mkdir(parents=True, exist_ok=True, mode=0o700)
            target = partial / f"{session_id}.json"
            target.write_bytes(sidecar.read_bytes())
            os.chmod(target, 0o600)


def failure_shutdown(attempt: MeasurementAttempt) -> None:
    for profile, process in list(attempt.processes.items()):
        if process.poll() is not None:
            continue
        session_id = attempt.active_sessions[profile]
        current = read_if_ready(attempt, profile)
        if current is None or current["terminal"]["state"] != "active":
            continue
        try:
            revision, _ = write_command(attempt, profile, session_id, "request-clean-shutdown")
            wait_ack(attempt, profile, session_id, revision, "request-clean-shutdown", deadline_ns=2_000_000_000)
        except role.ProofFailure:
            attempt.note("cleanup", f"{profile}-clean-shutdown-unacknowledged")


def test_adapter_paths() -> tuple[Path, str, str, str]:
    names = (
        "MIAZCORE_PEER_REENTRY_ROOT",
        "MIAZCORE_PEER_REENTRY_REALM",
        "MIAZCORE_PEER_REENTRY_CLIENT",
        "MIAZCORE_PEER_REENTRY_CARGO",
    )
    if any(name not in os.environ for name in (*names, "MIAZCORE_TEST_REALM_LOG")) or "MIAZCORE_ROLE_PROOF_TEST_ADAPTER" in os.environ:
        raise role.ProofFailure("test adapter requires explicit isolated fixture paths")
    root, realm, client, cargo = (Path(os.environ[name]).resolve() for name in names)
    if root == SOURCE_ROOT or root in SOURCE_ROOT.parents or SOURCE_ROOT in root.parents:
        raise role.ProofFailure("test adapter root must be separate from the working tree")
    if any(root not in path.parents for path in (realm, client, cargo)):
        raise role.ProofFailure("test adapter executables must be inside its fixture root")
    if root not in Path(os.environ["MIAZCORE_TEST_REALM_LOG"]).resolve().parents:
        raise role.ProofFailure("test Realm log must remain inside its fixture root")
    fixtures = SOURCE_ROOT / "scripts/fixtures/peer-reentry"
    if any(
        not actual.is_file() or actual.read_bytes() != (fixtures / expected).read_bytes()
        for actual, expected in (
            (realm, "fake-realm.sh"),
            (client, "fake-learning-client.py"),
            (cargo, "fake-cargo.sh"),
        )
    ):
        raise role.ProofFailure("test adapter requires exact repository-owned fake executables")
    return root, str(realm), str(client), str(cargo)


def main() -> int:
    global ROOT, TEST_CHILD_ENV
    adapter_value = os.environ.get("MIAZCORE_PEER_REENTRY_TEST_ADAPTER")
    test_adapter = adapter_value == "1"
    override_names = ("MIAZCORE_PEER_REENTRY_ROOT", "MIAZCORE_PEER_REENTRY_REALM", "MIAZCORE_PEER_REENTRY_CLIENT", "MIAZCORE_PEER_REENTRY_CARGO", "MIAZCORE_ROLE_PROOF_TEST_ADAPTER")
    if adapter_value is not None and not test_adapter:
        raise role.ProofFailure("peer re-entry measurement does not accept caller-controlled adapters")
    if test_adapter:
        adapter_root, adapter_realm, adapter_client, adapter_cargo = test_adapter_paths()
        TEST_CHILD_ENV = {name: os.environ[name] for name in ("MIAZCORE_TEST_REALM_LOG", "FAKE_BAD_B2_GUID") if name in os.environ}
        TEST_CHILD_ENV.update({"MIAZCORE_REALM_LOCK_HELD": "1", "MIAZCORE_SKIP_PULL": "1"})
    else:
        if any(name in os.environ for name in override_names):
            raise role.ProofFailure("peer re-entry measurement does not accept caller-controlled adapters")
        adapter_root, adapter_realm, adapter_client, adapter_cargo = ROOT, str(ROOT / "infra/azerothcore/realm"), str(ROOT / "target/debug/learning_client"), "cargo"
    if not test_adapter and sys.platform not in role.CAPTURE_HOSTS:
        raise role.ProofFailure("live peer re-entry measurement requires macOS or Linux")
    ROOT = adapter_root
    role.ROOT = ROOT
    if not test_adapter:
        verify_candidate_tree(ROOT)
    candidate = "0" * 40 if test_adapter else subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if not role.SHA_RE.fullmatch(candidate):
        raise role.ProofFailure("candidate identity is unavailable")

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    attempt_id = f"{stamp}-{candidate[:12]}-{os.getpid()}"
    scratch = ROOT / ".scratch/shared-host-peer-reentry"
    lock = ROOT / ".scratch/learning-client/.realm-test.lock"
    runtime = scratch / "runtime" / attempt_id
    attempt_dir = ROOT / "artifacts/peer-reentry-research/attempts" / attempt_id
    scratch.mkdir(parents=True, exist_ok=True)
    lock.parent.mkdir(parents=True, exist_ok=True)
    runtime.parent.mkdir(parents=True, exist_ok=True)
    attempt_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise role.ProofFailure("Reference Realm reset is already owned") from error
    attempt = MeasurementAttempt(attempt_id, runtime, attempt_dir)
    realm, client, cargo = adapter_realm, adapter_client, adapter_cargo
    old_lock_flag = os.environ.get("MIAZCORE_REALM_LOCK_HELD")
    success = False
    retain_lock = False
    phase = "preflight"

    def interrupted(_: int, __: Any) -> None:
        raise role.ProofFailure("interrupted")

    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    try:
        runtime.mkdir(mode=0o700)
        attempt_dir.mkdir(mode=0o700)
        os.chmod(runtime, 0o700)
        os.chmod(attempt_dir, 0o700)
        (lock / "owner").write_text(f"script=scripts/measure-peer-reentry.py\npid={os.getpid()}\nrun={attempt_id}\n")
        (attempt_dir / "candidate_sha").write_text(candidate + "\n")
        role.atomic_json(attempt_dir / "versions.json", role.versions(candidate, rust_version="test fixture" if test_adapter else None))
        os.environ["MIAZCORE_SKIP_PULL"] = "1"
        os.environ["MIAZCORE_REALM_LOCK_HELD"] = "1"
        run_realm(realm, "preflight", "preflight")
        role.run([cargo, "build", "--locked", "-q", "-p", "learning_client"], phase="Learning Client build", env=TEST_CHILD_ENV)
        records: list[dict[str, Any]] = []
        for number in range(1, SAMPLES + 1):
            if number == 1:
                phase = "initial"
                attempt.mutated = True
                reset_and_health(realm, phase, runtime / "initial-reset.marker")
            phase = f"sample {number} peer re-entry"
            evidence_dir = attempt_dir / f"sample-{number:02d}"
            runtime_dir = runtime / f"sample-{number:02d}"
            evidence_dir.mkdir(mode=0o700)
            record = sample_once(realm, client, attempt, number, runtime_dir, evidence_dir, automated=test_adapter)
            records.append(record)
            role.atomic_json(attempt_dir / "completed-samples.json", {"schema": "miazcore.peer-reentry-completed-samples.v1", "attempt_id": attempt_id, "completed": records})
            role.atomic_json(attempt_dir / "commands.json", {"schema": "miazcore.peer-reentry-commands.v1", "attempt_id": attempt_id, "commands": attempt.commands})
            phase = f"sample {number} final"
            reset_and_health(realm, phase, runtime / f"sample-{number}-final-reset.marker")
            attempt.processes.clear()
            attempt.session_dirs.clear()
            attempt.active_sessions.clear()

        delays = [record["timings"]["movement_ready_to_created_ns"] for record in records]
        summary = {
            "schema": "miazcore.peer-reentry-research.v1",
            "attempt_id": attempt_id,
            "candidate_sha": candidate,
            "machine_result": "PASS",
            "test_only": test_adapter,
            "samples": records,
            "same_guid_recreated": True,
            "movement_ready_to_created_ns": delays,
            "maximum_movement_ready_to_created_ns": max(delays),
            "observed_update_cadence_ns": [
                {
                    "first_update_after_move_command_ns": record["timings"]["first_update_after_move_command_ns"],
                    "terminal_update_after_move_command_ns": record["timings"]["terminal_update_after_move_command_ns"],
                    "first_to_terminal_update_ns": record["timings"]["first_to_terminal_update_ns"],
                }
                for record in records
            ],
            "final_realm_health": "passed",
            "timing_semantics": (
                "Timestamps use the controller's monotonic clock, not client or Realm event times. "
                "The return and observer sidecars are read independently, with 10 ms sleeps between unfinished polls. "
                "movement_ready_to_created_ns is the signed difference of the first polls seeing Created and MovementReady: "
                "negative when Created is seen first, zero if seen in the same poll, positive when MovementReady is seen first. "
                "The maximum is taken over those signed values. "
                "Fixture-offline success is bounded by the Realm helper's 1 s polling interval."
            ),
        }
        role.atomic_json(attempt_dir / "measurement.json", summary)
        subjects = {
            "candidate_sha": role.sha256(attempt_dir / "candidate_sha"),
            "versions.json": role.sha256(attempt_dir / "versions.json"),
            "commands.json": role.sha256(attempt_dir / "commands.json"),
            "completed-samples.json": role.sha256(attempt_dir / "completed-samples.json"),
            "measurement.json": role.sha256(attempt_dir / "measurement.json"),
        }
        for number in range(1, SAMPLES + 1):
            base = attempt_dir / f"sample-{number:02d}"
            for name in ("sample.json", "pair-a-sidecar.json", "pair-b-first-sidecar.json", "pair-b-return-sidecar.json"):
                relative = f"sample-{number:02d}/{name}"
                subjects[relative] = role.sha256(base / name)
        ordered_subjects = dict(sorted(subjects.items()))
        role.atomic_json(attempt_dir / "provenance.json", {
            "schema": "miazcore.peer-reentry-research-provenance.v1",
            "attempt_id": attempt_id,
            "candidate_sha": candidate,
            "test_only": test_adapter,
            "subjects": ordered_subjects,
            "subjects_sha256": hashlib.sha256(json.dumps(ordered_subjects, sort_keys=True).encode()).hexdigest(),
        })
        role.seal_attempt(attempt_dir)
        success = True
        print(f"[peer-reentry] PASS {attempt_id}", flush=True)
        print(f"[peer-reentry] evidence: {attempt_dir}", flush=True)
        return 0
    except role.ProofFailure as error:
        print(f"[peer-reentry] failed during {phase}: {str(error).replace(chr(10), ' ')[:120]}", file=sys.stderr, flush=True)
        attempt.note(phase, str(error).replace("\n", " ")[:120])
        failure_shutdown(attempt)
        copy_partial_sidecars(attempt)
        role.atomic_json(attempt_dir / "failure.json", {"schema": "miazcore.peer-reentry-research-failure.v1", "attempt_id": attempt_id, "candidate_sha": candidate, "phase": phase, "category": "measurement-failed", "test_only": test_adapter})
        role.atomic_json(attempt_dir / "commands.json", {"schema": "miazcore.peer-reentry-commands.v1", "attempt_id": attempt_id, "commands": attempt.commands})
        return 1
    finally:
        children_reaped = role.reap(attempt)
        if not children_reaped:
            retain_lock = True
            attempt.note("cleanup", "child-reap-failed")
        if not success and attempt.mutated and children_reaped:
            try:
                run_realm(realm, "failure offline settlement", "wait-character-offline", timeout=65)
            except role.ProofFailure:
                attempt.note("cleanup", "offline-settlement-failed")
            try:
                reset_and_health(realm, "failure recovery", runtime / "recovery-reset.marker")
            except role.ProofFailure:
                retain_lock = True
                attempt.note("recovery", "reset-or-health-failed")
        if children_reaped:
            import shutil

            shutil.rmtree(runtime, ignore_errors=True)
        if not retain_lock:
            (lock / "owner").unlink(missing_ok=True)
            lock.rmdir()
        if old_lock_flag is None:
            os.environ.pop("MIAZCORE_REALM_LOCK_HELD", None)
        else:
            os.environ["MIAZCORE_REALM_LOCK_HELD"] = old_lock_flag


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except role.ProofFailure as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
