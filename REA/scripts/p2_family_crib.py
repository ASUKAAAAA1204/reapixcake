"""P2-4：按密文前缀聚类，逐族用 JSON crib 推密钥流并评估解码。"""
import glob, os, collections

R = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
OUT = r"D:\programss\REA\REA\exports\p2-family-crib.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

fs = sorted(glob.glob(os.path.join(R, "**", "*.json"), recursive=True))
data = [(os.path.relpath(f, R), open(f, "rb").read()) for f in fs]
data = [(k, d) for k, d in data if d[:1] != 0x7b]
P(f"[密文文件] {len(data)}")

fam = collections.defaultdict(list)
for k, d in data:
    fam[bytes(d[:8])].append((k, d))
P("[族] " + ", ".join(f"{len(v)}" for _, v in sorted(fam.items(), key=lambda t: -len(t[1]))))

CRIBS = [b'{"Crop":{', b'{"Version"', b'{"type":', b'{"Crop": {"roi"']
VALID = set(range(32, 127)) | {9, 10, 13}

for pre, items in sorted(fam.items(), key=lambda t: -len(t[1])):
    if len(items) < 10:
        continue
    P(f"\n=== 族 {pre.hex()}  文件数={len(items)} ===")
    ref = items[0][1]
    best = None
    for crib in CRIBS:
        K = bytes(c ^ p for c, p in zip(ref[:len(crib)], crib))
        # 用该族每条文件解码前 60 字节，评分
        tot = ok = 0
        for k, d in items[:200]:
            n = min(60, len(d), len(K) + 52)
            dec = bytes(d[i] ^ (K[i] if i < len(K) else 0) for i in range(min(60, len(d))))
            tot += len(dec)
            ok += sum(1 for x in dec if x in VALID)
        if best is None or ok / tot > best[0]:
            best = (ok / tot, crib, K)
    P(f"  最佳 crib={best[1]!r} 可打印率={best[0]:.3f}")
    decs = collections.Counter()
    for k, d in items:
        dec = bytes(d[i] ^ best[2][i] for i in range(min(len(d), len(best[2]))))
        decs[dec] += 1
    P(f"  族内不同解码结果={len(decs)}")
    for dec, n in decs.most_common(3):
        P(f"    x{n}: {dec[:80]!r}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"[落盘] {OUT}")
