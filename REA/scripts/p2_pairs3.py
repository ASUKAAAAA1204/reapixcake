"""P2-4：验证 4 字节周期密钥流 ec cd ad cb，并确定尾部（NUL + 12B 签名）处理方式。"""
import json, os, collections

SRC = r"D:\programss\REA\REA\exports\p2-poll-capture.jsonl"
PAIRS = r"D:\programss\REA\REA\exports\p2-pairs3.txt"
KEY = bytes([0xec, 0xcd, 0xad, 0xcb])
lines = []
def P(s=""):
    print(s); lines.append(s)

rows = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
by_path = collections.OrderedDict()
for r in rows:
    if r.get("k") == "buf":
        by_path.setdefault(r["p"], []).append(r)

def h2b(s): return bytes(int(s[i:i + 2], 16) for i in range(0, len(s), 2))

pairs = []
for path, items in by_path.items():
    got = None
    for r in sorted(items, key=lambda x: int(x["tag"][1:])):
        b = h2b(r["hex"])
        if b and b[0] == 0x7b:
            got = b; break
    if not got: continue
    dp = path.replace("\\\\", "\\")
    if os.path.exists(dp):
        cp = open(dp, "rb").read()
        if len(cp) == len(got): pairs.append((dp, cp, got))

P(f"等长配对 {len(pairs)} 组\n")
P("各组：整体 XOR(周期4) 正确字节数 / 总字节；以及尾部 20B 的实际 K")
for dp, c, p in pairs:
    dec = bytes(x ^ KEY[i % 4] for i, x in enumerate(c))
    good = sum(1 for i in range(len(p)) if dec[i] == p[i])
    bad = [(i, c[i], p[i], dec[i]) for i in range(len(p)) if dec[i] != p[i]]
    P(f"\n{os.path.basename(os.path.dirname(dp))}: {good}/{len(p)} 不一致位={[(i, hex(p[i]), hex(c[i])) for i,_,p_,_ in [(i,p_,c_,d_) for i,p_,c_,d_ in bad]][:6]}")
    P(f"  尾部明文: {p[-20:].hex()}  |  {p[-20:]!r}")
    P(f"  尾部署文: {c[-20:].hex()}")
    P(f"  本段 K  : {bytes(a ^ b for a, b in zip(c[-20:], p[-20:])).hex()}")

# 尾部结构推断
P("\n===== 尾部结构推断 =====")
for dp, c, p in pairs:
    P(f"{os.path.basename(os.path.dirname(dp))}: n={len(p)} P[-24:]={p[-24:].hex()}  C[-24:]={c[-24:].hex()}")

open(PAIRS, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {PAIRS}")
