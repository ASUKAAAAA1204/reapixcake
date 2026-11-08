"""P2-4：固定密钥流假设检验——用 JSON 结构做 crib，统计全库解码一致性。"""
import glob, os, collections

R = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\effect"
OUT = r"D:\programss\REA\REA\exports\p2-crib-test.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

files = glob.glob(os.path.join(R, "**", "*.json"), recursive=True)
data = [open(f, "rb").read() for f in files]

P(f"[规模] 文件 {len(data)}  首字节分布 top: {collections.Counter(d[0] for d in data).most_common(6)}")

# 每个位置最常见密文字节
maxlen = max(len(d) for d in data)
common = []
for i in range(maxlen):
    c = collections.Counter(d[i] for d in data if len(d) > i)
    common.append(c.most_common(1)[0])

P("[最常见密文] 前40位: " + " ".join(f"{i}:{b:02x}({n})" for i, (b, n) in enumerate(common[:40])))

# crib 试验：假定基准文件明文以 {"Crop":{ 开头
crib = b'{"Crop":{'
base = [d for d in data if d[:1] == bytes([0x97]) and len(d) >= 16][0]
K = bytes(c ^ p for c, p in zip(base[:len(crib)], crib))
P(f"\n[crib] 基准={base[:16].hex()}  K={K.hex()}")

ok = tot = 0
for d in data:
    if len(d) < len(crib):
        continue
    if d[0] != 0x97:
        continue
    tot += 1
    dec = bytes(c ^ k for c, k in zip(d[:len(crib)], K))
    if dec == crib:
        ok += 1
P(f"[crib 结果] 首字节 0x97 的文件 {tot}，解码得到 crib 的 {ok}")

# 用「最常见密文 ↔ 最可能明文」反推 K 前缀（按位置假定常见明文）
guess = b'{"Crop":{"roi":[0.0,0.0,0.0,0.0]},"Rotate":{"orgAngle":0.0},"Inpaint":{"mode":0},"AgentPromptIDs":[],"Liquefy":{"mode":0}}'
K2 = bytes(cb ^ g for (cb, _), g in zip(common, guess))
P(f"\n[按位置反推] K2 前40={K2[:40].hex()}")

# 统计：用 K2 解码全部文件，可打印率
VALID = set(range(32, 127)) | {9, 10, 13}
scores = []
for d in data:
    n = min(len(d), len(K2))
    dec = bytes(d[i] ^ K2[i] for i in range(n))
    sc = sum(1 for x in dec if x in VALID) / n
    scores.append((sc, len(d), dec[:50]))
scores.sort(reverse=True)
P(f"[解码评分] 均值={sum(s[0] for s in scores)/len(scores):.3f}  最高={scores[0][0]:.3f}")
P(f"  最高样本: {scores[0][2]!r}")
P(f"  中位样本: {scores[len(scores)//2][2]!r}")

open(OUT, "w", encoding="utf-8").write("\n".join(lines))
P(f"[落盘] {OUT}")
