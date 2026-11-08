"""Collect ParamFlag -> effect/name pairs from decrypted effect configs.

Outputs exports/paramflag-map.csv with columns:
dir,effect_name,name,param_flag,default_degree,part_type
"""
import csv
import json
import os

ROOT = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT = r"D:\programss\REA\REA\exports\paramflag-map.csv"


def walk(node, ctx, rows):
    if isinstance(node, dict):
        flag = node.get("ParamFlag")
        if isinstance(flag, int):
            rows.append({
                "dir": ctx["dir"],
                "effect_name": node.get("EffectName") or ctx.get("effect", ""),
                "name": node.get("Name") or ctx.get("name", ""),
                "param_flag": flag,
                "default_degree": node.get("DefaultDegree", ""),
                "part_type": node.get("PartType", ""),
            })
        nn = node.get("Name")
        if isinstance(nn, str):
            ctx = dict(ctx, name=nn)
        en = node.get("EffectName")
        if isinstance(en, str):
            ctx = dict(ctx, effect=en)
        for k, v in node.items():
            if k in ("ParamFlag", "EffectName", "Name", "DefaultDegree", "PartType"):
                continue
            walk(v, ctx, rows)
    elif isinstance(node, list):
        for v in node:
            walk(v, ctx, rows)


rows = []
for base, _, files in os.walk(ROOT):
    for fn in files:
        if not fn.endswith(".json"):
            continue
        p = os.path.join(base, fn)
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        walk(data, {"dir": os.path.relpath(os.path.dirname(p), ROOT).replace("\\", "/")}, rows)

seen, uniq = set(), []
for r in rows:
    key = (r["dir"], r["param_flag"], r["name"], r["effect_name"])
    if key in seen:
        continue
    seen.add(key)
    uniq.append(r)

with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["dir", "effect_name", "name", "param_flag", "default_degree", "part_type"])
    w.writeheader()
    w.writerows(uniq)

flags = {r["param_flag"] for r in uniq}
named = [r for r in uniq if r["name"]]
print(f"rows={len(uniq)} unique_flags={len(flags)} named_rows={len(named)} -> {OUT}")
for flag in (0, 300, 3008, 3022, 90001, 90005):
    hit = [r for r in uniq if r["param_flag"] == flag]
    print(f"  {flag}: {len(hit)} " + "; ".join(f"{h['dir']}({h['name'] or h['effect_name']})" for h in hit[:3]))
