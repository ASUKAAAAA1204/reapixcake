"""P2：pixcook 结构探测——按 512B tar 式头块顺序切分条目，导出可读文本条目与清单。

已确认：容器内 'ustar  \\0' 头块共 3123 个且全部 512B 对齐；头块的 size/checksum 字段
与标准 GNU tar 不一致（无法用 tar 工具直接解包），故按“相邻头块间隔”切分 payload。
"""
import json, os, re

P = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
EXP = r"D:\programss\REA\REA\exports"
HITS = os.path.join(EXP, "pixcook-tar-headers.json")
TEXTDIR = os.path.join(EXP, "pixcook-text")


def main():
    hits = sorted(json.load(open(HITS, encoding="utf-8")))
    sz = os.path.getsize(P)
    f = open(P, "rb")
    ents = []
    for i, h in enumerate(hits):
        f.seek(h)
        d = f.read(512)
        name = d[:100].rstrip(b"\x00").decode("utf-8", "replace")
        try:
            size = int(d[124:136].replace(b"\x00", b" ").strip() or b"0")
        except ValueError:
            size = -1
        typ = d[156:157].decode("latin1")
        ents.append({"off": h, "end": hits[i + 1] if i + 1 < len(hits) else sz,
                     "name": name, "size": size, "type": typ})
    f.close()

    texts = []
    f = open(P, "rb")
    for e in ents:
        if e["type"] != "0" or e["end"] <= e["off"] + 512:
            continue
        f.seek(e["off"] + 512)
        raw = f.read(e["end"] - e["off"] - 512)
        raw = raw.rstrip(b"\x00")
        if not raw:
            continue
        printable = sum(1 for b in raw if 32 <= b < 127 or b in (9, 10, 13))
        if printable / len(raw) >= 0.95:
            e["text_bytes"] = len(raw)
            e["head"] = raw[:80].decode("utf-8", "replace").replace("\n", " ")
            texts.append((e, raw))
    f.close()

    # 落盘文本条目
    for e, raw in texts:
        safe = re.sub(r"[^0-9A-Za-z._/-]", "_", e["name"]).strip("/") or f"id_{e['off']}"
        tgt = os.path.join(TEXTDIR, safe)
        os.makedirs(os.path.dirname(tgt) or TEXTDIR, exist_ok=True)
        with open(tgt, "wb") as w:
            w.write(raw)
        e["saved"] = os.path.relpath(tgt, EXP)

    summary = {
        "file_size": sz,
        "header_blocks": len(hits),
        "type0_files": sum(1 for e in ents if e["type"] == "0"),
        "type5_dirs": sum(1 for e in ents if e["type"] == "5"),
        "numeric_id_names": sum(1 for e in ents if e["name"].isdigit()),
        "text_entries": len(texts),
        "text_bytes_total": sum(e["text_bytes"] for e, _ in texts),
        "ext": {},
    }
    for e in ents:
        k = os.path.splitext(e["name"])[1].lower() or "(dir)"
        summary["ext"][k] = summary["ext"].get(k, 0) + 1
    with open(os.path.join(EXP, "pixcook-manifest.json"), "w", encoding="utf-8") as w:
        json.dump({"summary": summary, "entries": ents}, w, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("text sample:", [e["saved"] for e, _ in texts[:15]])
    print("path sample:", [e["name"] for e in ents if not e["name"].isdigit()][:20])


main()
