"""P6: 定位 libPixCookNative.so 中 'ts_resources' 字符串的引用点与所在函数。

方法：字符串 file_off -> VA；扫描 exec 段 ADRP+ADD 组合命中该 VA；反汇编引用点前后，
看加载器如何消费该路径与资源缓冲（步长 / 记录数 / 传给哪个 native 接口）。
产物 exports/p6-so-ts-ref.json。
"""
import json
from elftools.elf.elffile import ELFFile
import capstone

SO = r"D:\programss\REA\REA\artifacts\android\libPixCookNative.so"
EXP = r"D:\programss\REA\REA\exports\p6-so-ts-ref.json"
TARGET = b"ts_resources"

data = open(SO, "rb").read()
elf = ELFFile(open(SO, "rb"))
segs = []
for s in elf.iter_sections():
    if s["sh_type"] == "SHT_PROGBITS" and s["sh_size"] > 0:
        segs.append((s["sh_offset"], s["sh_offset"] + s["sh_size"], s["sh_addr"], s.name))


def off2va(off):
    for a, b, va, n in segs:
        if a <= off < b:
            return va + (off - a), n
    return None, None


def va2off(va):
    for a, b, base, n in segs:
        if base <= va < base + (b - a):
            return a + (va - base), n
    return None, None


str_hits = []
i = 0
while True:
    j = data.find(TARGET, i)
    if j < 0:
        break
    va, sec = off2va(j)
    str_hits.append({"off": j, "va": va, "sec": sec})
    i = j + 1

print("string hits:", [(hex(h["off"]), hex(h["va"]) if h["va"] else None, h["sec"]) for h in str_hits])

addrs = {h["va"] for h in str_hits if h["va"]}
refs = []
texts = []
for s in elf.iter_sections():
    if not (s["sh_flags"] & 0x4 and s["sh_type"] == "SHT_PROGBITS" and s["sh_size"] > 0x1000):
        continue
    texts.append((s.name, s["sh_addr"], s["sh_size"]))
    off, size, base = s["sh_offset"], s["sh_size"], s["sh_addr"]
    buf = data[off:off + size]
    for k in range(0, len(buf) - 8, 4):
        w = int.from_bytes(buf[k:k + 4], "little")
        if (w & 0x9F000000) != 0x90000000:
            continue
        rd = w & 0x1F
        immlo = (w >> 29) & 3
        immhi = (w >> 5) & 0x7FFFF
        imm = (immhi << 2) | immlo
        if imm & (1 << 20):
            imm -= 1 << 21
        pc = base + k
        page = (pc & ~0xFFF) + (imm << 12)
        nw = int.from_bytes(buf[k + 4:k + 8], "little")
        if (nw & 0x7F800000) not in (0x11000000, 0x91000000):
            continue
        rn = (nw >> 5) & 0x1F
        if rn != rd:
            continue
        sh = (nw >> 22) & 1
        imm12 = (nw >> 10) & 0xFFF
        tgt = page + (imm12 << (12 if sh else 0))
        if tgt in addrs:
            refs.append({"ref_va": pc, "target_va": tgt, "sec": s.name})

print("exec sections:", [(n, hex(a), hex(sz)) for n, a, sz in texts])
print("refs:", [(hex(r["ref_va"]), r["sec"]) for r in refs])

# 反汇编每个引用点前 0x60、后 0x180
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
dis = []
for r in refs:
    start = r["ref_va"] - 0x60
    off, sec = va2off(start)
    if off is None:
        continue
    buf = data[off:off + 0x1E0]
    lines = []
    for ins in md.disasm(buf, start):
        lines.append(f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}")
        if ins.address > r["ref_va"] + 0x160:
            break
    dis.append({"ref_va": r["ref_va"], "sec": r["sec"], "lines": lines})

json.dump({"string_hits": str_hits, "refs": refs, "disasm": dis},
          open(EXP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("->", EXP)
for d in dis:
    print("\n== ref", hex(d["ref_va"]), d["sec"])
    print("\n".join(d["lines"]))
