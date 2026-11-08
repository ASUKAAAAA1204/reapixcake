"""P4-B2: 解析 native-ssl.jsonl 中的 HTTP/1.1 明文请求。

输入：exports/p4-flows/native-ssl.jsonl（p4_native_ssl_hook.py 产物）
输出：exports/p4-flows/native-requests.jsonl（方法/主机/路径/头/体，敏感头脱敏）
      exports/p4-native-summary.json（按主机+方法+路径去重统计）
"""
import json
import os
import re

IN = r"D:\programss\REA\REA\exports\p4-flows\native-ssl.jsonl"
OUT_REQ = r"D:\programss\REA\REA\exports\p4-flows\native-requests.jsonl"
OUT_SUM = r"D:\programss\REA\REA\exports\p4-native-summary.json"

SENSITIVE = {"authorization", "cookie", "set-cookie", "ts-token", "x-token", "token",
             "device-id", "track-point", "x-request-id", "x-request-timestamp",
             "sign", "x-sign", "x-signature"}


def redact(k, v):
    k = k.lower()
    if k in SENSITIVE:
        return "<REDACTED:%d>" % len(v)
    v = re.sub(r"(eyJ[A-Za-z0-9_-]{6,})\.eyJ[A-Za-z0-9_.-]+", r"\1.<JWT>", v)
    v = re.sub(r"([0-9]{11})", lambda m: m.group(1)[:3] + "****" + m.group(1)[-4:], v)
    return v


def parse_http(text):
    if not text:
        return None
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines:
        return None
    m = re.match(r"^(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) (\S+) HTTP/1\.[01]$", lines[0])
    if not m:
        return None
    method, target = m.group(1), m.group(2)
    headers = {}
    i = 1
    for i in range(1, len(lines)):
        if lines[i] == "":
            break
        if ": " in lines[i]:
            k, v = lines[i].split(": ", 1)
            headers[k] = v
    body = "\n".join(lines[i + 1:]).strip()
    host = headers.get("Host", "")
    return {
        "method": method,
        "host": host,
        "path": target.split("?")[0],
        "target": target,
        "headers": {k: redact(k, v) for k, v in headers.items()},
        "body_len": len(body),
        "body": body[:800] if body else "",
    }


def load_tx():
    out = []
    for line in open(IN, encoding="utf-8"):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("dir") == "tx":
            out.append(rec)
    return out


def parse_group(recs, seen, reqs):
    """按同一 SSL 对象（连接）内顺序解析：头部记录后紧跟其请求体。"""
    i = 0
    while i < len(recs):
        rec = recs[i]
        p = parse_http(rec.get("text"))
        i += 1
        if not p:
            continue
        try:
            need = int(p["headers"].get("Content-Length", "0") or 0)
        except ValueError:
            need = 0
        body = []
        got = 0
        while need > 0 and got < need and i < len(recs):
            nxt = recs[i].get("text") or ""
            body.append(nxt)
            got += len(nxt)
            i += 1
        p["body_len"] = got
        p["body"] = "".join(body)[:800]
        key = (p["host"], p["method"], p["path"])
        if key in seen:
            continue
        seen.add(key)
        p["t"] = rec.get("ts")
        p["conn"] = rec.get("ssl", "")
        reqs.append(p)


def main():
    if not os.path.exists(IN):
        print("missing", IN)
        return
    seen = set()
    reqs = []
    groups = {}
    for rec in load_tx():
        groups.setdefault(rec.get("ssl", ""), []).append(rec)
    for recs in groups.values():
        parse_group(recs, seen, reqs)

    with open(OUT_REQ, "w", encoding="utf-8") as f:
        for r in reqs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    hosts = {}
    for r in reqs:
        hosts.setdefault(r["host"], []).append(r["method"] + " " + r["path"])
    summary = {"count": len(reqs), "hosts": {h: v for h, v in sorted(hosts.items())}}
    with open(OUT_SUM, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)

    print("requests=%d hosts=%d -> %s" % (len(reqs), len(hosts), OUT_REQ))
    for h, v in sorted(hosts.items()):
        print(" ", h, len(v))


if __name__ == "__main__":
    main()
