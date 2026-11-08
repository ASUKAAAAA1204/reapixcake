"""P2-4：定位密文发散位点，判断密钥流是否与文件内容/长度相关。"""
import os, glob, itertools

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
MEM = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT = r"D:\programss\REA\REA\exports\p2-diverge-probe.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

mp = open(os.path.join(MEM, "_mem-122-c28aee70.json"), "rb").read()
ct = {}
for f in glob.glob(os.path.join(ROOT, "**", "*.json"), recursive=True):
    ct[os.path.relpath(f, ROOT)] = open(f, "rb").read()

by_len = {}
for k, v in ct.items():
    by_len.setdefault(len(v), []).append(k)
P("[长度分布] " + ", ".join(f"{L}:{len(v)}" for L, v in sorted(by_len.items()) if len(v) > 1))

# 122B 三文件逐位比较
g = by_len.get(122, [])
if len(g) > 1:
    base = ct[g[0]]
    for k in g[1:]:
        d = [i for i in range(min(len(base), len(ct[k]))) if base[i] != ct[k][i]]
        P(f"[发散] {g[0]} vs {k}: 首个差异位={d[0] if d else None} 差异数={len(d)} 位点={d[:20]}")

# 用 K 解码所有文件前 122B，统计「前缀正确字符数」
K = bytes(c ^ p for c, p in zip(ct[g[0]], mp)) if g else b""
valid = set(b'{}[]",:.-0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_ ')
def good_prefix(d):
    n = 0
    for c in d:
        if c in valid:
            n += 1
        else:
            break
    return n

stats = []
for k, v in ct.items():
    if len(v) < 40 or k in (r"config\none-config.json", r"config\none-toning-config.json"):
        continue
    d = bytes(v[i] ^ K[i] for i in range(min(122, len(v), len(K))))
    stats.append((good_prefix(d), len(v), k, d[:40]))
stats.sort(reverse=True)
P(f"\n[K前缀解码] 共{len(stats)}个；前缀正确字符数分布:")
import collections
cnt = collections.Counter(s[0] // 8 * 8 for s in stats)
P("   " + ", ".join(f"{a}+:{b}" for a, b in sorted(cnt.items())))
P("[样例 top3 / bottom3]")
for s in stats[:3]:
    P(f"   n={s[0]} len={s[1]} {s[2]}: {s[3]!r}")
for s in stats[-3:]:
    P(f"   n={s[0]} len={s[1]} {s[2]}: {s[3]!r}")

# 同一长度组内两两密文相等情况
same = 0
diff = 0
for L, ks in by_len.items():
    for a, b in itertools.combinations(ks, 2):
        if ct[a] == ct[b]:
            same += 1
        else:
            diff += 1
P(f"\n[同长度对] 完全相同={same}  不同={diff}")
for L, ks in sorted(by_len.items()):
    if len(ks) > 1 and len(ks) < 12:
        uniq = len(set(ct[k] for k in ks))
        P(f"   len={L}: 文件{len(ks)}个, 唯一密文{uniq}个")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
