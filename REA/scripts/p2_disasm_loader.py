"""P2-4：反汇编 effect.json 读取调用链上的关键函数（0xb6a678 / 0xb669c8 / 0xe7c5b2），
并将 call [rip+x] 解析为导入函数名，定位解密调用。"""
import pefile, capstone, os

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
OUT = r"D:\programss\REA\REA\exports\p2-disasm-loader.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

pe = pefile.PE(EXE, fast_load=True)
pe.parse_data_directories(directories=[
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
imgbase = pe.OPTIONAL_HEADER.ImageBase
data = open(EXE, "rb").read()

# IAT 名称表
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
P(f"[IAT] {len(iat)} 项")

md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)

def rva2off(rva):
    return pe.get_offset_from_rva(rva)

def disasm(rva, back=0x180, fwd=0x100, label=""):
    start_rva = max(0, rva - back)
    off = rva2off(start_rva)
    win = data[off: off + back + fwd]
    P(f"\n===== {label}  RVA=0x{rva:x} =====")
    prev = None
    for ins in md.disasm(win, imgbase + start_rva):
        mark = " <== " if ins.address in (imgbase + rva,) else "     "
        extra = ""
        if ins.mnemonic == "call" and "rip" in ins.op_str:
            try:
                disp = int(ins.op_str.split("rip + ")[1].rstrip("]"), 16)
                tgt = ins.address + ins.size + disp
                if tgt in iat:
                    extra = "   ; " + iat[tgt]
            except Exception:
                pass
        P(f"{mark}0x{ins.address:x}: {ins.mnemonic} {ins.op_str}{extra}")

for rva, note in [(0xb6a678, "ReadFile 返回点(内层读取函数)"),
                  (0xb669c8, "上层调用者B"),
                  (0xe7c5b2, "上层调用者C")]:
    disasm(rva, back=0x120, fwd=0x90, label=f"{note}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
