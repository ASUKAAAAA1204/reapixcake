"""P6: 载荷头部结构化程度分析（按字节位置统计跨文件分布）。"""
import zipfile, statistics, collections, json

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
z = zipfile.ZipFile(APK)
ids = [n for n in z.namelist() if n.startswith("assets/ts_resources/") and n.split("/")[-1].isdigit()]
sample = [z.read(n) for n in ids[:300]]

rows = []
for pos in list(range(0, 64)) + [64, 80, 96, 128, 160, 192, 256, 320, 512, 768, 1024, 2048]:
    vals = [d[pos] for d in sample if len(d) > pos]
    if not vals:
        continue
    c = collections.Counter(vals)
    rows.append({
        "pos": pos,
        "n": len(vals),
        "mean": round(statistics.mean(vals), 1),
        "distinct": len(c),
        "top": c.most_common(4),
        "top_frac": round(c.most_common(1)[0][1] / len(vals), 3),
        "uniform_expected_top": round(len(vals) / 256, 2),
    })

print(f"{'pos':>5} {'n':>4} {'mean':>6} {'distinct':>8} {'top':>22} {'frac':>6}")
for r in rows:
    print(f"{r['pos']:>5} {r['n']:>4} {r['mean']:>6} {r['distinct']:>8} {str(r['top'][:3]):>22} {r['top_frac']:>6}")

json.dump(rows, open(r"D:\programss\REA\REA\exports\p6-ts-header-structure.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 尾部同样统计
print("\n尾部：")
tailrows = []
for back in range(1, 33):
    vals = [d[-back] for d in sample if len(d) > back]
    c = collections.Counter(vals)
    tailrows.append((back, round(statistics.mean(vals), 1), len(c), round(c.most_common(1)[0][1] / len(vals), 3)))
for t in tailrows[:16]:
    print("  -%2d mean=%5.1f distinct=%3d top_frac=%.3f" % t)
