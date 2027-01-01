#!/usr/bin/env python3
"""Capture exact Learning Client windows through Hyprland, never the desktop."""

from __future__ import annotations

import json
import pathlib
import struct
import subprocess
import sys
import time
import zlib

TITLE = "Miazcore — Diagnostic World"
SIZE = [1280, 720]
SETTLE_SECONDS = 15


def output(command: list[str]) -> bytes:
    try:
        return subprocess.run(command, check=True, capture_output=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Hyprland capture failed: {command[0]} is unavailable or returned an error") from error


def find_window(pid: int, title: str) -> dict:
    windows = [
        window
        for window in json.loads(output(["hyprctl", "-j", "clients"]))
        if window["pid"] == pid and window["title"] == title and window["mapped"]
    ]
    if len(windows) != 1:
        raise SystemExit(f"Hyprland capture failed: expected exactly one window titled {title!r} for the client")
    return windows[0]


def request_native_size(window: dict) -> str:
    """Ask for the native size and return Hyprland's answer, which proves nothing."""
    selector = f'window = "address:{window["address"]}"'
    answers = [
        output(["hyprctl", "dispatch", f"hl.dsp.window.{request}, {selector} }})"])
        for request in ('float({ action = "on"', f"resize({{ x = {SIZE[0]}, y = {SIZE[1]}")
    ]
    return b" / ".join(answer.strip() for answer in answers).decode(errors="replace")


def settle(targets: list[tuple[int, str]]) -> list[dict]:
    """Give every window its native size; a tiled window can be arbitrarily small."""
    deadline = time.monotonic() + SETTLE_SECONDS
    while True:
        windows = [find_window(pid, title) for pid, title in targets]
        unsettled = [window for window in windows if window["size"] != SIZE]
        if not unsettled:
            time.sleep(1)  # Let the client present a frame at the final size.
            return windows
        answer = [request_native_size(window) for window in unsettled][-1]
        if time.monotonic() > deadline:
            raise SystemExit(f"Hyprland capture failed: the window did not reach its native size ({answer})")
        time.sleep(0.25)


def grab(window: dict) -> tuple[int, int, bytes]:
    """Read one window's own surface by its compositor identifier."""
    image = output(["grim", "-t", "ppm", "-T", window["stableId"], "-"])
    try:
        magic, size, depth, pixels = image.split(b"\n", 3)
        width, height = map(int, size.split())
    except ValueError:
        raise SystemExit("Hyprland capture failed: grim returned a malformed image") from None
    if magic != b"P6" or depth != b"255" or len(pixels) != width * height * 3:
        raise SystemExit("Hyprland capture failed: grim returned a malformed image")
    return width, height, pixels


def write_png(path: pathlib.Path, images: list[tuple[int, int, bytes]]) -> None:
    """Place equally tall images side by side in one RGB PNG."""
    width, height = sum(image[0] for image in images), images[0][1]
    rows = bytearray()
    for row in range(height):
        rows.append(0)
        for image_width, _, pixels in images:
            stride = image_width * 3
            rows += pixels[row * stride : (row + 1) * stride]

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    )


def capture_pair(png: pathlib.Path, metadata: pathlib.Path, pids: list[int]) -> None:
    targets = [(pid, f"{TITLE} — PAIR {letter}") for pid, letter in zip(pids, "AB")]
    windows = settle(targets)
    images = [grab(window) for window in windows]
    if images[0][:2] != images[1][:2]:
        raise SystemExit("Hyprland capture failed: both Pair windows must be on monitors with the same scale")
    write_png(png, images)
    records = [
        {
            "profile": profile,
            "pid": pid,
            "window_id": int(window["stableId"], 16),
            "title": title,
            "width": width,
            "height": height,
        }
        for profile, (pid, title), window, (width, height, _) in zip(("pair-a", "pair-b"), targets, windows, images)
    ]
    metadata.write_text(
        json.dumps({"schema": "miazcore.pair-window-capture.v1", "backend": "Hyprland", "windows": records}, indent=2, sort_keys=True)
    )


def main() -> None:
    match sys.argv[1:]:
        case ["window", pid, title, png]:
            write_png(pathlib.Path(png), [grab(settle([(int(pid), title)])[0])])
        case ["pair", png, metadata, pid_a, pid_b]:
            capture_pair(pathlib.Path(png), pathlib.Path(metadata), [int(pid_a), int(pid_b)])
        case _:
            raise SystemExit(f"usage: {sys.argv[0]} window <pid> <exact-title> <png> | pair <png> <json> <pid-a> <pid-b>")


if __name__ == "__main__":
    main()
