"""滤镜库：内置 LUT 由程序化生成，保持与原版滤镜槽位（pf=90098 / pf=300）一致。"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

from .color import FilterLut

_LUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "luts"))


def _proc_lut(name: str) -> FilterLut:
    """程序化生成基础滤镜（无外部素材时保证可用）。"""
    size = 33
    g = np.linspace(0.0, 1.0, size, dtype=np.float32)
    r, gg, b = np.meshgrid(g, g, g, indexing="ij")
    lut = np.stack([r, gg, b], axis=-1).astype(np.float32)

    if name == "japanese2":  # 日漫风Ⅱ：冷调 + 高饱和 + 提亮暗部
        lut[..., 0] = np.clip(lut[..., 0] * 0.96 + 0.02, 0.0, 1.0)
        lut[..., 2] = np.clip(lut[..., 2] * 1.08 + 0.03, 0.0, 1.0)
        lum = lut.mean(axis=-1, keepdims=True)
        lut = np.clip(lum + (lut - lum) * 1.18 + (0.045 * (1 - lum)), 0.0, 1.0)
    elif name == "film01":  # 胶片：S 曲线 + 微微分离色调
        x = lut
        lut = 0.5 + (x - 0.5) * 1.12
        lut = np.clip(lut, 0.0, 1.0)
        lut[..., 0] += 0.02 * (1 - lut[..., 0])
        lut[..., 2] += 0.03 * (1 - lut[..., 2])
    elif name == "warm01":
        lut[..., 0] = np.clip(lut[..., 0] * 1.06, 0.0, 1.0)
        lut[..., 2] = np.clip(lut[..., 2] * 0.94, 0.0, 1.0)
    elif name == "cool01":
        lut[..., 0] = np.clip(lut[..., 0] * 0.94, 0.0, 1.0)
        lut[..., 2] = np.clip(lut[..., 2] * 1.06, 0.0, 1.0)
    elif name == "mono":
        lum = lut.mean(axis=-1, keepdims=True)
        lut = np.repeat(lum, 3, axis=-1)
    else:
        pass
    return FilterLut(np.clip(lut, 0.0, 1.0))


@lru_cache(maxsize=32)
def get_filter(filter_id: str) -> FilterLut:
    """优先读 assets/luts/<id>.cube，否则回落到程序化。"""
    path = os.path.join(_LUT_DIR, f"{filter_id}.cube")
    if os.path.isfile(path):
        return FilterLut.from_cube(path)
    return _proc_lut(filter_id)


FILTER_TREE = [
    {"group": "推荐", "items": [
        {"id": "japanese2", "name": "日漫风Ⅱ"},
        {"id": "film01", "name": "胶片01"},
        {"id": "warm01", "name": "暖阳"},
        {"id": "cool01", "name": "清冷"},
        {"id": "mono", "name": "黑白"},
    ]},
]
