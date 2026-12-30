from __future__ import annotations

import struct
import zlib
from pathlib import Path


WIDTH = 720
HEIGHT = 1280


def chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def make_png(path: Path) -> None:
    rows: list[bytes] = []
    for y in range(HEIGHT):
        row = bytearray([0])
        for x in range(WIDTH):
            if 240 <= x < 480 and 570 <= y < 650:
                pixel = (255, 85, 40)
            elif 80 <= x < 640 and 120 <= y < 190:
                pixel = (245, 245, 245)
            else:
                pixel = (28, 30, 36)
            row.extend(pixel)
        rows.append(bytes(row))

    raw = b"".join(rows)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, level=9))
    png += chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[1]
    make_png(project_root / "tests" / "fixtures" / "screenshots" / "hello_screen.png")
