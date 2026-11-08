"""P3: 检查数字载荷中 "MNN" 字面出现的上下文，判断是否为明文 MNN 模型片段。"""
import json
import math
import re
from collections import Counter

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
IDX = r"D:\programss\REA\REA\exports\pixcook-index.json"
ents = {e["name"]: e for e in json.load(open(IDX, encoding="utf-8"))["entries"]}

CANDS = ["1101935546", "1766399112", "1008620675", "1006831172"]


def ent(b):
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 2)


def asc(b):
    return "".join(chr(c) if 32 <= c < 127 else "." for c in b)


with open(P, "rb") as f:
    for name in CANDS:
        e = ents[name]
        print("=" * 96)
        print(name, "size", e["size"])
        f.seek(e["payload_off"])
        buf = f.read(min(e["size"], 2 << 20))
        pos = 0
        shown = 0
        while shown < 4:
            i = buf.find(b"MNN", pos)
            if i < 0:
                break
            seg = buf[max(0, i - 96):i + 160]
            print(" @%d ent96=%.2f  %s" % (i, ent(seg), asc(seg)))
            pos = i + 1
            shown += 1
        # 打印头 512 与若干偏移的 ASCII 片段，看是否有连续性文本
        print(" head512:", asc(buf[:200]))
        for o in (2048, 8192, 32768):
            if o < len(buf):
                print(" @%d ent=%.2f %s" % (o, ent(buf[o:o + 1024]), asc(buf[o:o + 160])))
