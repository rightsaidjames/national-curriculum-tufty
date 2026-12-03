"""Generate the 24x24 menu icon (an open book)."""
import os
import struct
import zlib

ART = [
    "........................",
    "........................",
    "........................",
    "..xxxxxxx......xxxxxxx..",
    ".xooooooxx....xxooooooo.",
    ".xooooooooxx.xxoooooooo.",
    ".xo----oooox.xoo----ooo.",
    ".xoooooooox..xooooooooo.",
    ".xo-----oox..xoo-----oo.",
    ".xoooooooox..xooooooooo.",
    ".xo----oooox.xoo----ooo.",
    ".xoooooooox..xooooooooo.",
    ".xo-----oox..xoo-----oo.",
    ".xoooooooox..xooooooooo.",
    ".xo----oooox.xoo----ooo.",
    ".xoooooooox..xooooooooo.",
    ".xooooooooxx.xxoooooooo.",
    ".xxxxxxxxxxxxxxxxxxxxxx.",
    "..xxxxxxxxxx.xxxxxxxxx..",
    "........................",
    "........................",
    "........................",
    "........................",
    "........................",
]
COLOURS = {".": (0, 0, 0, 0), "x": (29, 78, 216, 255), "o": (248, 250, 252, 255), "-": (148, 163, 184, 255)}


def png(path):
    rows = b"".join(b"\x00" + bytes(c for ch in line.ljust(24, ".")[:24] for c in COLOURS[ch]) for line in ART)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 24, 24, 8, 6, 0, 0, 0))
    out += chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(out)


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    png(os.path.join(root, "app", "national_curriculum", "icon.png"))
    print("wrote app/national_curriculum/icon.png")
