"""P3: 对比 export_cache\\preset 目录，列出新出现的参数文件并解析 Params。

用法：
  python p3_preset_diff.py --baseline        # 记录当前目录快照 -> exports\\p3-preset-baseline.json
  python p3_preset_diff.py                   # 与快照对比，打印新增文件内容

产物：exports\\p3-preset-diff-<时间>.json
"""
import glob
import json
import os
import sys
import time

PRESET_DIR = r"D:\programss\REA\像素蛋糕\.PixCake-qt_pro Workspace\project\user_7248062\459058953\export_cache\preset"
BASE = r"D:\programss\REA\REA\exports\p3-preset-baseline.json"
OUTDIR = r"D:\programss\REA\REA\exports"


def snapshot():
    return {os.path.basename(p): os.path.getsize(p) for p in glob.glob(os.path.join(PRESET_DIR, "*"))}


def read_params(path):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        return {"error": str(e)[:60]}
    return d


def main():
    if "--baseline" in sys.argv:
        json.dump(snapshot(), open(BASE, "w", encoding="utf-8"), indent=1)
        print("baseline", len(snapshot()), "files")
        return

    base = json.load(open(BASE, encoding="utf-8"))
    now = snapshot()
    new = sorted(set(now) - set(base))
    changed = sorted(k for k in set(now) & set(base) if now[k] != base[k])

    payload = {"new": [], "changed": []}
    for name in new + changed:
        p = os.path.join(PRESET_DIR, name)
        payload["new" if name in new else "changed"].append(
            {"name": name, "size": now[name], "mtime": time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(p)),
                                                                     ), "content": read_params(p)})

    out = os.path.join(OUTDIR, "p3-preset-diff-%s.json" % time.strftime("%H%M%S"))
    json.dump(payload, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("new=%d changed=%d -> %s" % (len(new), len(changed), out))
    for item in payload["new"]:
        c = item["content"]
        params = c.get("Params") if isinstance(c, dict) else None
        if params:
            flat = []
            for grp, arr in params.items():
                for e in arr:
                    flat.append("%s pf=%s fe=%s" % (grp, e.get("pf"), e.get("fe")))
            print(item["mtime"], item["size"], "B |", "; ".join(flat))
        else:
            print(item["mtime"], item["size"], "B |", json.dumps(c, ensure_ascii=False)[:200])
    for item in payload["changed"]:
        print("CHANGED", item["mtime"], item["size"], "B |", json.dumps(item["content"], ensure_ascii=False)[:200])


if __name__ == "__main__":
    main()
