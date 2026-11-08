"""P4：额度与工程基线快照（零额度）。

产物：exports/p3-aigc-shot/baseline.json
"""
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime

EXE = r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe"
WS = r"D:\programss\REA\像素蛋糕\.PixCake-qt_pro Workspace"
LOG_ROOT = os.path.join(WS, "logs")
OUT = r"D:\programss\REA\REA\exports\p3-aigc-shot\baseline.json"


def sha256(path, limit=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def latest_log():
    best = None
    for root, _, files in os.walk(LOG_ROOT):
        for fn in files:
            if fn == "pixcake-aigc.txt":
                p = os.path.join(root, fn)
                m = os.path.getmtime(p)
                if best is None or m > best[0]:
                    best = (m, p)
    return best[1] if best else None


def quota(log_path):
    """提取最近一次各 AIGC 工具的总量/已用/剩余。"""
    if not log_path:
        return []
    rows = []
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = re.search(r"totalFreeCount= (\d+) usedFreeCount= (\d+) remainingFreeCount= (-?\d+)", line)
            if not m:
                continue
            tm = re.search(r"\[(\d\d:\d\d:\d\d)", line)
            tool = ""
            for key in ("oldphoto_restore", "inpaint", "outpaint", "scene", "remove_prop", "erase"):
                if key in line:
                    tool = key
                    break
            rows.append({"time": tm.group(1) if tm else "",
                         "tool_hint": tool,
                         "total": int(m.group(1)), "used": int(m.group(2)),
                         "remaining": int(m.group(3))})
    return rows[-6:]


def instances():
    proj = os.path.join(WS, "project")
    out = []
    if not os.path.isdir(proj):
        return out
    for user in os.listdir(proj):
        up = os.path.join(proj, user)
        if not os.path.isdir(up):
            continue
        for inst in os.listdir(up):
            cache = os.path.join(up, inst, "thumbnail_cache", "project")
            out.append({"user": user, "instance": inst,
                        "has_cache": os.path.isdir(cache)})
    return out


def main():
    log_path = latest_log()
    info = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "exe": EXE,
        "exe_sha256": sha256(EXE),
        "latest_aigc_log": log_path,
        "quota_last": quota(log_path),
        "workspace": WS,
        "instances": instances(),
        "processes": [],
        "hooks_verified": ["libssl!SSL_write", "libssl!SSL_read",
                           "Qt5Network!QNetworkAccessManager::post",
                           "Qt5Core!qUncompress",
                           "Qt5Gui!QImage::fromData(uchar*)", "Qt5Gui!QImage::fromData(QByteArray)"],
        "note": "零额度基线；不触发生成、不点击导出",
    }
    try:
        ps = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-Process pixcake,pix-worker -ErrorAction SilentlyContinue | "
             "Select-Object Id,ProcessName,StartTime | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=30)
        raw = ps.stdout.strip()
        if raw:
            data = json.loads(raw)
            info["processes"] = data if isinstance(data, list) else [data]
    except Exception as exc:
        info["process_error"] = str(exc)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: info[k] for k in ("generated_at", "quota_last", "processes")},
                     ensure_ascii=False, indent=2))
    print("->", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
