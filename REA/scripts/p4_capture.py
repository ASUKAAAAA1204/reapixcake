"""mitmproxy 抓包 addon：只落自有账号的请求元数据，敏感头脱敏。"""
import json, os, re, time

OUTDIR = r"D:\programss\REA\REA\exports\p4-flows"
LOG = os.path.join(OUTDIR, "flows.jsonl")
BODY = os.path.join(OUTDIR, "bodies")
os.makedirs(BODY, exist_ok=True)

SENSITIVE = {"authorization", "cookie", "set-cookie", "proxy-authorization", "x-token", "token",
             "x-device-id", "deviceid", "sign", "x-sign", "x-signature"}
_seq = [0]


def redact(k, v):
    k = k.lower()
    if k in SENSITIVE:
        return "<REDACTED:%d>" % len(v)
    v = re.sub(r"(eyJ[A-Za-z0-9_-]{6,})[A-Za-z0-9_.-]+", r"\1<JWT>", v)
    v = re.sub(r"([0-9]{11})", lambda m: m.group(1)[:3] + "****" + m.group(1)[-4:], v)
    return v


def write(obj):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def request(flow):
    _seq[0] += 1
    flow.id = str(_seq[0])
    h = {k: redact(k, v) for k, v in flow.request.headers.items()}
    write({
        "t": time.strftime("%H:%M:%S"), "id": flow.id, "type": "req",
        "method": flow.request.method, "url": flow.request.pretty_url.split("?")[0],
        "host": flow.request.host, "path": flow.request.path.split("?")[0],
        "headers": h, "size": len(flow.request.raw_content or b""),
    })


def response(flow):
    ct = flow.response.headers.get("content-type", "")
    info = {
        "t": time.strftime("%H:%M:%S"), "id": getattr(flow, "id", "?"), "type": "res",
        "status": flow.response.status_code, "host": flow.request.host,
        "path": flow.request.path.split("?")[0], "content_type": ct,
        "size": len(flow.response.raw_content or b""),
        "headers": {k: redact(k, v) for k, v in flow.response.headers.items()},
    }
    body = flow.response.raw_content or b""
    if "json" in ct and len(body) < 2_000_000:
        try:
            obj = json.loads(body)
            info["json_keys"] = list(obj)[:30] if isinstance(obj, dict) else "list"
            info["json_preview"] = json.dumps(obj, ensure_ascii=False)[:800]
            p = os.path.join(BODY, f"{info['id']}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=1)
            info["body_file"] = p
        except Exception:
            info["json_preview"] = body[:200].decode("utf-8", "replace")
    write(info)


def tls_failed_client(data):
    host = getattr(data, "sni", None) or getattr(getattr(data, "conn", None), "sni", None) or "?"
    write({"t": time.strftime("%H:%M:%S"), "type": "tls_failed_client",
           "host": str(host), "error": "client rejected mitm CA"})


def tls_failed_server(data):
    write({"t": time.strftime("%H:%M:%S"), "type": "tls_failed_server",
           "host": str(getattr(data, "server", "?")), "error": "upstream tls failed"})


def error(flow):
    write({"t": time.strftime("%H:%M:%S"), "id": getattr(flow, "id", "?"), "type": "error",
           "host": flow.request.host, "path": flow.request.path.split("?")[0],
           "error": str(flow.error)})
