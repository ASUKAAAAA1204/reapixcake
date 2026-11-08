"""P3: 在 pix-worker.exe 中定位 pixcook 相关常量与字符串（静态只读）。

重点：
  1. 已知头部解密密钥 ASCII "97d121dc" 的落点及其邻域（可能还有其它密钥/表）；
  2. "ustar" / "0000644" / "zstd decompress error" / "PixCook" 等字符串的偏移，
     便于后续 PE 节映射与 capstone xref。
"""
import pefile

BIN = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
TOKENS = [b"97d121dc", b"ustar", b"0000644", b"zstd decompress error",
          b"PixCook", b"pixcook", b"zstd decode error", b"appendModel"]

data = open(BIN, "rb").read()
pe = pefile.PE(BIN, fast_load=True)
secs = [(s.Name.rstrip(b"\x00").decode(), s.VirtualAddress, s.PointerToRawData,
         s.Misc_VirtualSize, s.SizeOfRawData) for s in pe.sections]
print("image_base", hex(pe.OPTIONAL_HEADER.ImageBase))
print("sections", [(n, hex(va), hex(pr), hex(vs), hex(rs)) for n, va, pr, vs, rs in secs])


def file_to_rva(off):
    for n, va, pr, vs, rs in secs:
        if pr <= off < pr + rs:
            return va + (off - pr), n
    return None, None


def show(t, ctx=128, limit=3):
    print("=" * 90)
    print("token", t, "count", data.count(t))
    pos = 0
    shown = 0
    while shown < limit:
        i = data.find(t, pos)
        if i < 0:
            break
        rva, sec = file_to_rva(i)
        a = max(0, i - ctx)
        seg = data[a:i + ctx * 2]
        asc = "".join(chr(c) if 32 <= c < 127 else "." for c in seg)
        print(" off=%08x rva=%s sec=%s" % (i, hex(rva) if rva else "-", sec))
        print("   hex:", data[i - 16:i + 48].hex())
        print("   asc:", "".join(chr(c) if 32 <= c < 127 else "." for c in data[i - 16:i + 48]))
        print("   ctx:", asc[:260])
        pos = i + 1
        shown += 1


for t in TOKENS:
    show(t)

# "97d121dc" 邻域做成 8 字节一行的常量表视图
i = data.find(b"97d121dc")
if i >= 0:
    print("=" * 90)
    print("neighborhood of key table @ file %08x" % i)
    for k in range(i - 256, i + 256, 8):
        if k < 0:
            continue
        chunk = data[k:k + 8]
        print("  %08x  %s  %s" % (k, chunk.hex(), "".join(chr(c) if 32 <= c < 127 else "." for c in chunk)))
