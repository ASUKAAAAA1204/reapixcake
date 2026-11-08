"""P2-4：在 pixcake.exe / pix-worker.exe 中定位对 "effect.json" 等明文串的代码引用（RIP-relative），
并用 capstone 反汇编引用点附近，寻找读取/解密调用链。"""
import pefile, capstone, os

EXES = [r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe",
        r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"]
OUT = r"D:\programss\REA\REA\exports\p2-xref-effectjson.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

TARGETS = {b"effect.json": None, b"AgentPromptIDs": None}

def rip_refs(code, sec_va, sec_file_off, imgbase):
    """返回 [(ref_va, target_va)]，匹配 REX.W 8D/8B mod=00 rm=101 的 RIP 相对寻址。"""
    res = []
    n = len(code)
    i = 0
    while i < n - 7:
        b = code[i]
        if b in (0x48, 0x4C) and code[i+1] in (0x8D, 0x8B):
            modrm = code[i+2]
            if (modrm & 0xC7) == 0x05:          # mod=00, rm=101
                disp = int.from_bytes(code[i+3:i+7], "little", signed=True)
                ref_va = sec_va + i
                tgt = ref_va + 7 + disp
                res.append((ref_va, tgt))
                i += 7
                continue
        i += 1
    return res

for exe in EXES:
    pe = pefile.PE(exe, fast_load=True)
    imgbase = pe.OPTIONAL_HEADER.ImageBase
    P(f"\n=== {os.path.basename(exe)} imagebase=0x{imgbase:x} ===")
    # 找出字符串的 VA（UTF-8 与 UTF-16）
    data = open(exe, "rb").read()
    str_vas = []
    for t in TARGETS:
        off = data.find(t)
        if off >= 0:
            rva = pe.get_rva_from_offset(off)
            str_vas.append((t, imgbase + rva, "utf8", off))
        off16 = data.find(b"\x00".join(bytes([c]) for c in t))
        if off16 >= 0:
            rva = pe.get_rva_from_offset(off16)
            str_vas.append((t, imgbase + rva, "utf16", off16))
    for t, va, enc, off in str_vas:
        P(f"[串] {t.decode()} {enc} file=0x{off:x} VA=0x{va:x}")

    targets = {va for _, va, _, _ in str_vas}
    hits = []
    for sec in pe.sections:
        if not (sec.Characteristics & 0x20000000):   # IMAGE_SCN_MEM_EXECUTE
            continue
        code = sec.get_data()
        sv = imgbase + sec.VirtualAddress
        for ref_va, tgt in rip_refs(code, sv, sec.PointerToRawData, imgbase):
            if tgt in targets or (tgt - 6) in targets or (tgt - 0x10) in targets:
                hits.append((ref_va, tgt, sec.Name.decode().strip('\x00')))
    P(f"[xref] 命中 {len(hits)} 处")
    for ref_va, tgt, sname in hits[:40]:
        P(f"   ref VA=0x{ref_va:x} -> 0x{tgt:x} ({sname})")

    # 反汇编命中点附近
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = False
    for ref_va, tgt, sname in hits[:12]:
        off = pe.get_offset_from_rva(ref_va - imgbase)
        win = data[max(0, off - 0x60): off + 0x40]
        start_va = ref_va - min(0x60, off)
        P(f"\n[disasm] ref=0x{ref_va:x}")
        for ins in md.disasm(win, start_va):
            mark = "  <== " if ins.address == ref_va else "      "
            P(f"{mark}0x{ins.address:x}: {ins.mnemonic} {ins.op_str}")
