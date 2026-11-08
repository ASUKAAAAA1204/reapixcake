"""P6: 修复后的解压判定（第二轮）。

上一版 `p6_decompress_trial.py` 的 lz4 分支传了不存在的 `store_size` 参数、
zstd "magicless" 分支是无效代码，两项实际从未跑通。本脚本按各库正确 API 重测：

- zstd：流式 `decompressobj()`（不要求帧头写 content size）
- zstd 补魔数：`28 b5 2f fd` + data
- lz4 block：`store_size` 两种取值都试
- lz4 frame：`04 22 4d 18` + data
- brotli / zlib / raw-deflate / gzip
"""
import zipfile, json, collections, math

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p6-decompress-trial2.json"

IDS = ["1056821692", "1019990406", "1027764201", "1029287893",
       "1012311352", "1036271616", "1004204747", "1006827448",
       "1006831172", "1015409213", "1016786067", "1018931829"]

MAGICS = [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"DDS ", "dds"),
          (b"PIXF", "pixf"), (b"TFL3", "tflite"), (b"RIFF", "riff"),
          (b"\x1f\x8b", "gzip"), (b"PK\x03\x04", "zip"), (b"{\"", "json")]


def magic_of(b):
    for k, v in MAGICS:
        if b.startswith(k):
            return v
    return None


def ent(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in c.values()), 2)


z = zipfile.ZipFile(APK)
import zstandard as zstd
import lz4.block as lzb
import lz4.frame as lzf
import brotli
import zlib

results = {}
for sid in IDS:
    name = f"assets/ts_resources/{sid}"
    d = z.read(name)
    trials = {}

    def attempt(tag, fn):
        try:
            out = fn()
            if isinstance(out, (bytes, bytearray)) and len(out) >= 16:
                trials[tag] = {"ok": True, "len": len(out), "entropy": ent(out[:4096]),
                               "magic": magic_of(out[:16]), "head": out[:16].hex()}
            else:
                trials[tag] = {"ok": False, "why": f"empty/short ({len(out) if out else 0})"}
        except Exception as e:
            trials[tag] = {"ok": False, "why": str(e)[:80]}

    attempt("zstd_stream", lambda: zstd.ZstdDecompressor().decompressobj().decompress(d))
    attempt("zstd_magic_prefix", lambda: zstd.ZstdDecompressor().decompressobj().decompress(b"\x28\xb5\x2f\xfd" + d))
    attempt("lz4_block_ss", lambda: lzb.decompress(d))
    attempt("lz4_block_noss", lambda: lzb.decompress(d, uncompressed_size=len(d)))
    attempt("lz4_frame_magic", lambda: lzf.decompress(b"\x04\x22\x4d\x18" + d))
    attempt("brotli", lambda: brotli.decompress(d))
    attempt("zlib", lambda: zlib.decompress(d))
    attempt("raw_deflate", lambda: zlib.decompress(d, -15))
    attempt("gzip", lambda: zlib.decompress(d, 31))

    results[sid] = {"size": len(d), "entropy_1k": ent(d[:1024]), "trials": trials}

json.dump(results, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

ok = [(i, t, v) for i, r in results.items() for t, v in r["trials"].items() if v.get("ok")]
print("success:", ok if ok else "none")
keys = list(next(iter(results.values()))["trials"])
for t in keys:
    n_ok = sum(1 for r in results.values() if r["trials"][t].get("ok"))
    sample_why = next(r["trials"][t].get("why", "") for r in results.values() if not r["trials"][t].get("ok"))
    print(f"{t:18s} ok={n_ok}/{len(results)}  first_fail={sample_why}")
print("->", OUT)
