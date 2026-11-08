# -*- coding: utf-8 -*-
"""打印 AI 布景 tar 各条目 name 字段原始字节，并尝试 4 种 key 轮转的 XOR 去混淆。"""
import sys

XOR4 = bytes([0xEC, 0xCD, 0xAD, 0xCB])


def show(path):
    with open(path, "rb") as f:
        off = 0
        for idx in range(9):
            f.seek(off)
            h = f.read(512)
            if h[257:262] != b"ustar":
                break
            raw = h[:100].rstrip(b"\x00")
            print("=" * 80)
            print("entry", idx, "raw hex", raw[:80].hex())
            for rot in range(4):
                dec = bytes(c ^ XOR4[(i + rot) & 3] for i, c in enumerate(raw))
                for enc in ("utf-8", "latin1"):
                    try:
                        print("  rot%d %-6s %r" % (rot, enc, dec.decode(enc)))
                        break
                    except Exception:
                        pass
            try:
                size = int(h[124:136].split(b"\x00")[0].strip().decode(), 8)
            except Exception:
                break
            off += 512 + (size + 511) // 512 * 512


if __name__ == "__main__":
    show(sys.argv[1])
