import json, os, struct

ROOT = r"D:\programss\REA\像素蛋糕\.PixCake-qt_pro Workspace\project"
OUT = r"D:\programss\REA\REA\exports\p3-liquify-scan.json"


def collect():
    hits = []
    for dirpath, _, names in os.walk(ROOT):
        if "liquify" not in dirpath.lower():
            continue
        for n in names:
            if n.lower().endswith(".bin"):
                hits.append(os.path.join(dirpath, n))
    return sorted(hits)


def runs_in(b):
    n = len(b)
    i = 40
    runs = []
    while i + 8 <= n:
        x, y = struct.unpack_from("<hh", b, i)
        if -400 <= x <= 12000 and -400 <= y <= 12000 and (x, y) != (-1, -1):
            j = i
            prev = (x, y)
            cnt = 1
            while j + 8 <= n:
                cx, cy = struct.unpack_from("<hh", b, j + 4)
                if (cx, cy) == (-1, -1):
                    break
                if not (-400 <= cx <= 12000 and -400 <= cy <= 12000):
                    break
                if abs(cx - prev[0]) > 60 or abs(cy - prev[1]) > 160:
                    break
                j += 4
                prev = (cx, cy)
                cnt += 1
            if cnt >= 25:
                runs.append({"start": i, "count": cnt, "first": [x, y], "last": list(prev)})
            i = j + 4
        else:
            i += 4
    return runs


def main():
    files = collect()
    out = {"root": ROOT, "samples": [], "summary": {}}
    for f in files:
        b = open(f, "rb").read()
        rec = {
            "path": os.path.relpath(f, ROOT),
            "size": len(b),
            "body": len(b) - 40,
            "body_mod8": (len(b) - 40) % 8,
            "header40": b[:40].hex(),
            "tail16": b[-16:].hex(),
            "sentinel_ffff_pairs": b.count(b"\xff\xff\xff\xff"),
            "coord_runs_off0": runs_in(b),
        }
        out["samples"].append(rec)
    out["summary"] = {
        "count": len(files),
        "header_variants": len({r["header40"] for r in out["samples"]}),
        "body_mod8_all_zero": all(r["body_mod8"] == 0 for r in out["samples"]),
        "runs_total": sum(len(r["coord_runs_off0"]) for r in out["samples"]),
        "run_len_range": [
            min((x["count"] for r in out["samples"] for x in r["coord_runs_off0"]), default=0),
            max((x["count"] for r in out["samples"] for x in r["coord_runs_off0"]), default=0),
        ],
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("samples", len(files))
    print(json.dumps(out["summary"], ensure_ascii=False))
    for r in out["samples"]:
        print(os.path.basename(r["path"]), r["size"], "runs", len(r["coord_runs_off0"]),
              "sentinel", r["sentinel_ffff_pairs"], "tail", r["tail16"])
        for x in r["coord_runs_off0"][:6]:
            print("  ", x)


if __name__ == "__main__":
    main()
