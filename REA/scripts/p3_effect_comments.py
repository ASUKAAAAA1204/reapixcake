"""P3 离线收口：从解密后的 effect.json 提取字段字典与量化字段说明。

effect.json 内部用 `"##FieldName##": "中文说明"` 这种键自带注释。
本脚本把 831 份配置里的注释汇总成字段字典，并单独导出 ContourFactor / FactorList
的取值形态（是否随效果强度变化、量纲、数组长度），用于补齐 P3 的 CPU 侧换算缺口。

只读，产物 exports/p3-field-dictionary.json。
"""
import json
import os
import re
import collections

BASE = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT = r"D:\programss\REA\REA\exports\p3-field-dictionary.json"

fields = collections.defaultdict(lambda: {"comment": "", "count": 0, "samples": []})
contour = []
factor = []
fail = []


def walk(node, path, rel):
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(k, str) and k.startswith("##") and k.endswith("##"):
                name = k[2:-2]
                rec = fields[name]
                if isinstance(v, str) and v and not rec["comment"]:
                    rec["comment"] = v
                rec["count"] += 1
                if len(rec["samples"]) < 3:
                    rec["samples"].append(rel)
                continue
            if isinstance(k, str) and k in ("ContourFactor", "FactorList"):
                rec = {"file": rel, "path": path, "key": k}
                if isinstance(v, list):
                    rec["len"] = len(v)
                    rec["head"] = v[:8]
                    rec["numeric"] = all(isinstance(x, (int, float)) for x in v[:8])
                else:
                    rec["value"] = v
                (contour if k == "ContourFactor" else factor).append(rec)
            walk(v, f"{path}/{k}", rel)
    elif isinstance(node, list):
        for i, v in enumerate(node[:64]):
            walk(v, f"{path}[{i}]", rel)


for dp, _dn, fn in os.walk(BASE):
    for f in fn:
        if not f.endswith(".json"):
            continue
        p = os.path.join(dp, f)
        rel = os.path.relpath(p, BASE).replace("\\", "/")
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception as e:
            fail.append({"file": rel, "err": str(e)[:80]})
            continue
        walk(d, "", rel)

out = {
    "decoded_files": sum(1 for dp, _dn, fn in os.walk(BASE) for f in fn if f.endswith(".json")),
    "parse_fail": fail,
    "field_comments": {k: v for k, v in sorted(fields.items(), key=lambda kv: -kv[1]["count"])},
    "contour_factor": contour,
    "factor_list": factor,
}
json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

print("decoded files:", out["decoded_files"], "parse_fail:", len(fail))
print("comment fields:", len(fields), "total occurrences:", sum(v["count"] for v in fields.values()))
print("ContourFactor hits:", len(contour), "FactorList hits:", len(factor))
print("\n== 注释字段 TOP 40 ==")
for k, v in sorted(fields.items(), key=lambda kv: -kv[1]["count"])[:40]:
    print(f"{v['count']:4d} {k:28s} {v['comment'][:40]}")
print("\n== ContourFactor 取值样本 ==")
for r in contour[:12]:
    print(r)
print("\n== FactorList 取值样本 ==")
for r in factor[:8]:
    print({kk: (vv if kk != "head" else vv) for kk, vv in r.items()})
print("->", OUT)
