"""P2-4：用已抓到的内存明文与同长度密文配对，判定是「固定换表」还是「位置相关密钥流」。"""
import os, glob

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
MEM = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT = r"D:\programss\REA\REA\exports\p2-mono-probe.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

mem = sorted(glob.glob(os.path.join(MEM, "*.json")))
for m in mem:
    b = open(m, "rb").read()
    P(f"[内存] {os.path.basename(m)} len={len(b)}")
    P(f"        {b[:200]!r}")

# 取 122B 明文
mp = open(os.path.join(MEM, "_mem-122-c28aee70.json"), "rb").read()
ct = {}
for f in glob.glob(os.path.join(ROOT, "**", "*.json"), recursive=True):
    ct[os.path.relpath(f, ROOT)] = open(f, "rb").read()
cands = [(k, v) for k, v in ct.items() if len(v) == len(mp)]
P(f"\n[候选] 同长度(={len(mp)}) 密文 {len(cands)} 个: {[k for k, _ in cands]}")

k0, c0 = cands[0]
P(f"[明文] {mp!r}")
P(f"[密文] {c0.hex()}")

# 1) 固定换表检验：同一明文字符在不同位置是否映射到同一密文字节
mapping = {}
conflict = 0
for i, (p, c) in enumerate(zip(mp, c0)):
    if p in mapping and mapping[p] != c:
        conflict += 1
        if conflict <= 10:
            P(f"   冲突 pos={i} char={chr(p)!r}(0x{p:02x}) 之前=0x{mapping[p]:02x} 现在=0x{c:02x}")
    mapping.setdefault(p, c)
P(f"[换表] 冲突数={conflict}  不同明文字符数={len(mapping)}")

# 2) 密钥流 K = C xor P
K = bytes(c ^ p for c, p in zip(c0, mp))
P(f"[K] {K.hex()}")

# 3) 换表是否可逆可读：用 mapping 逆表去解另一个不同长度文件
inv = {}
for p, c in mapping.items():
    inv[c] = p
other = [k for k in ct if len(ct[k]) != len(mp) and 100 <= len(ct[k]) <= 160][:6]
P("[逆表解码试验]")
for k in other:
    d = bytes(inv.get(b, ord('?')) for b in ct[k])
    P(f"   {k}: {d[:80]!r}")

# 4) 用 K 直接解同长度 122B 的另外两个（若与明文同构则应解出 JSON）
P("[同长度 K 解码]")
for k, v in cands:
    d = bytes(c ^ q for c, q in zip(v, K))
    P(f"   {k}: {d!r}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
