#!/usr/bin/env python3
"""Fail closed unless a compositor capture contains plausible frame data."""

from __future__ import annotations

import pathlib
import struct
import sys
import zlib
from collections.abc import Iterator

CHANNELS = {2: 3, 6: 4}
# Maps one channel byte to 1 when it is bright enough to count as lit.
LIT = bytes(value > 8 for value in range(256))


def fail(message: str) -> None:
    raise SystemExit(f"compositor capture failed: {message}")


def read_chunks(data: bytes) -> tuple[bytes, bytes]:
    """Return the header and the joined image data of a complete PNG."""
    header, compressed, offset = b"", [], 8
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        body = data[offset + 8 : offset + 8 + length]
        checksum = data[offset + 8 + length : offset + 12 + length]
        if checksum != struct.pack(">I", zlib.crc32(kind + body)):
            fail("screenshot data is truncated or corrupt")
        if kind == b"IHDR":
            header = body
        elif kind == b"IDAT":
            compressed.append(body)
        elif kind == b"IEND":
            return header, b"".join(compressed)
        offset += 12 + length
    fail("screenshot data is truncated or corrupt")


def decode_rows(raw: bytes, height: int, stride: int, channels: int) -> Iterator[bytearray]:
    """Undo the five PNG row filters."""
    above = bytearray(stride)
    for index in range(height):
        start = index * (stride + 1)
        kind, row = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        if kind == 1:
            for i in range(channels, stride):
                row[i] = (row[i] + row[i - channels]) & 255
        elif kind == 2:
            row = bytearray((value + up) & 255 for value, up in zip(row, above))
        elif kind == 3:
            for i in range(stride):
                left = row[i - channels] if i >= channels else 0
                row[i] = (row[i] + (left + above[i]) // 2) & 255
        elif kind == 4:
            for i in range(stride):
                left, corner = (row[i - channels], above[i - channels]) if i >= channels else (0, 0)
                up = above[i]
                estimate = left + up - corner
                by_left, by_up, by_corner = abs(estimate - left), abs(estimate - up), abs(estimate - corner)
                nearest = left if by_left <= by_up and by_left <= by_corner else up if by_up <= by_corner else corner
                row[i] = (row[i] + nearest) & 255
        elif kind != 0:
            fail("screenshot uses an unknown row filter")
        yield row
        above = row


def lit_pixels(row: bytearray, left: int, right: int, channels: int) -> int:
    marks = 0
    for channel in range(3):
        marks |= int.from_bytes(row[left * channels + channel : right * channels : channels].translate(LIT))
    return marks.bit_count()


def main() -> None:
    if len(sys.argv) not in {2, 3}:
        raise SystemExit(f"usage: {sys.argv[0]} <capture.png> [pair-a-width]")
    image = pathlib.Path(sys.argv[1])
    if not image.is_file() or image.stat().st_size < 100_000:
        fail("screenshot is implausibly small")
    data = image.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        fail("screenshot is not PNG")
    header, compressed = read_chunks(data)
    if len(header) != 13:
        fail("screenshot header is malformed")
    width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", header)
    if width < 1024 or height < 720:
        fail(f"screenshot is only {width}x{height}")
    if depth != 8 or color not in CHANNELS or interlace:
        fail("screenshot is not a plain 8-bit RGB image")
    split = int(sys.argv[2]) if len(sys.argv) == 3 else width
    if not 0 < split <= width or (len(sys.argv) == 3 and split == width):
        fail("Pair window split is invalid")

    channels = CHANNELS[color]
    stride = width * channels
    try:
        raw = zlib.decompress(compressed)
    except zlib.error:
        fail("screenshot data is truncated or corrupt")
    if len(raw) != height * (stride + 1):
        fail("screenshot data is truncated or corrupt")
    regions = [(0, split)] + ([(split, width)] if split < width else [])
    lit = [0] * len(regions)
    for row in decode_rows(raw, height, stride, channels):
        for index, (left, right) in enumerate(regions):
            lit[index] += lit_pixels(row, left, right, channels)
    if any(count < (right - left) * height // 100 for count, (left, right) in zip(lit, regions)):
        fail("screenshot window is black or near-empty")
    print(f"compositor capture: {width}x{height}")


if __name__ == "__main__":
    main()
