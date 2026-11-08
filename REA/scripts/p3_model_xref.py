"""P3: 定位 pix-worker.exe 中 AIModel 加载相关日志字符串的 RIP 相对引用。

目标：找到 `loadModelFromFile` / `LookupModelPath` / `loadmodelFromBuffer` 等日志的
引用函数，作为运行期 Frida hook 的候选地址，用于取解密后的模型 buffer。

做法：字符串文件偏移 -> RVA；扫 .text 中 RIP 相对 lea/mov；用 .pdata 定函数边界；
反汇编命中函数并列出其 call 目标（便于判断是否经过解密/解包）。

产物：exports/p3-model-xref.json
"""
import json
import re

import capstone
import pefile

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
OUT = r"D:\programss\REA\REA\exports\p3-model-xref.json"

STRINGS = [
    b"loadModelFromFile failed",
    b"[AIModel] LookupModelPath",
    b"loadmodelFromBuffer requires",
    b"appendModel: model not found",
    b"appendModelExternal",
    b"model not found in assets nor filesystem",
    b"CreatePerspectiveFromFbs",
]


def main():
    pe = pefile.PE(PE, fast_load=True)
    pe.parse_data_directories()
    raw = open(PE, "rb").read()

    targets = {}
    for s in STRINGS:
        off = raw.find(s)
        while off != -1:
            targets[pe.get_rva_from_offset(off)] = s.decode("latin1")
            off = raw.find(s, off + 1)

    text = [x for x in pe.sections if x.Name.rstrip(b"\x00") == b".text"][0]
    base = text.VirtualAddress
    buf = text.get_data()

    pat = re.compile(rb"[\x48-\x4f][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]")
    refs = []
    for m in pat.finditer(buf):
        i = m.start()
        if i + 7 > len(buf):
            continue
        disp = int.from_bytes(buf[i + 3:i + 7], "little", signed=True)
        tgt = base + i + 7 + disp
        if tgt in targets:
            refs.append({"ref_rva": hex(base + i), "target_rva": hex(tgt),
                         "target": targets[tgt], "op": hex(buf[i + 1])})

    funcs = sorted((e.struct.BeginAddress, e.struct.EndAddress)
                   for e in pe.DIRECTORY_ENTRY_EXCEPTION)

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

    for r in refs:
        f = func_of(int(r["ref_rva"], 16))
        r["func"] = [hex(f[0]), hex(f[1])] if f else None

    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    dumps = {}
    for r in refs:
        if not r["func"] or r["func"][0] in dumps:
            continue
        s, e = int(r["func"][0], 16), int(r["func"][1], 16)
        off = pe.get_offset_from_rva(s)
        code = raw[off:off + min(e - s, 0x1400)]
        lines, calls = [], []
        for ins in md.disasm(code, s):
            lines.append(f"{ins.address:08x}  {ins.mnemonic:<8} {ins.op_str}")
            if ins.mnemonic == "call" and ins.op_str.startswith("0x"):
                calls.append(ins.op_str)
        dumps[r["func"][0]] = {"range": [hex(s), hex(e)], "lines": lines,
                               "calls": calls}

    json.dump({"string_rvas": {hex(k): v for k, v in targets.items()},
               "refs": refs, "funcs": dumps},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("string RVAs:", {hex(k): v for k, v in targets.items()})
    print("refs:", len(refs))
    for r in refs:
        print(f"  {r['ref_rva']} -> {r['target']}  func={r['func']}")
    for s, d in dumps.items():
        print(f"=== func {s} {d['range']} {len(d['lines'])} ins, calls={len(d['calls'])} ===")
    print("->", OUT)


if __name__ == "__main__":
    main()
