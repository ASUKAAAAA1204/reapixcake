"""P2-4：在安装目录所有二进制中查找已知密钥流/密文特征字节，定位内置密钥。"""
import os, glob

BASE = r"D:\programss\REA\像素蛋糕\pixcake_2"
OUT = r"D:\programss\REA\REA\exports\p2-keysearch.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

K_PREFIX = bytes.fromhex("ece2e499a39fca97f18abcd0f6cdadb087ee97c7fcc3bd9cd1e9bdc7fcc3bdb6")
C_PREFIX = bytes.fromhex("97c0a7ebccefe8ad8aa8cebf9fef97ebb7c0a7ebcced8db0e1c78debcced8deb")
C_TAIL = bytes.fromhex("2a7869787425286 72a41246c".replace(" ", ""))

targets = [(b"K|16B", K_PREFIX), (b"K|8B", K_PREFIX[:8]), (b"K|32B", K_PREFIX[:32]),
           (b"C|8B", C_PREFIX[:8]), (b"C|16B", C_PREFIX), (b"C|TAIL", C_TAIL)]

exts = {".exe", ".dll", ".py", ".js", ".json", ".pyd", ".bin", ".pak", ".dat", ".rcc", ".so"}
files = []
for root, dirs, fs in os.walk(BASE):
    for f in fs:
        p = os.path.join(root, f)
        if os.path.splitext(f)[1].lower() in exts:
            files.append(p)
P(f"[扫描] 文件数={len(files)}（仅常见二进制/文本扩展名）")

hits = []
for p in files:
    try:
        if os.path.getsize(p) > 400 * 1024 * 1024:
            continue
        data = open(p, "rb").read()
    except Exception:
        continue
    for name, pat in targets:
        if name in (b"K|8B", b"C|8B"):
            # 8B 太短，跳过误报风险高的，仅记录不在随机位置的
            continue
        idx = data.find(pat)
        if idx != -1:
            hits.append((name.decode(), os.path.relpath(p, BASE), idx, os.path.getsize(p)))
            P(f"[命中] {name.decode()} {os.path.relpath(p, BASE)} off=0x{idx:x} size={os.path.getsize(p)}")

if not hits:
    P("[结果] 未命中任何已知密钥流/密文特征（说明密钥非明文内置或经二次派生）")

# 8B 前缀命中（仅统计，用于判断是否有表）
P("\n[8B 前缀命中（可能误报，仅供参考）]")
for p in files:
    try:
        data = open(p, "rb").read()
    except Exception:
        continue
    n = data.count(K_PREFIX[:8])
    if n:
        P(f"   K|8B {os.path.relpath(p, BASE)} x{n}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
