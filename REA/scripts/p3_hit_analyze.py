"""分析 p3_memscan 的命中块：用自相关找行 stride，命中即尝试还原 PNG。"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

d = sys.argv[1] if len(sys.argv) > 1 else r"D:\programss\REA\REA\exports\p3-memscan\w53028"
out_png = os.path.join(d, "png")
os.makedirs(out_png, exist_ok=True)

rows = []
for p in sorted(glob.glob(os.path.join(d, "img_*.bin"))):
    a = np.frombuffer(open(p, "rb").read(), dtype=np.uint8)
    if a.size < 200000:
        continue
    std = float(a.std())
    if std < 2.0:
        continue
    seg = a[: min(len(a), 2 << 20)].astype(np.int16)
    diff = np.abs(np.diff(seg)).astype(np.float32)
    diff -= diff.mean()
    n = 1 << int(np.ceil(np.log2(max(2, len(diff)))))
    spec = np.fft.rfft(diff, n)
    ac = np.fft.irfft(spec * np.conj(spec), n)[:24000]
    if ac[0] <= 0:
        continue
    acn = ac / ac[0]
    lo, hi = 12, min(24000, len(acn) - 1)
    lag = int(np.argmax(acn[lo:hi]) + lo)
    peak = float(acn[lag])
    rec = {"file": os.path.basename(p), "size": int(a.size), "std": round(std, 2),
           "lag": lag, "peak": round(peak, 3),
           "w3": (lag // 3 if lag % 3 == 0 else None), "w4": (lag // 4 if lag % 4 == 0 else None)}
    rows.append(rec)
    if peak < 0.35 or lag % 3 != 0:
        continue
    w = lag // 3
    h = a.size // lag
    if w < 100 or h < 90:
        continue
    img = a[: h * lag].reshape(h, w, 3)
    Image.fromarray(img).save(os.path.join(out_png, os.path.basename(p).replace(".bin", ".png")))
    rec["png"] = os.path.basename(p).replace(".bin", ".png")

rows.sort(key=lambda r: -r["peak"])
print(json.dumps(rows[:40], ensure_ascii=False, indent=1))
print("candidates:", sum(1 for r in rows if r.get("png")), "of", len(rows))
