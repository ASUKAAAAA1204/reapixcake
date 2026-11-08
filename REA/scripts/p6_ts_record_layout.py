"""P6: 96 B 定长记录的字段表提取。

对高熵大载荷按 96 B 切分，统计每条记录内 24 个 u32 槽位：
取值数、众数占比、值域、以及第 4 字节是否为前三字节的校验（sum / xor）。

只读，产物 `exports/p6-ts-record-layout.json`。
"""
import zipfile, json, collections

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p6-ts-record-layout.json"
IDS = ["1056821692", "1019990406", "1027764201", "1029287893", "1012311352", "1036271616"]

z = zipfile.ZipFile(APK)
out = {}
for sid in IDS:
    d = z.read(f"assets/ts_resources/{sid}")
    n = len(d)
    rec = n // 96
    slots = []
    for s in range(24):
        vals = [int.from_bytes(d[i * 96 + s * 4: i * 96 + s * 4 + 4], "little") for i in range(rec)]
        c = collections.Counter(vals)
        top, cnt = c.most_common(1)[0]
        b0 = [d[i * 96 + s * 4] for i in range(rec)]
        b1 = [d[i * 96 + s * 4 + 1] for i in range(rec)]
        b2 = [d[i * 96 + s * 4 + 2] for i in range(rec)]
        b3 = [d[i * 96 + s * 4 + 3] for i in range(rec)]
        slots.append({
            "slot": s,
            "distinct_u32": len(c),
            "top_value": f"{top:#010x}",
            "top_share": round(cnt / rec, 3),
            "min": f"{min(vals):#010x}", "max": f"{max(vals):#010x}",
            "b3_const": len(set(b3)) == 1,
            "b3_top": f"{collections.Counter(b3).most_common(1)[0][0]:#04x}",
            "b3_share": round(collections.Counter(b3).most_common(1)[0][1] / rec, 3),
            "sum_ck": round(sum(1 for i in range(rec) if (b0[i] + b1[i] + b2[i]) & 0xFF == b3[i]) / rec, 3),
            "xor_ck": round(sum(1 for i in range(rec) if (b0[i] ^ b1[i] ^ b2[i]) == b3[i]) / rec, 3),
        })
    out[sid] = {"size": n, "records": rec, "leftover": n % 96, "slots": slots}

json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

for sid, r in out.items():
    print(f"{sid} size={r['size']} records={r['records']} leftover={r['leftover']}")
    const = [s["slot"] for s in r["slots"] if s["b3_share"] >= 0.99]
    print("  恒定第4字节槽位:", const, "->", [r["slots"][i]["b3_top"] for i in const])
    print("  槽位 top_share:", [s["top_share"] for s in r["slots"]])
    print("  sum_ck 均值 %.3f  xor_ck 均值 %.3f" % (
        sum(s["sum_ck"] for s in r["slots"]) / 24, sum(s["xor_ck"] for s in r["slots"]) / 24))
print("->", OUT)
