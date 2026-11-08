"""P6/A4: 按 Android so 还原的完整变换做离线回归。

流程（impl A：调度表由同一 MT64 生成，对应非 PIXF 分支的构造方式）：
  1. seed = FNV-1a 64(key)
  2. N = min(size>>8, size>>12<224 ? size>>12 : size>>8)
  3. 由 MT64(seed) 取 4N 个 qword，构造 N 条块操作
  4. 解密 = 逆序执行块操作（每条都是对合）→ 再按 512 B 块做 keystream XOR
产物：exports/p6-pixcipher-test.json
"""
import json
import math
import collections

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
    """返回块操作列表 [(offA, offB, blk, flag)]。flag=1 -> XOR，0 -> 交换。"""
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
        a = q1 % slots
        b = q2 % slots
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
    mv = memoryview(buf)
    n = len(buf)
    off = 0
    while off < n:
        block = min(512, n - off)
        words = block // 8
        for w in range(words):
            v = mt.next()
            for j in range(8):
                mv[off + w * 8 + j] ^= (v >> (8 * j)) & 0xFF
        for j in range(words * 8, block):
            mv[off + j] ^= mt.next() & 0xFF
        off += block


def decrypt(data, key_str):
    seed = fnv1a(key_str.encode())
    buf = bytearray(data)
    ops = schedule(len(buf), seed)
    for op in reversed(ops):
        apply_op(buf, op)
    keystream_xor(buf, seed)
    return bytes(buf), len(ops)


def ent(b):
    if not b:
        return 0.0
    c = collections.Counter(b)
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in c.values())


MAGIC = [(b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpeg"), (b"DDS ", "dds"),
         (b"PIXF", "pixf"), (b"TFL3", "tflite"), (b"RIFF", "riff"),
         (b"{", "json"), (b"\x1f\x8b", "gzip"), (b"PK\x03\x04", "zip")]


def main():
    man = json.load(open(r"D:\programss\REA\REA\exports\pixcook-manifest.json", encoding="utf-8"))
    entries = [e for e in man["entries"] if e.get("name", "").isdigit()]
    entries.sort(key=lambda e: e["off"])
    f = open(r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook", "rb")

    offs = sorted(e["off"] for e in entries)
    nxt = {offs[i]: offs[i + 1] for i in range(len(offs) - 1)}

    # 取 12 个体积适中的条目（解码耗时可控）
    picks = []
    for e in entries:
        size = nxt.get(e["off"], 0) - (e["off"] + 512) if e["off"] in nxt else 0
        if 20000 <= size <= 400000:
            picks.append((e["name"], e["off"], size))
        if len(picks) >= 12:
            break

    KEY_FORMS = ["{id}", "ts_resources/{id}", "assets/ts_resources/{id}",
                 "{id}.pixf", "PixCook{id}", "pixcook{id}"]

    out = []
    for name, off, size in picks:
        f.seek(off + 512)
        raw = f.read(size)
        rec = {"id": name, "size": size, "raw_entropy": round(ent(raw), 2), "trials": []}
        for kf in KEY_FORMS:
            key = kf.format(id=name)
            dec, nops = decrypt(raw, key)
            hit = next((t for m, t in MAGIC if dec.startswith(m)), None)
            rec["trials"].append({"key": key, "ops": nops,
                                  "ent": round(ent(dec), 2),
                                  "magic": hit})
        out.append(rec)
        print(name, size, "raw", rec["raw_entropy"],
              [(t["magic"], t["ent"]) for t in rec["trials"]])

    json.dump(out, open(r"D:\programss\REA\REA\exports\p6-pixcipher-test.json", "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    hits = sum(1 for r in out for t in r["trials"] if t["magic"])
    print("hits", hits)
    print("-> exports/p6-pixcipher-test.json")


if __name__ == "__main__":
    main()
