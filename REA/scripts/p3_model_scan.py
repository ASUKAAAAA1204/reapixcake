"""P3: 在 pixcook 数字 ID 载荷中识别 AI 模型容器（离线）。

背景：P3-5 需要至少 2 个模型结构可解释。pixcook 的 2087 个数字 ID 条目
载荷此前判定为「明文自研记录格式」，但未排除其中夹带标准模型容器。

方法修正（2026-11-05）：
- 清单条目的 `off` 指向容器自身的 512 B tar 风格块头，块头 name 字段即数字 ID；
  块体（真正载荷）从 `off+512` 开始，长度取块头 size 字段（仅含 0-7 的数字按八进制读，
  否则按十进制），块体末尾按 512 B 零填充。此前把块头误读为「嵌套 mini-tar」，已纠正。
- 本脚本按上述偏移取出真实载荷，检测 tflite/zip/onnx/ncnn/MNN 特征与
  FlatBuffers 根表结构（MNN 模型即 FlatBuffers），并统计可打印率与熵。

产物：exports/p3-model-scan.json
"""
import json
import math
import re

PIXCOOK = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MANIFEST = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
OUT = r"D:\programss\REA\REA\exports\p3-model-scan.json"

OP_WORDS = ("Convolution", "Conv2D", "BatchNorm", "ReLU", "Softmax", "Pool",
            "InnerProduct", "Reshape", "Concat", "MNN")


def read_size(header):
    """块头 size 字段：全为 0-7 时按八进制，否则按十进制；越界返回 None。"""
    raw = header[124:136].split(b"\x00")[0].strip()
    if not raw or not raw.isdigit():
        return None
    s = raw.decode()
    if re.fullmatch(r"[0-7]+", s):
        return int(s, 8)
    return int(s)


def entropy(b):
    if not b:
        return 0.0
    freq = {}
    for c in b:
        freq[c] = freq.get(c, 0) + 1
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in freq.values()), 2)


def printable_ratio(b):
    if not b:
        return 0.0
    ok = sum(1 for c in b if 32 <= c < 127)
    return round(ok / len(b), 3)


def flatbuffer_ok(p):
    """FlatBuffers 根表快速校验：root offset + vtable soffset 一致性。"""
    if len(p) < 16:
        return None
    u32 = int.from_bytes(p[0:4], "little")
    if u32 < 8 or u32 % 4 or u32 >= len(p):
        return None
    i32 = int.from_bytes(p[u32:u32 + 4], "little", signed=True)
    if i32 > 0:
        return None
    vt = u32 - i32
    if vt < 4 or vt + 4 > len(p):
        return None
    vt_len = int.from_bytes(p[vt:vt + 2], "little")
    obj_len = int.from_bytes(p[vt + 2:vt + 4], "little")
    if vt_len < 4 or vt_len % 2 or obj_len == 0 or vt + vt_len > len(p):
        return None
    return {"root": u32, "vtable": vt, "vtable_len": vt_len, "object_len": obj_len}


def detect(head):
    """按载荷头部特征返回候选容器类型。"""
    hits = []
    if head[4:8] == b"TFL3":
        hits.append("tflite")
    if head[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        hits.append("zip(pytorch/onnx-bundle)")
    if head[:3] == b"MNN":
        hits.append("mnn-magic")
    if b"onnx" in head[:2048].lower():
        hits.append("onnx")
    if head[:8] == b"7767517\n":
        hits.append("ncnn")
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        hits.append("png")
    if head[:2] == b"\xff\xd8":
        hits.append("jpeg")
    return hits


manifest = json.load(open(MANIFEST, encoding="utf-8"))
entries = manifest["entries"]
numeric = [e for e in entries if re.fullmatch(r"\d{6,12}", str(e.get("name", "")))]

counts, candidates, flatbuf = {}, [], []
sizes, ents, printable = [], [], []
with open(PIXCOOK, "rb") as f:
    for e in numeric:
        f.seek(e["off"])
        header = f.read(512)
        size = read_size(header)
        avail = e["end"] - e["off"] - 512
        # 块头 size 若超出可用区，退回按「整条目减去头部、再去零尾」估计
        if size is None or size > avail or size <= 0:
            size = avail
        f.seek(e["off"] + 512)
        payload = f.read(min(size, 262144))
        sizes.append(size)
        ents.append(entropy(payload))
        printable.append(printable_ratio(payload[:4096]))
        kinds = detect(payload)
        fb = flatbuffer_ok(payload)
        if fb:
            flatbuf.append({"name": e["name"], "size": size, "fb": fb})
        mnn_pos = payload.find(b"MNN")
        if mnn_pos >= 0 and "mnn-magic" not in kinds:
            kinds.append("MNN-literal@%d" % mnn_pos)
        if kinds or fb:
            for k in kinds:
                counts[k] = counts.get(k, 0) + 1
            candidates.append({
                "name": e["name"],
                "size": size,
                "kinds": kinds,
                "flatbuffer": fb,
                "head_hex": payload[:16].hex(),
                "printable_ratio": printable_ratio(payload[:4096]),
                "entropy_64k": entropy(payload),
                "op_words": [w for w in OP_WORDS if w.encode() in payload],
            })

candidates.sort(key=lambda r: -r["size"])
sizes.sort()
ents.sort()
printable.sort()
ent_hi = sum(1 for x in ents if x >= 7.9)
summary = {
    "numeric_entries": len(numeric),
    "payload_size_min": sizes[0] if sizes else None,
    "payload_size_median": sizes[len(sizes) // 2] if sizes else None,
    "payload_size_max": sizes[-1] if sizes else None,
    "signature_counts": counts,
    "flatbuffer_candidates": len(flatbuf),
    "entropy_min": ents[0] if ents else None,
    "entropy_median": ents[len(ents) // 2] if ents else None,
    "entropy_max": ents[-1] if ents else None,
    "entropy_ge_7_9": ent_hi,
    "printable_median": printable[len(printable) // 2] if printable else None,
}
json.dump({"summary": summary, "candidates": candidates},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False))
for r in candidates[:10]:
    print(r["name"], r["size"], r["kinds"], r["flatbuffer"], r["head_hex"],
          r["printable_ratio"], r["entropy_64k"], r["op_words"])
print("->", OUT)
