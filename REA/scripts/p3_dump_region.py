# -*- coding: utf-8 -*-
"""从 minidump 中按虚拟地址导出内存区段，并统计 MNN 算子名，判定是否为模型明文。

用法: python p3_dump_region.py <dump> <hex_addr> [radius_MB]
"""
import math
import struct
import sys
from collections import Counter

TOKENS = [b"MNN", b"Convolution", b"ConvolutionDepthwise", b"BinaryOp", b"ReLU", b"ReLU6",
          b"Raster", b"Interp", b"Pool", b"Softmax", b"Reshape", b"Concat", b"Split",
          b"Blob", b"Backend", b"CPUBackend", b"Tensor", b"Net", b"OpType", b"qoir"]


def streams(path):
    with open(path, "rb") as f:
        hdr = f.read(32)
        sig, ver, nstreams, dir_rva = struct.unpack_from("<IIII", hdr, 0)
        assert sig == 0x504D444D
        f.seek(dir_rva)
        idx = [struct.unpack("<III", f.read(12)) for _ in range(nstreams)]
        for typ, size, rva in idx:
            if typ != 9:
                continue
            f.seek(rva)
            n, base = struct.unpack("<QQ", f.read(16))
            locs = [struct.unpack("<QQ", f.read(16)) for _ in range(n)]
            cum = 0
            for start, length in locs:
                yield start, base + cum, length
                cum += length


def ent(b):
    if not b:
        return 0
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 2)


def main():
    path, addr, radius = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]) << 20
    with open(path, "rb") as f:
        for start, off, length in streams(path):
            if start <= addr < start + length:
                print("range start=%x len=%.1fMB fileoff=%x" % (start, length / 1048576, off))
                lo = max(start, addr - radius)
                hi = min(start + length, addr + radius)
                f.seek(off + (lo - start))
                buf = f.read(hi - lo)
                outp = r"D:\programss\REA\REA\exports\p3-models\mem\region-%x.bin" % addr
                open(outp, "wb").write(buf)
                print("exported %d bytes -> %s" % (len(buf), outp))
                print("window entropies (64KB):",
                      [ent(buf[i:i + 65536]) for i in range(0, min(len(buf), 1 << 20), 65536)][:16])
                for t in TOKENS:
                    c = buf.count(t)
                    if c:
                        print("  %-20s %d" % (t.decode(), c))
                i = buf.find(b"MNN")
                while i >= 0:
                    seg = buf[max(0, i - 32):i + 64]
                    print("  MNN@%x len=%d %s" % (lo + i - max(0, i - 32), len(buf),
                                                  "".join(chr(x) if 32 <= x < 127 else "." for x in seg)))
                    i = buf.find(b"MNN", i + 1)
                return
    print("address not found in dump")


if __name__ == "__main__":
    main()
