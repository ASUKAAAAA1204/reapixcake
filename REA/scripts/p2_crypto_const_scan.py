import glob
import os

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2"

PATTERNS = {
    "AES_SBOX": bytes([0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76]),
    "AES_RCON": bytes([0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]),
    "CHACHA_CONST": b"expand 32-byte k",
    "XXTEA_DELTA": bytes([0xB9, 0x79, 0x37, 0x9E]),
    "SM4_SBOX": bytes([0xD6, 0x90, 0xE9, 0xFE, 0xCC, 0xE1, 0x3D, 0xB7, 0x16, 0xB6, 0x14, 0xC2, 0x28, 0xFB, 0x2C, 0x05]),
}

rows = []
files = []
for ext in ("*.exe", "*.dll"):
    files += glob.glob(os.path.join(ROOT, ext))
    files += glob.glob(os.path.join(ROOT, "**", ext), recursive=True)
files = sorted(set(files))

for path in files:
    try:
        if os.path.getsize(path) > 200 * 1024 * 1024:
            continue
        data = open(path, "rb").read()
    except Exception:
        continue
    hits = []
    for name, pat in PATTERNS.items():
        i = data.find(pat)
        n = data.count(pat)
        if n:
            hits.append((name, n, i))
    if hits:
        rows.append((os.path.relpath(path, ROOT), os.path.getsize(path), hits))

for rel, size, hits in rows:
    print(f"{rel}  {size}")
    for name, n, off in hits:
        print(f"   {name} count={n} first=0x{off:x}")
print("total files scanned:", len(files), "with hits:", len(rows))
