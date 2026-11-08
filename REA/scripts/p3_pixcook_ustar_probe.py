# -*- coding: utf-8 -*-
"""检验 pixcook 数字载荷是否为「加密的 tar」：在原始/多种变换后搜索 ustar 头。"""
import json
import re

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
IDX = r"D:\programss\REA\REA\exports\pixcook-index.json"
KEYS = [b"97d121dc", b"3kmfu4wy", b"8z2jfu4n", b"71623grt", b"83241abe", b"28s275rg", b"fb34503c"]
XOR4 = bytes([0xEC, 0xCD, 0xAD, 0xCB])

ents = [e for e in json.load(open(IDX, encoding="utf-8"))["entries"]
        if re.fullmatch(r"\d{6,12}", e["name"])][:40]
hits = []
with open(P, "rb") as f:
    for e in ents:
        f.seek(e["payload_off"])
        p = f.read(min(e["size"], 8192))
        found = []
        if b"ustar" in p:
            found.append(("raw", p.find(b"ustar")))
        for rot in range(4):
            d = bytes(c ^ XOR4[(i + rot) & 3] for i, c in enumerate(p))
            if b"ustar" in d:
                found.append(("xor4r%d" % rot, d.find(b"ustar")))
        for k in KEYS:
            for tag, fn in (("dec", lambda c, i: ((c - 1) & 0xFF) ^ k[i % 8]),
                            ("xor", lambda c, i: c ^ k[i % 8])):
                d = bytes(fn(c, i) for i, c in enumerate(p))
                if b"ustar" in d:
                    found.append(("%s:%s" % (tag, k.decode()), d.find(b"ustar")))
        if found:
            hits.append((e["name"], found))
print("tested", len(ents), "hits", len(hits))
for h in hits[:10]:
    print(h)
