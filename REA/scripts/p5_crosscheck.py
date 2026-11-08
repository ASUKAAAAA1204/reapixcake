"""P5-6 双端对照：效果清单、shader 路径、JNI/native 能力面比对。"""
import json, os, re, zipfile

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
DESK = r"D:\programss\REA\REA\exports\effect-decrypted"
PIX = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
OUT = r"D:\programss\REA\REA\exports\p5-crosscheck.json"

desk = {"config": set(), "configure-t": set(), "template": set()}
for k in desk:
    base = os.path.join(DESK, k)
    if os.path.isdir(base):
        for name in os.listdir(base):
            if os.path.isdir(os.path.join(base, name)):
                desk[k].add(name)
desk_all = set().union(*desk.values())

pix = json.load(open(PIX, encoding="utf-8"))["entries"]
desk_shaders = sorted({e["name"] for e in pix if e["name"].endswith((".frag", ".vert"))})
desk_shader_base = {os.path.basename(x) for x in desk_shaders}

res = {"desktop_effect_dirs": {k: sorted(v) for k, v in desk.items()},
       "desktop_effect_total": len(desk_all),
       "desktop_shader_count": len(desk_shaders)}

with zipfile.ZipFile(APK) as z:
    names = z.namelist()
    a_cfg = {n.split("/")[3] for n in names if n.startswith("assets/effect/config/") and n.endswith("/effect.json") and len(n.split("/")) == 5}
    a_ts_cfg = {n.split("/")[3] for n in names if n.startswith("assets/ts_resources/Configure/") and n.endswith("/effect.json") and len(n.split("/")) == 5}
    a_effectui = {n.split("/")[4] for n in names if n.startswith("assets/EffectUIConfig/AIEffect/AIEffects/") and n.endswith("/effect.json")}
    inter = sorted(desk_all & a_cfg)
    res.update({
        "android_effect_config_total": len(a_cfg),
        "android_ts_configure_total": len(a_ts_cfg),
        "android_effectui_ids": sorted(a_effectui),
        "intersection_desktop_android": len(inter),
        "intersection_sample": inter[:40],
        "desktop_only": sorted(desk_all - a_cfg),
        "android_only": sorted(a_cfg - desk_all),
        "android_ts_configure_names": sorted(a_ts_cfg),
    })

    so = z.read("lib/arm64-v8a/libPixCookNative.so")
    shaders = set(m.decode("latin-1") for m in re.findall(rb"glsl/[A-Za-z0-9_/.]{3,120}\.(?:frag|vert)", so))
    so_shader_base = {os.path.basename(x) for x in shaders}
    res["android_so_shader_paths"] = len(shaders)
    res["shader_basename_intersection"] = len(desk_shader_base & so_shader_base)
    res["shader_basename_intersection_sample"] = sorted(desk_shader_base & so_shader_base)[:40]
    res["android_so_shader_sample"] = sorted(shaders)[:40]

    cls = sorted({m.decode("latin-1") for m in re.findall(rb"com/xiangtian/[A-Za-z0-9_/$]{6,120}", so)})
    meth = sorted({m.strip(b"\x00").decode() for m in re.findall(rb"\x00native[A-Z][A-Za-z0-9_]{3,60}\x00", so)})
    res["jni_classes"] = len(cls)
    res["native_methods"] = len(meth)
    res["jni_class_sample"] = cls[:60]
    res["native_method_sample"] = meth[:60]

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)

print("desktop effects", len(desk_all), {k: len(v) for k, v in desk.items()})
print("android cfg", len(a_cfg), "ts cfg", len(a_ts_cfg), "overlap", len(inter))
print("desktop_only", len(res["desktop_only"]), res["desktop_only"][:30])
print("android_only", len(res["android_only"]), res["android_only"][:30])
print("effectui ids", res["android_effectui_ids"])
print("shaders desktop", len(desk_shaders), "android so", len(shaders), "basename overlap", len(desk_shader_base & so_shader_base))
print("jni classes", len(cls), "native methods", len(meth))
print("->", OUT)
