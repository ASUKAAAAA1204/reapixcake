"""P3-2/P3-3 静态替代：索引 pixcook 明文 shader 的 uniform/attribute，并与 effect.json 参数交叉映射。"""
import json, os, re, collections

TEXT = r"D:\programss\REA\REA\exports\pixcook-text\glsl"
EFF = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT1 = r"D:\programss\REA\REA\exports\p3-shader-index.json"
OUT2 = r"D:\programss\REA\REA\exports\p3-effect-mapping.json"

URE = re.compile(r"uniform\s+([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)(\s*\[\s*\d+\s*\])?", re.M)
ARE = re.compile(r"(?:attribute|in)\s+([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*;", re.M)
VER = re.compile(r"#version\s+(\d+)(\s+\w+)?")
NAME = re.compile(r"//\s*(.+)")


def walk_shaders():
    for root, _, files in os.walk(TEXT):
        for f in files:
            if f.endswith((".frag", ".vert")):
                yield os.path.join(root, f)


def shader_info(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    uniforms = sorted({(m.group(1), m.group(2)) for m in URE.finditer(src)})
    attrs = sorted({(m.group(1), m.group(2)) for m in ARE.finditer(src)})
    ver = VER.search(src)
    rel = os.path.relpath(path, TEXT).replace("\\", "/")
    group = rel.split("/")[0] if "/" in rel else "(root)"
    return {
        "path": rel,
        "group": group,
        "kind": "frag" if rel.endswith(".frag") else "vert",
        "lines": src.count("\n") + 1,
        "version": ver.group(1) + (ver.group(2) or "") if ver else None,
        "uniforms": [{"type": t, "name": n} for t, n in uniforms],
        "attributes": [{"type": t, "name": n} for t, n in attrs],
        "header": (NAME.search(src).group(1).strip() if NAME.search(src) else ""),
    }


def effect_json_params(path):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return set(), d if False else None
    keys = set()

    def rec(o):
        if isinstance(o, dict):
            for k, v in o.items():
                keys.add(k)
                rec(v)
        elif isinstance(o, list):
            for v in o:
                rec(v)
    rec(d)
    return keys, d


def main():
    infos = [shader_info(p) for p in walk_shaders()]
    infos.sort(key=lambda x: x["path"])
    groups = collections.Counter(i["group"] for i in infos)
    uni = collections.Counter(u["name"] for i in infos for u in i["uniforms"])
    json.dump({
        "shader_count": len(infos),
        "groups": dict(groups.most_common()),
        "top_uniforms": dict(uni.most_common(40)),
        "shaders": infos,
    }, open(OUT1, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    effects = []
    for name in sorted(os.listdir(os.path.join(EFF, "config"))) if os.path.isdir(os.path.join(EFF, "config")) else []:
        p = os.path.join(EFF, "config", name, "effect.json")
        if not os.path.exists(p):
            continue
        keys, obj = effect_json_params(p)
        if not keys:
            continue
        # 该效果目录下的 shader（pixcook Configure/<name>/... 中的 glsl 不在 glsl 树，按全局 uniform 交集近似）
        hits = {}
        for i in infos:
            overlap = sorted({u["name"] for u in i["uniforms"]} & keys)
            lower = sorted({u["name"] for u in i["uniforms"] if u["name"].lower() in {k.lower() for k in keys}})
            if overlap or lower:
                hits[i["path"]] = {"exact": overlap[:12], "ci": lower[:12]}
        effects.append({
            "effect": name,
            "param_keys": len(keys),
            "params_sample": sorted(keys)[:40],
            "shader_hits": dict(list(hits.items())[:10]),
        })

    json.dump({"effects": effects}, open(OUT2, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("shaders", len(infos), "groups", len(groups))
    for g, c in groups.most_common(12):
        print(f"  {g:<50} {c}")
    print("top uniforms:")
    for n, c in uni.most_common(20):
        print(f"  {n:<30} {c}")
    print("effects mapped", len(effects))
    for e in effects[:12]:
        print(" ", e["effect"], "keys", e["param_keys"], "hits", len(e["shader_hits"]))
    print("->", OUT1, OUT2)


if __name__ == "__main__":
    main()
