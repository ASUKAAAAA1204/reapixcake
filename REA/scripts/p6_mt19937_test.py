"""P6: 验证「MT19937-64 keystream XOR」假设。

依据（libPixCookNative.so 0x29789d0 区段反汇编）：
- FNV-1a 64 求 key 字符串摘要
- splitmix64 常量 0x5851F42D4C957F2D +1 初始化 312 字状态
- mag01 = 0xB5026F5AA96619E9
- 修匀常量 0x5555555555555555 / 0x71D67FFFEDA60000 / 0xFFF7EEE000000000, 位移 29/17/37/43
=> 标准 MT19937-64。本脚本用候选 key 生成 keystream 与载荷 XOR。
"""
import zipfile, math, collections, itertools, os, re

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
M64 = (1 << 64) - 1
AA = 0xB5026F5AA96619E9
UM = 0xFFFFFFFF80000000
LM = 0x7FFFFFFF


class MT64:
    def __init__(self, seed, lm=LM):
        self.mt = [0] * 312
        self.mt[0] = seed & M64
        for i in range(1, 312):
            p = self.mt[i - 1]
            self.mt[i] = (6364136223846793005 * (p ^ (p >> 62)) + i) & M64
        self.idx = 312
        self.lm = lm

    def next(self):
        if self.idx >= 312:
            for i in range(312):
                x = (self.mt[i] & UM) | (self.mt[(i + 1) % 312] & self.lm)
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
        y ^= (y >> 43)
        return y & M64


def fnv1a(s: bytes):
    h = 0xcbf29ce484222325
    for c in s:
        h ^= c
        h = (h * 0x100000001b3) & M64
    return h


def keystream_xor(data, seed, lm=LM):
    mt = MT64(seed, lm)
    out = bytearray(data)
    n = len(out) // 8
    for i in range(n):
        w = mt.next()
        o = i * 8
        for k in range(8):
            out[o + k] ^= (w >> (8 * k)) & 0xFF
    # 尾部按字节取同一套 keystream 的高位字节
    rest = len(out) - n * 8
    if rest:
        w = mt.next()
        for k in range(rest):
            out[n * 8 + k] ^= (w >> (8 * k)) & 0xFF
    return bytes(out)


def ent(b):
    c = collections.Counter(b)
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in c.values())


z = zipfile.ZipFile(APK)
IDS = [n.split("/")[-1] for n in z.namelist()
       if n.startswith("assets/ts_resources/") and n.split("/")[-1].isdigit()][:6]

KEY_FORMS = [
    lambda i: i,
    lambda i: "ts_resources/" + i,
    lambda i: "assets/ts_resources/" + i,
    lambda i: i + ".pixf",
    lambda i: "PixCook" + i,
    lambda i: "pixcook" + i,
]

hits = []
for sid in IDS:
    d = z.read("assets/ts_resources/" + sid)
    for kf in KEY_FORMS:
        name = kf(sid)
        seed = fnv1a(name.encode())
        for variant, s in (("fnv", seed), ("fnv_xor_len", seed ^ (((len(name) & 0xFFFFFFFF) << 32) | (len(name) & 0xFFFFFFFF)))):
            for lmname, lm in (("LM=0x7fffffff", LM), ("LM=0x7ffffffe", 0x7FFFFFFE)):
                out = keystream_xor(d[:4096], s, lm)
                ok = out[:4] == b"PIXF" or out[:4] == b"\x89PNG" or out[:4] == b"DDS "
                if ok:
                    hits.append((sid, name, variant, lmname, out[:16].hex(), len(d)))
                # 记录最小熵结果供人工判断
    # 未命中则打印该文件前几个候选的熵
    print("--", sid, "size", len(d))

print("HITS", hits)
if not hits:
    print("无命中：检查前 3 个 ID 的 6 种 key 形式的解出熵")
    for sid in IDS[:2]:
        d = z.read("assets/ts_resources/" + sid)
        for kf in KEY_FORMS:
            name = kf(sid)
            seed = fnv1a(name.encode())
            out = keystream_xor(d[:4096], seed)
            print(f"  {sid} key={name!r} ent={ent(out):.2f} head={out[:8].hex()}")
