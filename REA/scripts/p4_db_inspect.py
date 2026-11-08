"""P4：base.db 关键表抽样（dictionary/user/AI 场景目录），输出脱敏。"""
import json, re, sqlite3

DB = r"C:\Users\33671\AppData\Roaming\PixCake-qt_pro\db\base.db"
OUT = r"D:\programss\REA\REA\exports\p4-base-db-samples.json"
TABLES = ["dictionary", "user", "memorypool_conf", "craft_ai_scene_class",
          "craft_ai_scene_info", "craft_ai_scene_material", "craftDictionary"]


def redact(s):
    s = re.sub(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}", "<JWT>", s)
    s = re.sub(r"(token|secret|password|sign)[\"']?\s*[:=]\s*[\"']?[^\s,\"'}]{6,}", r"\1=***", s, flags=re.I)
    return s[:400]


def main():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c = con.cursor()
    out = {}
    for t in TABLES:
        try:
            c.execute(f'PRAGMA table_info("{t}")')
            cols = [r[1] for r in c.fetchall()]
            c.execute(f'SELECT COUNT(*) FROM "{t}"')
            n = c.fetchone()[0]
            c.execute(f'SELECT * FROM "{t}" LIMIT 3')
            rows = [[redact(str(v)) for v in row] for row in c.fetchall()]
            out[t] = {"cols": cols, "rows": n, "sample": rows}
        except sqlite3.Error as e:
            out[t] = {"error": str(e)}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for t, v in out.items():
        print("==", t, v.get("cols"))
        for r in v.get("sample", []):
            print("  ", " | ".join(x[:80] for x in r))
    print("->", OUT)


main()
