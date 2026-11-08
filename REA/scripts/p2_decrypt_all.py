"""P2-4：用 4 字节周期密钥流 ec/cd/ad/cb 批量解密 Resources/effect 下全部 effect.json，
输出到 exports/effect-decrypted/ 并做 JSON 合法性校验。"""
import os, json, re, collections

ROOT = r"D:\programss\REA\像素蛋糕\pixcake_2\resources\effect"
OUTDIR = r"D:\programss\REA\REA\exports\effect-decrypted"
REPORT = r"D:\programss\REA\REA\exports\p2-decrypt-all.txt"
KEY = bytes([0xec, 0xcd, 0xad, 0xcb])

def decrypt(data: bytes, key=KEY) -> bytes:
    n = len(key)
    return bytes(b ^ key[i % n] for i, b in enumerate(data))

lines = []
def P(s=""):
    print(s); lines.append(s)

files = []
for dirpath, _, names in os.walk(ROOT):
    for n in names:
        if n.lower().endswith(".json"):
            files.append(os.path.join(dirpath, n))

ok = fail = plain = 0
fail_list = []
records = []
for fp in sorted(files):
    raw = open(fp, "rb").read()
    # 明文样本直接复制
    if raw[:1] == b"{" or raw[:1] == b"\xef":
        out = raw; plain += 1
    else:
        out = decrypt(raw)
    rel = os.path.relpath(fp, ROOT)
    dst = os.path.join(OUTDIR, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    # 结构：前 (n-12) 字节为 XOR 加密的 JSON 正文，末尾 12 字节为明文签名常量
    # 正文最后一个未满 4 字节的分组使用不同规则 → 丢弃该残缺分组，再补齐括号
    n = len(out)
    B = n - 12 if n > 12 else n
    cut = B - (B % 4)
    prefix = out[:cut].decode("utf-8", "replace")

    def close_brackets(text):
        stack, instr, esc = [], False, False
        for ch in text:
            if instr:
                if esc: esc = False
                elif ch == "\\": esc = True
                elif ch == '"': instr = False
                continue
            if ch == '"': instr = True
            elif ch in "[{": stack.append(ch)
            elif ch in "]}":
                if stack: stack.pop()
        closers = "".join("]" if c == "[" else "}" for c in reversed(stack))
        return closers

    parsed = None
    err = ""
    for cand in (prefix + close_brackets(prefix), prefix, prefix + "}"):
        try:
            parsed, _e = json.JSONDecoder().raw_decode(cand.lstrip("\ufeff \t\r\n"))
            break
        except Exception as e:
            err = str(e)
            parsed = None
    if parsed is not None:
        open(dst, "w", encoding="utf-8", newline="") .write(json.dumps(parsed, ensure_ascii=False, indent=2))
        ok += 1
    else:
        open(dst, "wb").write(out)
        fail += 1
        fail_list.append((rel, len(raw), err if 'err' in dir() else ""))
    records.append((rel, len(raw), len(out), parsed is not None))

P(f"总文件 {len(files)}；成功解出合法 JSON {ok}；失败 {fail}；原本明文 {plain}")
if fail_list:
    P("\n===== 失败清单（前20） =====")
    for rel, n, e in fail_list[:20]:
        P(f"  {rel}  size={n}  err={e}")

# 抽样展示
P("\n===== 抽样：前 5 个成功解密内容 =====")
shown = 0
for rel, n, m, good in records:
    if good and shown < 5:
        P(f"\n--- {rel} (cipher {n}B) ---")
        P(open(os.path.join(OUTDIR, rel), encoding="utf-8").read()[:800])
        shown += 1

open(REPORT, "w", encoding="utf-8").write("\n".join(lines))
P(f"\n[落盘] {REPORT}")
