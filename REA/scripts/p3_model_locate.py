"""P3: 定位外部 AI 模型文件（离线只读）。

背景：`pix-worker.exe` 字符串显示模型按 hashId 加载：
  `[AIModel] LookupModelPath: external model file not exists, hashId=%u, path=%s`
  `[AIModel] LookupModelPath: MD5 mapping not found, hashId=%u, check PackageModelMap config`
  `appendModel: model not found for hashId=%u, builtin=%s`
说明模型有 builtin（安装包内）与 external（下载缓存）两类。本脚本读本地库配置，
并在应用数据目录中查找以数字 ID 命名的文件，给出外置模型的落地位置。

产物：exports/p3-model-locate.json
"""
import hashlib
import json
import os
import re
import sqlite3

APP_DIR = r"C:\Users\33671\AppData\Roaming\PixCake-qt_pro"
DB = os.path.join(APP_DIR, "db", "base.db")
DL = r"C:\Users\33671\AppData\Local\PixDownloader"
OUT = r"D:\programss\REA\REA\exports\p3-model-locate.json"

PIXCOOK = r"D:\programss\REA\像素蛋糕\pixcake_2\Resources\pixcook"
MANIFEST = r"D:\programss\REA\REA\exports\pixcook-manifest.json"
MD5_SOURCES = [
    r"D:\programss\REA\REA\artifacts\android\libPixCookNative.so",
    r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe",
    r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe",
]
HEX32 = re.compile(rb"[0-9a-fA-F]{32}")


def query(con, sql, args=()):
    try:
        cur = con.execute(sql, args)
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    except sqlite3.Error:
        return []


con = sqlite3.connect("file:%s?mode=ro&immutable=1" % DB.replace("\\", "/"), uri=True)
tables = [r[0] for r in con.execute(
    "select name from sqlite_master where type='table'")]

app_config = {}
rows = query(con, "select * from app_config")
if rows:
    app_config = rows[0]

dict_rows = query(con,
                  "select keyword,value from dictionary "
                  "where keyword like '%model%' or keyword like '%cache%' "
                  "or value like '%model%' or value like '%.mnn%'")
craft_rows = query(con,
                   "select keyword,value from craftDictionary "
                   "where keyword like '%model%' or value like '%model%' "
                   "or value like '%.mnn%'")

numeric_files, big_files = [], []
for root in (APP_DIR, DL):
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            try:
                size = os.path.getsize(fp)
            except OSError:
                continue
            name = os.path.splitext(fn)[0]
            if name.isdigit() and 6 <= len(name) <= 12:
                numeric_files.append({"path": fp, "size": size})
            if size >= 8 * 1024 * 1024:
                big_files.append({"path": fp, "size": size})

big_files.sort(key=lambda r: -r["size"])
numeric_files.sort(key=lambda r: -r["size"])

# ---- md5 匹配：pixcook 数字载荷 vs 二进制内嵌 32-hex（模型 md5 清单） ----
known = set()
for src in MD5_SOURCES:
    data = open(src, "rb").read()
    for m in HEX32.finditer(data):
        known.add(m.group().decode().lower())

def header_size(h):
    raw = h[124:136].split(b"\x00")[0].strip()
    if not raw or not raw.isdigit():
        return None
    s = raw.decode()
    return int(s, 8) if re.fullmatch(r"[0-7]+", s) else int(s)

manifest = json.load(open(MANIFEST, encoding="utf-8"))
entries = manifest["entries"]
numeric = [e for e in entries if re.fullmatch(r"\d{6,12}", str(e.get("name", "")))]
payload_md5, matched = {}, []
with open(PIXCOOK, "rb") as f:
    for e in numeric:
        f.seek(e["off"])
        hdr = f.read(512)
        size = header_size(hdr)
        avail = e["end"] - e["off"] - 512
        if not size or size > avail or size <= 0:
            size = avail
        f.seek(e["off"] + 512)
        payload = f.read(size)
        digest = hashlib.md5(payload).hexdigest()
        payload_md5[e["name"]] = digest
        if digest in known:
            matched.append({"name": e["name"], "size": size, "md5": digest})

result = {
    "tables": tables,
    "app_config": app_config,
    "dictionary_model_rows": dict_rows,
    "craft_dictionary_model_rows": craft_rows,
    "numeric_named_files": numeric_files[:30],
    "numeric_named_count": len(numeric_files),
    "big_files": big_files[:30],
    "embedded_hex32_unique": len(known),
    "payload_md5_count": len(payload_md5),
    "md5_matches": matched,
}
json.dump(result, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("tables:", tables)
print("defaultSavePath:", app_config.get("defaultSavePath"),
      "defaultCacheNumber:", app_config.get("defaultCacheNumber"),
      "defaultImportDir:", app_config.get("defaultImportDir"))
print("model dict rows:", dict_rows[:8])
print("numeric files:", len(numeric_files), "big files:", len(big_files))
print("embedded hex32:", len(known), "payload md5:", len(payload_md5),
      "matches:", len(matched))
for r in matched[:10]:
    print("  MATCH", r)
for r in numeric_files[:5]:
    print("  ", r)
for r in big_files[:5]:
    print("  BIG", r)
print("->", OUT)
