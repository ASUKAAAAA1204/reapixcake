"""P5 ts_resources 与 pixcook 关联验证：ID 交集、头部格式、key 复用、native/dex 引用。"""
import json, re, zipfile, collections, math

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
PIX = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
OUT = r"D:\programss\REA\REA\exports\p5-ts-probe.json"
KEY = bytes([0xEC, 0xCD, 0xAD, 0xCB])


def runs(b, minlen=6):
    out, cur = [], []
    for x in b:
        if 32 <= x < 127:
            cur.append(chr(x))
        else:
            if len(cur) >= minlen:
                out.append("".join(cur))
            cur = []
    if len(cur) >= minlen:
        out.append("".join(cur))
    return out


def entropy(b):
    c = collections.Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def xorhead(b):
    d = bytes(x ^ KEY[i % 4] for i, x in enumerate(b))
    return d


def main():
    pix = json.load(open(PIX, encoding="utf-8"))["entries"]
    pix_ids = sorted({e["name"] for e in pix if re.fullmatch(r"\d{6,12}", e["name"])})
    res = {"pixcook_numeric_ids": len(pix_ids)}

    with zipfile.ZipFile(APK) as z:
        ts = [i.filename for i in z.infolist() if i.filename.startswith("assets/ts_resources/")]
        ts_ids = sorted({n.rsplit("/", 1)[-1] for n in ts})
        inter = sorted(set(pix_ids) & set(ts_ids))
        res.update({
            "ts_count": len(ts_ids),
            "intersection": len(inter),
            "inter_sample": inter[:30],
            "pix_only": len(set(pix_ids) - set(ts_ids)),
            "ts_only": len(set(ts_ids) - set(pix_ids)),
            "ts_only_sample": sorted(set(ts_ids) - set(pix_ids))[:30],
        })

        samples = []
        for name in ts_ids[:10] + (["4101772452"] if "4101772452" in ts_ids else []):
            p = "assets/ts_resources/" + name
            try:
                data = z.read(p)[:1024]
            except KeyError:
                continue
            first = data[:16]
            samples.append({
                "name": name,
                "size": z.getinfo(p).file_size,
                "first16_hex": first.hex(),
                "magic_ddfd9dfb": first[:4] == bytes.fromhex("ddfd9dfb"),
                "xor_head_text": xorhead(data[:120]).decode("latin-1", "replace"),
                "ustar_at_257": data[257:263] == b"ustar " if len(data) > 263 else False,
                "entropy_first1k": round(entropy(data), 3),
                "runs": runs(data, 8)[:15],
            })
        res["samples"] = samples

        data = z.read("lib/arm64-v8a/libPixCookNative.so")
        hits = []
        for m in re.finditer(b"ts_resources", data):
            seg = data[max(0, m.start() - 300): m.start() + 600]
            hits.append({"off": m.start(), "runs": runs(seg, 6)[:25]})
        res["so_ts_hits"] = hits
        for pat in (b"pixcook", b"/pixcook", b"pixCook"):
            mid = data.find(pat)
            res.setdefault("so_pixcook_hits", []).append({"pat": pat.decode(), "off": mid})

        for dex in ("classes5.dex", "classes6.dex"):
            d = z.read(dex)
            hs = []
            for m in re.finditer(b"ts_resources", d):
                seg = d[max(0, m.start() - 200): m.start() + 400]
                hs.append({"off": m.start(), "runs": runs(seg, 4)[:25]})
            res.setdefault("dex_ts_hits", {})[dex] = hs

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    print("pixcook ids", len(pix_ids), "ts ids", len(ts_ids), "intersection", len(inter))
    print("pix_only", res["pix_only"], "ts_only", res["ts_only"])
    print("inter sample", inter[:20])
    print("ts_only sample", res["ts_only_sample"][:20])
    for s in samples:
        print("\n", s["name"], s["size"], "magic", s["magic_ddfd9dfb"], "ustar", s["ustar_at_257"], "ent", s["entropy_first1k"])
        print("  head16", s["first16_hex"])
        print("  xor:", repr(s["xor_head_text"][:80]))
        print("  runs:", s["runs"][:8])
    print("\nso ts hits", len(hits))
    for h in hits[:8]:
        print("  off", h["off"], h["runs"][:10])
    print("\ndex ts hits", {k: len(v) for k, v in res["dex_ts_hits"].items()})
    for k, v in res["dex_ts_hits"].items():
        for h in v[:5]:
            print("  ", k, h["off"], h["runs"][:8])
    print("->", OUT)


if __name__ == "__main__":
    main()
