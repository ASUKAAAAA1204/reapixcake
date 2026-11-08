"""P2-4：变换假设扫描——用已知(明文,密文)对推导逐位参数，再解密其它文件评分。"""
import os

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
MEM = r"D:\programss\REA\REA\exports\effect-decrypted"
OUT = r"D:\programss\REA\REA\exports\p2-transform-sweep.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

mp = open(os.path.join(MEM, "_mem-122-c28aee70.json"), "rb").read()
base = open(os.path.join(ROOT, "config", "BgShadowRetain", "effect.json"), "rb").read()
targets = {n: open(os.path.join(ROOT, "config", n, "effect.json"), "rb").read()
           for n in ["MakeupRemoval", "RemoveSweat", "BgBalance", "BeardProtect", "AISkinUnify"]}

SM4_S = bytes.fromhex(
    "d690e9fecce13db716b614c228fb2c05" "2b679a762abe04c3aa44132649860699"
    "9c4250f491ef987a33540b43edcfac62" "e4b31ca9c908e89580df94fa758f3fa6"
    "4707a7fcf37317ba83593c19e6854fa8" "686b81b27164da8bf8eb0f4b70569d35"
    "1e240e5e6358d1a225227c3b01217887" "d40046579fd327524c3602e7a0c4c89e"
    "eabf8ad240c738b5a3f7f2cef96115a1" "e0ae5da49b341a55ad933230f58cb1e3"
    "1df6e22e8266ca60c02923ab0d534e6f" "d5db3745defd8e2f03ff6a726d6c5b51"
    "8d1baf92bbddbc7f11d95c411f105ad8" "0ac13188a5cd7bbd2d74d012b8e5b4b0"
    "8969974a0c96777e65b9f109c56ec684" "18f07dec3adc4d2079ee5f3ed7cb3948")
AES_S = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76" "ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d83115" "04c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f84" "53d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa8" "51a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d1973" "60814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479" "e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a" "703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df" "8ca1890dbfe6426841992d0fb054bb16")

def bitrev(x):
    return int(f"{x:08b}"[::-1], 2)

def rotl(x, r):
    return ((x << r) | (x >> (8 - r))) & 0xFF

def rotr(x, r):
    return ((x >> r) | (x << (8 - r))) & 0xFF

INV4 = [0] * 256
for i, v in enumerate(SM4_S):
    INV4[v] = i
INVA = [0] * 256
for i, v in enumerate(AES_S):
    INVA[v] = i

# (推导 K 的函数, 解密函数)  约定 C = F(P, K)
H = {
    "xor":      (lambda p, c: p ^ c,            lambda c, k: c ^ k),
    "add":      (lambda p, c: (c - p) & 0xFF,   lambda c, k: (c - k) & 0xFF),
    "sub":      (lambda p, c: (p - c) & 0xFF,   lambda c, k: (c + k) & 0xFF),
    "sbox4_xor":(lambda p, c: SM4_S[p] ^ c,     lambda c, k: INV4[c ^ k]),
    "xs_sbox4": (lambda p, c: INV4[c] ^ p,      lambda c, k: INV4[c] ^ k),
    "aes_xor":  (lambda p, c: AES_S[p] ^ c,     lambda c, k: INVA[c ^ k]),
    "revstub":  (lambda p, c: None,             lambda c, k: None),
}
for r in range(1, 8):
    H[f"rot{r}_xor"] = (lambda p, c, r=r: rotl(p, r) ^ c, lambda c, k, r=r: rotr(c ^ k, r))
H["rev_xor"] = (lambda p, c: bitrev(p) ^ c, lambda c, k: bitrev(c ^ k))

VALID = set(range(32, 127)) | {9, 10, 13}
P(f"[基准] {len(base)} B  明文 {mp[:50]!r}...\n")

best_all = []
for name, (keyf, dec) in H.items():
    K = [keyf(p, c) for p, c in zip(mp, base)]
    if any(k is None for k in K):
        continue
    scores = []
    for tname, t in targets.items():
        n = min(len(t), len(K))
        d = bytes(dec(t[i], K[i]) for i in range(n))
        sc = sum(1 for x in d if x in VALID) / n
        scores.append((sc, tname, d))
    sc, tname, d = max(scores, key=lambda z: z[0])
    best_all.append((sc, name, tname, d))
    P(f"[{name:10s}] 最佳={sc:.3f} ({tname}) {d[:70]!r}")

best_all.sort(reverse=True)
P("\n[排行]")
for sc, name, t, d in best_all[:6]:
    P(f"  {sc:.3f}  {name}  on {t}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"[落盘] {OUT}")
