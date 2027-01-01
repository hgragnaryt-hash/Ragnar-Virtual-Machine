"""Generate RVM icon (.ico and .png) without external dependencies."""
from __future__ import annotations
import struct
import zlib
from pathlib import Path

SIZE = 64


def pixel(x: int, y: int):
    # Blue gradient background with rounded corners + white 'R' glyph
    margin = 4
    if x < margin or y < margin or x >= SIZE - margin or y >= SIZE - margin:
        # corner radius check
        cx = margin + 8 if x < margin + 8 else (SIZE - margin - 9 if x >= SIZE - margin - 9 else x)
        cy = margin + 8 if y < margin + 8 else (SIZE - margin - 9 if y >= SIZE - margin - 9 else y)
        if (x - cx) ** 2 + (y - cy) ** 2 > 8 ** 2:
            return (0, 0, 0, 0)
    # 'R' letter shape (blocky, bold)
    in_r = False
    # vertical stem
    if 18 <= x <= 25 and 16 <= y <= 48:
        in_r = True
    # top bar
    if 18 <= x <= 38 and 16 <= y <= 23:
        in_r = True
    # bowl right side
    if 34 <= x <= 41 and 20 <= y <= 33:
        in_r = True
    # middle bar
    if 18 <= x <= 38 and 29 <= y <= 35:
        in_r = True
    # diagonal leg
    if 28 <= x <= 45 and 35 <= y <= 48 and (x - 28) >= (y - 35) * 0.7 and (x - 28) <= (y - 35) * 0.7 + 8:
        in_r = True
    if in_r:
        return (255, 255, 255, 255)
    t = (y / SIZE)
    return (int(38 + 20 * t), int(98 + 40 * t), int(230 + 20 * t), 255)


def make_raw():
    rows = []
    for y in range(SIZE):
        row = bytearray([0])  # filter type 0
        for x in range(SIZE):
            row += bytes(pixel(x, y))
        rows.append(bytes(row))
    return b"".join(rows)


def make_png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(make_raw(), 9)) + chunk(b"IEND", b""))


def make_ico() -> bytes:
    png = make_png()
    # ICO with PNG payload (supported on Vista+)
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", SIZE, SIZE, 0, 0, 1, 32, len(png), 6 + 16)
    return header + entry + png


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "rvm" / "resources" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    (out / "rvm.png").write_bytes(make_png())
    (out / "rvm.ico").write_bytes(make_ico())
    print("Icons generated:", out)
