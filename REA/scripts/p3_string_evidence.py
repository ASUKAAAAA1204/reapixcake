# -*- coding: utf-8 -*-
"""从 pix-worker.exe / pixcake.exe 提取本地实现证据字符串（只读审计）。

输出 exports/p3-local-tools.txt，供 specs 引用；不修改客户端。
"""
import os
import re

BINS = [
    r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe",
    r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe",
]
OUT = r"D:\programss\REA\REA\exports\p3-local-tools.txt"

FILTERS = {
    "ToningParamSet": ["ToningParamSet", "LocalMaskParamSet", "PaletteParamSet"],
    "ColorGrading": ["ColorGrading", "ToneCurvePV2012", "HSLTunner", "Levels"],
    "BgClean": ["BgClean"],
    "BgDeMoire": ["BgDeMoire", "Demoire"],
    "BgCrease": ["BgCreaseRemoval", "CreaseRemoval"],
    "BgBalance": ["BgBalance"],
    "BgEnhance": ["BgEnhance"],
    "BgReplace": ["BgReplace", "AISceneSet", "SkyBgReplace"],
    "IdPhoto": ["IDPhotoTypesetting", "IdPhoto"],
    "UltraClear": ["UltraClear", "Restoration"],
    "AIErase": ["AIErase"],
    "Inpaint": ["Inpaint"],
    "SpotHealing": ["SpotHealing"],
    "PatchTool": ["PatchTool", "LayerPatch"],
    "CloneStamp": ["CloneStamp", "Stamp"],
    "Layer": ["LayerSpot", "LayerClone", "LayerPatch", "LayersModel", "LayerModel"],
}
EXTRA = {
    "AIErase": ["Native", "Quick", "Renderer", "Run", "Task", "Cloud", "GPU", "GL"],
    "Inpaint": ["Renderer", "Run", "GPU", "Native", "Result", "fbs", "Task", "Error"],
}


def strings(path):
    data = open(path, "rb").read()
    return [(m.start(), m.group().decode("ascii", "ignore"))
            for m in re.finditer(rb"[ -~]{5,}", data)]


def main():
    lines = []
    for path in BINS:
        lines.append("=" * 80)
        lines.append(os.path.basename(path) + "  " + str(os.path.getsize(path)) + " B")
        strs = strings(path)
        for label, kws in FILTERS.items():
            hits = [(o, s) for o, s in strs
                    if any(k.lower() in s.lower() for k in kws)]
            if label in EXTRA:
                sub = [x for x in hits
                       if any(e.lower() in x[1].lower() for e in EXTRA[label])]
                if sub:
                    hits = sub
            seen = set()
            uniq = []
            for o, s in hits:
                if s in seen:
                    continue
                seen.add(s)
                uniq.append((o, s))
            lines.append(f"\n--- {label}  ({len(uniq)} strings) ---")
            for o, s in uniq[:80]:
                lines.append(f"{o:08x}  {s}")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
    print("wrote", OUT, os.path.getsize(OUT))


if __name__ == "__main__":
    main()
