"""P3: 按 magicless zstd（无魔数帧）尝试解压 pixcook 数字载荷，并测试 7 密钥头部变换组合。

python-zstandard 支持 FORMAT_ZSTD1_MAGICLESS，可判"魔数被剥离/省略"的常见工程写法。
"""
import json
import re
import zstandard as zstd

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
KEYS = [b"97d121dc", b"3kmfu4wy", b"8z2jfu4n", b"71623grt", b"83241abe", b"28s275rg", b"fb34503c"]

ents = [e for e in json.load(open(MAN, encoding="utf-8"))["entries"]
        if re.fullmatch(r"\d{6,12}", str(e.get("name", "")))]
ents.sort(key=lambda e: e["off"])

variants = [("raw", None)]
for k in KEYS:
    variants.append(("dec:" + k.decode(), k))

ok_rows = []
with open(P, "rb") as f:
    for e in ents[:25]:
        stored = e["end"] - e["off"] - 512
        f.seek(e["off"] + 512)
        p = f.read(min(stored, 1 << 20))
        for tag, k in variants:
            blobs = [p]
            if k:
                for scope in (178, 256, 512):
                    if len(p) > scope:
                        blobs.append(bytes((((c - 1) & 0xFF) ^ k[i % 8]) for i, c in enumerate(p[:scope])) + p[scope:])
            for bi, blob in enumerate(blobs):
                for off in (0, 1):
                    try:
                        dctx = zstd.ZstdDecompressor(format=zstd.FORMAT_ZSTD1_MAGICLESS)
                        out = dctx.decompress(blob[off:], max_output_size=256 << 20)
                        if out:
                            ok_rows.append({"id": e["name"], "variant": tag, "scope_blob": bi,
                                            "off": off, "in": len(blob) - off, "out": len(out),
                                            "head": out[:64].hex(),
                                            "ascii": "".join(chr(c) if 32 <= c < 127 else "."
                                                             for c in out[:64])})
                    except Exception:
                        pass

print("magicless zstd ok:", len(ok_rows))
for r in ok_rows[:20]:
    print(r)
json.dump(ok_rows, open(r"D:\programss\REA\REA\exports\p3-magicless-zstd.json", "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
