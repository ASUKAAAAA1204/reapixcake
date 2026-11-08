"""P6: 对数字载荷做解压算法判定（zstd / brotli / lz4 / zlib）。"""
import zipfile, json, io, math, collections, sys

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"

IDS = ["1004204747", "1006827448", "1006831172", "1012311352", "1015409213",
       "1016786067", "1018931829", "1019990406", "1002072944"]

z = zipfile.ZipFile(APK)
avail = set(z.namelist())


def entropy(b):
    if not b:
        return 0
    c = collections.Counter(b)
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def printable(b):
    if not b:
        return 0
    return sum(1 for x in b if 9 <= x <= 13 or 32 <= x < 127) / len(b)


results = {}
for i in IDS:
    name = f"assets/ts_resources/{i}"
    if name not in avail:
        continue
    d = z.read(name)
    trials = {}

    def attempt(tag, fn):
        try:
            out = fn()
            if isinstance(out, (bytes, bytearray)) and out:
                trials[tag] = {"ok": True, "len": len(out),
                               "entropy": round(entropy(out[:4096]), 2),
                               "printable": round(printable(out[:4096]), 3),
                               "head": out[:32].hex(),
                               "text_head": out[:80].decode("utf-8", "replace")}
            else:
                trials[tag] = {"ok": False, "why": "empty"}
        except Exception as e:
            trials[tag] = {"ok": False, "why": str(e)[:90]}

    try:
        import zstandard as zstd
        attempt("zstd", lambda: zstd.ZstdDecompressor().decompress(d, max_output_size=8 << 20))
        attempt("zstd_magicless", lambda: zstd.ZstdDecompressor().decompress(
            zstd.ZstdCompressionParameters.from_level(3) and d, max_output_size=8 << 20))
    except Exception as e:
        trials["zstd_import"] = {"ok": False, "why": str(e)[:60]}

    try:
        import brotli
        attempt("brotli", lambda: brotli.decompress(d))
    except Exception as e:
        trials["brotli"] = {"ok": False, "why": str(e)[:60]}

    try:
        import lz4.block as lb
        attempt("lz4_block", lambda: lb.decompress(d, store_size=False))
    except Exception as e:
        trials["lz4_block"] = {"ok": False, "why": str(e)[:60]}

    import zlib
    attempt("zlib", lambda: zlib.decompress(d))
    attempt("raw_deflate", lambda: zlib.decompress(d, -15))
    attempt("gzip", lambda: zlib.decompress(d, 31))

    results[i] = {"size": len(d), "entropy": round(entropy(d[:4096]), 2), "trials": trials}

json.dump(results, open(r"D:\programss\REA\REA\exports\p6-decompress-trial.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

for i, r in results.items():
    print("==", i, "size", r["size"], "ent", r["entropy"])
    for t, v in r["trials"].items():
        print("   ", t, "ok" if v.get("ok") else "fail", v.get("why", ""), v.get("len", ""), v.get("printable", ""))
