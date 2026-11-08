"""P2-4：判定加密是否为「同明文→同密文」的确定性变换；定位 key 是否随路径/来源变化。"""
import os, glob, itertools, collections

R = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
OUT = r"D:\programss\REA\REA\exports\p2-determinism.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

ct = {os.path.relpath(f, R): open(f, "rb").read() for f in glob.glob(os.path.join(R, "**", "*.json"), recursive=True)}

# 同名文件跨 config / configure-t 对比
names = collections.defaultdict(list)
for k in ct:
    parts = k.split(os.sep)
    if len(parts) >= 2:
        names[(parts[0], parts[-2], len(parts))].append(k)
same_dir = collections.defaultdict(list)
for k in ct:
    d = os.path.dirname(k)
    same_dir[d].append(k)

P("[同名跨根对比]")
comp = 0
for k in sorted(ct):
    if k.startswith("config" + os.sep):
        alt = "configure-t" + os.sep + k[len("config" + os.sep):]
        if alt in ct:
            comp += 1
            eq = ct[k] == ct[alt]
            if comp <= 15 or not eq:
                P(f"   {'同' if eq else '异'} len={len(ct[k])}/{len(ct[alt])} {k}")
P(f"  对比{comp}组")

# 同目录同长度文件的唯一密文数
P("\n[同目录内同长度唯一密文]")
uniq_groups = 0
multi_groups = 0
for d, ks in sorted(same_dir.items()):
    bylen = collections.defaultdict(set)
    for k in ks:
        bylen[len(ct[k])].add(ct[k])
    tot = sum(len(v) for v in bylen.values())
    u = sum(len(set(v)) for v in bylen.values())
    cnt = sum(1 for v in bylen.values() if len(v) > 1)
    if cnt:
        multi_groups += 1
        P(f"   {d}: 同长度多值组={cnt} 唯一密文={u}/{tot}")

# 全库：同长度 → 唯一密文数
P("\n[全库同长度唯一密文]")
bylen = collections.defaultdict(list)
for k, v in ct.items():
    bylen[len(v)].append((k, v))
for L in sorted(bylen):
    ks = bylen[L]
    if len(ks) < 2:
        continue
    u = len(set(v for _, v in ks))
    P(f"   len={L:6d}: 文件{len(ks):4d}  唯一密文{u:4d}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"[落盘] {OUT}")
