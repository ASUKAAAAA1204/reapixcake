"""P3: 把 renderdoccmd convert -c xml 的结构导出压成摘要，便于离线核对。

只读 exports/frames/xml/*.xml，产物 exports/p3-rdc-summary.json。
"""
import collections
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET

XMLDIR = r"D:\programss\REA\REA\exports\frames\xml"
OUT = r"D:\programss\REA\REA\exports\p3-rdc-summary.json"
TARGETS = (145808, 145794, 145790, 83536)

KEY = re.compile(r"(u_degree|u_alpha|u_warp|EffectName|FacialRefine|FaceRetouch|FaceSurgery|glsl/|PixCook)", re.I)


def fields(el):
    d = {}
    for c in el:
        n = c.get("name")
        if n:
            d[n] = (c.text or "").strip()
    return d


def analyze(path):
    driver = None
    stats = collections.Counter()
    shaders = {}
    buffers = []
    textures = []
    draws = []
    labels = []
    cur_program = None
    last_use = None
    version = None

    for ev, el in ET.iterparse(path, events=("end",)):
        if el.tag == "driver":
            driver = (el.text or "").strip()
        if el.tag == "chunks":
            version = el.get("version")
        if el.tag != "chunk":
            continue
        name = el.get("name") or ""
        stats[name] += 1

        if name == "glShaderSource":
            f = fields(el)
            sid = f.get("shader")
            src = []
            for arr in el:
                if arr.get("name") == "sources":
                    for s in arr:
                        src.append(s.text or "")
            text = "".join(src)
            shaders[sid] = {
                "len": len(text),
                "sha1": hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:12],
                "kw": sorted(set(m.lower() for m in KEY.findall(text))),
                "head": text[:160].replace("\n", "\\n"),
            }
        elif name == "glObjectLabel":
            f = fields(el)
            if f.get("Label"):
                labels.append(f["Label"])
        elif name == "glBufferData":
            f = fields(el)
            try:
                buffers.append(int(f.get("bytesize", 0)))
            except ValueError:
                pass
        elif name in ("glTexImage2D", "glTexStorage2D"):
            f = fields(el)
            try:
                textures.append({"id": f.get("texture"),
                                 "w": int(f.get("width", 0)),
                                 "h": int(f.get("height", 0)),
                                 "fmt": f.get("internalformat", "")})
            except ValueError:
                pass
        elif name == "glUseProgram":
            f = fields(el)
            cur_program = f.get("Program") or f.get("program")
            last_use = cur_program
        elif name.startswith("glDraw"):
            draws.append({"api": name, "program": cur_program, "count": 1})
        el.clear()

    near = [b for b in buffers if any(abs(b - t) <= max(64, int(t * 0.02)) for t in TARGETS)]
    return {
        "driver": driver,
        "chunks_version": version,
        "chunk_count": sum(stats.values()),
        "top_apis": stats.most_common(25),
        "shader_count": len(shaders),
        "shaders": shaders,
        "shader_kw_hits": {k: v for k, v in shaders.items() if v["kw"]},
        "labels": labels[:60],
        "buffer_count": len(buffers),
        "buffer_top": sorted(buffers, reverse=True)[:15],
        "buffer_near_target": near,
        "texture_count": len(textures),
        "texture_top": sorted(textures, key=lambda t: t["w"] * t["h"], reverse=True)[:15],
        "draw_count": len(draws),
        "draw_programs": sorted(set(d["program"] for d in draws if d["program"])),
        "last_program_seen": last_use,
    }


def main():
    res = {}
    for fn in sorted(os.listdir(XMLDIR)):
        if not fn.endswith(".xml"):
            continue
        res[fn] = analyze(os.path.join(XMLDIR, fn))
    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, v in res.items():
        print("==", k, v["driver"], "chunks", v["chunk_count"], "draws", v["draw_count"],
              "shaders", v["shader_count"], "kw", len(v["shader_kw_hits"]))
        print("   buffer_top", v["buffer_top"][:6])
        print("   near_target", v["buffer_near_target"][:10])
        print("   tex_top", [(t["w"], t["h"], t["fmt"]) for t in v["texture_top"][:5]])
        print("   draw_programs", v["draw_programs"][:20])
        if v["shader_kw_hits"]:
            for sid, s in list(v["shader_kw_hits"].items())[:5]:
                print("   KW", sid, s["kw"], s["head"][:80])


if __name__ == "__main__":
    main()
