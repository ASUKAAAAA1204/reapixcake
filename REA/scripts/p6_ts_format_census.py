"""P6: ts_resources / pixcook 数字载荷的格式普查。

输出每个条目的：长度、首 4 字节、熵、可打印率、是否 PNG/JPEG(/DDS/JSON)、是否为已知文档头。
"""
import zipfile, json, math, collections, re, os

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p6-ts-format-census.json"

z = zipfile.ZipFile(APK)
names = [n for n in z.namelist() if n.startswith("assets/ts_resources/") and n.split("/")[-1].isdigit()]

KNOWN = {
    b"\x89PNG": "png",
    b"\xff\xd8\xff": "jpeg",
    b"DDS ": "dds",
    b"PIXF": "pixf",
    b"{\"": "json",
    b"{\n": "json",
    b"RIFF": "riff",
    b"KFT": "kft",
    b"\x1f\x8b": "gzip",
    b"PK\x03\x04": "zip",
    b"\x00\x00\x00\x00": "zeros",
}


def ent(b):
    if not b:
        return 0
    c = collections.Counter(b)
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in c.values()), 2)


def printable(b):
    if not b:
        return 0
    return round(sum(1 for x in b if 9 <= x <= 13 or 32 <= x < 127) / len(b), 3)


rows = []
for n in names:
    d = z.read(n)
    head = d[:4]
    tag = next((v for k, v in KNOWN.items() if d.startswith(k)), None)
    rows.append({
        "id": n.split("/")[-1],
        "size": len(d),
        "magic4": head.hex(),
        "type": tag,
        "entropy_1k": ent(d[:1024]),
        "entropy_all": ent(d) if len(d) <= 65536 else ent(d[:65536]),
        "printable_1k": printable(d[:1024]),
        "head16": d[:16].hex(),
        "tail16": d[-16:].hex(),
        "mod16": len(d) % 16,
        "mod512": len(d) % 512,
    })

census = {
    "count": len(rows),
    "by_type": dict(collections.Counter(r["type"] or "unknown" for r in rows)),
    "unknown_magic_top": dict(collections.Counter(r["magic4"] for r in rows if not r["type"]).most_common(20)),
    "size_total": sum(r["size"] for r in rows),
    "size_min": min(r["size"] for r in rows),
    "size_max": max(r["size"] for r in rows),
    "entropy_buckets": dict(collections.Counter(
        "0-4" if r["entropy_all"] < 4 else "4-6" if r["entropy_all"] < 6 else "6-7" if r["entropy_all"] < 7 else "7-7.5" if r["entropy_all"] < 7.5 else "7.5-8"
        for r in rows)),
    "printable_gt_0_9": sum(1 for r in rows if r["printable_1k"] > 0.9),
    "rows": rows,
}

json.dump(census, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("count", census["count"], "total MB", round(census["size_total"] / 2**20, 1))
print("by_type", census["by_type"])
print("unknown top", census["unknown_magic_top"])
print("entropy buckets", census["entropy_buckets"])
print("printable>0.9", census["printable_gt_0_9"])
print("size", census["size_min"], "-", census["size_max"])
print("->", OUT)
