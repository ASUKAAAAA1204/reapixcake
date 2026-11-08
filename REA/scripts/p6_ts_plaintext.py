"""P6: 导出 ts_resources 中少量明文条目（PNG/JSON/JPEG），并打印 JSON 内容。"""
import zipfile, os

APK = r"D:\programss\REA\像素蛋糕\像素蛋糕.apk"
OUT = r"D:\programss\REA\REA\exports\p6-ts-plaintext"
os.makedirs(OUT, exist_ok=True)

z = zipfile.ZipFile(APK)
names = [n for n in z.namelist() if n.startswith("assets/ts_resources/") and n.split("/")[-1].isdigit()]

found = []
for n in names:
    d = z.read(n)
    if d[:4] == b"\x89PNG":
        t = "png"
    elif d[:3] == b"\xff\xd8\xff":
        t = "jpg"
    elif d[:1] == b"{":
        t = "json"
    else:
        continue
    rid = n.split("/")[-1]
    found.append((rid, t, len(d)))
    ext = {"png": ".png", "jpg": ".jpg", "json": ".json"}[t]
    open(os.path.join(OUT, rid + ext), "wb").write(d)

print("plaintext entries:", len(found))
for r in found:
    print(" ", r)

for rid, t, sz in found:
    if t == "json":
        d = z.read("assets/ts_resources/" + rid)
        print("=== JSON", rid, sz)
        print(d[:2000].decode("utf-8", "replace"))
print("->", OUT)
