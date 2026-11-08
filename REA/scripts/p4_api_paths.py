"""P4-3：从主程序提取 /v1/api/* 等接口路径与鉴权关键字（去重用）。"""
import os, re

BINS = [
    r"D:\programss\REA\像素蛋糕\pixcake_2\pixcake.exe",
    r"D:\programss\REA\像素蛋糕\pixcake_2\pix-worker.exe",
    r"D:\programss\REA\像素蛋糕\pixcake_2\pixd.exe",
    r"D:\programss\REA\像素蛋糕\pixcake_2\pix-camera-link.exe",
    r"D:\programss\REA\像素蛋糕\pixcake_2\TsOss.dll",
    r"D:\programss\REA\像素蛋糕\pixcake_2\libcurl.dll",
]
OUT = r"D:\programss\REA\REA\exports\p4-api-paths.txt"
PATH = re.compile(rb"/v[0-9]{1,2}(?:/[A-Za-z0-9_{}.$:-]{1,40}){1,8}")
AUTH = re.compile(rb"(?:access_token|refresh_token|x-token|Authorization|accessToken|refreshToken|device_id|deviceId|nonce|timestamp|sign_type|app_secret|sts|OSS|signedUrl|sign_url)[A-Za-z0-9_:-]{0,20}")


def main():
    with open(OUT, "w", encoding="utf-8") as w:
        for p in BINS:
            if not os.path.exists(p):
                continue
            d = open(p, "rb").read()
            paths = sorted({m.decode("ascii", "replace") for m in PATH.findall(d)})
            auth = sorted({m.decode("ascii", "replace") for m in AUTH.findall(d)})
            w.write(f"\n===== {os.path.basename(p)}  paths={len(paths)}\n")
            for s in paths:
                w.write(s + "\n")
            w.write(f"--- auth keywords ({len(auth)})\n")
            for s in auth[:200]:
                w.write(s + "\n")
            print(os.path.basename(p), "paths", len(paths), "auth", len(auth))
    print("->", OUT)


main()
