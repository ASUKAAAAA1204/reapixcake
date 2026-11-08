"""P3: pixcook 数字载荷的压缩算法判定（离线只读）。

pix-worker.exe 含 `zstd decompress error` / `ZSTD decompress failed` 字符串，
说明容器载荷大概率为 zstd 流；本脚本在记录载荷前 4KB 中搜索 zstd/lz4/xz/gzip 魔数，
并对命中的偏移尝试流式解压，同时验证 plain=((c-1)^"97d121dc") 头部变换是否让魔数出现。
"""
import json
import re
import zlib

import zstandard as zstd
import lz4.frame as lz4f

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
KEY = b"97d121dc"

MAGICS = {
    b"\x28\xb5\x2f\xfd": "zstd",
    b"\x04\x22\x4d\x18": "lz4",
    b"\xfd7zXZ\x00": "xz",
    b"\x1f\x8b": "gzip",
    b"BZh": "bzip2",
}


def dec(b):
    return bytes((((c - 1) & 0xFF) ^ KEY[i & 7]) for i, c in enumerate(b))


ents = [e for e in json.load(open(MAN, encoding="utf-8"))["entries"]
        if re.fullmatch(r"\d{6,12}", str(e.get("name", "")))]
ents.sort(key=lambda e: e["off"])

rows = []
hit_stats = {}
with open(P, "rb") as f:
    for e in ents[:40]:
        stored = e["end"] - e["off"] - 512
        f.seek(e["off"] + 512)
        p = f.read(min(stored, 262144))
        rec = {"id": e["name"], "declared": e["size"], "stored": stored, "head32": p[:32].hex()}
        finds = []
        for variant, blob in (("raw", p), ("dec178", dec(p[:256]) + p[256:])):
            for off in range(0, 2048):
                chunk = blob[off:off + 4]
                if chunk in MAGICS:
                    finds.append((variant, MAGICS[chunk], off))
        rec["magic_finds"] = finds[:6]

        # 对 raw 全量尝试 zstd（含 magicless 猜测：从 0/N 起跳）
        for off in sorted({0} | {f[2] for f in finds}):
            for tag, blob in (("raw", p[off:]), ("dec", dec(p[off:off + 256]) + p[off + 256:])):
                try:
                    out = zstd.ZstdDecompressor().decompress(blob, max_output_size=64 << 20)
                    rec.setdefault("zstd_ok", []).append((tag, off, len(out),
                                                          out[:32].hex(), out[:64].decode("utf-8", "replace")))
                except Exception:
                    pass
                try:
                    out = lz4f.decompress(blob)
                    rec.setdefault("lz4_ok", []).append((tag, off, len(out), out[:32].hex()))
                except Exception:
                    pass
                try:
                    out = zlib.decompress(blob, -15)
                    rec.setdefault("deflate_ok", []).append((tag, off, len(out)))
                except Exception:
                    pass
        rows.append(rec)
        for fnd in finds:
            hit_stats[(fnd[1], fnd[2] // 64 * 64)] = hit_stats.get((fnd[1], fnd[2] // 64 * 64), 0) + 1

print("records", len(rows))
print("magic hit buckets (algo, off//64*64):", sorted(hit_stats.items(), key=lambda kv: -kv[1])[:20])
ok = [r for r in rows if r.get("zstd_ok") or r.get("lz4_ok") or r.get("deflate_ok")]
print("decoded records:", len(ok))
for r in rows[:10]:
    print(r["id"], "decl", r["declared"], "stored", r["stored"], "finds", r["magic_finds"][:3])
for r in ok[:10]:
    print("OK", r["id"], r.get("zstd_ok") or r.get("lz4_ok") or r.get("deflate_ok"))

json.dump({"rows": rows}, open(r"D:\programss\REA\REA\exports\p3-pixcook-codec-probe.json", "w",
                               encoding="utf-8"), ensure_ascii=False, indent=1)
