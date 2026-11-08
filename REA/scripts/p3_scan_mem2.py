# -*- coding: utf-8 -*-
"""在 minidump 全内存流中检索关键字节模式（不注入取证）。

用法: python p3_scan_mem2.py <dump> [more dumps...]
模式: zstd/lz4/png 魔数、tar 头 "ustar  "、资源路径前缀、明文 JSON 片段。
"""
import struct
import sys

PATTERNS = {
    "zstd": b"\x28\xb5\x2f\xfd",
    "lz4": b"\x04\x22\x4d\x18",
    "ustar": b"ustar  ",
    "Configure/": b"Configure/",
    "effect.json": b"effect.json",
    "png": b"\x89PNG\r\n\x1a\n",
    "qoir": b"qoir",
    "MNN": b"MNN",
    "pixcook": b"pixcook",
    "fbs": b"FlatBuffers",
}


def ranges(path):
    with open(path, "rb") as f:
        hdr = f.read(32)
        sig, ver, nstreams, dir_rva = struct.unpack_from("<IIII", hdr, 0)
        assert sig == 0x504D444D, "not MDMP: %08x" % sig
        f.seek(dir_rva)
        dirstreams = [struct.unpack("<III", f.read(12)) for _ in range(nstreams)]
        for typ, size, rva in dirstreams:
            if typ != 9:
                continue
            f.seek(rva)
            n, base = struct.unpack("<QQ", f.read(16))
            locs = [struct.unpack("<QQ", f.read(16)) for _ in range(n)]
            cum = 0
            for start, length in locs:
                yield start, base + cum, length
                cum += length


def scan(path):
    counts = {k: 0 for k in PATTERNS}
    samples = {k: [] for k in PATTERNS}
    total = 0
    with open(path, "rb") as f:
        for start, off, length in ranges(path):
            total += length
            if not length:
                continue
            f.seek(off)
            buf = f.read(length)
            for k, pat in PATTERNS.items():
                pos = 0
                while True:
                    i = buf.find(pat, pos)
                    if i < 0:
                        break
                    counts[k] += 1
                    if len(samples[k]) < 4:
                        samples[k].append((start + i, buf[max(0, i - 40):i + 80]))
                    pos = i + 1
    print("== %s  ranges total %.0f MB" % (path, total / 1048576))
    for k in PATTERNS:
        if counts[k]:
            print("  %-12s %6d" % (k, counts[k]))
            for addr, seg in samples[k]:
                asc = "".join(chr(c) if 32 <= c < 127 else "." for c in seg)
                print("       @%016x %s" % (addr, asc))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        scan(p)
