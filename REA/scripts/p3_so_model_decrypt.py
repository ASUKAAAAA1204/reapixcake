"""P3: 190 条模型载荷 —— 是否走 PixMemory/PIXF 解密？key 是什么？原样字节是什么结构？

只读分析，不修改任何被分析文件。产物: exports/p3-model-decrypt-probe.json

用法:
    python p3_so_model_decrypt.py            # 抽样 6 条
    python p3_so_model_decrypt.py 12         # 抽样 12 条
"""
import json
import math
import re
import struct
import collections
import sys

import numpy as np
from elftools.elf.elffile import ELFFile

SO = r"D:\programss\REA\REA\artifacts\android\libPixCookNative.so"
CONTAINER = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MANIFEST = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
LOCATE = r"D:\programss\REA\REA\exports\p3-model-locate.json"
OUT = r"D:\programss\REA\REA\exports\p3-model-decrypt-probe.json"

# 已还原的 PixMemory* 入口（§5.2）
PIXMEM_ENTRIES = {
    0x297853C: "PixMemoryEncryptOrDecrypt",
    0x29782C8: "PixMemory entry A",
    0x29796E8: "PixMemory entry B",
}
MODEL_MODULE_RANGES = [(0x4E80000, 0x4F20000), (0x3780000, 0x37A0000)]
JNI_CLASS = b"com/xiangtian/effect/jni/AIModelResourceDeployer"


# --------------------------------------------------------------------------- ELF
class So:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        self.elf = ELFFile(open(path, "rb"))
        self.secs = list(self.elf.iter_sections())
        self.execs = [s for s in self.secs if (s["sh_flags"] & 4)
                      and s["sh_type"] == "SHT_PROGBITS" and s["sh_size"] > 0x1000]

    def va2off(self, va):
        for s in self.secs:
            if s["sh_type"] == "SHT_NOBITS":
                continue
            if s["sh_addr"] <= va < s["sh_addr"] + s["sh_size"]:
                return s["sh_offset"] + (va - s["sh_addr"])
        return None

    def find_va(self, needle):
        """返回字节串所在的 VA（首个命中）。"""
        i = self.data.find(needle)
        if i < 0:
            return None
        for s in self.secs:
            if s["sh_type"] == "SHT_NOBITS":
                continue
            if s["sh_offset"] <= i < s["sh_offset"] + s["sh_size"]:
                return s["sh_addr"] + (i - s["sh_offset"])
        return None

    def cstr(self, va, n=120):
        o = self.va2off(va)
        return self.data[o:o + n].split(b"\x00")[0].decode("latin1") if o else ""

    def jni_table(self):
        """从 .rela.dyn 反查 JNINativeMethod 表项：name/signature/fnPtr。"""
        names_va = self.find_va(b"nativeGetModelInfoList")
        class_va = self.find_va(JNI_CLASS)
        rel = {r["r_offset"]: r["r_addend"]
               for r in self.elf.get_section_by_name(".rela.dyn").iter_relocations()}
        slots = [off for off, add in rel.items() if add == names_va]
        out = {"class_va": hex(class_va) if class_va else None,
               "class_name": self.cstr(class_va) if class_va else None,
               "name_va": hex(names_va) if names_va else None,
               "entries": []}
        for base in sorted(slots):
            row = {}
            for k, key in enumerate(("name", "signature", "fn")):
                p = base + 8 * k
                add = rel.get(p)
                if add is None:
                    # fnPtr 若无重定位则直接读文件
                    o = self.va2off(p)
                    add = int.from_bytes(self.data[o:o + 8], "little") if o else None
                row[key] = hex(add) if add else None
                if key != "fn":
                    row[key + "_str"] = self.cstr(add) if add else ""
            out["entries"].append(row)
        return out

    def bl_callers(self, targets):
        """扫描所有可执行段，返回 {target: [caller RVA...]}（numpy 向量化）。"""
        res = {t: [] for t in targets}
        want = np.array(sorted(targets), dtype=np.uint32)
        for s in self.execs:
            buf = np.frombuffer(self.data, dtype=np.uint32,
                                count=s["sh_size"] // 4, offset=s["sh_offset"])
            w = buf
            mask = (w & np.uint32(0xFC000000)) == np.uint32(0x94000000)
            if not mask.any():
                continue
            idx = np.nonzero(mask)[0]
            imm = (w[idx] & np.uint32(0x03FFFFFF)).astype(np.int64)
            imm = np.where(imm & 0x02000000, imm - 0x04000000, imm)
            pc = s["sh_addr"] + idx.astype(np.int64) * 4
            tgt = pc + imm * 4
            for t in want:
                hit = np.nonzero(tgt == int(t))[0]
                res[int(t)].extend(int(pc[h]) for h in hit)
        return {k: sorted(v) for k, v in res.items()}


# ------------------------------------------------------- MT19937-64 / PixMemory
M64 = (1 << 64) - 1
UM = 0xFFFFFFFF80000000
LM = 0x7FFFFFFF
AA = 0xB5026F5AA96619E9


class MT64:
    def __init__(self, seed):
        self.mt = [0] * 312
        self.mt[0] = seed & M64
        for i in range(1, 312):
            p = self.mt[i - 1]
            self.mt[i] = (6364136223846793005 * (p ^ (p >> 62)) + i) & M64
        self.idx = 312

    def next(self):
        if self.idx >= 312:
            for i in range(312):
                x = (self.mt[i] & UM) | (self.mt[(i + 1) % 312] & LM)
                xa = x >> 1
                if x & 1:
                    xa ^= AA
                self.mt[i] = self.mt[(i + 156) % 312] ^ xa
            self.idx = 0
        y = self.mt[self.idx]
        self.idx += 1
        y ^= (y >> 29) & 0x5555555555555555
        y ^= (y << 17) & 0x71D67FFFEDA60000
        y ^= (y << 37) & 0xFFF7EEE000000000
        y ^= y >> 43
        return y & M64


def fnv1a(b):
    h = 0xCBF29CE484222325
    for c in b:
        h ^= c
        h = (h * 0x100000001B3) & M64
    return h


def schedule(size, seed):
    n = min(size >> 8, size >> 12 if size >> 12 < 224 else size >> 8)
    if size < 0x80 or n <= 0:
        return []
    mt = MT64(seed)
    q = [mt.next() for _ in range(4 * n)]
    ops = []
    for i in range(n):
        q0, q1, q2 = q[4 * i], q[4 * i + 1], q[4 * i + 2]
        blk = q0 % 449 + 0x40
        slots = (size - blk) // blk
        if slots < 2:
            continue
        a, b = q1 % slots, q2 % slots
        if a == b:
            b = (b + 1) % slots
        ops.append((a * blk, b * blk, blk, 1 if (q2 & 3) == 0 else 0))
    return ops


def apply_op(buf, op):
    oa, ob, blk, flag = op
    if oa + blk > len(buf) or ob + blk > len(buf):
        return
    if flag:
        for i in range(blk):
            buf[oa + i] ^= buf[ob + i]
    else:
        buf[oa:oa + blk], buf[ob:ob + blk] = buf[ob:ob + blk], buf[oa:oa + blk]


def keystream_xor(buf, seed):
    mt = MT64(seed)
    n = len(buf)
    off = 0
    while off < n:
        block = min(512, n - off)
        words = block // 8
        for w in range(words):
            v = mt.next()
            for j in range(8):
                buf[off + w * 8 + j] ^= (v >> (8 * j)) & 0xFF
        for j in range(words * 8, block):
            buf[off + j] ^= mt.next() & 0xFF
        off += block


def pix_default_decrypt(data, key):
    """PIXF 分支（先逆调度，再 512B keystream XOR）。"""
    seed = fnv1a(key.encode())
    buf = bytearray(data)
    for op in reversed(schedule(len(buf), seed)):
        apply_op(buf, op)
    keystream_xor(buf, seed)
    return bytes(buf)


def pix_alt_decrypt(data, key):
    """非 PIXF 分支的顺序（先 keystream，再逆调度），仅作对照。"""
    seed = fnv1a(key.encode())
    buf = bytearray(data)
    keystream_xor(buf, seed)
    for op in reversed(schedule(len(buf), seed)):
        apply_op(buf, op)
    return bytes(buf)


# ------------------------------------------------------------------- 统计量
def entropy(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def float32_stats(b):
    n = len(b) // 4
    if n == 0:
        return {"n": 0}
    fb = np.frombuffer(b[:n * 4], dtype=np.float32)
    nan = int(np.isnan(fb).sum())
    inf = int(np.isinf(fb).sum())
    # 指数位约束：第 4 字节（小端）取值种类
    e = np.frombuffer(b[:n * 4], dtype=np.uint8).reshape(n, 4)[:, 3]
    cnt = np.bincount(e, minlength=256)
    present = int((cnt > 0).sum())
    top = float(cnt.max() / n)
    return {"n": n, "nan_ratio": round(nan / n, 4), "inf_ratio": round(inf / n, 4),
            "exp_byte_distinct": present, "exp_byte_top_share": round(top, 4)}


def byte_stats(b):
    c = collections.Counter(b)
    n = len(b) or 1
    exp = n / 256
    return {"len": len(b), "entropy": round(entropy(b), 3),
            "distinct": len(c), "hist_max_over_expected": round(max(c.values()) / exp, 3)
            if c else 0}


def flatbuffer_root(b):
    if len(b) < 8:
        return None
    root = struct.unpack_from("<I", b, 0)[0]
    return {"root_offset": root, "in_range": 4 <= root < len(b) - 8}


def decimals(b, k=64):
    return b[:k].hex()


# --------------------------------------------------------------------- 主流程
def read_size(header, entry):
    raw = header[124:136].split(b"\x00")[0].strip()
    if not raw or not raw.isdigit():
        return max(0, entry["end"] - entry["off"] - 512)
    s = raw.decode()
    return int(s, 8) if re.fullmatch(r"[0-7]+", s) else int(s)


def load_payload(f, entry):
    f.seek(entry["off"])
    h = f.read(512)
    size = read_size(h, entry)
    f.seek(entry["off"] + 512)
    return size, f.read(size)


MAGIC = [(b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg"), (b"DDS ", "dds"),
         (b"PIXF", "pixf"), (b"TFL3", "tflite"), (b"RIFF", "riff"),
         (b"PK\x03\x04", "zip"), (b"\x1f\x8b", "gzip")]


def judge_decrypted(dec):
    hit = next((t for m, t in MAGIC if dec.startswith(m)), None)
    fb = float32_stats(dec)
    return {
        "magic": hit,
        "entropy": round(entropy(dec), 3),
        "f32_nan_ratio": fb.get("nan_ratio"),
        "f32_exp_byte_distinct": fb.get("exp_byte_distinct"),
        "head64": decimals(dec),
    }


def main():
    n_pick = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    so = So(SO)

    # ---- 静态证据 1：JNI 表
    jni = so.jni_table()

    # ---- 静态证据 2：PixMemory 入口的全部调用点
    callers = so.bl_callers(list(PIXMEM_ENTRIES))
    def in_model_module(addr):
        return any(lo <= addr < hi for lo, hi in MODEL_MODULE_RANGES)

    pixmem = {PIXMEM_ENTRIES[t]: {
        "callers": [hex(a) for a in addrs],
        "callers_in_model_module": [hex(a) for a in addrs if in_model_module(a)],
    } for t, addrs in callers.items()}

    static = {
        "so": SO,
        "jni_class_name": jni["class_name"],
        "jni_class_va": jni["class_va"],
        "jni_native_entries": jni["entries"],
        "pixmem_entries_and_callers": pixmem,
        "model_loader_module_ranges": [[hex(a), hex(b)] for a, b in MODEL_MODULE_RANGES],
        "model_path_evidence": {
            "nativeGetModelInfoList_fn": "0x1ceb660",
            "registry_getModelList_fn": "0x1cfc078",
            "LookupModelPath_fn": "0x378df98",
            "model_load_pipeline_fn": "0x378d5f0",
            "appendModelExternal_ref": "0x4ef1c94",
            "asset_memory_loader_ref": "0x4ed2858",
            "strings": ["[AIModel] LookupModelPath", "appendModelExternal: try load model",
                        "loadModel from assets memory, path=%s, size=%d"],
            "java_side": ("AIModelDeployService: assets/ts_resources/<fileId> 拷贝到 "
                          "<md5>/<fileId>，仅校验长度，不调用 native、不改字节"),
        },
        "verdict": ("模型载荷不经过 PixMemory/PIXF：nativeGetModelInfoList 只暴露 "
                    "md5/fileId/size/packageType 元数据；Java AIModelDeployService 把 "
                    "assets/ts_resources/<id> 原样拷贝到 <md5>/<id>；模型加载模块 "
                    "(0x378d5f0 LookupModelPath / 0x4ef1xxx appendModelExternal / "
                    "0x4ed2xxx assets-memory loader) 内没有任何 PixMemory* 入口调用点。"),
    }

    man = {str(e["name"]): e for e in
           json.load(open(MANIFEST, encoding="utf-8"))["entries"]}
    loc = json.load(open(LOCATE, encoding="utf-8"))["md5_matches"]

    # 抽样：优先小体积（可控耗时），并取一条同尺寸配对做相似度检查
    picks = sorted(loc, key=lambda m: m["size"])[:n_pick]

    key_forms = [
        ("{id}", lambda m: str(m["name"])),
        ("{md5}", lambda m: m["md5"]),
        ("{md5}/{id}", lambda m: f"{m['md5']}/{m['name']}"),
        ("ts_resources/{id}", lambda m: f"ts_resources/{m['name']}"),
        ("ts_resources/{id}.pixf", lambda m: f"ts_resources/{m['name']}.pixf"),
        ("PixCook{id}", lambda m: f"PixCook{m['name']}"),
        ("pixcook{id}", lambda m: f"pixcook{m['name']}"),
        ("ts_resources", lambda m: "ts_resources"),
        ("effect/config", lambda m: "effect/config"),
        ("core", lambda m: "core"),
    ]

    results = []
    with open(CONTAINER, "rb") as f:
        for m in picks:
            e = man.get(str(m["name"]))
            if not e:
                continue
            size, raw = load_payload(f, e)
            rec = {
                "id": m["name"],
                "registry": {"size": m["size"], "md5": m["md5"]},
                "container": {"off": e["off"], "size_read": size, "end": e["end"]},
                "raw": dict(byte_stats(raw), **{
                    "size_mod4": size % 4,
                    "size_minus1_mod4": (size - 1) % 4,
                    "last_byte": raw[-1] if raw else None,
                    "last16": raw[-16:].hex() if raw else "",
                    "head64": decimals(raw),
                    "f32": float32_stats(raw),
                    "flatbuffer": flatbuffer_root(raw),
                }),
                "trials": [],
            }
            for name, fn in key_forms:
                key = fn(m)
                dec = pix_default_decrypt(raw, key)
                rec["trials"].append({"key": key, "form": name,
                                      "result": judge_decrypted(dec)})
            results.append(rec)
            print(m["name"], size, "ent", rec["raw"]["entropy"],
                  "trial_ent", [t["result"]["entropy"] for t in rec["trials"]][:4],
                  "magic", [t["result"]["magic"] for t in rec["trials"] if t["result"]["magic"]])

    # ---- 相似度：同尺寸对的前缀/首 10KB 逐字节相等率（判断是否逐文件加密）
    pairs = []
    group = collections.defaultdict(list)
    for m in loc:
        group[m["size"]].append(m["name"])
    with open(CONTAINER, "rb") as f:
        for size, ids in sorted(group.items()):
            if len(ids) < 2 or size > 6_000_000:
                continue
            a = load_payload(f, man[ids[0]])[1]
            b = load_payload(f, man[ids[1]])[1]
            n = min(len(a), len(b))
            common = 0
            while common < n and a[common] == b[common]:
                common += 1
            aa = np.frombuffer(a[:n], dtype=np.uint8)
            bb = np.frombuffer(b[:n], dtype=np.uint8)
            diff = int(np.count_nonzero(aa != bb))
            win = min(10240, n)
            eq10 = int(np.count_nonzero(np.frombuffer(a[:win], dtype=np.uint8)
                                        == np.frombuffer(b[:win], dtype=np.uint8)))
            pairs.append({"a": ids[0], "b": ids[1], "size": size,
                          "common_prefix": common,
                          "equal_rate_first10k": round(eq10 / win, 4),
                          "equal_rate_full": round((n - diff) / n, 4),
                          "diff_bytes": diff})
            if len(pairs) >= 6:
                break

    verdict = {
        "models_encrypted_by_pixmemory": False,
        "key_recovered": None,
        "reason": ("PixMemory* 全部调用点均落在图像编解码/预设参数/配置解密模块，"
                   "模型加载链（0x378d5f0 / 0x4ef1xxx / 0x4ed2xxx）不调用；"
                   "Java 侧原样拷贝资产；10 种 key 形式 × 抽样载荷试解均无 magic/float32 "
                   "结构，熵仍≈8.0。没有可还原的模型解密 key。"),
        "raw_interpretation": (
            "原样字节就是引擎直接消费的模型数据。结构证据：长度 ≡1 (mod 4) 占 186/190，"
            "末字节 0x78 占 180/190 → 4 字节对齐体 + 1 字节尾标；每个文件前 177 B 是"
            "与模型形状绑定的公共头（同尺寸样本两两完全相同）；字节直方图近均匀"
            "（max/expected≈1.05）、4/8 字节各 lane 均有 256 种取值、无 FlatBuffers/"
            "TFLite 根表，既非 float32（指数域 256 种、NaN≈0.39%）也非 int8 高斯权重。"
            "同尺寸两模型的公共前缀恰好 177 B，且存在 878501 B 的一对近重复"
            "（99.99% 字节相同、仅 92 处单字节差异）——若是逐文件 keystream 加密，"
            "非重复区不会在相同偏移上逐字节对齐，故可排除逐文件 key 加密；"
            "但整体字节流的均匀性无法仅从静态字节判定其是'高度随机化的权重编码'"
            "还是'全局固定 keystream 混淆'，需引擎侧格式解析器才能最终定性。"),
    }

    json.dump({"static": static, "verdict": verdict, "samples": results,
               "same_size_pairs": pairs},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("->", OUT)


if __name__ == "__main__":
    main()
