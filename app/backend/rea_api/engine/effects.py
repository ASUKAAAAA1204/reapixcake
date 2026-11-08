"""预设特效层：在整幅画面上叠加泛光/柔焦/漏光/光束。

与原版预设一致——直接叠加在成片上，只做影调与光效，不抠主体、不去背景。
产出 (overlay_bgr, alpha)：overlay 由 render.py 按 layer.blend 混合，alpha 控制覆盖范围。
"""
from __future__ import annotations

import cv2
import numpy as np

EFFECT_DEFAULTS: dict[str, dict] = {
    "bloom": {"blend": "screen", "opacity": 0.38},
    "softfocus": {"blend": "soft-light", "opacity": 0.5},
    "leak": {"blend": "screen", "opacity": 0.3},
    "beam": {"blend": "screen", "opacity": 0.25},
}

EFFECT_NAMES: dict[str, str] = {
    "bloom": "泛光",
    "softfocus": "柔焦",
    "leak": "漏光",
    "beam": "光束",
}

# 平滑蒙版在缩略尺寸上生成再放大，避免全幅大核高斯过慢
_PROFILE_MAX = 1400


def _luma(f: np.ndarray) -> np.ndarray:
    return 0.114 * f[..., 0] + 0.587 * f[..., 1] + 0.299 * f[..., 2]


def _profile(shape: tuple[int, int], fn) -> np.ndarray:
    h, w = shape
    scale = min(1.0, _PROFILE_MAX / max(h, w))
    sh, sw = max(8, int(h * scale)), max(8, int(w * scale))
    prof = fn(sh, sw)
    if (sh, sw) != (h, w):
        prof = cv2.resize(prof, (w, h), interpolation=cv2.INTER_LINEAR)
    return prof


def _bloom(base: np.ndarray, spec: dict) -> tuple[np.ndarray, np.ndarray]:
    thr = float(spec.get("threshold", 0.68))
    radius = float(spec.get("radius", 0.022))
    strength = float(spec.get("strength", 1.0))

    def prof(sh: int, sw: int) -> np.ndarray:
        small = cv2.resize(base, (sw, sh), interpolation=cv2.INTER_AREA)
        f = small.astype(np.float32) / 255.0
        m = np.clip((_luma(f) - thr) / max(1e-3, 1.0 - thr), 0.0, 1.0)
        m = cv2.GaussianBlur(m, (0, 0), max(1.0, min(sh, sw) * radius))
        return np.clip(m * 255.0 * strength, 0.0, 255.0).astype(np.uint8)

    # 屏幕叠加原图本身，alpha 只保留高光，形成柔和辉光
    return base.copy(), _profile(base.shape[:2], prof)


def _softfocus(base: np.ndarray, spec: dict) -> tuple[np.ndarray, np.ndarray]:
    h, w = base.shape[:2]
    scale = min(1.0, _PROFILE_MAX / max(h, w))
    sh, sw = max(8, int(h * scale)), max(8, int(w * scale))
    small = cv2.resize(base, (sw, sh), interpolation=cv2.INTER_AREA)
    radius = float(spec.get("radius", 0.012))
    blur = cv2.GaussianBlur(small, (0, 0), max(1.0, min(sh, sw) * radius))
    overlay = cv2.resize(blur, (w, h), interpolation=cv2.INTER_LINEAR) if (sh, sw) != (h, w) else blur
    return overlay, np.full((h, w), 255, np.uint8)


def _leak(base: np.ndarray, spec: dict) -> tuple[np.ndarray, np.ndarray]:
    h, w = base.shape[:2]
    angle = np.deg2rad(float(spec.get("angle", 35.0)))
    reach = float(spec.get("reach", 1.0))
    strength = float(spec.get("strength", 1.0))
    rgb = spec.get("color") or [255, 168, 108]

    def prof(sh: int, sw: int) -> np.ndarray:
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        nx = xx / max(sw - 1, 1) - (0.5 + 0.72 * np.cos(angle))
        ny = yy / max(sh - 1, 1) - (0.5 + 0.72 * np.sin(angle))
        d = np.sqrt(nx * nx + ny * ny)
        g = np.clip(1.0 - d / max(1e-3, reach), 0.0, 1.0) ** 2.2
        return np.clip(g * 255.0 * strength, 0.0, 255.0).astype(np.uint8)

    overlay = np.empty((h, w, 3), np.uint8)
    overlay[..., 0] = int(rgb[2])
    overlay[..., 1] = int(rgb[1])
    overlay[..., 2] = int(rgb[0])
    return overlay, _profile((h, w), prof)


def _beam(base: np.ndarray, spec: dict) -> tuple[np.ndarray, np.ndarray]:
    h, w = base.shape[:2]
    angle = np.deg2rad(float(spec.get("angle", 35.0)))
    width = float(spec.get("width", 0.14))
    strength = float(spec.get("strength", 1.0))
    rgb = spec.get("color") or [255, 244, 224]

    def prof(sh: int, sw: int) -> np.ndarray:
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        nx = xx / max(sw - 1, 1) - 0.5
        ny = yy / max(sh - 1, 1) - 0.5
        dx, dy = np.cos(angle), np.sin(angle)
        perp = np.abs(-dy * nx + dx * ny)
        along = dx * nx + dy * ny
        band = np.exp(-((perp / max(1e-3, width)) ** 2) * 2.0)
        fade = np.clip(0.55 - along * 1.6, 0.0, 1.0)
        g = band * (0.25 + 0.75 * fade)
        return np.clip(g * 255.0 * strength, 0.0, 255.0).astype(np.uint8)

    overlay = np.empty((h, w, 3), np.uint8)
    overlay[..., 0] = int(rgb[2])
    overlay[..., 1] = int(rgb[1])
    overlay[..., 2] = int(rgb[0])
    return overlay, _profile((h, w), prof)


_BUILDERS = {
    "bloom": _bloom,
    "softfocus": _softfocus,
    "leak": _leak,
    "beam": _beam,
}


def build_effect(kind: str, base_bgr: np.ndarray, spec: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """在全幅成片上生成特效层；base_bgr 为 uint8 BGR。返回 (overlay_bgr, alpha_u8)。"""
    fn = _BUILDERS.get(kind)
    if fn is None:
        raise ValueError(f"unknown effect {kind}")
    overlay, alpha = fn(base_bgr, spec or {})
    if overlay.ndim == 2:
        overlay = cv2.cvtColor(overlay, cv2.COLOR_GRAY2BGR)
    return overlay, alpha
