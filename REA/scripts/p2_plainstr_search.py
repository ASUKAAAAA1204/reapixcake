"""P2-4：在二进制中定位 effect 明文特征串（AgentPromptIDs / orgAngle / Liquefy / roi），用于静态锚定解密代码。"""
import os, glob

BASE = r"D:\programss\REA\像素蛋糕\pixcake_2"
OUT = r"D:\programss\REA\REA\exports\p2-plainstr-search.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

TARGETS = [b"AgentPromptIDs", b"orgAngle", b"Liquefy", b'{"Crop":{', b"cropMode", b"effect.json"]
files = [p for p in glob.glob(os.path.join(BASE, "**", "*"), recursive=True)
         if os.path.isfile(p) and os.path.splitext(p)[1].lower() in (".exe", ".dll", ".pyd", ".so", ".node")]

P(f"[扫描二进制] {len(files)} 个")
for p in files:
    try:
        if os.path.getsize(p) < 200 * 1024:
            continue
        data = open(p, "rb").read()
    except Exception:
        continue
    hits = []
    for t in TARGETS:
        i = data.find(t)
        # UTF-16LE
        i2 = data.find(b"\x00".join(bytes([ch]) for ch in t))
        if i >= 0 or i2 >= 0:
            hits.append((t.decode(), hex(i) if i >= 0 else None, hex(i2) if i2 >= 0 else None))
    if hits:
        P(f"[{os.path.relpath(p, BASE)}] size={len(data)/1e6:.1f}MB")
        for h in hits:
            P(f"   {h[0]:16s} utf8={h[1]} utf16={h[2]}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"[落盘] {OUT}")
