"""幂等下载本地生成与超分模型（断点续传 + 大小校验）。"""
from __future__ import annotations

import os
import sys

import httpx

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models"))

FILES = [
    ("checkpoints/sd_xl_base_1.0.safetensors",
     "https://hf-mirror.com/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors",
     6_940_000_000),
    ("upscale_models/RealESRGAN_x4plus.pth",
     "https://hf-mirror.com/ai-forever/Real-ESRGAN/resolve/main/RealESRGAN_x4.pth",
     67_040_989),
]


def download(url: str, dest: str, expect: int) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.isfile(dest):
        size = os.path.getsize(dest)
        if size >= expect * 0.95:
            print(f"[skip] {dest} ({size/1e9:.2f} GB)")
            return
    tmp = dest + ".part"
    pos = os.path.getsize(tmp) if os.path.isfile(tmp) else 0
    headers = {"Range": f"bytes={pos}-"} if pos else {}
    print(f"[get] {os.path.basename(dest)} from {pos/1e9:.2f} GB")
    with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=600.0) as r:
        r.raise_for_status()
        mode = "ab" if pos else "wb"
        with open(tmp, mode) as f:
            done = pos
            for chunk in r.iter_bytes(1024 * 512):
                f.write(chunk)
                done += len(chunk)
                if done // (1024 ** 3) != (done - len(chunk)) // (1024 ** 3):
                    print(f"  {done/1e9:.2f} GB")
    os.replace(tmp, dest)
    print(f"[ok] {dest} {os.path.getsize(dest)/1e9:.2f} GB")


def main() -> int:
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    for rel, url, expect in FILES:
        if only and only not in rel:
            continue
        try:
            download(url, os.path.join(ROOT, rel.replace("/", os.sep)), expect)
        except Exception as e:
            print(f"[fail] {rel}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
