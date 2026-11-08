"""P4-B2: 将 native-ssl-rx.jsonl 的读分片重组为完整 HTTP 响应并与请求配对。

输入：exports/p4-flows/native-ssl-rx.jsonl（p4_native_ssl_hook.py --out ...）
输出：exports/p4-api-responses.json（按 host+method+path 去重后的响应样本）
      exports/p4-flows/native-pairs.jsonl（逐条配对明细，敏感值脱敏）

说明：SSL_read 每次最多返回 4096 B，同一 SSL* 的文本按时间序拼接后才能解析完整报文。
"""
import json
import os
import re
from urllib.parse import urlsplit

IN = r"D:\programss\REA\REA\exports\p4-flows\native-ssl-rx.jsonl"
OUT_SUM = r"D:\programss\REA\REA\exports\p4-api-responses.json"
OUT_PAIRS = r"D:\programss\REA\REA\exports\p4-flows\native-pairs.jsonl"

MAX_LEN = 0x7FFFFFFF
REQ_LINE = re.compile(r"(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) (\S+) HTTP/1\.[01]")
RES_LINE = re.compile(r"HTTP/1\.[01] (\d{3})")


def clean_text(rec):
    n = int(rec.get("len") or 0)
    if n <= 0 or n > MAX_LEN:
        return ""
    return rec.get("text") or ""


def load_groups():
    groups = {}
    order = 0
    with open(IN, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("event") or rec.get("dir") not in ("tx", "rx"):
                continue
            rec["_i"] = order
            order += 1
            groups.setdefault(rec.get("ssl") or "", []).append(rec)
    return groups


def parse_headers(raw):
    lines = raw.replace("\r\n", "\n").split("\n")
    headers = {}
    for ln in lines:
        if not ln:
            break
        if ":" in ln:
            k, v = ln.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return headers


def read_message(stream, pos, is_req):
    """从 pos 解析一条 HTTP 报文，返回 (data, next_pos) 或 (None, pos)。"""
    if is_req:
        m = REQ_LINE.search(stream, pos)
    else:
        m = RES_LINE.search(stream, pos)
    if not m:
        return None, pos
    head_end = stream.find("\r\n\r\n", m.start())
    if head_end < 0:
        head_end = stream.find("\n\n", m.start())
        if head_end < 0:
            return None, pos
        sep = 2
    else:
        sep = 4
    head = stream[m.start():head_end]
    headers = parse_headers(head)
    body_start = head_end + sep
    status = int(m.group(1)) if not is_req else None
    target = m.group(2) if is_req else ""

    if headers.get("transfer-encoding", "").lower() == "chunked":
        body_parts = []
        p = body_start
        while True:
            eol = stream.find("\r\n", p)
            if eol < 0:
                return None, pos
            size_s = stream[p:eol].split(";")[0].strip()
            try:
                size = int(size_s, 16)
            except ValueError:
                return None, pos
            p = eol + 2
            if size == 0:
                break
            body_parts.append(stream[p:p + size])
            p += size
            if stream[p:p + 2] == "\r\n":
                p += 2
        body = "".join(body_parts)
        next_pos = p
    else:
        try:
            need = int(headers.get("content-length", "0") or 0)
        except ValueError:
            need = 0
        body = stream[body_start:body_start + need]
        next_pos = body_start + need

    return {
        "method": m.group(1) if is_req else None,
        "target": target,
        "status": status,
        "headers": headers,
        "body": body,
    }, next_pos


def parse_stream(stream, is_req):
    out = []
    pos = 0
    while pos < len(stream):
        msg, nxt = read_message(stream, pos, is_req)
        if not msg:
            break
        out.append(msg)
        if nxt <= pos:
            break
        pos = nxt
    return out


SENSITIVE_KEY = re.compile(
    r'(?i)("(?:access_key_id|access_key_secret|security_token|token|im_key|'
    r'secret|sign|authorization|cookie|x-token|ts-token)[\w-]*"\s*:\s*")(?:\\.|[^"\\])*("|$)'
)


def redact(text):
    text = SENSITIVE_KEY.sub(r"\1<REDACTED>\2", text)
    text = re.sub(r"(?im)^((?:authorization|cookie|x-token|ts-token|x-sign)[^\r\n:]*):[^\r\n]*",
                  r"\1: <REDACTED>", text)
    text = re.sub(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_.-]+(?:\.[A-Za-z0-9_.-]+)?", "<JWT>", text)
    text = re.sub(r"1[3-9][0-9]{9}", lambda m: m.group(0)[:3] + "****" + m.group(0)[-4:], text)
    return text


def sanitize_source():
    """就地脱敏抓取原文，避免令牌/凭证留在 5 MB 级 jsonl 中。"""
    lines = []
    with open(IN, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except Exception:
                lines.append(line)
                continue
            if rec.get("text"):
                rec["text"] = redact(rec["text"])
            lines.append(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(IN, "w", encoding="utf-8") as f:
        f.writelines(lines)


def main():
    groups = load_groups()
    pairs = []
    for ssl, recs in groups.items():
        recs.sort(key=lambda r: (r.get("ts") or 0, r["_i"]))
        tx = "".join(clean_text(r) for r in recs if r["dir"] == "tx")
        rx = "".join(clean_text(r) for r in recs if r["dir"] == "rx")
        reqs = parse_stream(tx, True)
        ress = parse_stream(rx, False)
        for req, res in zip(reqs, ress):
            host = req["headers"].get("host", "")
            path = req["target"].split("?")[0]
            pairs.append({
                "conn": ssl,
                "host": host,
                "method": req["method"],
                "path": path,
                "target": req["target"],
                "status": res["status"],
                "req_len": len(req["body"]),
                "resp_len": len(res["body"]),
                "content_type": res["headers"].get("content-type", ""),
                "content_encoding": res["headers"].get("content-encoding", ""),
                "resp_head": redact(res["body"][:600]),
            })

    with open(OUT_PAIRS, "w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    summary = {}
    for p in pairs:
        key = p["host"] + " " + p["method"] + " " + p["path"]
        item = summary.setdefault(key, {
            "host": p["host"], "method": p["method"], "path": p["path"],
            "status": p["status"], "content_type": p["content_type"],
            "content_encoding": p["content_encoding"],
            "count": 0, "resp_len": p["resp_len"], "sample": p["resp_head"],
        })
        item["count"] += 1
        if p["resp_len"] > item["resp_len"]:
            item["resp_len"] = p["resp_len"]
            item["sample"] = p["resp_head"]

    out = {
        "source": os.path.basename(IN),
        "pairs": len(pairs),
        "unique_endpoints": len(summary),
        "endpoints": [summary[k] for k in sorted(summary)],
    }
    with open(OUT_SUM, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print("pairs=%d endpoints=%d -> %s" % (len(pairs), len(summary), OUT_SUM))
    for k in sorted(summary):
        print(" ", summary[k]["status"], k, summary[k]["resp_len"])
    sanitize_source()


if __name__ == "__main__":
    main()
