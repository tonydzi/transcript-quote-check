#!/usr/bin/env python3
"""Draw assets/icon.png (512x512 RGBA speech-bubble glyph) with the Python standard library only.

What it does: paints a rounded speech bubble with a tail, two quotation marks inside it and a green check
badge in the corner into a pixel buffer and writes it as a PNG through zlib (IHDR + IDAT + IEND chunks).
Why stdlib: the repo has no dependencies, and the icon must be reproducible by anyone with Python 3.9+.
Usage: python tools/make_icon.py [out.png]   (default: assets/icon.png next to this repo)
Does NOT: anti-alias, read fonts, or need Pillow.
"""
import os
import struct
import sys
import zlib

W = H = 512
BG = (0, 0, 0, 0)
BUBBLE = (33, 76, 140, 255)
MARK = (255, 255, 255, 255)
BADGE = (25, 135, 84, 255)
TICK = (255, 255, 255, 255)


def inside_round_rect(x, y, x0, y0, x1, y1, r):
    """True if pixel (x, y) is inside the rectangle [x0, x1) x [y0, y1) with corner radius r."""
    if not (x0 <= x < x1 and y0 <= y < y1):
        return False
    cx = min(max(x, x0 + r), x1 - 1 - r)
    cy = min(max(y, y0 + r), y1 - 1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def near_segment(x, y, ax, ay, bx, by, half):
    """True if pixel (x, y) is within `half` pixels of the segment from (ax, ay) to (bx, by)."""
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / float(dx * dx + dy * dy)))
    px, py = ax + t * dx, ay + t * dy
    return (x - px) ** 2 + (y - py) ** 2 <= half * half


def quote_mark(x, y, cx, cy):
    """True if pixel (x, y) belongs to one quotation mark: a dot at (cx, cy) with a tail going up-right."""
    if (x - cx) ** 2 + (y - cy) ** 2 <= 34 * 34:
        return True
    return near_segment(x, y, cx + 14, cy - 20, cx + 40, cy - 78, 13)


def pixel(x, y):
    """Colour of one pixel of the glyph (layers from top to bottom)."""
    # Check badge in the lower right corner, drawn over everything else.
    if (x - 392) ** 2 + (y - 392) ** 2 <= 88 * 88:
        if near_segment(x, y, 350, 394, 380, 424, 12) or near_segment(x, y, 380, 424, 436, 358, 12):
            return TICK
        return BADGE
    # Two quotation marks inside the bubble.
    if quote_mark(x, y, 172, 250) or quote_mark(x, y, 286, 250):
        return MARK
    # Bubble body and its tail (a triangle under the lower left part).
    if inside_round_rect(x, y, 48, 64, 464, 360, 64):
        return BUBBLE
    if 360 <= y < 448 and 112 <= x < 112 + (448 - y) * 1.3:
        return BUBBLE
    return BG


def png(width, height, rows):
    """Encode RGBA rows (lists of 4-tuples) as PNG bytes."""
    raw = b"".join(b"\x00" + bytes(c for px in r for c in px) for r in rows)  # filter type 0 per row

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def main():
    """Write the icon to argv[1] or to assets/icon.png and print the path."""
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "assets", "icon.png")
    with open(out, "wb") as f:
        f.write(png(W, H, [[pixel(x, y) for x in range(W)] for y in range(H)]))
    print(out)


if __name__ == "__main__":
    main()
