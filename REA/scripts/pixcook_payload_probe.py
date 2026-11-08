"""P6: pixcook 数字 ID 载荷的字节级结构探测（只读）。

目标：判定 2087 个数字 ID 载荷是压缩、加密还是二者叠加，寻找可复用的
结构特征（魔数、块长、尾部常量、ID 相关性），并与 Android ts_resources 同 ID 文件对照。
"""
import json, os, math, collections, re, sys

PIX = r"D:\programss\REA\REA\Resources\pixcook" if os.path.exists(r"D:\programss\REA\REA\Resources\pixcook") else None
CANDIDATES = [
    r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook",
    r"D:\programss\REA\像素蛋糕\pixcake_2\resources\pixcook",
]
if PIX is None:
    for c in CANDIDATES:
        if os.path.exists(c):
            PIX = c
            break
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
OUT = r"D:\programss\REA\REA\exports\pixcook-payload-probe.json"
APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"


def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def report_payloads(data, entries, limit=400):
    nums = [e for e in entries if str(e["name"]).isdigit()]
    nums.sort(key=lambda e: e["off"])
    # 计算每个条目的真实 payload 边界：头块 512 B 之后到下一个头块起点
    offs = sorted(e["off"] for e in entries)
    nxt = {}
    for i, o in enumerate(offs):
        nxt[o] = offs[i + 1] if i + 1 < len(offs) else len(data)

    rows = []
    for e in nums[:limit]:
        start = e["off"] + 512
        end = nxt[e["off"]]
        p = data[start:end]
        rows.append({
            "id": e["name"],
            "off": e["off"],
            "payload_len": len(p),
            "head16": p[:16].hex(),
            "first64_hex": p[:64].hex(),
            "tail16": p[-16:].hex(),
            "entropy_all": round(entropy(p), 3),
            "entropy_head1k": round(entropy(p[:1024]), 3),
            "mod16": len(p) % 16,
            "mod512": len(p) % 512,
        })

    # 结构统计
    head2 = collections.Counter(r["head16"][:4] for r in rows)
    tail4 = collections.Counter(r["tail16"][-4:] for r in rows)
    head8 = collections.Counter(r["head16"][:8] for r in rows)
    lens = [r["payload_len"] for r in rows]
    return {
        "count": len(rows),
        "payload_len_min": min(lens) if lens else 0,
        "payload_len_max": max(lens) if lens else 0,
        "head_first_byte": dict(collections.Counter(r["head16"][:2] for r in rows).most_common(12)),
        "head_u32_le": dict(head8.most_common(10)),
        "head_u32_be": dict(collections.Counter(reversed_pair(h) for h in head8).most_common(10)),
        "tail_last4": dict(tail4.most_common(10)),
        "mod16": dict(collections.Counter(r["mod16"] for r in rows)),
        "mod512": dict(collections.Counter(r["mod512"] for r in rows)),
        "entropy_mean": round(sum(r["entropy_all"] for r in rows) / len(rows), 3) if rows else 0,
        "entropy_head_mean": round(sum(r["entropy_head1k"] for r in rows) / len(rows), 3) if rows else 0,
        "samples": rows[:40],
    }


def reversed_pair(h):
    # 把 8 字节 hex 切成两组 4 字节，做字节反转便于看大端
    b = bytes.fromhex(h)
    return b[3::-1].hex() + b[7:3:-1].hex()


def main():
    if not PIX:
        print("pixcook not found"); sys.exit(1)
    data = open(PIX, "rb").read()
    man = json.load(open(MAN, encoding="utf-8"))["entries"]
    rep = report_payloads(data, man)
    rep["pixcook_path"] = PIX
    rep["file_size"] = len(data)

    # 头 100 B 解密（已知 EC CD AD CB 周期 XOR）
    key = bytes([0xEC, 0xCD, 0xAD, 0xCB])
    head = bytes(b ^ key[i % 4] for i, b in enumerate(data[:100]))
    rep["header_xor_decoded"] = head.hex()
    rep["header_xor_ascii"] = "".join(chr(c) if 32 <= c < 127 else "." for c in head)

    json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("payloads", rep["count"], "entropy mean", rep["entropy_mean"], "head mean", rep["entropy_head_mean"])
    print("len", rep["payload_len_min"], "-", rep["payload_len_max"])
    print("head_u32_le", rep["head_u32_le"])
    print("head_u32_be", rep["head_u32_be"])
    print("tail_last4", rep["tail_last4"])
    print("mod16", rep["mod16"], "mod512", rep["mod512"])
    print("header:", rep["header_xor_ascii"])
    for s in rep["samples"][:8]:
        print(s["id"], s["payload_len"], "mod16", s["mod16"], "H", s["head16"], "T", s["tail16"])
    print("->", OUT)


if __name__ == "__main__":
    main()
