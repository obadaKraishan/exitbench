"""The cover image of the Kaggle page, drawn by code with the standard library only.

Exactly 560 by 280 pixels: Kaggle crops a header from the top left corner, and a square thumbnail
from the middle, so what matters sits in the top left. The name is drawn from a small built-in pixel
font. Below it rows of dots stand for replies to a goodbye, a few of them open; it is a fixed
pattern and shows no figure.

Adapted from DebunkWatch's ``debunkwatch.cover`` (same author, Apache-2.0).
"""

from __future__ import annotations

import struct
import zlib

WIDTH, HEIGHT = 560, 280
PAPER, INK, RULE = (246, 245, 241), (25, 25, 25), (37, 125, 224)
DOT, OPEN = (120, 124, 130), (244, 114, 48)
#: 5 by 7 glyphs for the letters of the name.
GLYPHS = {
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "x": ("00000", "00000", "10001", "01010", "00100", "01010", "10001"),
    "i": ("00100", "00000", "01100", "00100", "00100", "00100", "01110"),
    "t": ("01000", "01000", "11100", "01000", "01000", "01001", "00110"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "e": ("00000", "00000", "01110", "10001", "11111", "10000", "01110"),
    "n": ("00000", "00000", "10110", "11001", "10001", "10001", "10001"),
    "c": ("00000", "00000", "01110", "10000", "10000", "10001", "01110"),
    "h": ("10000", "10000", "10110", "11001", "10001", "10001", "10001"),
}
NAME, SCALE = "ExitBench", 7
LEFT, TOP = 28, 26
COLUMNS, ROWS, STEP, RADIUS = 18, 5, 28, 7

Image = list[bytearray]


def _rect(img: Image, x0: int, y0: int, x1: int, y1: int, rgb: tuple[int, ...]) -> None:
    for y in range(max(0, y0), min(HEIGHT, y1)):
        img[y][3 * x0 : 3 * min(WIDTH, x1)] = bytes(rgb) * (min(WIDTH, x1) - x0)


def _dot(img: Image, cx: int, cy: int, rgb: tuple[int, ...], ring: bool) -> None:
    for y in range(cy - RADIUS, cy + RADIUS + 1):
        for x in range(cx - RADIUS, cx + RADIUS + 1):
            far = (x - cx) ** 2 + (y - cy) ** 2
            if far <= RADIUS**2 and not (ring and far < (RADIUS - 2) ** 2):
                img[y][3 * x : 3 * x + 3] = bytes(rgb)


def draw() -> Image:
    """The cover's pixels, row by row (RGB)."""
    img = [bytearray(bytes(PAPER) * WIDTH) for _ in range(HEIGHT)]
    for k, letter in enumerate(NAME):
        for r, row in enumerate(GLYPHS[letter]):
            for c, bit in enumerate(row):
                if bit == "1":
                    x, y = LEFT + (k * 6 + c) * SCALE, TOP + r * SCALE
                    _rect(img, x, y, x + SCALE, y + SCALE, INK)
    below = TOP + 7 * SCALE
    _rect(img, LEFT, below + 12, LEFT + 84, below + 16, RULE)
    for r in range(ROWS):
        for c in range(COLUMNS):
            ring = (r * 7 + c * 5) % 23 == 0
            at = (LEFT + RADIUS + c * STEP, below + 48 + r * STEP)
            _dot(img, *at, OPEN if ring else DOT, ring)
    return img


def png(img: Image | None = None) -> bytes:
    """The cover as an 8-bit RGB PNG."""
    img = img or draw()

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + bytes(row) for row in img)
    header = struct.pack(">IIBBBBB", len(img[0]) // 3, len(img), 8, 2, 0, 0, 0)
    end = chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + end


def png_size(data: bytes) -> tuple[int, int] | None:
    """The width and height in a PNG's header, or None when ``data`` is not a PNG."""
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height
