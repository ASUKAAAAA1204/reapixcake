"""P5 深度交叉验证：APK 资源结构、ts_resources 上下文、native 导出符号、双端 effect 清单对照。"""
import json, os, re, struct, zipfile

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p5-assets-deep.json"
DESK = r"D:\programss\REA\REA\exports\effect-decrypted"


def printable_runs(b, minlen=6):
    runs, cur = [], []
    for x in b:
        if 32 <= x < 127 or x in (9, 10, 13):
            cur.append(chr(x))
        else:
            if len(cur) >= minlen:
                runs.append("".join(cur))
            cur = []
    if len(cur) >= minlen:
        runs.append("".join(cur))
    return runs


def ctx(data, needle, before=400, after=1200):
    out = []
    start = 0
    while True:
        i = data.find(needle, start)
        if i < 0:
            break
        seg = data[max(0, i - before): i + len(needle) + after]
        out.append({"off": i, "runs": printable_runs(seg, 8)[:40]})
        start = i + 1
        if len(out) >= 40:
            break
    return out


def elf_symbols(data):
    """解析 ELF64 dynsym/dynstr，返回导出/导入函数名。"""
    try:
        if data[:4] != b"\x7fELF" or data[4] != 2:
            return {"error": "not elf64"}
        shoff = struct.unpack_from("<Q", data, 0x28)[0]
        shentsize = struct.unpack_from("<H", data, 0x3A)[0]
        shnum = struct.unpack_from("<H", data, 0x3C)[0]
        shstrndx = struct.unpack_from("<H", data, 0x3E)[0]
        secs = []
        for i in range(shnum):
            o = shoff + i * shentsize
            name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from("<IIQQQQIIQQ", data, o)
            secs.append(dict(name=name, typ=typ, off=off, size=size, link=link, entsize=entsize))
        strtab = secs[shstrndx]
        names = []
        dynsym = dynstr = None
        for s in secs:
            nm = data[strtab["off"] + s["name"]:].split(b"\x00", 1)[0].decode("latin-1")
            if nm == ".dynsym":
                dynsym = s
            elif nm == ".dynstr":
                dynstr = s
        if not dynsym or not dynstr:
            return {"error": "no dynsym"}
        n = dynsym["size"] // 24
        syms = []
        for i in range(n):
            o = dynsym["off"] + i * 24
            st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from("<IBBHQQ", data, o)
            if not st_name:
                continue
            nm = data[dynstr["off"] + st_name:].split(b"\x00", 1)[0].decode("latin-1")
            syms.append({
                "name": nm,
                "bind": st_info >> 4,
                "type": st_info & 0xF,
                "shndx": st_shndx,
                "size": st_size,
            })
        return {"count": len(syms), "syms": syms}
    except Exception as e:
        return {"error": repr(e)}


def main():
    res = {}
    with zipfile.ZipFile(APK) as z:
        infos = z.infolist()
        entries = [{"name": i.filename, "size": i.file_size, "comp": i.compress_size} for i in infos]
        res["entries"] = len(entries)
        res["total_uncompressed"] = sum(e["size"] for e in entries)

        # assets 二级目录聚合
        agg = {}
        for e in entries:
            if not e["name"].startswith("assets/"):
                continue
            parts = e["name"].split("/")
            key = "/".join(parts[:2]) if len(parts) > 1 else "assets"
            a = agg.setdefault(key, {"count": 0, "bytes": 0})
            a["count"] += 1
            a["bytes"] += e["size"]
        res["assets_dirs"] = sorted(
            [{"dir": k, **v} for k, v in agg.items()], key=lambda x: -x["bytes"])

        # 大文件（>1MB）
        big = sorted([e for e in entries if e["size"] > 1_000_000], key=lambda x: -x["size"])
        res["largest"] = big[:80]

        # 疑似模型/资源文件
        pat = re.compile(r"(\.mnn|\.onnx|\.pt$|\.param|\.bin|\.dat$|\.pak|\.bundle|\.zip$|\.7z$|\.tar$|\.db$|\.model|\.tflite|\.rknn|\.ncnn)")
        res["model_like"] = sorted(
            [e for e in entries if pat.search(e["name"].lower())], key=lambda x: -x["size"])[:200]
        res["ts_entries"] = [e for e in entries if "ts_resources" in e["name"].lower()]

        # 检查 effect 配置目录名
        android_effects = set()
        for e in entries:
            m = re.match(r"assets/effect/config/([^/]+)/effect\.json$", e["name"])
            if m:
                android_effects.add(m.group(1))
        res["android_effect_config_names"] = sorted(android_effects)
        res["android_effect_config_count"] = len(android_effects)

        # JNI / native
        native = {}
        for lib in ("lib/arm64-v8a/libPixCookNative.so", "lib/arm64-v8a/libcamerawirelesscontrol.so",
                    "lib/arm64-v8a/libCC0000006AA3B68100031FB3A32FD7B1.so", "lib/arm64-v8a/libn.so"):
            try:
                data = z.read(lib)
            except KeyError:
                continue
            syms = elf_symbols(data)
            jni = [s for s in syms.get("syms", []) if s["name"].startswith("Java_")]
            exports = [s for s in syms.get("syms", []) if s["bind"] == 1]
            native[lib] = {
                "size": len(data),
                "sym_total": syms.get("count"),
                "jni": sorted(jni, key=lambda x: x["name"]),
                "exports_sample": sorted([s["name"] for s in exports])[:400],
            }
            if lib.endswith("libPixCookNative.so"):
                native[lib]["ts_ctx"] = ctx(data, b"ts_resources")
                native[lib]["pixcook_ctx"] = ctx(data, b"pixcook")[:10]
                native[lib]["effect_ctx"] = ctx(data, b"effect.json")[:10]
                native[lib]["model_ctx"] = ctx(data, b"meanshape")[:6]
        res["native"] = native

        for dex in ("classes5.dex", "classes6.dex"):
            data = z.read(dex)
            res.setdefault("dex_ts_ctx", {})[dex] = ctx(data, b"ts_resources", 300, 900)[:20]

    # 桌面端 effect 清单
    desk = {}
    for root, _, files in os.walk(DESK):
        for f in files:
            if f == "effect.json":
                rel = os.path.relpath(os.path.join(root, f), DESK).replace("\\", "/")
                desk[rel.split("/")[0] + "/" + rel.split("/")[1] if "/" in rel else rel] = True
    res["desktop_effect_dirs"] = sorted(desk)
    res["desktop_effect_count"] = len(desk)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)

    print("entries", res["entries"], "uncompressed", res["total_uncompressed"])
    print("assets dirs", len(res["assets_dirs"]))
    for d in res["assets_dirs"][:20]:
        print(f"  {d['dir']:<70} {d['count']:>5} {d['bytes']:>14,}")
    print("largest:")
    for e in res["largest"][:25]:
        print(f"  {e['size']:>12,}  {e['name']}")
    print("model_like", len(res["model_like"]))
    for e in res["model_like"][:25]:
        print(f"  {e['size']:>12,}  {e['name']}")
    print("ts_entries", len(res["ts_entries"]))
    for e in res["ts_entries"][:20]:
        print("  ", e["name"], e["size"])
    print("android effect config", res["android_effect_config_count"], res["android_effect_config_names"][:30])
    print("desktop effect dirs", res["desktop_effect_count"])
    for lib, v in native.items():
        print(lib, "sym_total", v["sym_total"], "jni", len(v["jni"]))
        for s in v["jni"][:30]:
            print("   JNI", s["name"])
    print("->", OUT)


if __name__ == "__main__":
    main()
