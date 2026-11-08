"""Analyze downloaded AI inpaint payloads (*.fbs) from fast.pixcakeai.com.

Usage: python p3_fbs_probe.py <file.fbs>
"""
import sys
import math
import zlib
import gzip
import collections

MAGICS = {
    b"\x89PNG\r\n\x1a\n": "PNG",
    b"JFIF": "JPEG-JFIF",
    b"\xff\xd8\xff": "JPEG-SOI",
    b"RIFF": "RIFF",
    b"\x1f\x8b": "GZIP",
    b"PK\x03\x04": "ZIP",
    b"BM": "BMP",
    b"II*\x00": "TIFF-LE",
    b"\x0a\x05\x01\x00": "FB-root?",
}


def entropy(bs: bytes) -> float:
    if not bs:
        return 0.0
    c = collections.Counter(bs)
    n = len(bs)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def main(path: str) -> None:
    data = open(path, "rb").read()
    print(f"file={path} size={len(data)}")
    print(f"entropy(whole)={entropy(data):.4f}")
    # per-chunk entropy
    for i in range(0, min(len(data), 4096 * 4), 4096):
        chunk = data[i:i + 4096]
        print(f"  chunk@{i:8d} entropy={entropy(chunk):.4f} printable={sum(1 for b in chunk if 32 <= b < 127) / len(chunk):.3f}")

    print("\n--- magic scan ---")
    for magic, name in MAGICS.items():
        idx = data.find(magic)
        print(f"  {name:10s} first@{idx}")

    print("\n--- printable ratio ---")
    pr = sum(1 for b in data if 32 <= b < 127)
    print(f"  printable={pr}/{len(data)} = {pr / len(data):.3f}")

    print("\n--- top 12 bytes ---")
    for b, v in collections.Counter(data).most_common(12):
        print(f"  0x{b:02X} {v:8d} {v / len(data):.4f}")

    print("\n--- tail 64 bytes ---")
    print("  " + " ".join(f"{b:02X}" for b in data[-64:]))

    print("\n--- strings (>=8 printable) in first 2MB ---")
    import re
    for m in list(re.finditer(rb"[ -~]{8,}", data[:2 * 1024 * 1024]))[:40]:
        print(f"  @{m.start():8d} {m.group()[:120]!r}")

    print("\n--- zlib/gzip attempt on whole ---")
    for name, fn in (("zlib", zlib.decompress), ("gzip", gzip.decompress)):
        try:
            out = fn(data)
            print(f"  {name}: OK -> {len(out)}")
        except Exception as e:
            print(f"  {name}: fail ({e})")


if __name__ == "__main__":
    main(sys.argv[1])
