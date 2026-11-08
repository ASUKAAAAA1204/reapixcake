"""P2-4：继续沿 effect.json 读取链反汇编，解析 rip 相对字符串与 IAT 调用。
目标：定位解密函数（读取整文件后由 0xe7c580 构造对象，需看它后续调用 0xb61490 / 0x2c7470 是否是解析/解密）。"""
import pefile, capstone, re

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
OUT = r"D:\programss\REA\REA\exports\p2-disasm-chain.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

pe = pefile.PE(EXE, fast_load=True)
pe.parse_data_directories(directories=[
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
    pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
imgbase = pe.OPTIONAL_HEADER.ImageBase
data = open(EXE, "rb").read()
size_of_image = pe.OPTIONAL_HEADER.SizeOfImage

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
md.detail = True

def rva2off(rva):
    return pe.get_offset_from_rva(rva)

def read_str_va(va, maxlen=96):
    """按 VA 尝试读取 ASCII / UTF-16 / 指针表，返回描述。"""
    try:
        off = pe.get_offset_from_rva(va - imgbase)
    except Exception:
        return None
    if off is None or off < 0 or off >= len(data):
        return None
    chunk = data[off: off + maxlen]
    # ASCII
    m = re.match(rb"[ -~]{4,}", chunk)
    if m and len(m.group(0)) >= 4:
        return "ASCII: " + m.group(0).decode(errors="replace")
    # UTF-16LE
    m = re.match(rb"(?:[ -~]\x00){4,}", chunk)
    if m:
        return "UTF16: " + m.group(0).decode("utf-16le", errors="replace")
    return None

def disasm(rva, nbytes, label):
    off = rva2off(rva)
    win = data[off: off + nbytes]
    P(f"\n===== {label}  RVA=0x{rva:x} (VA=0x{imgbase+rva:x}) =====")
    for ins in md.disasm(win, imgbase + rva):
        extra = ""
        # call [rip+x] -> IAT
        if ins.mnemonic == "call":
            if "rip + " in ins.op_str and "[" in ins.op_str:
                try:
                    disp = int(ins.op_str.split("rip + ")[1].rstrip("]"), 16)
                    tgt = ins.address + ins.size + disp
                    if tgt in iat:
                        extra = "   ; " + iat[tgt]
                    elif tgt < 0x140000000 or tgt > imgbase + size_of_image:
                        extra = f"   ; [IND out-of-image 0x{tgt:x}]"
                except Exception:
                    pass
            elif ins.op_str.startswith("0x"):
                try:
                    tgt = int(ins.op_str, 16) - imgbase
                    extra = f"   ; sub_0x{tgt:x}"
                except Exception:
                    pass
        # lea/mov rip-relative
        if "rip + " in ins.op_str:
            try:
                disp = int(ins.op_str.split("rip + ")[1].rstrip("]"), 16)
                tgt = ins.address + ins.size + disp
                s = read_str_va(tgt)
                if s:
                    extra = "   ; \"" + s + '"'
                else:
                    extra = f"   ; ->0x{tgt:x}"
            except Exception:
                pass
        P(f"    0x{ins.address:x}: {ins.mnemonic} {ins.op_str}{extra}")

# 1) 0xe7c580 完整函数（读取文件后构造对象）
disasm(0xe7c580, 0x380, "调用者C函数 0xe7c580（读文件并构造对象）")
# 2) 0xb61490
disasm(0xb61490, 0x200, "被调 0xb61490")
# 3) 0x2c7470
disasm(0x2c7470, 0x240, "被调 0x2c7470（疑似 JSON 解析/解密）")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {OUT}")
