# -*- coding: utf-8 -*-
"""板块 1/2/3/4/5/6/8 复现完成度取证（只读，不修改客户端数据）。

产出：
  exports/p3-board-state.json   工程态/调色态/历史归档/着色器 uniform/二进制字符串证据
用法：python p3_board_state.py
"""
import glob
import json
import os
import re
import shutil
import sqlite3
import tempfile
import zipfile

WS = r"D:\programss\REA\像素蛋糕\.PixCake-qt_pro Workspace"
PROJ_ROOT = os.path.join(WS, "project")
CACHE_DB = os.path.join(WS, "reportcache.db")
ARCHIVE = os.path.join(PROJ_ROOT, "user_7248062", "459763977", "archive")
GLSL = r"D:\programss\REA\REA\exports\pixcook-text\glsl"
BIN = r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe"
OUT = r"D:\programss\REA\REA\exports\p3-board-state.json"


def load_json_any(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def section_stats(obj):
    if not isinstance(obj, dict):
        return None
    out = {"keys": list(obj)}
    params = obj.get("Params")
    if isinstance(params, list):
        pfs = [p.get("pf") for p in params if isinstance(p, dict)]
        out.update({
            "params": len(params),
            "visible": obj.get("Visible"),
            "pf_count": len(set(pfs)),
            "pf_min": min(pfs) if pfs else None,
            "pf_max": max(pfs) if pfs else None,
            "pf": pfs,
        })
    return out


def project_state():
    insts = sorted(glob.glob(os.path.join(PROJ_ROOT, "user_*", "*")),
                   key=lambda p: os.path.getmtime(p))
    if not insts:
        return None
    res = {"instances": {}}
    for inst in insts:
        item = project_instance(inst)
        if item:
            res["instances"][os.path.relpath(inst, PROJ_ROOT)] = item
    return res


def project_instance(inst):
    res = {"instance": os.path.relpath(inst, PROJ_ROOT), "states": {}}
    for tag in ("c_p_f_e", "c_p_o_p"):
        hits = glob.glob(os.path.join(inst, "**", tag, "*.json"), recursive=True)
        if not hits:
            continue
        fp = hits[0]
        d = load_json_any(fp)
        if not isinstance(d, dict):
            continue
        cfg = json.loads(d["configJsonStr"]) if "configJsonStr" in d else None
        ton = json.loads(d["toningJsonStr"]) if "toningJsonStr" in d else None
        rec = {
            "file": os.path.relpath(fp, inst),
            "outer_keys": list(d),
            "config_keys": list(cfg) if isinstance(cfg, dict) else None,
            "config_pt_f": (len(cfg.get("Params", {}).get("PT_F", []))
                            if isinstance(cfg, dict) else None),
            "config_temp": (list(cfg.get("Temp", {})) if isinstance(cfg, dict) else None),
            "toning": {},
        }
        if isinstance(ton, dict):
            for k, v in ton.items():
                st = section_stats(v)
                rec["toning"][k] = st if st else v
        if isinstance(ton, dict) and "Local" in ton and isinstance(ton["Local"], list):
            loc = []
            for it in ton["Local"]:
                sp = it.get("StrParams")
                try:
                    spo = json.loads(sp) if sp else {}
                except Exception:
                    spo = None
                loc.append({
                    "keys": list(it),
                    "layer_index": it.get("LayerIndex"),
                    "mask_id": it.get("MaskID"),
                    "visible": it.get("Visible"),
                    "params": len(spo.get("Params", [])) if isinstance(spo, dict) else None,
                    "pf": [p.get("pf") for p in spo.get("Params", [])
                           if isinstance(p, dict)] if isinstance(spo, dict) else None,
                })
            rec["toning"]["Local"] = {"list": loc}
        res["states"][tag] = rec
    return res


def archive_state():
    out = {"zips": []}
    for zp in sorted(glob.glob(os.path.join(ARCHIVE, "*", "*.zip"))):
        item = {"file": os.path.relpath(zp, ARCHIVE), "size": os.path.getsize(zp)}
        try:
            with zipfile.ZipFile(zp) as z:
                item["entries"] = z.namelist()[:40]
                for n in z.namelist():
                    if n.endswith("manifest.json"):
                        m = json.loads(z.read(n).decode("utf-8"))
                        item["manifest_keys"] = list(m) if isinstance(m, dict) else None
                        item["manifest"] = m
                        break
        except Exception as e:
            item["error"] = str(e)
        out["zips"].append(item)
    return out


def reportcache():
    if not os.path.exists(CACHE_DB):
        return None
    tmp = tempfile.mkdtemp(prefix="rea_rc_")
    for suf in ("", "-wal", "-shm"):
        if os.path.exists(CACHE_DB + suf):
            shutil.copy2(CACHE_DB + suf, os.path.join(tmp, "reportcache.db" + suf))
    con = sqlite3.connect(os.path.join(tmp, "reportcache.db"))
    cur = con.cursor()
    tables = [r[0] for r in cur.execute(
        "select name from sqlite_master where type='table'")]
    out = {"tables": {}}
    for t in tables:
        try:
            cur.execute('select count(*) from "%s"' % t)
            n = cur.fetchone()[0]
            cur.execute('pragma table_info("%s")' % t)
            cols = [c[1] for c in cur.fetchall()]
            cur.execute('select * from "%s" limit 3' % t)
            rows = cur.fetchall()
            out["tables"][t] = {"rows": n, "cols": cols,
                               "sample": [list(map(str, r))[:8] for r in rows]}
        except Exception as e:
            out["tables"][t] = {"error": str(e)}
    con.close()
    return out


SHADERS = {
    "white_balance": r"TempTint\TempTint.frag",
    "hsl": r"HSLTuner\HSLTuner.frag",
    "lut_3d": r"LUT\LUT_3D_256_16.frag",
    "lut_curve": r"LUT\LUT_RGBCurves.frag",
    "color": r"Color.frag",
    "multi_color": r"MultiColor.frag",
    "fade": r"Fade\Fade.frag",
    "sharpness": r"Sharpness\Sharpness.frag",
}


def shader_uniforms():
    out = {}
    for k, rel in SHADERS.items():
        fp = os.path.join(GLSL, rel)
        if not os.path.exists(fp):
            out[k] = {"missing": fp}
            continue
        txt = open(fp, encoding="utf-8", errors="ignore").read()
        uni = sorted(set(re.findall(r"uniform\s+[A-Za-z0-9_]+\s+([A-Za-z0-9_]+)", txt)))
        out[k] = {"path": rel.replace("\\", "/"), "uniforms": uni, "size": len(txt)}
    return out


def string_evidence():
    data = open(BIN, "rb").read()
    pat = re.compile(rb"[ -~]{6,}")
    strings = [m.group().decode("ascii", "ignore") for m in pat.finditer(data)]
    keys = ["ToningParamSet", "LocalMaskParamSet", "ColorGrading", "WhiteBalance",
            "ToneCurve", "Levels", "HSLTun", "UltraClear", "Restoration",
            "AIErase", "Inpaint", "SpotHealing", "PatchTool", "CloneStamp",
            "BgClean", "BgDeMoire", "BgCreaseRemoval", "BgBalance", "BgEnhance",
            "BgReplace", "IDPhotoTypesetting", "Layer"]
    out = {}
    for kw in keys:
        hits = [s for s in strings if kw.lower() in s.lower()]
        out[kw] = {"count": len(hits), "sample": hits[:12]}
    return out


def main():
    state = {
        "project": project_state(),
        "archive": archive_state(),
        "reportcache": reportcache(),
        "shader_uniforms": shader_uniforms(),
        "binary_strings": string_evidence(),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(state, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")
    if state["project"]:
        for inst, item in state["project"]["instances"].items():
            print("instance", inst)
            for tag, rec in item["states"].items():
                print(" ", tag, "config PT_F", rec["config_pt_f"], "toning sections",
                      list(rec["toning"]))
    print("archives", len(state["archive"]["zips"]))
    print("db tables", list(state["reportcache"]["tables"]) if state["reportcache"] else None)
    for k, v in state["binary_strings"].items():
        print(f"  {k}: {v['count']}")


if __name__ == "__main__":
    main()
