"""RAW 原生工作流：LibRaw（rawpy）解码到 16-bit 线性数据，再做相机外白平衡/曝光。

数据约定：
- `develop_raw()` 返回 uint16 BGR **线性** 光（未做 gamma），已用相机白平衡归一；
- `linear_to_srgb_u8()` 只用于缩略图/展示，不是编辑主数据。
"""
from __future__ import annotations

import io
import os

import cv2
import numpy as np

RAW_EXTS = {
    ".cr3", ".cr2", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng",
    ".raf", ".orf", ".rw2", ".pef", ".srw", ".3fr", ".fff", ".iiq", ".mos",
    ".mrw", ".x3f", ".erf", ".mef", ".mfw",
}


def is_raw(ext: str) -> bool:
    return ext.lower() in RAW_EXTS


def develop_raw(blob: bytes) -> np.ndarray | None:
    """RAW 字节 → uint16 BGR 线性光；解码失败返回 None。"""
    try:
        import rawpy
    except ImportError:
        return None
    try:
        with rawpy.imread(io.BytesIO(blob)) as raw:
            try:
                rgb = raw.postprocess(use_camera_wb=True, no_auto_bright=True,
                                      output_bps=16, gamma=(1, 1),
                                      output_color=rawpy.ColorSpace.sRGB)
            except Exception:
                rgb = raw.postprocess(use_camera_wb=False, no_auto_bright=True,
                                      output_bps=16, gamma=(1, 1),
                                      output_color=rawpy.ColorSpace.sRGB)
    except Exception:
        return None
    if rgb is None or rgb.size == 0:
        return None
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def linear_to_srgb_u8(lin_bgr16: np.ndarray) -> np.ndarray:
    """线性 BGR uint16 → sRGB 显示器 BGR uint8（仅用于缩略图与预览）。"""
    x = np.clip(lin_bgr16.astype(np.float32) / 65535.0, 0.0, 1.0)
    y = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)
    return (np.clip(y, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
