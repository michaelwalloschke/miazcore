#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).with_name("measure-peer-reentry.py")
SPEC = importlib.util.spec_from_file_location("peer_reentry_measurement", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def pose(east: float) -> dict[str, float | int]:
    return {"map_id": 0, "east": east, "north": -8_949.95, "elevation": 83.53, "orientation": 0.0}


def sample() -> dict:
    return {
        "schema": "miazcore.peer-reentry-sample.v1",
        "sample": 1,
        "sessions": {
            "pair-a": {"session_id": "a-1", "pid": 100, "guid": "00000000000000aa"},
            "pair-b-first": {"session_id": "b-1", "pid": 101, "guid": "00000000000000bb"},
            "pair-b-return": {"session_id": "b-2", "pid": 102, "guid": "00000000000000bb"},
        },
        "observations": [
            {"event": "pair-b-first-movement-ready", "monotonic_ns": 10},
            {"event": "pair-b-first-clean-logout", "monotonic_ns": 20},
            {"event": "pair-b-first-offline", "monotonic_ns": 25},
            {"event": "pair-a-observed-first-removed", "monotonic_ns": 30, "sequence": 2},
            {"event": "realm-observed-pair-b-offline", "monotonic_ns": 40},
            {"event": "pair-b-return-process-started", "monotonic_ns": 50},
            {"event": "pair-b-return-movement-ready", "monotonic_ns": 60},
            {"event": "pair-a-observed-return-created", "monotonic_ns": 70, "sequence": 3},
            {"event": "pair-b-return-move-command", "monotonic_ns": 72},
            {"event": "pair-a-observed-first-return-update", "monotonic_ns": 80, "sequence": 4},
            {"event": "pair-a-observed-terminal-move", "monotonic_ns": 90, "sequence": 5},
            {"event": "pair-b-return-clean-logout", "monotonic_ns": 100},
            {"event": "pair-b-return-offline", "monotonic_ns": 105},
            {"event": "pair-a-observed-final-removed", "monotonic_ns": 110, "sequence": 6},
        ],
        "poses": {
            "return_entry_anchor": pose(1.0),
            "return_created": pose(1.1),
            "terminal_submitted": pose(4.0),
            "terminal_observed": pose(4.1),
        },
        "timings": {
            "movement_ready_to_created_ns": 10,
            "first_update_after_move_command_ns": 8,
            "terminal_update_after_move_command_ns": 18,
            "first_to_terminal_update_ns": 10,
        },
    }


def rejected(change) -> None:
    value = sample()
    change(value)
    try:
        MODULE.validate_sample_record(value)
    except MODULE.ProofFailure:
        return
    raise AssertionError("invalid peer re-entry sample was accepted")


def check_reentry_polling(created_poll: int, ready_poll: int, expected_delta_ns: int) -> None:
    with tempfile.TemporaryDirectory(prefix="peer-reentry-order-") as directory:
        root = Path(directory)
        observer_path, return_path = root / "pair-a.json", root / "pair-b.json"
        guid_a, guid_b = "00000000000000aa", "00000000000000bb"
        process = SimpleNamespace(poll=lambda: None)
        attempt = SimpleNamespace(
            attempt_id="test", processes={"pair-a": process, "pair-b": process},
            sidecar={"pair-a": observer_path, "pair-b": return_path}.__getitem__,
        )
        tick = 0

        def publish_sidecars() -> None:
            events = [{
                "sequence": 3, "kind": "remote-created", "submitted": None,
                "remote": {"guid": guid_b, "realm_observed_pose": pose(1.0), "fault_category": None},
            }] if tick >= created_poll else []
            for profile, path, guid, client_events in (
                ("pair-a", observer_path, guid_a, events),
                ("pair-b", return_path, guid_b, []),
            ):
                if profile == "pair-b" and tick < ready_poll:
                    continue
                MODULE.role.atomic_json(path, {
                    "schema": "miazcore.shared-host-replication-sidecar.v1", "attempt_id": "test",
                    "profile": profile, "guid": guid, "entry_anchor": pose(1.0),
                    "movement_ready": True, "events": client_events,
                    "terminal": {"state": "active", "failure_category": None, "acknowledged_revision": None,
                                 "command_result": None, "projection_snap_acknowledged": False},
                })

        def advance(_seconds: float) -> None:
            nonlocal tick
            tick += 1
            publish_sidecars()

        publish_sidecars()
        clock = SimpleNamespace(monotonic_ns=lambda: 1 + tick * 10_000_000, sleep=advance)
        with patch.object(MODULE, "time", clock):
            ready, created, ready_ns, created_ns = MODULE.wait_reentry_ready_and_created(attempt, 2, guid_b)

        assert ready["guid"] == guid_b and created["sequence"] == 3
        assert created_ns - ready_ns == expected_delta_ns, (created_ns, ready_ns)


check_reentry_polling(created_poll=0, ready_poll=2, expected_delta_ns=-20_000_000)
check_reentry_polling(created_poll=1, ready_poll=1, expected_delta_ns=0)
check_reentry_polling(created_poll=2, ready_poll=0, expected_delta_ns=20_000_000)

def observe_created(value: dict, created_ns: int, delta_ns: int) -> None:
    value["observations"][7]["monotonic_ns"] = created_ns
    value["timings"]["movement_ready_to_created_ns"] = delta_ns


for created_ns, delta_ns in ((52, -8), (60, 0), (70, 10)):
    record = sample()
    observe_created(record, created_ns, delta_ns)
    MODULE.validate_sample_record(record)

rejected(lambda value: observe_created(value, created_ns=49, delta_ns=-11))
rejected(lambda value: observe_created(value, created_ns=73, delta_ns=13))
rejected(lambda value: observe_created(value, created_ns=52, delta_ns=8))
rejected(lambda value: value["sessions"]["pair-b-return"].update(guid="00000000000000cc"))
rejected(lambda value: value["sessions"]["pair-b-return"].update(pid=101))
rejected(lambda value: value["observations"][5].update(monotonic_ns=35))
rejected(lambda value: value["observations"][5].update(monotonic_ns=39))
rejected(lambda value: value["observations"][4].update(monotonic_ns=65))
rejected(lambda value: value["poses"]["return_created"].update(map_id=1))
rejected(lambda value: value["poses"]["return_created"].update(east=1.251))
rejected(lambda value: value["poses"]["terminal_observed"].update(east=4.251))
rejected(lambda value: value["sessions"]["pair-b-return"].update(guid="gggggggggggggggg"))

original_stdin = MODULE.sys.stdin
original_select = MODULE.role.select.select
review_attempt = SimpleNamespace(processes={}, commands=[])
MODULE.sys.stdin = SimpleNamespace(isatty=lambda: False)
try:
    try:
        MODULE.role.review("ManualReentryReturnedReview 1/3", review_attempt)
    except MODULE.ProofFailure:
        pass
    else:
        raise AssertionError("live measurement accepted without a human-present terminal")

    MODULE.sys.stdin = SimpleNamespace(isatty=lambda: False)
    MODULE.role.review("ManualReentryReturnedReview 1/3", review_attempt, automated=True)

    MODULE.sys.stdin = SimpleNamespace(isatty=lambda: True, readline=lambda: "PASS\n")
    MODULE.role.select.select = lambda *_args: ([MODULE.sys.stdin], [], [])
    MODULE.role.review("ManualReentryReturnedReview 1/3", review_attempt)

    MODULE.sys.stdin = SimpleNamespace(isatty=lambda: True, readline=lambda: "NO\n")
    try:
        MODULE.role.review("ManualReentryReturnedReview 1/3", review_attempt)
    except MODULE.ProofFailure:
        pass
    else:
        raise AssertionError("manual review accepted a response other than PASS")
finally:
    MODULE.role.select.select = original_select
    MODULE.sys.stdin = original_stdin

adapter_names = (
    "MIAZCORE_PEER_REENTRY_TEST_ADAPTER",
    "MIAZCORE_PEER_REENTRY_ROOT",
    "MIAZCORE_PEER_REENTRY_REALM",
    "MIAZCORE_PEER_REENTRY_CLIENT",
    "MIAZCORE_PEER_REENTRY_CARGO",
    "MIAZCORE_ROLE_PROOF_TEST_ADAPTER",
)
old_adapter_values = {name: MODULE.os.environ.pop(name, None) for name in adapter_names}
try:
    MODULE.os.environ["MIAZCORE_PEER_REENTRY_TEST_ADAPTER"] = "1"
    try:
        MODULE.main()
    except MODULE.ProofFailure as error:
        if "explicit isolated fixture paths" not in str(error):
            raise
    else:
        raise AssertionError("test adapter ran without explicit fixture paths")

    MODULE.os.environ.update({
        "MIAZCORE_PEER_REENTRY_ROOT": str(MODULE.ROOT),
        "MIAZCORE_PEER_REENTRY_REALM": str(MODULE.ROOT / "infra/azerothcore/realm"),
        "MIAZCORE_PEER_REENTRY_CLIENT": str(MODULE.ROOT / "target/debug/learning_client"),
        "MIAZCORE_PEER_REENTRY_CARGO": str(MODULE.ROOT / "target/debug/cargo"),
        "MIAZCORE_TEST_REALM_LOG": str(MODULE.ROOT / "realm-calls"),
    })
    try:
        MODULE.main()
    except MODULE.ProofFailure as error:
        if "separate from the working tree" not in str(error):
            raise
    else:
        raise AssertionError("test adapter accepted the real working tree as its fixture root")

    with tempfile.TemporaryDirectory(prefix="peer-reentry-copied-realm-") as directory:
        fixture_root = Path(directory)
        fixture_realm = fixture_root / "realm"
        shutil.copyfile(MODULE.SOURCE_ROOT / "infra/azerothcore/realm", fixture_realm)
        MODULE.os.environ.update({
            "MIAZCORE_PEER_REENTRY_ROOT": str(fixture_root),
            "MIAZCORE_PEER_REENTRY_REALM": str(fixture_realm),
            "MIAZCORE_PEER_REENTRY_CLIENT": str(fixture_root / "client"),
            "MIAZCORE_PEER_REENTRY_CARGO": str(fixture_root / "cargo"),
            "MIAZCORE_TEST_REALM_LOG": str(fixture_root / "realm-calls"),
        })
        try:
            MODULE.test_adapter_paths()
        except MODULE.ProofFailure as error:
            if "repository-owned fake executables" not in str(error):
                raise
        else:
            raise AssertionError("test adapter accepted the canonical Realm helper")
finally:
    for name, value in old_adapter_values.items():
        MODULE.os.environ.pop(name, None)
        if value is not None:
            MODULE.os.environ[name] = value

print("peer re-entry sample contract passed")
