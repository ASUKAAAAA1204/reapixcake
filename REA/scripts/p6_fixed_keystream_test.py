"""P6: 固定 keystream 假设检验 —— 用每字节位置的众数作为密钥估计，解出头部。"""
import zipfile, collections, json

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
z = zipfile.ZipFile(APK)
ids = [n for n in z.namelist() if n.startswith("assets/ts_resources/") and n.split("/")[-1].isdigit()]
sample = [z.read(n) for n in ids[:300]]

W = 256
mode = []
for pos in range(W):
    vals = [d[pos] for d in sample if len(d) > pos]
    if not vals:
        mode.append(0)
        continue
    mode.append(collections.Counter(vals).most_common(1)[0][0])

print("estimated keystream (mode per position), first 64:")
print(" ".join(f"{m:02x}" for m in mode[:64]))

print("\nXt = ct XOR mode  (前 96 字节):")
for sid, d in zip(ids[:6], sample[:6]):
    x = bytes(d[i] ^ mode[i] for i in range(min(96, len(d))))
    txt = "".join(chr(c) if 32 <= c < 127 else "." for c in x)
    print(f"  {sid:>12} {x[:32].hex()}")
    print(f"               {txt}")

# 统计：用众数解密后，每位置零值占比
print("\n各位置解密后 0 值占比（前 64）:")
for pos in range(64):
    vals = [d[pos] ^ mode[pos] for d in sample if len(d) > pos]
    c = collections.Counter(vals)
    print(f"  {pos:>2}: zero={c[0]/len(vals):.3f} top={c.most_common(3)}")

# 与 Android 与桌面 pixcook 同 ID 的完全一致性检查
print("\n桌面 pixcook vs Android ts_resources 全字节一致性:")
man = json.load(open(r"D:\programss\REA\REA\exports\pixcook-manifest.json", encoding="utf-8"))["entries"]
pixpath = None
import os
for c in [r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook", r"D:\programss\REA\像素蛋糕\pixcake_2\resources\pixcook"]:
    if os.path.exists(c):
        pixpath = c
        break
print("pixcook:", pixpath)
if pixpath:
    data = open(pixpath, "rb").read()
    offs = sorted(e["off"] for e in man)
    nxt = {}
    for i, o in enumerate(offs):
        nxt[o] = offs[i + 1] if i + 1 < len(offs) else len(data)
    checked = 0
    for e in man:
        name = str(e["name"])
        if not name.isdigit():
            continue
        p = f"assets/ts_resources/{name}"
        if p not in z.namelist():
            continue
        a = z.read(p)
        start = e["off"] + 512
        b = data[start:start + len(a)]
        if b == a:
            checked += 1
            if checked <= 5:
                print(f"  {name}: 完全一致 len={len(a)}")
        else:
            print(f"  {name}: 不一致 len={len(a)}")
            break
    print("  完全一致条目数:", checked)
