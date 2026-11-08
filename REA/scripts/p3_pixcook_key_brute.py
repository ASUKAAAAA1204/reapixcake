"""P3: 用 worker 内嵌的 7 个 8 字节密钥表暴力验证 pixcook 载荷头部变换。

已确认常量表（RVA 0x9341018 / 0x9413b30）：
  97d121dc, 3kmfu4wy, 8z2jfu4n, 71623grt, 83241abe, 28s275rg, fb34503c
负载变换候选：p = ((c-1) ^ k[i%8]) 与 p = (c ^ k[i%8])，作用范围 178 / 512 / 全量。
判据：出现 zstd/lz4/xz/gzip 魔数、可打印率、熵变化。
"""
import json
import math
import re
from collections import Counter

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"

KEYS = [b"97d121dc", b"3kmfu4wy", b"8z2jfu4n", b"71623grt", b"83241abe", b"28s275rg", b"fb34503c"]
MAGICS = {b"\x28\xb5\x2f\xfd": "zstd", b"\x04\x22\x4d\x18": "lz4", b"\xfd7zXZ": "xz",
          b"\x1f\x8b": "gzip", b"PK\x03\x04": "zip", b"{\"": "json", b"\x89PNG": "png",
          b"\xff\xd8\xff": "jpeg", b"DDS ": "dds"}


def ent(b):
    if not b:
        return 0.0
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 2)


def asc(b):
    return "".join(chr(c) if 32 <= c < 127 else "." for c in b)


ents = [e for e in json.load(open(MAN, encoding="utf-8"))["entries"]
        if re.fullmatch(r"\d{6,12}", str(e.get("name", "")))]
ents.sort(key=lambda e: e["off"])

rows = []
with open(P, "rb") as f:
    for e in ents[:12]:
        f.seek(e["off"] + 512)
        p = f.read(min(e["end"] - e["off"] - 512, 65536))
        r = {"id": e["name"], "len": len(p), "ent": ent(p)}
        for k in KEYS:
            for scope in (178, 512, len(p)):
                for tag, fn in (("dec", lambda c, i: ((c - 1) & 0xFF) ^ k[i % 8]),
                                ("xor", lambda c, i: c ^ k[i % 8])):
                    out = bytes(fn(c, i) for i, c in enumerate(p[:scope]))
                    hits = [m for m in MAGICS if any(m in out[:min(len(out), 600)] for m in (m,))]
                    hdr = out[:48]
                    pr = sum(1 for c in out if 32 <= c < 127 or c in (9, 10, 13)) / max(1, len(out))
                    if hits or pr > 0.85:
                        r.setdefault("finds", []).append(
                            {"key": k.decode(), "op": tag, "scope": scope,
                             "ent": ent(out), "printable": round(pr, 3),
                             "magic": hits, "head": asc(hdr)})
        rows.append(r)

print("keys tested:", [k.decode() for k in KEYS])
for r in rows:
    print("=" * 100)
    print(r["id"], "len", r["len"], "ent", r["ent"])
    for f in r.get("finds", [])[:6]:
        print("  HIT", f)
print("total finds", sum(len(r.get("finds", [])) for r in rows))
json.dump(rows, open(r"D:\programss\REA\REA\exports\p3-pixcook-key-brute.json", "w",
                    encoding="utf-8"), ensure_ascii=False, indent=1)
