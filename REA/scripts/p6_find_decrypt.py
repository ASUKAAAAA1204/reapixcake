"""P6: 静态定位 pix-worker.exe 中 PixMemoryDecryptInplace / PixMemoryEncryptOrDecrypt 的实现。

方法：
1. 在原始文件里找目标字符串，换算 RVA；
2. 在 .text 段扫描 `REX.W + 8D /r` 的 RIP 相对 LEA，计算目标地址，命中字符串 RVA 即为引用点；
3. 用 .pdata (ExceptionDirectory) 把引用点映射到函数起点；
4. 反汇编函数体。
"""
import pefile, capstone, re, sys, json

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
OUT = r"D:\programss\REA\REA\exports\p6-crypto-locate.json"

TARGETS = [
    b"PixMemoryDecryptInplace failed",
    b"failed to PixMemoryDecryptInplace: %s",
    b"PixMemoryEncryptOrDecrypt copy size mismatch (originSize:",
    b"failed check md5: ",
]

pe = pefile.PE(PE, fast_load=True)
pe.parse_data_directories()
text = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
raw = open(PE, "rb").read()

# 1) 字符串偏移 -> RVA
str_hits = {}
for t in TARGETS:
    i = 0
    found = []
    while True:
        j = raw.find(t, i)
        if j < 0:
            break
        try:
            rva = pe.get_rva_from_offset(j)
        except Exception:
            rva = None
        found.append({"file_off": j, "rva": rva})
        i = j + 1
    str_hits[t.decode()] = found[:6]
print("string hits:", json.dumps(str_hits, ensure_ascii=False))

# 2) 扫描 lea rip 相对
text_data = text.get_data()
text_rva = text.VirtualAddress
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = False

target_rvas = {h["rva"] for v in str_hits.values() for h in v if h["rva"]}
refs = []
modrm_rip = {0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D}
for m in re.finditer(b"\x48\x8d", text_data):
    pass  # 占位


def scan_lea(buf, base_rva):
    out = []
    n = len(buf)
    i = 0
    while i < n - 7:
        b0 = buf[i]
        if b0 in (0x48, 0x4C) and buf[i + 1] == 0x8D and buf[i + 2] in modrm_rip:
            disp = int.from_bytes(buf[i + 3:i + 7], "little", signed=True)
            end = base_rva + i + 7
            tgt = end + disp
            if tgt in target_rvas:
                out.append({"ref_rva": base_rva + i, "target_rva": tgt})
            i += 7
            continue
        i += 1
    return out


refs = scan_lea(text_data, text_rva)
print("refs found:", len(refs), refs[:10])

# 3) .pdata 映射
funcs = []
if hasattr(pe, "DIRECTORY_ENTRY_EXCEPTION"):
    for ent in pe.DIRECTORY_ENTRY_EXCEPTION:
        funcs.append((ent.struct.BeginAddress, ent.struct.EndAddress))
funcs.sort()


def func_of(rva):
    for b, e in funcs:
        if b <= rva < e:
            # .pdata 提供的是 RVA（相对 image base）
            return b, e
    return None


mapped = []
for r in refs:
    f = func_of(r["ref_rva"])
    mapped.append({**r, "func_start": f[0] if f else None, "func_end": f[1] if f else None})
print("mapped funcs:", mapped)

# 4) 反汇编函数体
dumps = []
seen = set()
for m in mapped:
    if not m["func_start"] or m["func_start"] in seen:
        continue
    seen.add(m["func_start"])
    start_rva, end_rva = m["func_start"], min(m["func_end"], m["func_start"] + 0x800)
    off = pe.get_offset_from_rva(start_rva)
    code = raw[off: off + (end_rva - start_rva)]
    lines = []
    for ins in md.disasm(code, start_rva):
        lines.append(f"{ins.address:08x}  {ins.mnemonic:<8} {ins.op_str}")
        if len(lines) >= 120:
            break
    dumps.append({"func_rva": hex(start_rva), "func_end": hex(end_rva), "disasm": lines})

json.dump({"strings": str_hits, "refs": mapped, "funcs": dumps},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("->", OUT)
for d in dumps:
    print("=== func", d["func_rva"], "===")
    print("\n".join(d["disasm"][:40]))
