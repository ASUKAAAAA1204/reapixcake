"""P6: 在 libPixCookNative.so 中定位 PixMemoryDecryptInplace 的 ARM64 实现。

方法：找字符串 VA -> 扫描 .text 里的 ADRP+ADD 引用 -> 反汇编引用点所在函数。
"""
import re, json, sys
from elftools.elf.elffile import ELFFile
import capstone

SO = r"D:\programss\REA\REA\artifacts\android\libPixCookNative.so"
TARGETS = [
    b"PixMemoryDecryptInplace failed",
    b"failed to PixMemoryDecryptInplace",
    b"PixMemoryEncryptOrDecrypt copy size mismatch",
    b"failed check md5:",
]

f = open(SO, "rb")
elf = ELFFile(f)
data = open(SO, "rb").read()

# 建立 file_off -> VA 映射（仅 PROGBITS 段）
segs = []
for s in elf.iter_sections():
    if s["sh_type"] == "SHT_PROGBITS" and s["sh_size"] > 0:
        segs.append((s["sh_offset"], s["sh_offset"] + s["sh_size"], s["sh_addr"], s.name))


def off2va(off):
    for a, b, va, name in segs:
        if a <= off < b:
            return va + (off - a), name
    return None, None


str_hits = {}
addrs = set()
for t in TARGETS:
    i = 0
    found = []
    while True:
        j = data.find(t, i)
        if j < 0:
            break
        va, sec = off2va(j)
        found.append({"off": j, "va": va, "sec": sec})
        if va:
            addrs.add(va)
        i = j + 1
    str_hits[t.decode("ascii")] = found[:4]
print("strings:", json.dumps(str_hits, ensure_ascii=False, indent=1))

text_segs = [s for s in elf.iter_sections() if s["sh_flags"] & 0x4 and s["sh_type"] == "SHT_PROGBITS" and s["sh_size"] > 0x1000]
print("exec sections:", [(s.name, hex(s['sh_addr']), s['sh_size']) for s in text_segs])

md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
md.detail = True

refs = []
for s in text_segs:
    off = s["sh_offset"]
    size = s["sh_size"]
    buf = data[off:off + size]
    base = s["sh_addr"]
    # 扫描 4 字节对齐指令
    for i in range(0, len(buf) - 8, 4):
        w = int.from_bytes(buf[i:i + 4], "little")
        # ADRP: 1xx10000 ... (mask 0x9F000000 == 0x90000000)
        if (w & 0x9F000000) == 0x90000000:
            rd = w & 0x1F
            immlo = (w >> 29) & 0x3
            immhi = (w >> 5) & 0x7FFFF
            imm = (immhi << 2) | immlo
            if imm & (1 << 20):
                imm -= 1 << 21
            pc = base + i
            page = (pc & ~0xFFF) + (imm << 12)
            # 下一条指令 ADD imm12
            nw = int.from_bytes(buf[i + 4:i + 8], "little")
            if (nw & 0x7F800000) == 0x11000000 or (nw & 0x7F800000) == 0x91000000:
                rn = (nw >> 5) & 0x1F
                if rn == rd:
                    rdd = nw & 0x1F
                    sh = (nw >> 22) & 1
                    imm12 = (nw >> 10) & 0xFFF
                    target = page + (imm12 << (12 if sh else 0))
                    if target in addrs:
                        refs.append({"ref_va": pc, "target": target, "target_va": target})
print("refs:", len(refs), [hex(r["ref_va"]) for r in refs[:10]])

json.dump({"strings": str_hits, "refs": refs}, open(r"D:\programss\REA\REA\exports\p6-so-xref.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
