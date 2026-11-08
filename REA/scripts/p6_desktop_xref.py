"""P6/A3: 桌面 pix-worker.exe 中 PixMemory* 日志字符串的 RIP 相对引用定位。

目标：找到打印 "PixMemory...Inplace failed" 的包装函数，并导出其反汇编窗口，
用于判断 key 参数的来源（全局常量 / 配置 / 字符串派生）。

产物：exports/p6-desktop-xref.json
"""
import json
import re

import capstone
import pefile

PE = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
OUT = r"D:\programss\REA\REA\exports\p6-desktop-xref.json"

STRINGS = [
    b"PixMemoryEncryptInplace failed, size=%zu",
    b"PixMemoryDecryptInplace failed",
    b"failed to PixMemoryDecryptInplace: %s",
]


def main():
    pe = pefile.PE(PE, fast_load=True)
    pe.parse_data_directories()
    raw = open(PE, "rb").read()

    # 1) 字符串文件偏移 -> RVA
    targets = {}
    for s in STRINGS:
        off = raw.find(s)
        while off != -1:
            rva = pe.get_rva_from_offset(off)
            targets[rva] = s.decode("latin1")
            off = raw.find(s, off + 1)

    text = [x for x in pe.sections if x.Name.rstrip(b"\x00") == b".text"][0]
    base = text.VirtualAddress
    buf = text.get_data()

    # 2) 扫描 .text 中的 RIP 相对 lea/mov
    pat = re.compile(rb"[\x48-\x4f][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]")
    refs = []
    for m in pat.finditer(buf):
        i = m.start()
        if i + 7 > len(buf):
            continue
        disp = int.from_bytes(buf[i + 3:i + 7], "little", signed=True)
        tgt = base + i + 7 + disp
        if tgt in targets:
            refs.append({"ref_rva": base + i, "target_rva": tgt,
                         "target": targets[tgt], "op": hex(buf[i + 1])})

    # 3) .pdata 函数边界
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

    out = []
    for r in refs:
        f = func_of(r["ref_rva"])
        out.append({**r, "func": [hex(f[0]), hex(f[1])] if f else None})

    # 4) 反汇编命中的函数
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
        code = raw[off:off + min(e - s, 0x800)]
        dumps[s] = [f"{ins.address:08x}  {ins.mnemonic:<8} {ins.op_str}"
                    for ins in md.disasm(code, s)][:260]

    json.dump({"string_rvas": {hex(k): v for k, v in targets.items()},
               "refs": out,
               "funcs": {hex(k): v for k, v in dumps.items()}},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("string RVAs:", {hex(k): v for k, v in targets.items()})
    print("refs:", len(out))
    for r in out:
        print(f"  {r['ref_rva']:x} -> {r['target']}  func={r['func']}")
    for s, lines in dumps.items():
        print(f"=== func {s:x} ({len(lines)} ins) ===")
    print("->", OUT)


if __name__ == "__main__":
    main()
