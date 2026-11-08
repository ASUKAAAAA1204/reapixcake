"""P2-4：反汇编 effect.json 读取链 frame3/4（0x7007ecc / 0x7007b39），找解密循环。"""
import pefile, capstone, re

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
OUT = r"D:\programss\REA\REA\exports\p2-disasm-7007.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

pe = pefile.PE(EXE, fast_load=True)
pe.parse_data_directories(directories=[
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
imgbase = pe.OPTIONAL_HEADER.ImageBase
data = open(EXE, "rb").read()

iat = {}
for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
    dll = entry.dll.decode(errors="ignore")
    for imp in entry.imports:
        if imp.address:
            iat[imp.address] = f"{dll}!{(imp.name or b'').decode(errors='ignore')}"
for entry in getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", []):
    dll = entry.dll.decode(errors="ignore")
    for imp in entry.imports:
        if imp.address:
            iat.setdefault(imp.address, f"{dll}!{(imp.name or b'').decode(errors='ignore')}")

md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

def read_str_va(va, maxlen=120):
    try:
        off = pe.get_offset_from_rva(va - imgbase)
    except Exception:
        return None
    if off is None or off < 0 or off >= len(data):
        return None
    chunk = data[off: off + maxlen]
    m = re.match(rb"[ -~]{5,}", chunk)
    if m:
        return "ASCII: " + m.group(0).decode(errors="replace")
    m = re.match(rb"(?:[ -~]\x00){5,}", chunk)
    if m:
        return "UTF16: " + m.group(0).decode("utf-16le", errors="replace")
    return None

def disasm(rva, nbytes, label):
    off = pe.get_offset_from_rva(rva)
    win = data[off: off + nbytes]
    P(f"\n===== {label}  RVA=0x{rva:x} =====")
    for ins in md.disasm(win, imgbase + rva):
        extra = ""
        if ins.mnemonic == "call":
            if "rip + " in ins.op_str and "[" in ins.op_str:
                try:
                    disp = int(ins.op_str.split("rip + ")[1].rstrip("]"), 16)
                    tgt = ins.address + ins.size + disp
                    extra = ("   ; " + iat[tgt]) if tgt in iat else f"   ; [ptr 0x{tgt:x}]"
                except Exception:
                    pass
            elif ins.op_str.startswith("0x"):
                try:
                    extra = f"   ; sub_0x{int(ins.op_str,16)-imgbase:x}"
                except Exception:
                    pass
        if "rip + " in ins.op_str:
            try:
                disp = int(ins.op_str.split("rip + ")[1].rstrip("]"), 16)
                tgt = ins.address + ins.size + disp
                s = read_str_va(tgt)
                extra = ('   ; "'+s+'"') if s else f"   ; ->0x{tgt:x}"
            except Exception:
                pass
        P(f"    0x{ins.address:x}: {ins.mnemonic} {ins.op_str}{extra}")

disasm(0x7007a80, 0x580, "frame3 上下文 0x7007ecc")
disasm(0x7008a08, 0x40, "frame4 返回点")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
