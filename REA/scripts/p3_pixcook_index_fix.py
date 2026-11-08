"""P3: pixcook 标准 tar 头正确解析（size 为八进制）+ 全量条目索引与载荷分类。

修正点：此前把 size 字段按十进制读，导致 "声明 2073170 / 实际 555008" 的假象；
按八进制 2073170(8) = 554616 恰好等于实际槽位（补齐 512）。故容器就是类 tar 归档，
载荷未做整体压缩，只有部分条目（数字 ID）是高熵已压缩/加密内容。

产物：exports/pixcook-index.json
"""
import json
import math
import re
import struct
from collections import Counter

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
OUT = r"D:\programss\REA\REA\exports\pixcook-index.json"

MAGICS = [
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"DDS ", "dds"),
    (b"RIFF", "riff"),
    (b"\x1f\x8b", "gzip"),
    (b"\x28\xb5\x2f\xfd", "zstd"),
    (b"\x04\x22\x4d\x18", "lz4"),
    (b"PK\x03\x04", "zip"),
    (b"{\"", "json"),
    (b"\x7fELF", "elf"),
    (b"PIXF", "pixf"),
    (b"MNN", "mnn?"),
]


def ent(b):
    if not b:
        return 0.0
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 2)


def field_octal(h, a, b):
    raw = h[a:b].split(b"\x00")[0].strip()
    if not raw:
        return 0
    try:
        return int(raw, 8)
    except ValueError:
        return -1


def magic_of(b):
    for k, v in MAGICS:
        if b.startswith(k):
            return v
    return None


size_total = None
entries = []
bad = 0
with open(P, "rb") as f:
    import os
    size_total = os.path.getsize(P)
    off = 0
    while off + 512 <= size_total:
        f.seek(off)
        h = f.read(512)
        if h[257:262] != b"ustar":
            bad += 1
            break
        name = h[:100].split(b"\x00")[0].decode("utf-8", "replace")
        prefix = h[345:500].split(b"\x00")[0].decode("utf-8", "replace")
        full = (prefix + "/" if prefix else "") + name
        typ = chr(h[156]) if h[156] else "0"
        size = field_octal(h, 124, 136)
        if size < 0:
            bad += 1
            break
        payload_off = off + 512
        stored = size
        slot = (size + 511) // 512 * 512
        head = b""
        if stored:
            f.seek(payload_off)
            head = f.read(min(64, stored))
        e = {
            "off": off, "payload_off": payload_off, "name": full, "type": typ,
            "size": size, "slot": slot,
            "head16": head[:16].hex(), "magic": magic_of(head),
            "printable": round(sum(1 for c in head if 32 <= c < 127) / max(1, len(head)), 2),
        }
        entries.append(e)
        off = payload_off + slot
        # tar 允许 1~2 个全零块作为归档结束
        if h[156] == 0 and size == 0:
            pass

summary = {
    "file_size": size_total,
    "entries": len(entries),
    "chain_broken_at": entries[-1]["off"] if bad else None,
    "types": dict(Counter(e["type"] for e in entries)),
    "magic": dict(Counter(e["magic"] for e in entries)),
    "numeric": sum(1 for e in entries if e["name"].split("/")[-1].isdigit()),
    "numeric_magic": dict(Counter(e["magic"] for e in entries
                                 if e["name"].split("/")[-1].isdigit())),
    "size_max": max(e["size"] for e in entries) if entries else 0,
}
json.dump({"summary": summary, "entries": entries}, open(OUT, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False, indent=1))
print("first numeric samples:")
for e in [x for x in entries if x["name"].split("/")[-1].isdigit()][:12]:
    print(" ", e["name"], e["size"], e["magic"], e["head16"])
print("->", OUT)
