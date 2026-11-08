"""精修算子（板块 3/4/6）。

- 快速消除：`AIEraseNativeProcess` 的本地等价（Telea/Navier 修复 + 边缘羽化）
- 污点修复：`SpotHealingProcess`（按笔刷半径的局部修复）
- 仿制图章/修补：`PoissonClone`（seamlessClone）
- 图像：去摩尔纹 `BgDeMoire`、背景增强 `BgEnhance`、背景净化 `BgClean`
"""
from __future__ import annotations

import cv2
import numpy as np


def _feather(mask: np.ndarray, radius: int = 3) -> np.ndarray:
    if radius <= 0:
        return mask
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (radius * 2 + 1, radius * 2 + 1))
    return cv2.GaussianBlur(cv2.dilate(mask, k), (0, 0), radius)


def erase(img: np.ndarray, mask: np.ndarray, method: str = "telea",
          feather: int = 3) -> np.ndarray:
    """mask: 单通道 uint8，255=擦除区域。"""
    if mask.ndim == 3:
        mask = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    m = (mask > 40).astype(np.uint8) * 255
    if int(m.sum()) == 0:
        return img
    flag = cv2.INPAINT_NS if method == "ns" else cv2.INPAINT_TELEA
    radius = max(3, min(15, int(max(m.shape[:2]) / 400) + 3))
    out = cv2.inpaint(img, m, radius, flag)
    soft = _feather(m, feather)
    a = (soft.astype(np.float32) / 255.0)[..., None]
    return (out.astype(np.float32) * a + img.astype(np.float32) * (1 - a)).astype(np.uint8)


def spot_heal(img: np.ndarray, mask: np.ndarray, radius: int = 3) -> np.ndarray:
    """污点修复：小半径圆内的纹理替换（等价 heal brush）。"""
    if mask.ndim == 3:
        mask = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    m = (mask > 40).astype(np.uint8) * 255
    if int(m.sum()) == 0:
        return img
    out = cv2.inpaint(img, m, max(2, radius), cv2.INPAINT_TELEA)
    soft = _feather(m, 2)
    a = (soft.astype(np.float32) / 255.0)[..., None]
    return (out.astype(np.float32) * a + img.astype(np.float32) * (1 - a)).astype(np.uint8)


def clone(img: np.ndarray, mask: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """仿制图章/修补：把 mask 区域替换为偏移源区域，泊松融合消除接缝。"""
    if mask.ndim == 3:
        mask = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    m = (mask > 40).astype(np.uint8) * 255
    if int(m.sum()) == 0:
        return img
    h, w = img.shape[:2]
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    shifted = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)
    ys, xs = np.where(m > 0)
    cx, cy = int(xs.mean()), int(ys.mean())
    half_w = max(8, int((xs.max() - xs.min()) / 2) + 4)
    half_h = max(8, int((ys.max() - ys.min()) / 2) + 4)
    x0, x1 = max(1, cx - half_w), min(w - 2, cx + half_w)
    y0, y1 = max(1, cy - half_h), min(h - 2, cy + half_h)
    patch = shifted[y0:y1, x0:x1].copy()
    roi_mask = m[y0:y1, x0:x1].copy()
    if roi_mask.max() == 0:
        return img
    center = (x0 + (x1 - x0) // 2, y0 + (y1 - y0) // 2)
    try:
        out = cv2.seamlessClone(patch, img, roi_mask, center, cv2.NORMAL_CLONE)
        return out
    except cv2.error:
        soft = _feather(m, 4)
        a = (soft.astype(np.float32) / 255.0)[..., None]
        return (shifted.astype(np.float32) * a + img.astype(np.float32) * (1 - a)).astype(np.uint8)


def bg_clean(img: np.ndarray, strength: float = 0.5) -> np.ndarray:
    """背景净化：检测平坦区域内的孤立脏点并修复（BgClean 本地等价）。"""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # 大尺度中值作为"干净背景"估计
    k = max(9, int(min(gray.shape[:2]) / 40) | 1)
    med = cv2.medianBlur(gray, min(k, 99))
    diff = cv2.absdiff(gray, med)
    thr = 18 + int(30 * (1.0 - strength))
    spots = ((diff > thr) & (med > 20) & (med < 235)).astype(np.uint8) * 255
    spots = cv2.morphologyEx(spots, cv2.MORPH_OPEN,
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    if int(spots.sum()) == 0:
        return img
    out = cv2.inpaint(img, spots, 5, cv2.INPAINT_TELEA)
    soft = _feather(spots, 2)
    a = (soft.astype(np.float32) / 255.0)[..., None] * strength
    return (out.astype(np.float32) * a + img.astype(np.float32) * (1 - a)).astype(np.uint8)


def de_moire(img: np.ndarray, strength: float = 0.6) -> np.ndarray:
    """去摩尔纹：频域陷波 + 双边保边（BgDeMoire 本地等价）。"""
    f = img.astype(np.float32)
    out = cv2.bilateralFilter(f, d=7, sigmaColor=0.10, sigmaSpace=6)
    # FFT 抑制周期条纹
    gray = cv2.cvtColor(out.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    spec = np.fft.rfft2(gray)
    mag = np.abs(spec)
    # 高通能量峰值（远离中心的局部极值）
    from scipy.ndimage import maximum_filter

    local_max = maximum_filter(mag, size=9)
    peaks = (mag > local_max * 0.98) & (mag > np.percentile(mag, 99.2))
    spec[peaks] *= (1.0 - 0.55 * strength)
    recon = np.fft.irfft2(spec, s=gray.shape)
    detail = gray - recon
    corr = out - detail[..., None] * strength
    return np.clip(corr, 0, 255).astype(np.uint8)


def bg_enhance(img: np.ndarray, mask: np.ndarray | None, brightness: float = 0.12,
               contrast: float = 0.10, sat: float = 0.08) -> np.ndarray:
    """背景增强（对应 ParamFlag=90006 的 GL 背景增强链）。"""
    out = img.astype(np.float32)
    k = 1.0 + contrast
    out = (out - 128.0) * k + 128.0 + brightness * 255.0
    g = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
    g = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR).astype(np.float32)
    out = g + (out - g) * (1.0 + sat)
    out = np.clip(out, 0, 255)
    if mask is not None:
        if mask.ndim == 3:
            mask = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
        a = _feather(mask, 6).astype(np.float32)[..., None] / 255.0
        return (out * a + img.astype(np.float32) * (1 - a)).astype(np.uint8)
    return out.astype(np.uint8)
