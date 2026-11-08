"""
P2-4 补充：effect.json 密文结构探测（无需 Ghidra 即可证伪/定位算法族）

测试项：
1. 全字节范围统计（是否真的全部 >= 0x80）
2. 两两密文 XOR 的零字节比例（固定密钥流 → 结构区大量 0x00）
3. XOR 结果的周期自相关（固定周期密钥流检测）
4. 单字节 XOR / 0x80 翻转 是否得到可读 JSON
5. 相邻字节差分（证明是否存在字节替换 S 盒：差分分布均匀 = 换表；不均匀 = 加密）
"""
import os, json, glob, math, itertools

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
OUT = r"D:\programss\REA\REA\exports\p2-cipher-probe.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

files = sorted(glob.glob(os.path.join(ROOT, "**", "*.json"), recursive=True))
ct = {}
for f in files:
    b = open(f, "rb").read()
    p = os.path.relpath(f, ROOT)
    ct[p] = b
P(f"[文件] 总数={len(ct)}")

def is_json(b):
    return b[:1] == b"{" and b[-1:] in (b"}", b"\n", b"\r", b" ")

plain = {k: v for k, v in ct.items() if is_json(v)}
cipher = {k: v for k, v in ct.items() if not is_json(v)}
P(f"[分类] 明文JSON={len(plain)}  密文={len(cipher)}")
P(f"[明文样本] {list(plain)[:5]}")

# 1) 字节范围
hi_only = 0
lo_cnt = 0
for k, v in cipher.items():
    if all(x >= 0x80 for x in v):
        hi_only += 1
    lo_cnt += sum(1 for x in v if x < 0x80)
P(f"[统计] 密文中全字节>=0x80 的文件数={hi_only}/{len(cipher)}；全部密文中 <0x80 的字节总数={lo_cnt}")

# 字节值分布
dist = [0]*256
for v in cipher.values():
    for x in v:
        dist[x] += 1
tot = sum(dist)
P("[分布] 非零值 top15 = " + ", ".join(f"{i:02x}:{c}" for i, c in sorted(enumerate(dist), key=lambda t: -t[1])[:15]))
P(f"[分布] 不同值个数={sum(1 for c in dist if c)}  0x80..0xff 占比={sum(dist[0x80:])/max(tot,1):.3f}")

# 2) 两两 XOR 零字节比例
samples = [k for k in cipher if 100 <= len(cipher[k]) <= 200][:40]
best = []
for a, b in itertools.combinations(samples, 2):
    x, y = cipher[a], cipher[b]
    n = min(len(x), len(y))
    if n < 90:
        continue
    z = sum(1 for i in range(n) if x[i] == y[i])
    best.append((z / n, a, b, n))
best.sort(reverse=True)
P("[两两XOR] 同位置字节相等比例 top8:")
for r, a, b, n in best[:8]:
    P(f"   {r:.3f}  n={n}  {os.path.basename(a)} vs {os.path.basename(b)}")

# 3) 周期自相关（对 X = C1 XOR C2，也直接对单文件）
def period_score(buf, maxp=200):
    res = []
    for p in range(2, min(maxp, len(buf)//2)+1):
        eq = sum(1 for i in range(len(buf)-p) if buf[i] == buf[i+p])
        res.append((eq/(len(buf)-p), p))
    res.sort(reverse=True)
    return res[:5]

if len(samples) >= 2:
    a, b = best[0][1], best[0][2]
    n = min(len(cipher[a]), len(cipher[b]))
    x = bytes(cipher[a][i] ^ cipher[b][i] for i in range(n))
    P(f"[周期] 最佳配对 {os.path.basename(a)} XOR {os.path.basename(b)} 自相关 top5: {period_score(x)}")
    P(f"        XOR 结果 hex: {x.hex()}")

# 4) 单字节 XOR 与 0x80 翻转
sample = cipher[samples[0]]
P(f"[参考] 样本 {samples[0]} len={len(sample)} hex={sample.hex()}")
printable = set(range(0x20, 0x7f)) | {9, 10, 13}
res = []
for key in range(256):
    d = bytes(x ^ key for x in sample)
    sc = sum(1 for c in d if c in printable) / len(d)
    if d[:1] == b"{" or sc > 0.9:
        res.append((sc, key, d))
res.sort(reverse=True)
P("[单字节XOR] 可打印率最高:")
for sc, key, d in res[:5]:
    P(f"   key=0x{key:02x} p={sc:.3f} head={d[:60]!r}")

# 5) 差分分析：c[i] XOR c[i+1] 的分布熵（若是 S 盒替换，差分应近似均匀）
for name in list(cipher)[:3]:
    v = cipher[name]
    dd = [v[i] ^ v[i+1] for i in range(len(v)-1)]
    h = [dd.count(i) for i in range(256)]
    H = -sum((c/len(dd))*math.log2(c/len(dd)) for c in h if c)
    P(f"[差分熵] {os.path.basename(name)} = {H:.2f} bit (8.0=完美均匀)")

# 6) 与内存明文做成已知明文，尝试反推 keystream 并跨文件复用
mem = r"D:\programss\REA\REA\exports\effect-decrypted"
memf = sorted(glob.glob(os.path.join(mem, "*.json")))
P(f"[内存明文] {[os.path.basename(x) for x in memf]}")
if memf:
    mp = open(memf[0], "rb").read()
    P(f"   明文 len={len(mp)} head={mp[:40]!r}")
    cand = [(k, v) for k, v in cipher.items() if len(v) == len(mp)]
    P(f"   同长度密文候选={len(cand)}: {[os.path.basename(k) for k, _ in cand][:8]}")
    for k, v in cand[:5]:
        ks = bytes(v[i] ^ mp[i] for i in range(len(mp)))
        P(f"   {k} keystream head={ks[:32].hex()} >=0x80 占比={sum(1 for c in ks if c>=0x80)/len(ks):.2f}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
