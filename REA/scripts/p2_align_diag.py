"""P2-4：精确对齐诊断——用已知明文/密文对解码同长度文件，逐位标注正确/错误。"""
import os, glob

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
MEM = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT = r"D:\programss\REA\REA\exports\p2-align-diag.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

mp = open(os.path.join(MEM, "_mem-122-c28aee70.json"), "rb").read()
ct = {}
for f in glob.glob(os.path.join(ROOT, "**", "*.json"), recursive=True):
    ct[os.path.relpath(f, ROOT)] = open(f, "rb").read()

base_key = r"config\BgShadowRetain\effect.json"
base = ct[base_key]
K = bytes(c ^ p for c, p in zip(base, mp))
P(f"[基准] {base_key} 明文=内存122B")
P(f"[基准明文] {mp.decode('utf-8', 'replace')}")
P("[索引]     " + "".join(str(i % 10) for i in range(len(mp))))
P(f"[基准密文] {base.hex()}")

for k in [r"config\MakeupRemoval\effect.json", r"config\RemoveSweat\effect.json"]:
    v = ct[k]
    d = bytes(v[i] ^ K[i] for i in range(min(len(v), len(K))))
    P(f"\n[{k}]")
    P(f"  密文 {v.hex()}")
    P(f"  解码 {d.decode('utf-8', 'replace')}")
    same = ["^" if v[i] == base[i] else "x" for i in range(min(len(v), len(base)))]
    P("  密文差异 " + "".join(same))
    ok = []
    for i in range(min(len(d), len(mp))):
        ok.append("." if d[i:i+1] == mp[i:i+1] else "!")
    P("  与基准明文不符位 " + "".join(ok))
    diffs = [i for i, c in enumerate(same) if c == "x"]
    bad = [i for i, c in enumerate(ok) if c == "!"]
    P(f"  密文差异位={diffs}")
    P(f"  解码错误位={bad}")
    # 检验：解码错误位 是否 >= 首个密文差异位
    if diffs:
        P(f"  首个密文差异={diffs[0]}  首个解码错误={bad[0] if bad else None}  错误中早于差异的位数={sum(1 for i in bad if i < diffs[0])}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
