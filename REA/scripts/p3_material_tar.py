# -*- coding: utf-8 -*-
"""解析 AI 布景素材 .bin：类 tar + name 字段 XOR 0xECCDADCB 混淆。

用法: python p3_material_tar.py <bin 文件>
输出：条目清单（真名、类型、size 八进制）、载荷魔数、熵。
"""
import math
import os
import sys
from collections import Counter

XOR4 = bytes([0xEC, 0xCD, 0xAD, 0xCB])
MAGICS = [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"DDS ", "dds"),
          (b"\x28\xb5\x2f\xfd", "zstd"), (b"\x04\x22\x4d\x18", "lz4"), (b"PK\x03\x04", "zip"),
          (b"\x1f\x8b", "gzip"), (b"RIFF", "riff"), (b"{\"", "json"), (b"\x00\x00\x00\x00", "zero")]


def ent(b):
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 2)


def unxor(b):
    return bytes(c ^ XOR4[i & 3] for i, c in enumerate(b))


def octal(h, a, b):
    raw = h[a:b].split(b"\x00")[0].strip()
    try:
        return int(raw, 8) if raw else 0
    except ValueError:
        return -1


def magic(b):
    for k, v in MAGICS:
        if b.startswith(k):
            return v
    return "-"


def main(path):
    total = os.path.getsize(path)
    print("file", path, total)
    off = 0
    n = 0
    with open(path, "rb") as f:
        while off + 512 <= total and n < 200:
            f.seek(off)
            h = f.read(512)
            if h[257:262] != b"ustar":
                print("chain break at", off, "magic", h[257:262])
                break
            name = unxor(h[:100]).split(b"\x00")[0].decode("utf-8", "replace")
            prefix = h[345:500].split(b"\x00")[0].decode("utf-8", "replace")
            typ = chr(h[156]) if h[156] else "0"
            size = octal(h, 124, 136)
            print("%-64s type=%s size=%d slot=%d" % (prefix + "|" + name, typ, size,
                                                     (size + 511) // 512 * 512))
            if typ in ("0", "\x00"):
                f.seek(off + 512)
                head = f.read(min(size, 4096))
                print("      magic=%-6s ent=%.2f head=%s" %
                      (magic(head), ent(head), head[:32].hex()))
            off += 512 + (size + 511) // 512 * 512
            n += 1
    print("entries", n, "end", off, "total", total)


if __name__ == "__main__":
    main(sys.argv[1])
