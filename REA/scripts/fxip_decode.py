"""FXIP 离线解码：plain[i] = payload[q[i]] ^ K[i]

置换层数按 L 自适应（每层 8 bit）：q = xor(ident_k[i], K[i]) << (8k)

用法：python fxip_decode.py <fxip> <zero> <ident> [ident2] [ident3] --out <前缀>
"""
import argparse
import struct

from PIL import Image


def load(path):
    return open(path, "rb").read()


def parse_fxip(d):
    assert d[:4] == b"FXIP", "不是 FXIP"
    f08 = struct.unpack("<Q", d[8:16])[0]
    f24 = struct.unpack("<Q", d[24:32])[0]
    T = struct.unpack("<I", d[32:36])[0]
    half = f08 // 2
    assert f24 == 0x28 + half
    payload = d[0x28:f24] + d[f24 + T:f24 + T + half]
    return f08, T, payload


def solve(qz, layers):
    L = len(qz)
    need = max(1, (L - 1).bit_length() // 8 + ((L - 1).bit_length() % 8 > 0))
    assert len(layers) >= need, f"L={L} 需要 {need} 层，只给了 {len(layers)}"
    q = [0] * L
    for k, layer in enumerate(layers[:need]):
        assert len(layer) == L
        for i in range(L):
            q[i] |= (layer[i] ^ qz[i]) << (8 * k)
    assert sorted(q) == list(range(L)), "置换表不完整"
    return q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sample")
    ap.add_argument("zero")
    ap.add_argument("idents", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = load(a.sample)
    qz = load(a.zero)
    f08, T, P = parse_fxip(d)
    q = solve(qz, [load(p) for p in a.idents])
    plain = bytes(P[q[i]] ^ qz[i] for i in range(f08))
    open(a.out + ".jpg", "wb").write(plain)
    im = Image.open(a.out + ".jpg")
    im.load()
    im.save(a.out + ".png")
    print(f"{a.out}.jpg len={len(plain)} head={plain[:4].hex()} tail={plain[-2:].hex()}")
    print(f"PIL {im.size} {im.mode} -> {a.out}.png")


if __name__ == "__main__":
    main()
