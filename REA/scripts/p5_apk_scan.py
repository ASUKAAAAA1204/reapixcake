"""P5：Android 安装包静态交叉验证（哈希、条目构成、dex/so 中的端点与资源名）。"""
import hashlib, json, os, re, zipfile

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p5-apk-scan.json"
STR = r"D:\programss\REA\REA\artifacts\mobile-strings.txt"
HOST = re.compile(rb"[A-Za-z0-9-]{2,40}\.(?:pixcakeai|pixcheese|pixcake)[a-z.]{0,10}")
URL = re.compile(rb"https?://[A-Za-z0-9._~:/?#\[\]@!$&()*+,;=%-]{6,160}")
ASSETKW = re.compile(rb"ts_resources|effect\.json|pixcook|\.rcc|lut|meanshape", re.I)


def main():
    os.makedirs(os.path.dirname(STR), exist_ok=True)
    h = hashlib.sha256()
    with open(APK, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    res = {"file": APK, "size": os.path.getsize(APK), "sha256": h.hexdigest()}
    z = zipfile.ZipFile(APK)
    names = z.namelist()
    res["entries"] = len(names)
    top = {}
    ext = {}
    for n in names:
        t = n.split("/", 1)[0]
        top[t] = top.get(t, 0) + 1
        e = os.path.splitext(n)[1].lower() or "(none)"
        ext[e] = ext.get(e, 0) + 1
    res["top_dirs"] = sorted(top.items(), key=lambda x: -x[1])[:12]
    res["ext"] = sorted(ext.items(), key=lambda x: -x[1])[:15]
    res["libs"] = [n for n in names if n.startswith("lib/") and n.endswith(".so")]
    res["dex"] = [n for n in names if n.endswith(".dex")]
    res["assets_hits"] = [n for n in names if re.search(r"ts_resource|effect\.json|pixcook|\.rcc$|lut", n, re.I)][:60]

    hosts, urls, assets = {}, {}, {}
    for n in res["dex"] + res["libs"]:
        try:
            d = z.read(n)
        except Exception:
            continue
        for m in set(HOST.findall(d)):
            hosts.setdefault(m.decode("ascii", "replace"), set()).add(n)
        for m in set(URL.findall(d)):
            urls.setdefault(m.decode("ascii", "replace"), set()).add(n)
        for m in set(ASSETKW.findall(d)):
            assets.setdefault(m.decode("ascii", "replace"), set()).add(n)
    res["hosts"] = {k: sorted(v) for k, v in sorted(hosts.items())}
    res["url_count"] = len(urls)
    res["urls_sample"] = sorted(urls)[:60]
    res["asset_keywords"] = {k: sorted(v) for k, v in assets.items()}

    # 二进制 manifest 的字符串池粗提取（包名/权限）
    try:
        man = z.read("AndroidManifest.xml")
        runs = re.findall(rb"[\x20-\x7e]{5,80}", man)
        res["manifest_strings"] = sorted({r.decode("ascii", "replace") for r in runs
                                          if b"com." in r or b"android." in r})[:80]
        res["manifest_prefix"] = man[:16].hex()
    except KeyError:
        res["manifest_strings"] = []

    json.dump(res, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(STR, "w", encoding="utf-8") as w:
        for k in sorted(hosts):
            w.write(f"HOST {k}  <- {', '.join(sorted(hosts[k])[:3])}\n")
        for u in sorted(urls)[:400]:
            w.write("URL  " + u + "\n")
    print("size", res["size"], "sha256", res["sha256"][:16], "entries", res["entries"])
    print("dex", res["dex"], "libs", len(res["libs"]))
    print("hosts", list(res["hosts"].keys()))
    print("asset_hits", res["assets_hits"][:10])
    print("->", OUT, STR)


main()
