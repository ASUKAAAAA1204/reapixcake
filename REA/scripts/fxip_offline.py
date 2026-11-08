"""PixCake FXIP 容器离线解码器（独立运行，无需启动 PixCake / Frida）。

算法：
    plain[i] = P[q[i]] ^ K[i]          (0 <= i < f08)
    q          = 对恒等置换依次「逆序」执行 region 表的块交换
    region 表  = n 条 {u32 a, u32 b, u16 c, u16 d}，位于 f24 = 0x28 + f08//2
    交换       = swap(q[a*c : a*c+c], q[b*c : b*c+c])，按 entry 从后往前
    K          = 固定密钥流（与长度无关），由 2.1 MB 全零探针获取
    布局       = 40B 头 | half1(f08//2) | region 表 | half2(f08 - f08//2)

仅支持图像类（头部 0x10 = 0xcbf29ce484222325）；其它类别 ID
（如 CameraLook 配置 / .cube LUT 的 0xba106a4cafdb7080）密钥流不同，会被跳过。

用法：
    python fxip_offline.py <输入文件或目录> [-o 输出目录] [-K 密钥流文件]
"""
import argparse
import io
import os
import struct
import sys

import numpy as np

DEFAULT_K = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fxip_k.bin")
IMAGE_CLASS_ID = 0xCBF29CE484222325  # 头部 0x10：图像类密钥/类别 ID


def parse_container(d):
    """返回 (f08, table, payload, cookie)；不是 FXIP 返回 None。"""
    if len(d) < 0x28 or d[:4] != b"FXIP":
        return None
    f08 = struct.unpack("<Q", d[8:16])[0]
    f24 = struct.unpack("<Q", d[24:32])[0]
    T = struct.unpack("<I", d[32:36])[0]
    if f08 <= 0 or T % 12 or f24 + T > len(d):
        return None
    # 载荷分两段：前 f08//2 字节 + region 表 + 余下 (f08 - f08//2) 字节
    h1 = f08 // 2
    h2 = f08 - h1
    if 0x28 + h1 != f24 or f24 + T + h2 > len(d):
        return None
    payload = d[0x28:f24] + d[f24 + T:f24 + T + h2]
    cookie = struct.unpack("<Q", d[16:24])[0]
    return f08, d[f24:f24 + T], payload, cookie


def build_q(f08, table):
    """按 region 表逆序执行块交换，得到 dst -> src 的置换。"""
    n = len(table) // 12
    q = np.arange(f08, dtype=np.int32)
    for i in range(n - 1, -1, -1):
        a, b, c, _d = struct.unpack("<IIHH", table[i * 12:(i + 1) * 12])
        if c == 0:
            continue
        p, s = a * c, b * c
        if p + c > f08 or s + c > f08 or p == s:
            continue
        q[p:p + c], q[s:s + c] = q[s:s + c].copy(), q[p:p + c].copy()
    return q


def decode_file(data, K):
    got = parse_container(data)
    if got is None:
        return None, "not-fxip"
    f08, table, payload, cookie = got
    if cookie != IMAGE_CLASS_ID:
        return None, f"unsupported-class({cookie:#018x})"
    if f08 > len(K):
        return None, f"key-too-short({f08}>{len(K)})"
    q = build_q(f08, table)
    P = np.frombuffer(payload, dtype=np.uint8)
    plain = P[q] ^ K[:f08]
    return plain.tobytes(), None


def guess_ext(b):
    if b[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    return ".bin"


def main():
    ap = argparse.ArgumentParser(description="PixCake FXIP 离线解码器")
    ap.add_argument("target", help="FXIP 文件或含 FXIP 的目录")
    ap.add_argument("-o", "--out-dir", default="fxip_out", help="输出目录")
    ap.add_argument("-K", "--key", default=DEFAULT_K, help="密钥流文件（默认脚本同目录 fxip_k.bin）")
    args = ap.parse_args()

    if not os.path.exists(args.key):
        print(f"缺少密钥流文件: {args.key}", file=sys.stderr)
        return 2
    K = np.fromfile(args.key, dtype=np.uint8)
    os.makedirs(args.out_dir, exist_ok=True)

    if os.path.isdir(args.target):
        targets = []
        for dp, _, fs in os.walk(args.target):
            for fn in fs:
                p = os.path.join(dp, fn)
                try:
                    if os.path.getsize(p) < 40:
                        continue
                    with open(p, "rb") as f:
                        if f.read(4) == b"FXIP":
                            targets.append(p)
                except OSError:
                    pass
    else:
        targets = [args.target]

    ok = nonimg = bad = 0
    for p in targets:
        data = open(p, "rb").read()
        out, err = decode_file(data, K)
        if err:
            bad += 1
            print(f"[skip] {p}: {err}")
            continue
        ext = guess_ext(out)
        name = os.path.splitext(os.path.basename(p))[0] + ext
        dst = os.path.join(args.out_dir, name)
        i = 1
        while os.path.exists(dst):
            dst = os.path.join(args.out_dir, f"{os.path.splitext(name)[0]}_{i}{ext}")
            i += 1
        open(dst, "wb").write(out)
        if ext == ".bin":
            nonimg += 1
            print(f"[非图像] {p} -> {dst} ({len(out)} B)")
        else:
            ok += 1
            dim = ""
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(out))
                dim = f" {im.width}x{im.height} {im.mode}"
            except Exception:
                pass
            print(f"[OK] {p} -> {dst}{dim}")
    print(f"\n合计: 图像 {ok} / 非图像 {nonimg} / 跳过 {bad}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
