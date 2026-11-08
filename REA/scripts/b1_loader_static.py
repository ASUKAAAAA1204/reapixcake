"""B1 离线补证：判断 PixMemory 加载函数 0x8c6ae80 是否位于 pixcook/ts_resources 资源链路。

做法（只读 pix-worker.exe）：
1. 在 .text 中找所有指向 0x8c6ae80 的直接 call / RIP 相对取址，得到调用方函数集合；
2. 对每个调用方函数反汇编，解析其中的 RIP 相对字符串引用；
3. 全量搜索 pixcook / ts_resources / .pixf / PixMemory 相关字符串，定位引用它们的函数；
4. 求交集：是否有函数同时“引用资源路径字符串”和“调用 PixMemory 加载器”。

产物：exports/b1-loader-static.json
用法：python b1_loader_static.py
"""
import json

import capstone
import pefile

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
OUT = r"D:\programss\REA\REA\exports\b1-loader-static.json"

TARGETS = {0x8C6AE80: "loader_8c6ae80"}
KEYWORDS = ["pixcook", "ts_resources", ".pixf", "PixMemory", "Resources/", "resource"]

pe = pefile.PE(PE, fast_load=True)
pe.parse_data_directories()
raw = open(PE, "rb").read()
text = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".text"][0]
tbuf = text.get_data()
tbase = text.VirtualAddress
tend = tbase + len(tbuf)

md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = True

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


def rva_bytes(rva, n=64):
    try:
        off = pe.get_offset_from_rva(rva)
        return raw[off:off + n]
    except Exception:
        return b""


def ascii_at(rva, minlen=4):
    b = rva_bytes(rva, 96)
    out = bytearray()
    for c in b:
        if 0x20 <= c < 0x7F:
            out.append(c)
        else:
            break
    s = out.decode("utf-8", "ignore")
    return s if len(s) >= minlen else None


def utf16_at(rva, minlen=4):
    b = rva_bytes(rva, 192)
    chars = []
    for i in range(0, len(b) - 1, 2):
        v = int.from_bytes(b[i:i + 2], "little")
        if 0x20 <= v < 0x7F:
            chars.append(chr(v))
        else:
            break
    s = "".join(chars)
    return s if len(s) >= minlen else None


# ---- 1. 指向 loader 的直接引用 ----
CALL_OPS = {0xE8}
RIP_MODRM = {0x05, 0x0D, 0x15, 0x1D, 0x25, 0x2D, 0x35, 0x3D}

refs_to_loader = []
i = 0
n = len(tbuf)
while i < n - 7:
    # call rel32
    if tbuf[i] == 0xE8:
        disp = int.from_bytes(tbuf[i + 1:i + 5], "little", signed=True)
        tgt = tbase + i + 5 + disp
        if tgt in TARGETS:
            refs_to_loader.append({"ref_rva": tbase + i, "kind": "call", "target": hex(tgt)})
            i += 5
            continue
    # 48-4F 8D/8B rip-relative
    if 0x48 <= tbuf[i] <= 0x4F and tbuf[i + 1] in (0x8D, 0x8B) and tbuf[i + 2] in RIP_MODRM:
        disp = int.from_bytes(tbuf[i + 3:i + 7], "little", signed=True)
        tgt = tbase + i + 7 + disp
        if tgt in TARGETS:
            refs_to_loader.append({"ref_rva": tbase + i, "kind": "lea/mov", "target": hex(tgt)})
            i += 7
            continue
    i += 1

callers = {}
for r in refs_to_loader:
    f = func_of(r["ref_rva"])
    r["func"] = [hex(f[0]), hex(f[1])] if f else None
    if f:
        callers[f[0]] = f


# ---- 2. 字符串引用扫描 ----
def rip_string_refs(start, end):
    """反汇编函数，收集 RIP 相对字符串引用。"""
    off = pe.get_offset_from_rva(start)
    code = raw[off:off + min(end - start, 0x1000)]
    out = []
    for ins in md.disasm(code, start):
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                tgt = ins.address + ins.size + op.mem.disp
                s = ascii_at(tgt) or utf16_at(tgt)
                if s:
                    out.append({"insn": f"{ins.address:x}: {ins.mnemonic} {ins.op_str}",
                                "str_rva": hex(tgt), "text": s[:160]})
        if ins.address + ins.size >= end:
            break
    return out


# 关键词字符串 RVA：扫描整个 .text + .rdata + .data 的 ASCII/UTF-16
strings = {}
for sec in pe.sections:
    name = sec.Name.rstrip(b"\x00").decode("latin1")
    data = sec.get_data()
    base = sec.VirtualAddress
    low = data.lower()
    for kw in KEYWORDS:
        k = kw.encode("ascii").lower()
        pos = low.find(k)
        while pos != -1:
            if pos >= 2 and 0x20 <= data[pos - 1] < 0x7F:
                pos = low.find(k, pos + 1)
                continue
            strings.setdefault(kw, []).append({"sec": name, "str_rva": hex(base + pos)})
            pos = low.find(k, pos + 1)

kw_rvas = set()
for kw, items in strings.items():
    for it in items:
        kw_rvas.add(int(it["str_rva"], 16))

kw_ref_funcs = {}
kw_refs = []
i = 0
while i < n - 7:
    if 0x48 <= tbuf[i] <= 0x4F and tbuf[i + 1] in (0x8D, 0x8B) and tbuf[i + 2] in RIP_MODRM:
        disp = int.from_bytes(tbuf[i + 3:i + 7], "little", signed=True)
        tgt = tbase + i + 7 + disp
        if tgt in kw_rvas:
            s = ascii_at(tgt) or utf16_at(tgt) or ""
            f = func_of(tbase + i)
            kw_refs.append({"ref_rva": hex(tbase + i), "str_rva": hex(tgt), "text": s[:120],
                            "func": hex(f[0]) if f else None})
            if f:
                kw_ref_funcs.setdefault(f[0], []).append(s[:120])
        i += 7
        continue
    i += 1

# ---- 3. 调用方函数内字符串 ----
caller_strings = {}
for start, (b, e) in callers.items():
    caller_strings[hex(start)] = rip_string_refs(b, e)

overlap = sorted(set(callers) & set(kw_ref_funcs))

out = {
    "pe": PE,
    "loader_candidates": {hex(k): v for k, v in TARGETS.items()},
    "refs_to_loader": refs_to_loader,
    "caller_funcs": [hex(x) for x in sorted(callers)],
    "caller_strings": caller_strings,
    "keyword_strings": strings,
    "keyword_ref_funcs": {hex(k): v for k, v in kw_ref_funcs.items()},
    "overlap_funcs": [hex(x) for x in overlap],
    "summary": {
        "loader_ref_count": len(refs_to_loader),
        "caller_func_count": len(callers),
        "keyword_ref_func_count": len(kw_ref_funcs),
        "overlap_func_count": len(overlap),
    },
}

with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=1)

print(json.dumps(out["summary"], ensure_ascii=False, indent=1))
print("callers:", out["caller_funcs"])
print("overlap:", out["overlap_funcs"])
print("->", OUT)
