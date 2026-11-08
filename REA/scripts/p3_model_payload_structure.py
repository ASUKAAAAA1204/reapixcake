"""P3: 对 md5 命中模型清单的载荷做结构剖析（离线，只读）。

目的：判断这 190 条「静息态近均匀」的模型载荷究竟是
  (a) 加密/混淆块，还是 (b) 定长数值数组（float32/int8 量化权重）。
判据：
  1. 字节位置 mod 4 的取值分布 —— float32 数组的第 4 字节（指数/符号）应显著受限；
  2. 按 float32 解释后的数值合理性（NaN/Inf 比例、量级、|v|<=10 占比）；
  3. 头部 64 B 与其余部分的熵差 —— 是否存在结构头；
  4. 96 B 周期的常量槽位 —— 与 §4.5 的记录表结构对照。

产物：exports/p3-model-payload-structure.json
"""
import json
import math
import re
import struct

PIXCOOK = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MANIFEST = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
MATCHES = r"D:\programss\REA\REA\exports\p3-model-locate.json"
OUT = r"D:\programss\REA\REA\exports\p3-model-payload-structure.json"

SAMPLE = 8


def read_size(header):
    raw = header[124:136].split(b"\x00")[0].strip()
    if not raw or not raw.isdigit():
        return None
    s = raw.decode()
    if re.fullmatch(r"[0-7]+", s):
        return int(s, 8)
    return int(s)


def entropy(b):
    if not b:
        return 0.0
    freq = {}
    for c in b:
        freq[c] = freq.get(c, 0) + 1
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in freq.values()), 2)


def payload(name, off):
    with open(PIXCOOK, "rb") as fh:
        fh.seek(off)
        hdr = fh.read(512)
        size = read_size(hdr)
        fh.seek(off + 512)
        return fh.read(size), size


def mod4_stats(b):
    out = {}
    for r in range(4):
        vals = b[r::4]
        freq = {}
        for c in vals:
            freq[c] = freq.get(c, 0) + 1
        top = max(freq.values()) / len(vals) if vals else 0
        out[r] = {"distinct": len(freq), "top_share": round(top, 3),
                  "entropy": entropy(bytes(vals))}
    return out


def float32_stats(b):
    n = len(b) // 4
    if not n:
        return None
    vals = struct.unpack("<%df" % n, b[:n * 4])
    nan = sum(1 for v in vals if v != v)
    inf = sum(1 for v in vals if v in (float("inf"), float("-inf")))
    finite = [v for v in vals if v == v and abs(v) != float("inf")]
    if not finite:
        return {"count": n, "nan": nan, "inf": inf}
    small = sum(1 for v in finite if abs(v) <= 10)
    unit = sum(1 for v in finite if abs(v) <= 1)
    return {"count": n, "nan": round(nan / n, 4), "inf": round(inf / n, 4),
            "abs_le_10": round(small / len(finite), 3),
            "abs_le_1": round(unit / len(finite), 3),
            "min": round(min(finite), 4), "max": round(max(finite), 4),
            "median": round(sorted(finite)[len(finite) // 2], 5)}


def constant_slots(b, period=96, limit=2000):
    total = min(len(b) // period, limit)
    if total < 4:
        return None
    slots = []
    for i in range(0, period, 4):
        cnt = {}
        for j in range(total):
            key = b[j * period + i:j * period + i + 4]
            cnt[key] = cnt.get(key, 0) + 1
        slots.append({"off": i, "distinct": len(cnt),
                      "top_share": round(max(cnt.values()) / total, 3)})
    const = [s for s in slots if s["top_share"] >= 0.99]
    return {"records": total, "constant_slots": const[:12], "slot_count": len(slots)}


manifest = json.load(open(MANIFEST, encoding="utf-8"))
entries = [e for e in manifest["entries"]
           if re.fullmatch(r"\d{6,12}", str(e.get("name", "")))]
matches = json.load(open(MATCHES, encoding="utf-8"))["md5_matches"]
by_name = {str(e["name"]): e for e in entries}

sel = matches[::max(1, len(matches) // SAMPLE)][:SAMPLE]
rows = []
for m in sel:
    e = by_name.get(m["name"])
    if not e:
        continue
    b, size = payload(m["name"], e["off"])
    rows.append({
        "name": m["name"], "size": size, "len_mod4": size % 4,
        "len_mod16": size % 16, "len_mod96": size % 96,
        "entropy": entropy(b), "entropy_head64": entropy(b[:64]),
        "entropy_tail64": entropy(b[-64:]),
        "head64_hex": b[:64].hex(),
        "mod4": mod4_stats(b[:min(len(b), 200000)]),
        "float32": float32_stats(b[:min(len(b), 200000) * 4 // 4]),
        "slots96": constant_slots(b) if size > 20000 else None,
    })

json.dump({"sample": rows}, open(OUT, "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

for r in rows:
    print(f"{r['name']} size={r['size']} mod4={r['len_mod4']} mod16={r['len_mod16']} "
          f"H={r['entropy']} Hhead={r['entropy_head64']}")
    print("  mod4:", {k: (v["distinct"], v["top_share"]) for k, v in r["mod4"].items()})
    if r["float32"]:
        print("  f32:", r["float32"])
    if r["slots96"]:
        print("  96B records:", r["slots96"]["records"],
              "const slots:", r["slots96"]["constant_slots"][:4])
    print("  head64:", r["head64_hex"][:96])
print("->", OUT)
