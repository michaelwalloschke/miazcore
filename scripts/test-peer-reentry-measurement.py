#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace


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


MODULE.validate_sample_record(sample())
rejected(lambda value: value["observations"][7].update(monotonic_ns=59))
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
original_select = MODULE.select.select
review_attempt = SimpleNamespace(processes={}, commands=[])
MODULE.sys.stdin = SimpleNamespace(isatty=lambda: False)
try:
    try:
        MODULE.review_ready_pair(review_attempt, 1, automated=False)
    except MODULE.ProofFailure:
        pass
    else:
        raise AssertionError("live measurement accepted without a human-present terminal")

    MODULE.sys.stdin = SimpleNamespace(isatty=lambda: True, readline=lambda: "PASS\n")
    MODULE.select.select = lambda *_args: ([MODULE.sys.stdin], [], [])
    MODULE.review_ready_pair(review_attempt, 1, automated=False)

    MODULE.sys.stdin = SimpleNamespace(isatty=lambda: True, readline=lambda: "NO\n")
    try:
        MODULE.review_ready_pair(review_attempt, 1, automated=False)
    except MODULE.ProofFailure:
        pass
    else:
        raise AssertionError("manual review accepted a response other than PASS")
finally:
    MODULE.select.select = original_select
    MODULE.sys.stdin = original_stdin

print("peer re-entry sample contract passed")
