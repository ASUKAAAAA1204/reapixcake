# -*- coding: utf-8 -*-
"""逐字段打印数字条目的 tar 头，寻找承担密钥/IV/版本的隐藏字段（uname/gname/dev/mtime/prefix）。"""
import json

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
IDX = r"D:\programss\REA\REA\exports\pixcook-index.json"
ents = {e["name"]: e for e in json.load(open(IDX, encoding="utf-8"))["entries"]}

FIELDS = [("name", 0, 100), ("mode", 100, 108), ("uid", 108, 116), ("gid", 116, 124),
          ("size", 124, 136), ("mtime", 136, 148), ("chksum", 148, 156), ("typeflag", 156, 157),
          ("linkname", 157, 257), ("magic", 257, 265), ("uname", 265, 297), ("gname", 297, 329),
          ("devmajor", 329, 337), ("devminor", 337, 345), ("prefix", 345, 500)]
NAMES = ["1002072944", "1006831172", "1004204747", "1013770530", "1008620675"]

with open(P, "rb") as f:
    for n in NAMES:
        e = ents[n]
        f.seek(e["off"])
        h = f.read(512)
        print("=" * 92)
        print(n, "off", e["off"], "size", e["size"])
        for nm, a, b in FIELDS:
            seg = h[a:b]
            tr = seg.rstrip(b"\x00")
            if not tr:
                continue
            asc = tr.decode("latin1")
            print("  %-9s %s  %s" % (nm, tr[:40].hex(), asc[:40]))
        print("  full_first160:", h[:160].hex())
