"""P3 提取器：从已重组抓包中拆出 AIGC multipart 字段与 .fbs 结果。

用法：
  python p3_extract_aigc.py <shot-dir>
"""
import json
import os
import re
import sys

FBS_MAGIC = b".8e232ed:8o2'2ud78a292ed"


def parse_multipart(body, boundary=None):
    if boundary is None:
        m = re.search(rb"boundary=([^\r\n;]+)", body[:4000], re.I)
        boundary = m.group(1).strip(b'"') if m else None
    out = {"boundary": None, "fields": [], "files": []}
    if not boundary:
        return out
    out["boundary"] = boundary.decode("utf-8", "replace")
    sep = b"--" + boundary
    parts = body.split(sep)
    for p in parts[1:]:
        if p.startswith(b"--"):
            break
        p = p.lstrip(b"\r\n")
        head_end = p.find(b"\r\n\r\n")
        if head_end < 0:
            continue
        head = p[:head_end].decode("utf-8", "replace")
        data = p[head_end + 4:]
        if data.endswith(b"\r\n"):
            data = data[:-2]
        name = re.search(r'name="([^"]*)"', head)
        fname = re.search(r'filename="([^"]*)"', head)
        item = {
            "name": name.group(1) if name else "",
            "filename": fname.group(1) if fname else "",
            "size": len(data),
            "ctype": (re.search(r"Content-Type:\s*(\S+)", head, re.I).group(1)
                      if re.search(r"Content-Type:\s*(\S+)", head, re.I) else ""),
        }
        if not data:
            continue
        if len(data) <= 4096:
            txt = data.decode("utf-8", "replace")
            if txt.isprintable() or txt.startswith("{"):
                item["value"] = txt[:2000]
                out["fields"].append(item)
                continue
        out["files"].append(item)
        out.setdefault("_file_data", []).append((item, data))
    return out


def extract_fbs(src_dir, out_dir):
    """在 read 流中按魔数切出 .fbs。"""
    raw = os.path.join(src_dir, "raw")
    found = []
    for name in sorted(os.listdir(raw)):
        if not name.endswith(".bin"):
            continue
        blob = open(os.path.join(raw, name), "rb").read()
        pos = 0
        while True:
            i = blob.find(FBS_MAGIC, pos)
            if i < 0:
                break
            # 容器尾：最后一段以 PNG IEND + 06 00 00 00 结束；此处先给保守边界
            j = blob.find(FBS_MAGIC, i + 24)
            end = j if j > 0 else len(blob)
            data = blob[i:end]
            tag = f"{name}_{i}"
            path = os.path.join(out_dir, "fbs_" + tag + ".fbs")
            with open(path, "wb") as f:
                f.write(data)
            found.append({"source": name, "offset": i, "size": len(data), "file": path,
                          "next_magic": j})
            pos = end
    return found


def main():
    src = sys.argv[1]
    out_dir = os.path.join(src, "artifacts")
    os.makedirs(out_dir, exist_ok=True)
    http = os.path.join(src, "http")

    gen = None
    gen_boundary = None
    for name in os.listdir(http):
        if not name.endswith(".body"):
            continue
        cand = os.path.join(http, name)
        data = open(cand, "rb").read()
        if b"/v1/api/aigc/task/generate" in data[:0]:
            continue
        head = os.path.join(http, name[:-5] + ".txt")
        if os.path.exists(head):
            h = open(head, "rb").read(4096)
            if b"aigc/task/generate" in h:
                gen = cand
                hm = re.search(r"boundary=([^\r\n;]+)", h.decode("utf-8", "replace"), re.I)
                gen_boundary = hm.group(1).strip().encode() if hm else None

    report = {"multipart": None, "fbs": None}
    if gen:
        body = open(gen, "rb").read()
        mp = parse_multipart(body, gen_boundary)
        saved = []
        for item, data in mp.pop("_file_data", []):
            p = os.path.join(out_dir, "part_" + (item["name"] or "blob") + ".bin")
            with open(p, "wb") as f:
                f.write(data)
            item["saved"] = p
            saved.append(item)
        report["multipart"] = {"source": gen, "size": len(body), **mp, "files_saved": saved}

    report["fbs"] = extract_fbs(src, out_dir)
    with open(os.path.join(src, "extract-report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report["multipart"], ensure_ascii=False, indent=2))
    print("fbs:", json.dumps(report["fbs"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
