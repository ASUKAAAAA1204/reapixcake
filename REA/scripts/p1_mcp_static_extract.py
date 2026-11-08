"""P1: 从 pixcake.exe 静态还原 MCP 工具定义（离线，不启动客户端）。

背景：`tools/list` 被账号 beta 门禁拒绝，但工具入参/出参 JSON Schema（含中文
description/enum）与 `[XxxTool]` 日志前缀均以明文存放在主程序 .rdata 中。

流程：
  1. 在 `.rdata` 工具定义窗口内扫描 `"type": "object"` 起始的平衡 JSON 对象；
  2. 在 `.text` 中找每个 schema 字符串的 RIP 相对 lea 引用点，在引用点附近
     （±3000 B）找最近的 `[XxxTool]` 日志前缀，得到 schema ↔ 工具类配对；
  3. 由类名反推 snake_case 工具名，并核对它是否也以独立字符串存在。

只读本机安装副本，产物 exports/mcp-tools-static.json。
"""
import json
import re

import pefile

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
OUT = r"D:\programss\REA\REA\exports\mcp-tools-static.json"

WIN_LO, WIN_HI = 163450000, 163620000   # schema 连续排布窗口
NEAR = 3000                              # 引用点搜索半径（字节）
TOOL_TAG = re.compile(r"\[([A-Za-z][A-Za-z0-9_]*Tool)\]")
LEA = re.compile(b"\x48\x8d")            # REX.W lea（modrm 再判 rip 相对）
RIP_MODRM = {b"\x05", b"\x0d", b"\x15", b"\x1d", b"\x25", b"\x2d", b"\x35", b"\x3d"}


def scan_json_objects(data, lo, hi):
    out, seen = [], set()
    needle = b'"type": "object"'
    i = lo
    while True:
        i = data.find(needle, i, hi)
        if i < 0:
            break
        start = data.rfind(b"{", max(lo, i - 2000), i)
        if start < 0:
            i += 1
            continue
        pos, depth, in_str, esc = start, 0, False, False
        while pos < hi:
            c = data[pos:pos + 1]
            if in_str:
                if esc:
                    esc = False
                elif c == b"\\":
                    esc = True
                elif c == b'"':
                    in_str = False
            elif c == b'"':
                in_str = True
            elif c == b"{":
                depth += 1
            elif c == b"}":
                depth -= 1
                if depth == 0:
                    break
            pos += 1
        raw = data[start:pos + 1]
        try:
            obj = json.loads(raw.decode("utf-8"))
        except Exception:
            i += 1
            continue
        key = json.dumps(obj, ensure_ascii=False, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append({"offset": start,
                        "top_props": sorted((obj.get("properties") or {}).keys()),
                        "schema": obj})
        i = max(i + 1, pos)
    return out


def camel_to_snake(name):
    """GetProjectListTool -> get_project_list；AICullingTool -> ai_culling"""
    name = name[:-4] if name.endswith("Tool") else name
    name = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", "_", name)
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    return name.lower()


def main():
    data = open(EXE, "rb").read()
    pe = pefile.PE(EXE, fast_load=True)
    img = pe.OPTIONAL_HEADER.ImageBase
    rdata = next(s for s in pe.sections if s.Name.startswith(b".rdata"))
    text = next(s for s in pe.sections if s.Name.startswith(b".text"))
    tva = img + text.VirtualAddress
    tbytes = data[text.PointerToRawData:text.PointerToRawData + text.SizeOfRawData]

    def va_of_rdata(off):
        return img + rdata.VirtualAddress + (off - rdata.PointerToRawData)

    def va_to_off(v):
        for s in pe.sections:
            sv = img + s.VirtualAddress
            if sv <= v < sv + s.SizeOfRawData:
                return s.PointerToRawData + (v - sv)
        return None

    def cstr(v, maxlen=120):
        o = va_to_off(v)
        if o is None:
            return None
        raw = data[o:o + maxlen]
        end = raw.find(b"\x00")
        if end < 0:
            end = maxlen
        s = raw[:end]
        if not s or any(c < 32 or c > 126 for c in s):
            return None
        return s.decode()

    # 全文 lea rip 目标：addr -> [target_va]
    xrefs = []
    for m in LEA.finditer(tbytes):
        i = m.start()
        if i + 7 > len(tbytes) or tbytes[i + 2:i + 3] not in RIP_MODRM:
            continue
        xrefs.append((tva + i, tva + i + 7 +
                      int.from_bytes(tbytes[i + 3:i + 7], "little", signed=True)))
    by_target = {}
    for addr, tgt in xrefs:
        by_target.setdefault(tgt, []).append(addr)

    schemas = scan_json_objects(data, WIN_LO, WIN_HI)

    # schema ↔ [XxxTool] 配对
    pairs, unpaired = [], []
    for s in schemas:
        sv = va_of_rdata(s["offset"])
        addrs = by_target.get(sv, [])
        best = None
        for a in addrs:
            for addr, tgt in xrefs:
                if abs(addr - a) > NEAR:
                    continue
                st = cstr(tgt)
                if not st:
                    continue
                m = TOOL_TAG.search(st)
                if m and (best is None or abs(addr - a) < best[0]):
                    best = (abs(addr - a), m.group(1))
        if best:
            pairs.append({"schema_offset": s["offset"], "top_props": s["top_props"],
                          "class": best[1],
                          "tool_name": camel_to_snake(best[1]),
                          "distance": best[0], "schema": s["schema"]})
        else:
            unpaired.append({"schema_offset": s["offset"], "top_props": s["top_props"],
                             "schema": s["schema"]})

    # 反推工具名是否也作为独立字符串存在（佐证）
    for p in pairs:
        p["name_string_present"] = data.count(p["tool_name"].encode() + b"\x00") > 0

    tools = {}
    for p in pairs:
        tools.setdefault(p["tool_name"], {"class": p["class"], "schemas": []})
        tools[p["tool_name"]]["schemas"].append(
            {"schema_offset": p["schema_offset"], "top_props": p["top_props"]})

    # 全量类名清单（含未匹配到 schema 的类，用于说明覆盖边界）
    class_tags = {}
    for m in re.finditer(rb"\[([A-Za-z][A-Za-z0-9_]{2,60}Tool)\]", data):
        cls = m.group(1).decode()
        class_tags[cls] = class_tags.get(cls, 0) + 1
    paired_classes = {p["class"] for p in pairs}
    no_schema = sorted(set(class_tags) - paired_classes)

    report = {
        "exe": EXE,
        "schema_count": len(schemas),
        "paired_schema_count": len(pairs),
        "unpaired_schema_count": len(unpaired),
        "tool_count": len(tools),
        "tool_classes_all": sorted(class_tags),
        "classes_without_schema": no_schema,
        "tools": tools,
        "paired": pairs,
        "unpaired": unpaired,
        "note": "schema 与工具类名均为明文；配对依据是 .text 中 schema 引用点 ±3000 B "
                "内最近的 [XxxTool] 日志前缀。工具名由类名反推，需 beta 账号 tools/list 复核。",
    }
    json.dump(report, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("schemas:", len(schemas), "paired:", len(pairs), "tools:", len(tools),
          "unpaired:", len(unpaired), "->", OUT)
    print("names:", sorted(tools))


if __name__ == "__main__":
    main()
