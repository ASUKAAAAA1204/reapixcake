"""P4-3/4：从客户端日志还原端点地图与鉴权线索（query 值脱敏）。"""
import json, os, re

LOGS = r"D:\programss\REA\像素蛋糕\.PixCake-qt_pro Workspace\logs"
OUT_J = r"D:\programss\REA\REA\exports\p4-endpoints.json"
OUT_A = r"D:\programss\REA\REA\exports\p4-auth-lines.txt"
URL = re.compile(r"(?:https?|wss)://[A-Za-z0-9._-]+(?:/[^\s\"'<>]*)?")
SENS = re.compile(r"(?i)(token|ticket|secret|sign|key|password|code)=([^&\"'\s]+)")
AUTH_KW = re.compile(r"(?i)(token|refresh|login|logout|sign|sts|oss|device|nonce|timestamp|verify|captcha|risk)")


def redact(s):
    return SENS.sub(lambda m: m.group(1) + "=***", s)


def main():
    hosts = {}
    auth_lines = []
    n_files = 0
    for dp, _dn, fn in os.walk(LOGS):
        for f in fn:
            if not f.lower().endswith(".txt"):
                continue
            p = os.path.join(dp, f)
            n_files += 1
            try:
                lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
            except OSError:
                continue
            for ln in lines:
                if "pixcakeai.com" not in ln and "pixcheese.com" not in ln and "pixcakepc" not in ln:
                    continue
                for m in URL.findall(ln):
                    u = redact(m.rstrip("-,.;"))
                    rest = u.split("://", 1)[1]
                    host = rest.split("/", 1)[0]
                    path = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
                    hosts.setdefault(host, {}).setdefault(path, 0)
                    hosts[host][path] += 1
                if AUTH_KW.search(ln) and len(auth_lines) < 4000:
                    auth_lines.append(redact(ln.strip())[:300])
    out = {h: {"paths": dict(sorted(v.items(), key=lambda x: -x[1]))} for h, v in sorted(hosts.items())}
    json.dump({"source_files": n_files, "hosts": out}, open(OUT_J, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(OUT_A, "w", encoding="utf-8").write("\n".join(auth_lines))
    for h, v in out.items():
        print(f"{h}  paths={len(v['paths'])}")
        for pth, c in list(v["paths"].items())[:6]:
            print(f"   {c:>3}x {pth[:110]}")
    print(f"logs={n_files} auth_lines={len(auth_lines)}")
    print("->", OUT_J, OUT_A)


main()
