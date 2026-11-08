"""P4-3：静态端点测绘——从 H5 前端、运行期配置/日志中提取 URL/域名并归类落盘。"""
import json, os, re

OUT = r"D:\programss\REA\REA\exports\p4-static-endpoints.json"
ROOTS = [
    (r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\www", "www"),
    (r"C:\Users\33671\AppData\Local\PixCake-qt_pro", "localdata"),
    (r"C:\Users\33671\AppData\Roaming\PixCake-qt_pro", "roaming"),
]
PAT = re.compile(rb"(?:https?|wss?)://[A-Za-z0-9._~:/?#\[\]@!$&()*+,;=%-]{4,200}")
SKIP_EXT = (".bin", ".rcc", ".pixcook", ".png", ".jpg", ".jpeg", ".webp", ".ttf", ".otf", ".woff", ".woff2")


def collect(root):
    out = {}
    if not os.path.isdir(root):
        return out
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            if f.lower().endswith(SKIP_EXT):
                continue
            try:
                if os.path.getsize(p) > 80 * 1024 * 1024:
                    continue
                d = open(p, "rb").read()
            except OSError:
                continue
            for m in PAT.findall(d):
                u = m.decode("utf-8", "replace").rstrip(".,;\"'")
                out.setdefault(u, set()).add(os.path.relpath(p, root))
    return out


def main():
    res = {}
    for root, tag in ROOTS:
        got = collect(root)
        res[tag] = {u: sorted(v)[:3] for u, v in got.items()}
        print(tag, len(got), "urls")
    hosts = {}
    for tag, m in res.items():
        for u in m:
            h = re.sub(r"^[a-z]+://", "", u).split("/")[0].split(":")[0]
            hosts.setdefault(h, set()).add(tag)
    payload = {"by_source": res, "hosts": {h: sorted(t) for h, t in hosts.items()}}
    json.dump(payload, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("hosts:", sorted(hosts))
    print("->", OUT)


main()
