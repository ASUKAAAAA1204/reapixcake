# -*- coding: utf-8 -*-
"""UI 验证辅助：抓取屏幕区域、与基准图做像素差分，输出客观的预览变化证据。

用法：
  python p3_ui_probe.py cap <name> <x1> <y1> <x2> <y2>
  python p3_ui_probe.py diff <baseline.png> <x1> <y1> <x2> <y2>
"""
import os
import sys

from PIL import Image, ImageChops, ImageGrab, ImageStat

OUT = r"D:\programss\REA\REA\exports\p3-ui"
os.makedirs(OUT, exist_ok=True)


def cap(name, box, scale=1.0):
    im = ImageGrab.grab(bbox=box).convert("RGB")
    if scale != 1.0:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    path = os.path.join(OUT, name)
    im.save(path)
    print(f"saved {path} {im.size}")
    return path


def diff(baseline, box):
    a = Image.open(baseline).convert("RGB")
    b = ImageGrab.grab(bbox=box).convert("RGB")
    if a.size != b.size:
        a = a.resize(b.size, Image.LANCZOS)
    d = ImageChops.difference(a, b)
    s = ImageStat.Stat(d)
    print("box", box)
    print("mean", [round(v, 3) for v in s.mean])
    print("rms", [round(v, 3) for v in s.rms])
    print("max", max(d.getextrema()[i][1] for i in range(3)))
    print("changed_bbox", d.getbbox())
    # 变化像素占比（任一通道差 > 4）
    g = d.convert("L").point(lambda v: 255 if v > 4 else 0)
    hist = g.histogram()
    changed = hist[255]
    total = g.width * g.height
    print(f"changed_px {changed}/{total} = {changed / total * 100:.2f}%")


def main():
    cmd = sys.argv[1]
    if cmd == "cap":
        name = sys.argv[2]
        box = tuple(int(v) for v in sys.argv[3:7])
        scale = float(sys.argv[7]) if len(sys.argv) > 7 else 1.0
        cap(name, box, scale)
    elif cmd == "diff":
        baseline = sys.argv[2]
        box = tuple(int(v) for v in sys.argv[3:7])
        diff(baseline, box)


if __name__ == "__main__":
    main()
