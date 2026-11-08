"""P6: ARM64 反汇编窗口。用法: python p6_so_disasm.py <hex_va> [count]"""
import sys
import capstone

SO = r"D:\programss\REA\REA\artifacts\android\libPixCookNative.so"
data = open(SO, "rb").read()
va = int(sys.argv[1], 16)
count = int(sys.argv[2]) if len(sys.argv) > 2 else 200
off = va  # 本 so 的 .text/.rodata 均为 sh_addr == sh_offset
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
for i, ins in enumerate(md.disasm(data[off:off + count * 4 + 64], va)):
    if i >= count:
        break
    print(f"{ins.address:08x}  {ins.mnemonic:<10} {ins.op_str}")
