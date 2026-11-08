import glob
import json
import os

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\resources\effect\config"
SAMPLES = glob.glob(r"D:\programss\REA\REA\exports\effect-decrypted\_mem-122-*.json")
plain = open(SAMPLES[0], "rb").read()
print("plain len", len(plain), plain[:60])

cands = []
for p in glob.glob(os.path.join(ROOT, "**", "effect.json"), recursive=True):
    d = open(p, "rb").read()
    if len(d) == len(plain):
        cands.append((p, d))
print("same-length candidates:", len(cands))


def best_period(k):
    best = None
    for per in range(2, 62):
        if per >= len(k):
            break
        mism = sum(1 for i in range(per, len(k)) if k[i] != k[i % per])
        if best is None or mism < best[1]:
            best = (per, mism)
    return best


for p, d in cands:
    k = bytes(a ^ b for a, b in zip(d, plain))
    per, mism = best_period(k)
    ratio = 1 - mism / max(1, len(k) - per)
    if mism <= 2 or ratio > 0.9:
        print("HIT", p, "period", per, "mism", mism, "ratio", round(ratio, 3))
    print("cand", os.path.basename(os.path.dirname(p)), "bestp", per, "mism", mism)
