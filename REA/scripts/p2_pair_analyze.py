"""P2-4：从 p2-poll-capture.jsonl 提取真实的 (密文, 明文) 对，并检验变换类型。
判据：t0 首字节 >=0x80 视为密文；后续任一轮首字节 == 0x7b 且可解析为 UTF-8 视为明文。"""
import json, re, collections, os

SRC = r"D:\programss\REA\REA\exports\p2-poll-capture.jsonl"
OUT = r"D:\programss\REA\REA\exports\p2-pairs.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

rows = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
by_path = collections.OrderedDict()
for r in rows:
    if r.get("k") == "buf":
        by_path.setdefault(r["p"], []).append(r)

def to_bytes(hexs):
    try:
        return bytes(int(hexs[i:i+2], 16) for i in range(0, len(hexs), 2))
    except Exception:
        return b""

def printable(b):
    if not b:
        return False
    ok = sum(1 for x in b if 9 <= x < 13 or 32 <= x < 127)
    return ok / len(b) > 0.95 and b[0] == 0x7b

pairs = []
for path, items in by_path.items():
    items = sorted(items, key=lambda r: int(r["tag"][1:]))
    ciph = plain = None
    for r in items:
        b = to_bytes(r["hex"])
        if not b:
            continue
        if ciph is None and b[0] >= 0x80:
            ciph = b
        if plain is None and printable(b):
            plain = b
            break
    if ciph and plain:
        pairs.append((path, ciph, plain))

P(f"提取到真实配对：{len(pairs)} / 观察文件数 {len(by_path)}")
for path, c, p in pairs:
    P(f"\n--- {os.path.basename(os.path.dirname(path))}  cipher_len={len(c)} plain_len={len(p)}")
    P(f"  C = {c.hex()}")
    P(f"  P = {p.hex()}")
    P(f"  T = {p.decode('utf-8', 'replace')}")

# 用第一对推导流密钥 k = C xor P，检查其余对是否同一密钥流
if pairs:
    P("\n===== 固定密钥流假设检验 =====")
    _, c0, p0 = pairs[0]
    k0 = bytes(a ^ b for a, b in zip(c0, p0))
    P(f"K(len={len(k0)}) = {k0.hex()}")
    for path, c, p in pairs[1:]:
        same_len_prefix = min(len(k0), len(c))
        dec = bytes(c[i] ^ k0[i] for i in range(same_len_prefix))
        valid = dec[:same_len_prefix]
        ok = sum(1 for x in valid if 9 <= x < 13 or 32 <= x < 127) / max(1, len(valid))
        match = sum(1 for i in range(same_len_prefix) if dec[i] == p[i])
        P(f"  {os.path.basename(os.path.dirname(path))}: 用K0解码可打印率={ok:.3f} 与真明文一致率={match}/{same_len_prefix}")
    # 检查 K 是否有周期
    P("\n===== K0 周期自相关（相同字节位置差）=====")
    for period in (16, 32, 64, 120, 121, 122, 128, 256):
        if len(k0) >= period:
            eq = sum(1 for i in range(len(k0) - period) if k0[i] == k0[i + period])
            P(f"  period={period}: 相同字节数 {eq}/{len(k0)-period}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
