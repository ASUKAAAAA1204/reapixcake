"""P4：本地 SQLite 缓存测绘——列出表结构，扫描 URL/API 痕迹（token/签名参数脱敏）。"""
import glob, json, os, re, sqlite3

ROOT = r"C:\Users\33671\AppData\Roaming\PixCake-qt_pro"
OUT = r"D:\programss\REA\REA\exports\p4-db-scan.json"
URL = re.compile(r"[a-z]+://[^\s'\"<>]{6,300}", re.I)
API = re.compile(r"/(?:api|v\d|openapi|pc|business|oss|sts)[A-Za-z0-9_/\-]*", re.I)
SENS = re.compile(r"(token|ticket|secret|signature|AccessKeyId|Expires)=[^&'\"]+", re.I)


def redact(s):
    return SENS.sub(lambda m: m.group(1) + "=***", s)[:400]


def scan(db):
    res = {"tables": [], "urls": {}, "apis": {}}
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except sqlite3.Error as e:
        return {"error": str(e)}
    cur = con.cursor()
    try:
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r[0] for r in cur.fetchall()]
    except sqlite3.Error as e:
        return {"error": str(e)}
    for t in tables:
        try:
            cur.execute(f'SELECT COUNT(*) FROM "{t}"')
            n = cur.fetchone()[0]
            cur.execute(f'PRAGMA table_info("{t}")')
            cols = [c[1] for c in cur.fetchall()]
        except sqlite3.Error:
            continue
        res["tables"].append({"name": t, "rows": n, "cols": cols})
        if n > 200000:
            continue
        try:
            cur.execute(f'SELECT * FROM "{t}" LIMIT 2000')
            rows = cur.fetchall()
        except sqlite3.Error:
            continue
        for row in rows:
            for v in row:
                if not isinstance(v, str) or len(v) < 8:
                    continue
                for u in URL.findall(v):
                    res["urls"].setdefault(redact(u), set()).add(t)
                for a in API.findall(v):
                    if len(a) > 4:
                        res["apis"].setdefault(a, set()).add(t)
    con.close()
    res["urls"] = {k: sorted(v) for k, v in res["urls"].items()}
    res["apis"] = {k: sorted(v) for k, v in res["apis"].items()}
    return res


def main():
    dbs = sorted(glob.glob(os.path.join(ROOT, "**", "*.db"), recursive=True))
    out = {}
    for db in dbs[:8]:
        out[os.path.relpath(db, ROOT)] = scan(db)
        print(os.path.relpath(db, ROOT), "tables", len(out[os.path.relpath(db, ROOT)].get("tables", [])))
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("->", OUT)


main()
