"""P6: ts_resources 高熵载荷的补充格式探测（第二轮）。

在 §4.4 已排除 MNN flatbuffer / 裸 deflate / float32 权重之后，追加五类廉价决定性测试：

1. 单字节 XOR（0..255）：是否出现已知魔数（排除"整体偏置混淆"）
2. 裸 inflate 从偏移 0..64 起解 + gzip 包裹
3. 补 zstd / lz4 帧魔数后再解（排除"头被剥掉的标准压缩流"）
4. ASTC(16 B/块) / ETC2(8 B/块) 块结构统计：逐位置取值数、块模式分布
5. 16 B 块内首字节高/低位分布（ASTC 块模式占低 11 bit）

只读，不修改任何安装文件。
"""
import zipfile, json, math, collections

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p6-ts-format-probe2.json"

MAGICS = [
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"DDS ", "dds"),
    (b"PIXF", "pixf"),
    (b"TFL3", "tflite"),
    (b"RIFF", "riff"),
    (b"\x1f\x8b", "gzip"),
    (b"PK\x03\x04", "zip"),
    (b"\x28\xb5\x2f\xfd", "zstd"),
    (b"\x04\x22\x4d\x18", "lz4"),
    (b"\xfd7zXZ\x00", "xz"),
    (b"{\"", "json"),
]


def ent(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in c.values()), 2)


def magic_of(b):
    for k, v in MAGICS:
        if b.startswith(k):
            return v
    return None


z = zipfile.ZipFile(APK)
names = [n for n in z.namelist() if n.startswith("assets/ts_resources/") and n.split("/")[-1].isdigit()]

# 取样：长度 16 的整数倍、非明文、20 KB–400 KB
samples = []
for n in names:
    d = z.read(n)
    if len(d) < 20000 or len(d) > 400000 or len(d) % 16:
        continue
    if magic_of(d[:16]):
        continue
    if ent(d[:4096]) < 7.0:
        continue
    samples.append((n.split("/")[-1], d))
    if len(samples) >= 12:
        break

report = {"samples": [], "xorc": None, "inflate": None, "compressors": None, "blocks": None}

# ---- 1) 单字节 XOR ----
xor_hits = []
for sid, d in samples:
    head = d[:16]
    for c in range(256):
        if magic_of(bytes(b ^ c for b in head)):
            xor_hits.append({"id": sid, "xor": c, "magic": magic_of(bytes(b ^ c for b in head))})
report["xorc"] = {"hits": xor_hits, "tested": len(samples) * 256}

# ---- 2) 裸 inflate 从偏移 0..64 ----
import zlib
inflate_hits = []
for sid, d in samples:
    for off in range(0, 65):
        try:
            o = zlib.decompressobj(-15)
            out = o.decompress(d[off:], 65536)
            if out and len(out) >= 32:
                inflate_hits.append({"id": sid, "off": off, "out_len": len(out),
                                     "out_magic": magic_of(out[:16]), "out_head": out[:16].hex()})
                break
        except Exception:
            continue
report["inflate"] = {"hits": inflate_hits, "tested": len(samples) * 65}

# ---- 3) 补魔数后再解 ----
comp_hits = []
try:
    import zstandard as zstd
    has_zstd = True
except Exception:
    has_zstd = False
try:
    import lz4.frame as lz4f
    has_lz4 = True
except Exception:
    has_lz4 = False

for sid, d in samples:
    if has_zstd:
        for prefix in (b"\x28\xb5\x2f\xfd",):
            try:
                out = zstd.ZstdDecompressor().decompress(prefix + d, max_output_size=1 << 20)
                if out:
                    comp_hits.append({"id": sid, "algo": "zstd+magic", "out_len": len(out),
                                      "out_magic": magic_of(out[:16])})
            except Exception:
                pass
    if has_lz4:
        try:
            out = lz4f.decompress(b"\x04\x22\x4d\x18" + d)
            if out:
                comp_hits.append({"id": sid, "algo": "lz4+magic", "out_len": len(out),
                                  "out_magic": magic_of(out[:16])})
        except Exception:
            pass
report["compressors"] = {"hits": comp_hits, "zstd_available": has_zstd, "lz4_available": has_lz4}


# ---- 4) ASTC(16B) / ETC2(8B) 块结构统计 ----
def block_stats(d, stride):
    nb = len(d) // stride
    cols = [[d[i * stride + p] for i in range(nb)] for p in range(stride)]
    per_pos = []
    for p in range(stride):
        c = collections.Counter(cols[p])
        per_pos.append({"pos": p, "distinct": len(c), "top": c.most_common(3),
                        "top_share": round(c.most_common(1)[0][1] / nb, 3),
                        "entropy": ent(cols[p])})
    return {"stride": stride, "blocks": nb, "per_pos": per_pos}


big = max(samples, key=lambda t: len(t[1]))
d = big[1]
astc = block_stats(d, 16)
etc = block_stats(d, 8)

# ASTC 块模式（低 11 bit）取值分布
mode_dist = collections.Counter(((d[i] | (d[i + 1] << 8)) & 0x7FF) for i in range(0, len(d), 16))
mode_n = sum(mode_dist.values())
# 合法块模式的粗略判据：ASTC 规范中块模式 11 bit，若高 3 位为 0b111 则进入 void-extent 区
reserved_like = sum(v for k, v in mode_dist.items() if (k >> 8) == 0x7)
report["blocks"] = {
    "file": big[0], "size": len(d),
    "astc16": astc, "etc8": etc,
    "astc_mode": {
        "distinct_modes": len(mode_dist),
        "mode_n": mode_n,
        "top": mode_dist.most_common(5),
        "reserved_like_share": round(reserved_like / mode_n, 4),
    },
    "head64": d[:64].hex(),
    "entropy_head64": ent(d[:64]),
    "entropy_body": ent(d[64:]),
}

# 长度分解：能否凑成接近方形的块矩阵
def factor_pairs(k):
    out = []
    for a in range(1, int(math.isqrt(k)) + 1):
        if k % a == 0:
            out.append((a, k // a))
    return out

report["dims"] = []
for sid, s in samples[:6]:
    nb = len(s) // 16
    pairs = factor_pairs(nb)
    report["dims"].append({"id": sid, "size": len(s), "blocks16": nb, "pairs": pairs[:6]})

json.dump(report, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("xor hits", len(xor_hits), "/", report["xorc"]["tested"])
print("inflate hits", len(inflate_hits), "/", report["inflate"]["tested"])
print("compressor hits", comp_hits, "zstd", has_zstd, "lz4", has_lz4)
print("block file", big[0], len(d))
print("  head64 ent", report["blocks"]["entropy_head64"], "body ent", report["blocks"]["entropy_body"])
print("  astc pos0-3:", [(p["pos"], p["distinct"], p["entropy"]) for p in astc["per_pos"][:4]])
print("  astc pos8-15:", [(p["pos"], p["distinct"], p["entropy"]) for p in astc["per_pos"][8:]])
print("  etc  pos0-3:", [(p["pos"], p["distinct"], p["entropy"]) for p in etc["per_pos"][:4]])
print("  astc modes distinct", report["blocks"]["astc_mode"]["distinct_modes"],
      "reserved-like", report["blocks"]["astc_mode"]["reserved_like_share"])
print("->", OUT)
