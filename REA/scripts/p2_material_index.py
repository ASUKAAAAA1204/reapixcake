"""P2-6：汇总素材索引（DB 场景素材 + RCC 图片 + pixcook 条目 + effect 配置）。"""
import csv, json, os, sqlite3

EXP = r"D:\programss\REA\REA\exports"
DB = r"C:\Users\33671\AppData\Roaming\PixCake-qt_pro\db\base.db"
OUT = os.path.join(EXP, "material-index.csv")
DEC = os.path.join(EXP, "effect-decrypted")


def main():
    rows = []
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c = con.cursor()
    for r in c.execute("SELECT materialId,effectMaterialId,materialName,materialUrl,"
                       "localMaterial,materialMd5,resolution FROM craft_ai_scene_material"):
        rows.append(["ai_scene_material", r[0], r[2], 0, "cloud-db",
                     f"effectId={r[1]}; md5={r[5]}; res={r[6]}; local={r[4]}; url={r[3]}"])
    for r in c.execute("SELECT presuitId,presuitName,materialCount,coverUrl FROM craft_ai_scene_info"):
        rows.append(["ai_scene", r[0], r[1], 0, "cloud-db",
                     f"materials={r[2]}; cover={r[3]}"])
    con.close()

    for fn, tag in [("PixCakeMaterial.rcc", "rcc-material"), ("PixCakeSequenceFrame.rcc", "rcc-sequence")]:
        m = json.load(open(os.path.join(EXP, f"rcc-manifest-{fn}.json"), encoding="utf-8"))
        for e in m["entries"]:
            rows.append(["rcc_image" if not e["dir"] else "rcc_dir", e["path"], e["path"],
                         e.get("stored", 0), tag, f"doff={e.get('doff')}; flags={e.get('flags')}"])

    m = json.load(open(os.path.join(EXP, "pixcook-manifest.json"), encoding="utf-8"))
    for e in m["entries"]:
        cat = "pixcook_model" if e["name"].isdigit() else (
            "pixcook_shader" if e["name"].endswith((".frag", ".vert")) else
            ("pixcook_config" if e["name"].endswith((".json", ".txt")) else "pixcook_asset"))
        rows.append([cat, e["name"], e["name"], e.get("text_bytes", e.get("size", 0)),
                     "pixcook", f"headerOff={e['off']}"])

    for dp, _dn, fn in os.walk(DEC):
        for f in fn:
            if not f.endswith(".json"):
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, DEC).replace("\\", "/")
            try:
                d = json.load(open(p, encoding="utf-8"))
                keys = "/".join(sorted(d.keys())) if isinstance(d, dict) else "list"
            except Exception:
                keys = "parse-fail"
            rows.append(["effect_config", rel, rel, os.path.getsize(p), "effect-decrypted", f"topKeys={keys}"])

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["category", "key", "name", "size_bytes", "source", "extra"])
        w.writerows(rows)
    print("rows", len(rows), "->", OUT)


main()
