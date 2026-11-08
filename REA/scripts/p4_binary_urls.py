"""P4：从安装目录 PE/DLL 提取 URL 与 API 主机痕迹。"""
import os, re

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2"
OUT = r"D:\programss\REA\REA\exports\p4-binary-urls.txt"
PAT = re.compile(rb"(?:https?://|wss?://)[A-Za-z0-9._~:/?#\[\]@!$&()*+,;=%-]{6,180}")
HOST = re.compile(rb"[A-Za-z0-9-]{2,40}\.(?:pixcakeai|pixcheese|pixcake)[a-z.]{0,10}")
API = re.compile(rb"(?<![A-Za-z0-9_])/(?:api|openapi|gateway|v\d{1,2})/[A-Za-z0-9_/-]{2,80}")


def main():
    with open(OUT, "w", encoding="utf-8") as w:
        for dp, _dn, fn in os.walk(ROOT):
            for f in fn:
                if not f.lower().endswith((".exe", ".dll")):
                    continue
                p = os.path.join(dp, f)
                try:
                    d = open(p, "rb").read()
                except OSError:
                    continue
                urls = sorted({m.decode("ascii", "replace") for m in PAT.findall(d)})
                hosts = sorted({m.decode("ascii", "replace") for m in HOST.findall(d)})
                apis = sorted({m.decode("ascii", "replace") for m in API.findall(d)})
                if urls or hosts or apis:
                    w.write(f"\n===== {os.path.relpath(p, ROOT)} ({len(d)} B)\n")
                    for u in urls[:80]:
                        w.write(f"URL  {u}\n")
                    for h in hosts[:40]:
                        w.write(f"HOST {h}\n")
                    for a in apis[:80]:
                        w.write(f"API  {a}\n")
                    print(os.path.relpath(p, ROOT), "urls", len(urls), "hosts", len(hosts), "apis", len(apis))
    print("->", OUT)


main()
