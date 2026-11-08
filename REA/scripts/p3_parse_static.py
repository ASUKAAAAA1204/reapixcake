"""P2：解析 `FbsAIGCResponseHandlerBase::handleResponseParse` 的调用面。

输入：pixcake.exe（imagebase 0x140000000，函数 RVA 0x491c382，长度 4561 B）
输出：exports/p3-parse-static.json —— 每条 call 的目标（模块内 RVA / IAT 导入名）

用法：
  python p3_parse_static.py
"""
import json
import os

import capstone
import pefile

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
OUT = r"D:\programss\REA\REA\exports\p3-parse-static.json"
FUNC_RVA = 0x491c382
FUNC_SIZE = 4561


def build_iat(pe):
    iat = {}
    pe.parse_data_directories(
        directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]]
    )
    for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        dll = entry.dll.decode("utf-8", "replace")
        for imp in entry.imports:
            if imp.name and imp.address:
                iat[imp.address] = "%s!%s" % (dll, imp.name.decode("utf-8", "replace"))
    return iat


def section_of(pe, va):
    for s in pe.sections:
        start = pe.OPTIONAL_HEADER.ImageBase + s.VirtualAddress
        end = start + max(s.Misc_VirtualSize, s.SizeOfRawData)
        if start <= va < end:
            return s.Name.decode("utf-8", "replace").strip("\x00")
    return None


def main():
    pe = pefile.PE(EXE, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    iat = build_iat(pe)
    with open(EXE, "rb") as f:
        data = f.read()
    # RVA -> 文件偏移
    def rva2off(rva):
        for s in pe.sections:
            if s.VirtualAddress <= rva < s.VirtualAddress + max(s.Misc_VirtualSize, s.SizeOfRawData):
                return s.PointerToRawData + (rva - s.VirtualAddress)
        return None

    off = rva2off(FUNC_RVA)
    code = data[off:off + FUNC_SIZE]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = False
    calls = []
    strings = []
    for insn in md.disasm(code, base + FUNC_RVA):
        if insn.mnemonic == "lea" and "rip" in insn.op_str:
            body = insn.op_str.split("[rip")[1].split("]")[0].strip()
            sign = -1 if body.startswith("-") else 1
            try:
                disp = int(body.lstrip("+-").strip(), 16) * sign
            except ValueError:
                continue
            va = insn.address + insn.size + disp
            off2 = rva2off(va - base)
            if off2 is None:
                continue
            chunk = data[off2:off2 + 64]
            txt = bytes(b for b in chunk if 32 <= b < 127).decode("latin1", "ignore")
            if len(txt) >= 6 and chunk[:1].isascii():
                strings.append({"rva": hex(va - base), "s": txt.split("\x00")[0][:48]})
        if insn.mnemonic != "call":
            continue
        op = insn.op_str
        rec = {"va": hex(insn.address), "rva": hex(insn.address - base), "op": op}
        if op.startswith("qword ptr [rip"):
            body = op.split("[rip")[1].split("]")[0].strip()
            sign = -1 if body.startswith("-") else 1
            disp = int(body.lstrip("+-").strip(), 16) * sign
            slot = insn.address + insn.size + disp
            rec["iat_slot"] = hex(slot)
            rec["target"] = iat.get(slot, "<indirect>")
            so = rva2off(slot - base)
            if so is not None:
                q = int.from_bytes(data[so:so + 8], "little")
                rec["slot_qword"] = hex(q)
                if 0x10000 <= q < 0x8000000:
                    rec["slot_target_rva"] = hex(q)
                    rec["section"] = section_of(pe, base + q)
        else:
            try:
                target = int(op, 16)
            except ValueError:
                rec["target"] = op
                calls.append(rec)
                continue
            rec["target_rva"] = hex(target - base)
            rec["section"] = section_of(pe, target)
            rec["target"] = iat.get(target, rec["target_rva"])
        calls.append(rec)

    out = {
        "exe": EXE,
        "image_base": hex(base),
        "function_rva": hex(FUNC_RVA),
        "function_size": FUNC_SIZE,
        "call_count": len(calls),
        "import_hits": [c for c in calls if "!" in str(c.get("target", ""))],
        "internal_calls": [c for c in calls if c.get("target_rva") and c.get("section")],
        "strings": strings,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("calls=%d import_hits=%d internal=%d -> %s" % (
        len(calls), len(out["import_hits"]), len(out["internal_calls"]), OUT))
    for c in out["import_hits"]:
        print(" ", c["rva"], c.get("target"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
