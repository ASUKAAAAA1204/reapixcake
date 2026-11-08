"""P3: pixcook 记录级字节探测（离线只读）。

目的：确认 512B 头块与载荷的真实布局，验证头部解密原语
plain = ((cipher - 1) & 0xFF) ^ key[i & 7], key = b"97d121dc"
作用范围（是否只影响 name 字段 / 是否覆盖整条记录头）。
"""
import json

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
KEY = b"97d121dc"
XOR4 = bytes([0xEC, 0xCD, 0xAD, 0xCB])

ents = json.load(open(MAN, encoding="utf-8"))["entries"]


def dec(b, off=0):
    return bytes((((c - 1) & 0xFF) ^ KEY[(i + off) & 7]) for i, c in enumerate(b))


def asc(b):
    return "".join(chr(c) if 32 <= c < 127 else "." for c in b)


wanted = ["1002072944", "1004204747", "1006831172"]
named = [e for e in ents if e["name"] == "Configure/Glow/effect.json"][:1]

with open(P, "rb") as f:
    for e in [ents[0]] + named + [x for x in ents if x["name"] in wanted]:
        f.seek(e["off"])
        hdr = f.read(512)
        print("=" * 100)
        print("name=%r off=%d end=%d size=%d type=%r" % (e["name"], e["off"], e["end"], e["size"], e["type"]))
        print(" hdr 0..100 raw :", hdr[:100].hex())
        print(" hdr 0..100 dec :", dec(hdr[:100]).hex())
        print(" hdr 0..100 xor4:", asc(bytes(c ^ XOR4[i & 3] for i, c in enumerate(hdr[:100]))))
        print(" hdr raw ascii  :", asc(hdr[:100]))
        print(" hdr dec ascii  :", asc(dec(hdr[:100])))
        for rng, tag in (((100, 136), "mode/uid/gid/size"), ((136, 157), "mtime/chk/flags"),
                         ((156, 160), "type"), ((257, 265), "magic"), ((329, 345), "owner")):
            seg = hdr[rng[0]:rng[1]]
            print(" %s raw=%r dec=%r" % (tag, seg, dec(seg, rng[0])))
        f.seek(e["off"] + 512)
        p = f.read(min(256, e["end"] - e["off"] - 512))
        print(" payload head raw:", p[:128].hex())
        print(" payload head dec:", dec(p[:128]).hex())
        print(" payload ascii   :", asc(p[:160]))
        print(" payload tail    :", end=" ")
        f.seek(max(e["off"] + 512, e["end"] - 256))
        t = f.read(256)
        print(t[-64:].hex())
