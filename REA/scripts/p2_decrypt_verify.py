"""P2-4：解密结果验收——与内存明文配对逐条比对；统计结构；抽查大文件。"""
import json, os, collections

SRC = r"D:\programss\REA\REA\exports\p2-poll-capture.jsonl"
OUTDIR = r"D:\programss\REA\REA\exports\effect-decrypted"
ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\resources\effect"
REPORT = r"D:\programss\REA\REA\exports\p2-decrypt-verify.txt"
lines = []
def P(s=""):
    print(s); lines.append(s)

def h2b(s): return bytes(int(s[i:i+2], 16) for i in range(0, len(s), 2))
rows = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
by_path = collections.OrderedDict()
for r in rows:
    if r.get("k") == "buf":
        by_path.setdefault(r["p"], []).append(r)

P("===== 与内存明文逐条比对 =====")
n_same = n_diff = 0
for path, items in by_path.items():
    mem = None
    for r in sorted(items, key=lambda x: int(x["tag"][1:])):
        b = h2b(r["hex"])
        if b and b[0] == 0x7b:
            mem = b; break
    if not mem:
        continue
    dp = path.replace("\\\\", "\\")
    rel = os.path.relpath(dp, ROOT)
    dec_path = os.path.join(OUTDIR, rel)
    if not os.path.exists(dec_path):
        continue
    try:
        mem_obj, _ = json.JSONDecoder().raw_decode(mem.decode("utf-8", "replace"))
        dec_obj = json.load(open(dec_path, encoding="utf-8"))
    except Exception as e:
        P(f"  [解析失败] {rel}: {e}")
        continue
    if mem_obj == dec_obj:
        n_same += 1
        P(f"  [一致] {rel}")
    else:
        n_diff += 1
        P(f"  [不一致] {rel}\n    mem={json.dumps(mem_obj, ensure_ascii=False)[:300]}\n    dec={json.dumps(dec_obj, ensure_ascii=False)[:300]}")

P(f"\n比对结果：一致 {n_same}，不一致 {n_diff}")

P("\n===== 全局统计 =====")
sizes = []
keys = collections.Counter()
sub = collections.Counter()
bad = 0
for dirpath, _, names in os.walk(OUTDIR):
    for nm in names:
        if not nm.endswith(".json"):
            continue
        fp = os.path.join(dirpath, nm)
        rel = os.path.relpath(fp, OUTDIR)
        size = os.path.getsize(fp)
        sizes.append(size)
        sub[rel.split(os.sep)[0]] += 1
        try:
            obj = json.load(open(fp, encoding="utf-8"))
            if isinstance(obj, dict):
                keys.update(obj.keys())
        except Exception:
            bad += 1
P(f"文件数 {len(sizes)}，最小 {min(sizes)}，最大 {max(sizes)}，总 {sum(sizes)}B，解析失败 {bad}")
P("顶层键分布: " + json.dumps(keys.most_common(12), ensure_ascii=False))
P("子目录分布: " + json.dumps(sub.most_common(), ensure_ascii=False))

P("\n===== 大文件抽查 =====")
for name in ["config\\HairColorAdjust\\effect.json", "config\\FaceShaping3D\\effect.json",
             "config\\BrightEye\\effect.json"]:
    fp = os.path.join(OUTDIR, name)
    if os.path.exists(fp):
        obj = json.load(open(fp, encoding="utf-8"))
        P(f"\n--- {name} ({os.path.getsize(fp)}B) ---")
        P(json.dumps(obj, ensure_ascii=False)[:1200])

open(REPORT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {REPORT}")
