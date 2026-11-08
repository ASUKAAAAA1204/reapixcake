# -*- coding: utf-8 -*-
"""解包 AI 布景素材 .bin（类 tar；仅首条目录头 name 字段被 XOR 0xECCDADCB 混淆）。

用法: python p3_material_extract.py <bin> <输出目录>
"""
import os
import sys

XOR4 = bytes([0xEC, 0xCD, 0xAD, 0xCB])


def unxor(b):
    return bytes(c ^ XOR4[i & 3] for i, c in enumerate(b))


def main(src, dst):
    os.makedirs(dst, exist_ok=True)
    total = os.path.getsize(src)
    off = 0
    idx = 0
    with open(src, "rb") as f:
        while off + 512 <= total:
            f.seek(off)
            h = f.read(512)
            if h[257:262] != b"ustar":
                break
            raw = h[:100].split(b"\x00")[0]
            name = None
            for cand in (raw, unxor(raw)):
                try:
                    s = cand.decode("utf-8")
                    if all(32 <= ord(c) < 127 or ord(c) > 127 for c in s) and s:
                        name = s
                        break
                except Exception:
                    continue
            if name is None:
                name = "entry_%d.bin" % idx
            if h[156:157] not in (b"0", b"\x00"):
                off += 512
                continue
            size = int(h[124:136].split(b"\x00")[0].strip().decode(), 8)
            f.seek(off + 512)
            data = f.read(size)
            out = os.path.join(dst, name.replace("/", "_"))
            with open(out, "wb") as g:
                g.write(data)
            print("%-24s %8d -> %s" % (name, size, out))
            off += 512 + (size + 511) // 512 * 512
            idx += 1
    print("done", idx, "entries", off, "/", total)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
