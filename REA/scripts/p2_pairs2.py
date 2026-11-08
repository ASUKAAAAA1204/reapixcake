"""P2-4：用「内存明文 + 磁盘密文」构成真实配对，检验是否为固定密钥流 XOR。"""
import json, collections, os

SRC = r"D:\programss\REA\REA\exports\p2-poll-capture.jsonl"
OUT = r"D:\programss\REA\REA\exports\p2-pairs2.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

rows = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
by_path = collections.OrderedDict()
for r in rows:
    if r.get("k") == "buf":
        by_path.setdefault(r["p"], []).append(r)

def h2b(s):
    return bytes(int(s[i:i+2], 16) for i in range(0, len(s), 2))

pairs = []
for path, items in by_path.items():
    got = None
    for r in sorted(items, key=lambda x: int(x["tag"][1:])):
        b = h2b(r["hex"])
        if b and b[0] == 0x7b:
            got = b; break
    if not got:
        continue
    disk_path = path.replace("\\\\", "\\")
    c = open(disk_path, "rb").read() if os.path.exists(disk_path) else b""
    pairs.append((path, c, got))

P(f"配对数量：{len(pairs)}")
P("\n===== 配对明细 =====")
for path, c, p in pairs:
    name = os.path.basename(os.path.dirname(path))
    P(f"\n[{name}] disk_cipher={len(c)}B mem_plain={len(p)}B")
    P(f"  C={c.hex()}")
    P(f"  P={p.hex()}")
    P(f"  K=C^P={bytes(a^b for a,b in zip(c,p)).hex() if len(c)==len(p) else 'len-mismatch'}")

ok = [(path, c, p) for path, c, p in pairs if len(c) == len(p) and len(c) > 0]
P(f"\n===== 等长配对：{len(ok)} =====")
if ok:
    base_name, c0, p0 = ok[0]
    k0 = bytes(a ^ b for a, b in zip(c0, p0))
    P(f"基准 [{os.path.basename(os.path.dirname(base_name))}] K={k0.hex()}")
    same = 0
    for path, c, p in ok[1:]:
        k = bytes(a ^ b for a, b in zip(c, p))
        n = min(len(k), len(k0))
        eq = sum(1 for i in range(n) if k[i] == k0[i])
        dec = bytes(c[i] ^ k0[i] for i in range(n))
        good = sum(1 for i in range(n) if dec[i] == p[i])
        P(f"  [{os.path.basename(os.path.dirname(path))}] len={len(c)} K相同率={eq}/{n} 用K0解码正确率={good}/{n}")
        if eq == n: same += 1
    P(f"K 完全相同的配对：{same}/{len(ok)-1}")
    # K0 内部重复情况
    P("\n===== K0 字节分布 / 重复 =====")
    P("K0 分组(每16B): " + " | ".join(k0[i:i+16].hex() for i in range(0, len(k0), 16)))
    # 检查 K 是否等于某个固定字节序列（例如全同）
    P(f"K0 是否全相同: {len(set(k0)) == 1}, 不同字节数={len(set(k0))}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
