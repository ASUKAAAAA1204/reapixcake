"""P5：Android assets 内 effect.json 与桌面端加密/结构交叉验证。"""
import json, os, re, zipfile

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p5-effect-crosscheck.json"
KEY = bytes([0xEC, 0xCD, 0xAD, 0xCB])


def try_parse(b):
    try:
        return json.loads(b.decode("utf-8")), "plaintext"
    except Exception:
        pass
    dec = bytes(x ^ KEY[i % 4] for i, x in enumerate(b))
    for cut in (0, 1, 2, 3):
        s = dec[: len(dec) - cut] if cut else dec
        txt = s.decode("utf-8", "replace").rstrip("\x00\r\n ")
        for tail in ("", "}", "]}", "}]}"):
            try:
                return json.loads(txt + tail), "xor-ec-cd-ad-cb"
            except Exception:
                continue
    return None, "unknown"


def main():
    z = zipfile.ZipFile(APK)
    names = [n for n in z.namelist() if n.lower().endswith("effect.json")]
    res = []
    stats = {}
    for n in names:
        d = z.read(n)
        obj, mode = try_parse(d)
        stats[mode] = stats.get(mode, 0) + 1
        item = {"name": n, "size": len(d), "mode": mode}
        if isinstance(obj, dict):
            item["top"] = sorted(obj.keys())[:8]
        res.append(item)
    json.dump({"total": len(names), "modes": stats, "files": res},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("effect.json", len(names), "modes", stats)
    for r in res[:6]:
        print(" ", r["size"], r["mode"], r.get("top"), r["name"]) 
    print("->", OUT)


main()
