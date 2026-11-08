"""Disassemble the function that contains a given file offset.

Resolves RIP-relative string references and IAT call targets so the AIGC/.fbs
decode routine can be read without a debugger.

Usage: python p3_fbs_disasm.py <exe> <file_offset_hex> [max_insns]
"""
import struct
import sys

import capstone
import pefile


def sec_of(pe, rva):
    for s in pe.sections:
        if s.VirtualAddress <= rva < s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData):
            return s
    return None


def rva_to_off(pe, rva):
    s = sec_of(pe, rva)
    if not s:
        return None
    return s.PointerToRawData + (rva - s.VirtualAddress)


def read_str(pe, raw, va):
    rva = va - pe.OPTIONAL_HEADER.ImageBase
    s = sec_of(pe, rva)
    if not s:
        return None
    off = s.PointerToRawData + (rva - s.VirtualAddress)
    chunk = raw[off:off + 160]
    if not chunk:
        return None
    txt = []
    for b in chunk:
        if 32 <= b < 127:
            txt.append(chr(b))
        else:
            break
    return "".join(txt) if len(txt) >= 4 else None


def pdata_func(pe, rva):
    for entry in getattr(pe, "DIRECTORY_ENTRY_EXCEPTION", []):
        b = entry.struct.BeginAddress
        e = entry.struct.EndAddress
        if b <= rva < e:
            return b, e
    return None


def iat_names(pe):
    names = {}
    try:
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            for imp in entry.imports:
                if imp.address and imp.name:
                    names[imp.address - pe.OPTIONAL_HEADER.ImageBase] = imp.name.decode(errors="ignore")
    except Exception:
        pass
    return names


def main(path, foff, limit):
    pe = pefile.PE(path)
    raw = open(path, "rb").read()
    va = None
    for s in pe.sections:
        if s.PointerToRawData <= foff < s.PointerToRawData + s.SizeOfRawData:
            va = pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress + (foff - s.PointerToRawData)
    rva = va - pe.OPTIONAL_HEADER.ImageBase
    print(f"file={foff:#x} va={va:#x}")
    rng = pdata_func(pe, rva)
    if rng:
        print(f"pdata function rva={rng[0]:#x}..{rng[1]:#x} va={pe.OPTIONAL_HEADER.ImageBase + rng[0]:#x}"
              f" size={rng[1] - rng[0]}")
        start = rng[0]
    else:
        print("no pdata entry; starting 0x200 bytes before")
        start = max(0, rva - 0x200)
    iat = iat_names(pe)
    off = rva_to_off(pe, start)
    code = raw[off:off + 0x20000]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    base = pe.OPTIONAL_HEADER.ImageBase + start
    n = 0
    for ins in md.disasm(code, base):
        extra = ""
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                tgt = ins.address + ins.size + op.mem.disp
                s = read_str(pe, raw, tgt)
                if s:
                    extra += f'  ; "{s[:70]}"'
                else:
                    trva = tgt - pe.OPTIONAL_HEADER.ImageBase
                    if trva in iat:
                        extra += f"  ; IAT:{iat[trva]}"
        if ins.mnemonic == "call" and ins.operands and ins.operands[0].type == capstone.x86.X86_OP_MEM:
            op = ins.operands[0]
            if op.mem.base == capstone.x86.X86_REG_RIP:
                tgt = ins.address + ins.size + op.mem.disp
                trva = tgt - pe.OPTIONAL_HEADER.ImageBase
                if trva in iat:
                    extra += f"  ; CALL:{iat[trva]}"
        print(f"  {ins.address:#012x}  {ins.mnemonic:8s} {ins.op_str}{extra}")
        n += 1
        if n >= limit:
            break


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]) if len(sys.argv) > 3 else 400)
