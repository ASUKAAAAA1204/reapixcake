"""P3: 在 pix-worker.exe 中做 RIP-相对 LEA 交叉引用（静态只读）。

用于定位引用指定字符串的代码（如 ByteBuffer / zstd / LookupModelPath 日志点），
输出引用指令的 RVA，并给出附近 0x40 字节的反汇编与 call 目标，便于选择挂钩点。
"""
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

BIN = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
TARGETS_STR = [
    b"ByteBuffer: using RawBuffer",
    b"zstd decompress error",
    b"zstd decode error",
    b"[AIModel] LookupModelPath: external model file not exists",
    b"appendModel: model not found",
    b"../../../Resources/pixcook",
    b"no such engine",
    b"PackageModelMap",
]

data = open(BIN, "rb").read()
pe = pefile.PE(BIN, fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase


def sec_of(off):
    for s in pe.sections:
        pr = s.PointerToRawData
        rs = s.SizeOfRawData
        if pr <= off < pr + rs:
            return s, s.VirtualAddress + (off - pr)
    return None, None


# 字符串 RVA
str_rva = {}
for t in TARGETS_STR:
    i = data.find(t)
    s, rva = sec_of(i)
    str_rva[rva] = t
    print("str %-55r file=%08x rva=%s" % (t, i, hex(rva) if rva else "-"))

text = pe.sections[0]
tstart, tsize = text.PointerToRawData, text.SizeOfRawData
texva = text.VirtualAddress
md = Cs(CS_ARCH_X86, CS_MODE_64)

print("scanning .text ...")
hits = {}
i = tstart
end = tstart + tsize
while i < end - 7:
    b = data[i]
    if b in (0x48, 0x4C):
        m = data[i + 1]
        # 48 8d /r  (mod=00, rm=101) => 0x05 | 0x0d | 0x15 | 0x1d | 0x25 | 0x2d | 0x35 | 0x3d
        if m == 0x8D and data[i + 2] in (0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D):
            disp = int.from_bytes(data[i + 3:i + 7], "little", signed=True)
            instr_rva = texva + (i - tstart)
            tgt = instr_rva + 7 + disp
            if tgt in str_rva:
                hits.setdefault(tgt, []).append(instr_rva)
            i += 7
            continue
    i += 1

for tgt, vas in hits.items():
    print("=" * 90)
    print("STR", str_rva[tgt][:50], "rva", hex(tgt), "xrefs", [hex(v) for v in vas])
    for v in vas[:3]:
        off = tstart + (v - texva)
        chunk = data[off - 0x40:off + 0x20]
        for ins in md.disasm(chunk, v - 0x40):
            print("   %08x  %-28s %s %s" % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
