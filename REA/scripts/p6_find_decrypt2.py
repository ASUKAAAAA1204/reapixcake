"""P6: 扫描 .text 中所有指向目标字符串的 RIP 相对引用（48-4F 前缀全覆盖）。"""
import pefile, capstone, json

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
OUT = r"D:\programss\REA\REA\exports\p6-crypto-locate2.json"
TARGET_RVAS = {
    162944997: "PixMemoryDecryptInplace failed",
    164864280: "failed to PixMemoryDecryptInplace: %s",
}

pe = pefile.PE(PE, fast_load=True)
pe.parse_data_directories()
text = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
raw = open(PE, "rb").read()
buf = text.get_data()
base = text.VirtualAddress

modrm_rip = {0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D}
refs = []
i = 0
n = len(buf)
while i < n - 7:
    if 0x48 <= buf[i] <= 0x4F and buf[i + 1] in (0x8D, 0x8B) and buf[i + 2] in modrm_rip:
        disp = int.from_bytes(buf[i + 3:i + 7], "little", signed=True)
        tgt = base + i + 7 + disp
        if tgt in TARGET_RVAS:
            refs.append({"ref_rva": base + i, "target": TARGET_RVAS[tgt], "op": hex(buf[i + 1])})
        i += 7
        continue
    i += 1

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


out = []
for r in refs:
    f = func_of(r["ref_rva"])
    out.append({**r, "func": [hex(f[0]), hex(f[1])] if f else None})
print(json.dumps(out, ensure_ascii=False, indent=1))

md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
dumps = {}
for r in out:
    if not r["func"]:
        continue
    s = int(r["func"][0], 16)
    if s in dumps:
        continue
    e = int(r["func"][1], 16)
    off = pe.get_offset_from_rva(s)
    code = raw[off:off + min(e - s, 0x600)]
    dumps[s] = [f"{ins.address:08x}  {ins.mnemonic:<8} {ins.op_str}" for ins in md.disasm(code, s)][:150]

for s, lines in dumps.items():
    print("=== func", hex(s), "===")
    print("\n".join(lines))
json.dump({"refs": out, "funcs": {hex(k): v for k, v in dumps.items()}}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("->", OUT)
