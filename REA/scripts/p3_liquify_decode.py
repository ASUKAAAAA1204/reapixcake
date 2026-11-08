"""P3: 通用 FlatBuffers 启发式解析器（无 schema），用于 liquify/*.bin。

用法：python p3_liquify_decode.py <bin> [--maxdepth 6]
输出：结构树（table/vtable/vector/标量），vector 打印元素数与样本值。
"""
import struct
import sys


class Buf:
    def __init__(self, d):
        self.d = d

    def u32(self, p):
        if p + 4 > len(self.d):
            return None
        return struct.unpack_from("<I", self.d, p)[0]

    def i32(self, p):
        return struct.unpack_from("<i", self.d, p)[0]

    def f32(self, p):
        return struct.unpack_from("<f", self.d, p)[0]

    def u16(self, p):
        return struct.unpack_from("<H", self.d, p)[0]


def parse_table(b, pos, depth, budget, out):
    if pos + 4 > len(b.d) or pos < 4:
        return None
    soff = b.i32(pos)
    vt = pos - soff
    if not (0 < vt <= len(b.d) - 4):
        return None
    vlen = b.u16(vt)
    olen = b.u16(vt + 2)
    if vlen < 4 or vlen % 2 or vlen > 200 or olen > 4096:
        return None
    if vt + vlen > len(b.d):
        return None
    fields = []
    for i in range(4, vlen, 2):
        off = b.u16(vt + i)
        if off == 0:
            continue
        fp = pos + off
        if fp + 4 > len(b.d):
            continue
        fields.append((i // 2 - 1, off, fp))
    return {"pos": pos, "vt": vt, "vlen": vlen, "olen": olen, "fields": fields}


def describe_vec(b, fp, depth, budget, out):
    """field 值按大端相对偏移解释为 vector"""
    off = b.u32(fp)
    if off is None or off == 0 or off > len(b.d):
        return None
    vp = fp + off
    if vp + 4 > len(b.d):
        return None
    cnt = b.u32(vp)
    if cnt == 0 or cnt > 200000:
        return None
    remain = len(b.d) - vp - 4
    out.append("%svec @%d count=%d remain=%d" % ("  " * depth, vp, cnt, remain))
    # 尝试元素解释：float / int32 / 嵌套 table
    best = None
    for es in (4, 8, 12, 16, 20, 24, 32):
        if cnt * es > remain + 8:
            continue
        if remain % es == 0 and (remain - cnt * es) < es * 2:
            best = es
            break
    if best:
        start = vp + 4
        out.append("%s  stride=%d -> 元素整块对齐" % ("  " * depth, best))
        n = min(cnt, 6)
        for k in range(n):
            p = start + k * best
            vals = [b.f32(p + 4 * j) for j in range(min(best, 16) // 4)]
            out.append("%s  [%d] %s" % ("  " * depth, k, " ".join("%.4g" % v for v in vals)))
        return {"kind": "vec", "count": cnt, "stride": best, "pos": vp}
    return {"kind": "vec", "count": cnt, "stride": None, "pos": vp}


def walk(b, root, depth=0, maxdepth=5, out=None):
    if out is None:
        out = []
    if depth > maxdepth:
        return out
    t = parse_table(b, root, depth, maxdepth, out)
    if not t:
        out.append("%s不是合法 table @%d" % ("  " * depth, root))
        return out
    out.append("%stable @%d (vtable@%d vlen=%d objlen=%d fields=%d)"
               % ("  " * depth, root, t["vt"], t["vlen"], t["olen"], len(t["fields"])))
    for idx, off, fp in t["fields"]:
        f32 = b.f32(fp)
        v = b.u32(fp)
        note = ""
        if abs(f32) > 1e-9 and abs(f32) < 1e9:
            note = " f32=%.5g" % f32
        out.append("%sfield#%d off=%d @%d u32=%d%s" % ("  " * depth, idx, off, fp, v, note))
        vec = describe_vec(b, fp, depth + 1, maxdepth, out)
        if vec is None:
            # 尝试作为子 table
            sub = parse_table(b, fp + b.i32(fp) if abs(b.i32(fp)) < len(b.d) else fp, depth + 1, maxdepth, out)
            if sub and sub["vlen"] < 200:
                walk(b, sub["pos"], depth + 1, maxdepth, out)
    return out


def main():
    path = sys.argv[1]
    maxdepth = int(sys.argv[sys.argv.index("--maxdepth") + 1]) if "--maxdepth" in sys.argv else 5
    d = open(path, "rb").read()
    b = Buf(d)
    print("size", len(d))
    root = struct.unpack_from("<I", d, 0)[0]
    print("root offset", root)
    for line in walk(b, root, 0, maxdepth)[:120]:
        print(line)


if __name__ == "__main__":
    main()
