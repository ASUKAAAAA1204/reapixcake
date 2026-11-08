# -*- coding: utf-8 -*-
"""读取 base.db 中的项目/路径信息，拿到可打开的工程文件路径。"""
import sqlite3

DB = "file:C:/Users/33671/AppData/Roaming/PixCake-qt_pro/db/base.db?mode=ro"
c = sqlite3.connect(DB, uri=True)
tables = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
print("tables:", tables)
for t in tables:
    try:
        cur = c.execute("select * from %s limit 1" % t)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    except Exception as e:
        print(t, "ERR", e)
        continue
    if not rows:
        continue
    row = rows[0]
    hits = {k: str(v)[:120] for k, v in zip(cols, row)
            if isinstance(v, str) and any(s in str(v).lower() for s in
                                          ("img_", ".pix", "\\\\", "/", "workspace", "proj", "jpg", "cr3", "arw"))}
    print("--", t, "cols", len(cols), "pathish", hits)
