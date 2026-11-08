#!/usr/bin/env python3
"""P2-2: probe the pixcook container: header, entropy profile, magic repeats, zlib hits."""
import json
import math
import os
from collections import Counter

PATH = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
OUT = r"D:\programss\REA\REA\exports\pixcook-probe.json"
MAGIC = bytes.fromhex("ddfd9dfbdff89af9")

CHUNK = 8 * 1024 * 1024


def entropy(counter, total):
    if not total:
        return 0.0
    return -sum(v / total * math.log2(v / total) for v in counter.values())


def main():
    result = {"path": PATH, "size": os.path.getsize(PATH)}
    with open(PATH, "rb") as f:
        head = f.read(256)
        result["header_hex"] = head[:64].hex()
        result["magic_at_0"] = head[:8] == MAGIC

        # full scan: magic positions, zlib headers, per-chunk entropy
        magic_hits = []
        zlib_hits = 0
        blocks = []
        pos = 0
        f.seek(0)
        while True:
            buf = f.read(CHUNK)
            if not buf:
                break
            c = Counter(buf)
            blocks.append({"offset": pos, "entropy": round(entropy(c, len(buf)), 3),
                           "distinct": len(c)})
            idx = buf.find(MAGIC)
            while idx != -1:
                magic_hits.append(pos + idx)
                idx = buf.find(MAGIC, idx + 1)
            zlib_hits += sum(buf.count(h) for h in (b"\x78\x01", b"\x78\x9c", b"\x78\xda"))
            pos += len(buf)
            if len(magic_hits) > 500:
                break

    result["magic_hits_total_first_pass"] = len(magic_hits)
    result["magic_hits_head"] = magic_hits[:20]
    result["zlib_header_hits"] = zlib_hits
    result["blocks"] = blocks
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != "blocks"}, ensure_ascii=False, indent=2))
    print("block entropy (first 8):", [b["entropy"] for b in blocks[:8]])


if __name__ == "__main__":
    main()
