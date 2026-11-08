"""P6: 通用反汇编窗口工具（PE）。用法: python p6_disasm.py <hex_rva> [count]"""
import pefile, capstone, sys

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
pe = pefile.PE(PE, fast_load=True)
pe.parse_data_directories()
raw = open(PE, "rb").read()
funcs = sorted((e.struct.BeginAddress, e.struct.EndAddress) for e in pe.DIRECTORY_ENTRY_EXCEPTION)


def func_of(rva):
    lo, hi = 0, len(funcs) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        b, e = funcs[mid]
        if rva < b:
            hi = mid - 1
        elif rva >= e:
            lo = mid + 1
        else:
            return b, e
    return None


rva = int(sys.argv[1], 16)
count = int(sys.argv[2]) if len(sys.argv) > 2 else 400
f = func_of(rva)
if f:
    print("func", hex(f[0]), "-", hex(f[1]), "size", f[1] - f[0])
limit = min(f[1] - rva, 0x4000) if f else 0x1000
off = pe.get_offset_from_rva(rva)
code = raw[off:off + limit]
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
for i, ins in enumerate(md.disasm(code, rva)):
    if i >= count:
        break
    print(f"{ins.address:08x}  {ins.mnemonic:<8} {ins.op_str}")
