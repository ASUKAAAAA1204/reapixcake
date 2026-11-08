# -*- coding: utf-8 -*-
"""检查 AI 布景本地素材 .bin 头部结构，与 pixcook 数字载荷对比。"""
import glob
import math
import os
from collections import Counter

ROOT = r"D:\programss\REA\像素蛋糕\.PixCake-qt_pro Workspace\material\aiscene"


def ent(b):
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 2)


files = sorted(glob.glob(ROOT + "/**/*.bin", recursive=True))
print("bins:", len(files))
for p in files[:12]:
    sz = os.path.getsize(p)
    with open(p, "rb") as f:
        h = f.read(1024)
        f.seek(max(0, sz // 2))
        m = f.read(1024)
    print("%-58s %8d  head=%s  entH=%.2f entM=%.2f" %
          (os.path.basename(p), sz, h[:24].hex(), ent(h), ent(m)))
    print("    ascii:", "".join(chr(c) if 32 <= c < 127 else "." for c in h[:120]))
