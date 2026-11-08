"""P3: 校验 pixcook 记录的载荷边界与头部 size 字段语义（离线只读）。

对若干已知条目：
  - 从 off+512 起连续读出 3 个 512 块，显示 JSON 结束位置与后续字节；
  - 检查 off+512+ceil(size/512)*512 处是否也是 'ustar' 头（验证 size=未压缩长度假设）。
"""
import json
import re

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MAN = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
ents = json.load(open(MAN, encoding="utf-8"))["entries"]
by_name = {e["name"]: e for e in ents}

targets = ["Configure/Glow/effect.json", "Configure/LensBlur/effect.json",
           "Configure/HeadNarrow/effect.json", "1004204747", "1006827448"]

with open(P, "rb") as f:
    for name in targets:
        e = by_name.get(name)
        if not e:
            print("missing", name)
            continue
        off, size = e["off"], e["size"]
        print("=" * 90)
        print(name, "off", off, "declared", size, "manifest_end", e["end"], "delta", e["end"] - off)
        f.seek(off + 512)
        buf = f.read(2048)
        print("  payload[0:96]:", "".join(chr(c) if 32 <= c < 127 else "." for c in buf[:96]))
        # 找 JSON 结束
        last = max(buf.rfind(b"}"), buf.rfind(b"]"))
        print("  last brace at", last, "bytes after:", buf[last + 1:last + 40].hex())
        for cand in (off + 1024, off + 512 + ((size + 511) // 512) * 512):
            f.seek(cand)
            h = f.read(512)
            print("  probe @%d (+%d): magic=%r name=%r sizefield=%r" %
                  (cand, cand - off, h[257:263], h[:24],
                   h[124:136].split(b"\x00")[0]))
