"""P2：Qt RCC(qres) 解析器——按 Qt 5.15 rcc.cpp 实际二进制布局解析并产出清单/解包。

布局（Qt 源码 src/tools/rcc/rcc.cpp 依据）：
  header: magic 'qres'(4) version(4) treeOff(4) dataOff(4) namesOff(4) [flags(4) if version>=3]
  node (version>=2 = 22B, version==1 = 14B):
    dir : nameOff(4) flags(2) childCount(4) childOff(4) [lastmod(8)]
    file: nameOff(4) flags(2) country(2) language(2) dataOff(4) [lastmod(8)]
  name entry: length(2) hash(4) UTF-16BE chars(2*length)
  data entry: storedSize(4) + payload；压缩时 payload = qCompress 输出(内层 4B 原始长度 + zlib)
  flags: Compressed=0x01  Directory=0x02  CompressedZstd=0x04
"""
import json, os, struct, sys, zlib

RES = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources"
EXPORTS = r"D:\programss\REA\REA\exports"
OUTDIR = os.path.join(EXPORTS, "rcc")

F_COMP, F_DIR, F_ZSTD = 0x01, 0x02, 0x04


def be32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def be16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def parse(path):
    d = open(path, "rb").read()
    assert d[:4] == b"qres", "not qres"
    version = be32(d, 4)
    tree_off, data_off, name_off = be32(d, 8), be32(d, 12), be32(d, 16)
    flags = be32(d, 20) if version >= 3 else 0
    node_size = 22 if version >= 2 else 14
    span = len(d) - tree_off
    n_nodes, rem = divmod(span, node_size)
    assert rem == 0, f"tree span {span} not multiple of node {node_size}"

    def name_at(off):
        p = name_off + off
        n = be16(d, p)
        return d[p + 6:p + 6 + 2 * n].decode("utf-16-be", "replace")

    nodes = []
    for i in range(n_nodes):
        base = tree_off + i * node_size
        no = be32(d, base)
        fl = be16(d, base + 4)
        if fl & F_DIR:
            nodes.append({"name_off": no, "flags": fl, "count": be32(d, base + 6),
                          "child": be32(d, base + 10)})
        else:
            nodes.append({"name_off": no, "flags": fl, "country": be16(d, base + 6),
                          "lang": be16(d, base + 8), "doff": be32(d, base + 10)})

    entries = []  # 展开后的绝对路径清单
    stack = [(0, "")]  # (node index, path prefix)
    while stack:
        idx, prefix = stack.pop()
        n = nodes[idx]
        for ci in range(n["child"], n["child"] + n["count"]):
            c = nodes[ci]
            cname = name_at(c["name_off"])
            rel = (prefix + "/" + cname) if prefix else cname
            if c["flags"] & F_DIR:
                entries.append({"path": rel, "dir": True})
                stack.append((ci, rel))
            else:
                blob = d[data_off + c["doff"]:]
                stored = be32(blob, 0)
                entries.append({"path": rel, "dir": False, "flags": c["flags"],
                                "doff": c["doff"], "stored": stored})

    # 解压与大小校验
    ok = fail = 0
    for e in entries:
        if e["dir"]:
            continue
        blob = d[data_off + e["doff"]: data_off + e["doff"] + 4 + e["stored"]]
        if e["flags"] & F_COMP:
            try:
                e["usize"] = be32(blob, 4)
                e["payload"] = zlib.decompress(blob[8:])
                ok += 1
            except Exception as ex:
                e["usize"] = be32(blob, 4)
                e["payload"] = None
                e["err"] = str(ex)
                fail += 1
        else:
            e["payload"] = blob[4:]
            e["usize"] = len(e["payload"])
            ok += 1
    return {"path": path, "version": version, "flags": flags, "size": len(d),
            "nodes": n_nodes, "data_off": data_off, "name_off": name_off,
            "tree_off": tree_off, "entries": entries, "blob": d,
            "ok": ok, "fail": fail}


def main():
    do_extract = "--extract" in sys.argv
    summary = []
    for fn in ["PixCakeMaterial.rcc", "PixCakeSequenceFrame.rcc"]:
        fp = os.path.join(RES, fn)
        r = parse(fp)
        files = [e for e in r["entries"] if not e["dir"]]
        dirs = [e for e in r["entries"] if e["dir"]]
        ext = {}
        for e in files:
            k = os.path.splitext(e["path"])[1].lower() or "(none)"
            ext[k] = ext.get(k, 0) + 1
        s = {"file": fn, "qres_version": r["version"], "flags": r["flags"],
             "size": r["size"], "nodes": r["nodes"], "dirs": len(dirs), "files": len(files),
             "compressed": sum(1 for e in files if e["flags"] & F_COMP),
             "decomp_ok": r["ok"], "decomp_fail": r["fail"],
             "sum_usize": sum(e["usize"] for e in files),
             "ext": sorted(ext.items(), key=lambda x: -x[1])[:15],
             "sample": [e["path"] for e in files[:12]]}
        summary.append(s)
        print(json.dumps(s, ensure_ascii=False, indent=2))
        man = os.path.join(EXPORTS, f"rcc-manifest-{fn}.json")
        with open(man, "w", encoding="utf-8") as f:
            json.dump({"file": fn, "version": r["version"], "entries": [
                {k: v for k, v in e.items() if k != "payload"} for e in r["entries"]]},
                f, ensure_ascii=False, indent=1)
        print(f"[清单] {man}")
        if do_extract:
            root = os.path.join(OUTDIR, os.path.splitext(fn)[0])
            for e in r["entries"]:
                tgt = os.path.join(root, e["path"])
                if e["dir"]:
                    os.makedirs(tgt, exist_ok=True)
                elif e["payload"] is not None:
                    os.makedirs(os.path.dirname(tgt), exist_ok=True)
                    with open(tgt, "wb") as f:
                        f.write(e["payload"])
            print(f"[解包] {root}")
    with open(os.path.join(EXPORTS, "p2-rcc-summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)


main()
