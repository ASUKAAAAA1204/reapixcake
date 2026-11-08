"""调色引擎（板块 1/2）。

参数语义对齐 REA/specs/board-repro.md §1–§2 与 specs/effect-params.md §7：
白平衡(TempTint) → 曝光/影调(ACR ToneCurve) → 对比 → 色阶 → 曲线 → HSL(8 色)
→ 色彩分级 → 饱和度/自然饱和度 → 滤镜 LUT → 质感/锐化/降噪 → 暗角/颗粒。
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from ..schemas import AdjustParams


# ---------------------------------------------------------------- 基础色彩工具

def _srgb_to_linear(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1 / 2.4)) - 0.055)


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def _smooth_window(x: np.ndarray, center: float, sigma: float) -> np.ndarray:
    return np.exp(-((x - center) ** 2) / (2.0 * sigma * sigma))


def _curve_lut(points: list[list[float]], size: int = 1024) -> np.ndarray:
    """把曲线控制点转成单调 LUT（PCHIP 插值，越界外推为端点）。"""
    if not points or len(points) < 2:
        return np.linspace(0.0, 1.0, size, dtype=np.float32)
    pts = np.array(points, dtype=np.float64)
    pts = pts[np.argsort(pts[:, 0])]
    x, y = pts[:, 0], pts[:, 1]
    x = np.clip(x, 0.0, 1.0)
    y = np.clip(y, 0.0, 1.0)
    # 去重（同 x 取后值）
    keep = np.concatenate([[True], np.diff(x) > 1e-6])
    x, y = x[keep], y[keep]
    if x.size < 2:
        return np.linspace(0.0, 1.0, size, dtype=np.float32)
    try:
        from scipy.interpolate import PchipInterpolator

        f = PchipInterpolator(x, y, extrapolate=False)
        gx = np.linspace(0.0, 1.0, size)
        gy = f(gx)
        gy = np.where(gx <= x[0], y[0], gy)
        gy = np.where(gx >= x[-1], y[-1], gy)
    except Exception:
        gy = np.interp(np.linspace(0.0, 1.0, size), x, y)
    return np.clip(gy, 0.0, 1.0).astype(np.float32)


def _map_lut(channel: np.ndarray, lut: np.ndarray) -> np.ndarray:
    idx = np.clip(channel, 0.0, 1.0) * (lut.size - 1)
    i0 = np.floor(idx).astype(np.int32)
    i1 = np.minimum(i0 + 1, lut.size - 1)
    t = (idx - i0).astype(np.float32)
    return lut[i0] * (1.0 - t) + lut[i1] * t


# ---------------------------------------------------------------- 各阶段

def _white_balance(rgb: np.ndarray, temp: float, tint: float) -> np.ndarray:
    """TempTint：色温（蓝↔黄）、色调（绿↔品红）。"""
    if temp == 0.0 and tint == 0.0:
        return rgb
    r_gain = 1.0 + 0.32 * temp
    b_gain = 1.0 - 0.32 * temp
    g_gain = 1.0 + 0.10 * tint
    m_gain = 1.0 - 0.10 * tint
    out = np.empty_like(rgb)
    out[..., 0] = rgb[..., 0] * r_gain * m_gain
    out[..., 1] = rgb[..., 1] * g_gain
    out[..., 2] = rgb[..., 2] * b_gain * m_gain
    # 保持亮度：整体按白平衡后的亮度归一
    l0 = _luma(rgb) + 1e-6
    l1 = _luma(out) + 1e-6
    scale = np.clip((l0 / l1)[..., None], 0.5, 2.0)
    return out * scale


def _tone_curve(rgb: np.ndarray, p) -> np.ndarray:
    """曝光 + 高光/阴影/白色/黑色 + 对比，作用在亮度上并保留色比。"""
    if p.exposure == 0.0 and p.contrast == 0.0 and p.highlights == 0.0 \
            and p.shadows == 0.0 and p.whites == 0.0 and p.blacks == 0.0:
        return rgb

    lin = _srgb_to_linear(np.clip(rgb, 0.0, 1.0))
    lin = lin * (2.0 ** p.exposure)

    l = _luma(lin)
    delta = np.zeros_like(l)

    if p.highlights != 0.0:
        delta += p.highlights * 0.55 * _smooth_window(l, 0.78, 0.20)
    if p.shadows != 0.0:
        delta += p.shadows * 0.55 * _smooth_window(l, 0.22, 0.20)
    if p.whites != 0.0:
        delta += p.whites * 0.45 * _smooth_window(l, 0.97, 0.12)
    if p.blacks != 0.0:
        delta += p.blacks * 0.45 * _smooth_window(l, 0.03, 0.12)

    if np.any(delta):
        # 用亮度通道承载增减，色比按原样缩放
        target = np.clip(l + delta, 0.0, 1.0)
        ratio = np.clip(target / np.maximum(l, 1e-5), 0.2, 5.0)
        lin = lin * ratio[..., None]

    if p.contrast != 0.0:
        k = 1.0 + p.contrast
        lin = np.maximum((lin - 0.18) * k + 0.18, 0.0)

    return _linear_to_srgb(lin)


def _levels_curve(rgb: np.ndarray, p) -> np.ndarray:
    out = rgb.copy()
    if p.black != 0.0 or p.white != 1.0 or p.gamma != 1.0:
        span = max(p.white - p.black, 1e-4)
        out = np.clip((out - p.black) / span, 0.0, 1.0)
        if p.gamma != 1.0:
            out = out ** (1.0 / p.gamma)
    for i, (rb, rw) in enumerate(((p.r_black, p.r_white), (p.g_black, p.g_white),
                                  (p.b_black, p.b_white))):
        if rb != 0.0 or rw != 1.0:
            span = max(rw - rb, 1e-4)
            out[..., i] = np.clip((out[..., i] - rb) / span, 0.0, 1.0)
    return out


def _curves(rgb: np.ndarray, p) -> np.ndarray:
    c = p
    if not (c.luma or c.red or c.green or c.blue):
        return rgb
    out = rgb
    if c.luma:
        lut = _curve_lut(c.luma)
        l = _luma(out)
        mapped = _map_lut(l, lut)
        ratio = np.clip(mapped / np.maximum(l, 1e-5), 0.2, 5.0)
        out = out * ratio[..., None]
    for i, pts in enumerate((c.red, c.green, c.blue)):
        if pts:
            out[..., i] = _map_lut(np.clip(out[..., i], 0.0, 1.0), _curve_lut(pts))
    return np.clip(out, 0.0, 1.0)


def _rgb_to_hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.max(rgb, axis=-1)
    mn = np.min(rgb, axis=-1)
    d = mx - mn
    h = np.zeros_like(mx)
    mask = d > 1e-6
    rc = np.where(mask, (mx - r) / np.maximum(d, 1e-6), 0.0)
    gc = np.where(mask, (mx - g) / np.maximum(d, 1e-6), 0.0)
    bc = np.where(mask, (mx - b) / np.maximum(d, 1e-6), 0.0)
    h = np.where(r == mx, bc - gc, np.where(g == mx, 2.0 + rc - bc, 4.0 + gc - rc))
    h = (h * 60.0) % 360.0
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    return h, s, mx


def _hsv_to_rgb(h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    h = h % 360.0
    c = v * s
    x = c * (1 - np.abs((h / 60.0) % 2 - 1))
    m = v - c
    conds = [
        (h < 60, c, x, 0),
        (h < 120, x, c, 0),
        (h < 180, 0, c, x),
        (h < 240, 0, x, c),
        (h < 300, x, 0, c),
        (True, c, 0, x),
    ]
    r = np.zeros_like(h)
    g = np.zeros_like(h)
    b = np.zeros_like(h)
    for cond, cr, cg, cb in conds:
        sel = cond if isinstance(cond, np.ndarray) else np.full(h.shape, cond)
        r = np.where(sel, cr, r)
        g = np.where(sel, cg, g)
        b = np.where(sel, cb, b)
    return np.clip(np.stack([r + m, g + m, b + m], axis=-1), 0.0, 1.0)


_HSL_CENTERS = [
    ("red", 0.0), ("orange", 30.0), ("yellow", 60.0), ("green", 120.0),
    ("aqua", 180.0), ("blue", 240.0), ("purple", 270.0), ("magenta", 315.0),
]


def _hsl_tuner(rgb: np.ndarray, hsl) -> np.ndarray:
    vals = [getattr(hsl, name) for name, _ in _HSL_CENTERS]
    if all(abs(v[0]) < 1e-6 and abs(v[1]) < 1e-6 and abs(v[2]) < 1e-6 for v in vals):
        return rgb

    h, s, v = _rgb_to_hsv(rgb)
    dh = np.zeros_like(h)
    ds = np.zeros_like(s)
    dl = np.zeros_like(v)
    sigma = 32.0
    for (name, center), (vh, vs, vl) in zip(_HSL_CENTERS, vals):
        if abs(vh) < 1e-6 and abs(vs) < 1e-6 and abs(vl) < 1e-6:
            continue
        dist = np.abs((h - center + 180.0) % 360.0 - 180.0)
        w = np.exp(-(dist ** 2) / (2.0 * sigma * sigma))
        # 低饱和像素减弱权重，避免灰区被染色
        w = w * np.clip(s * 4.0, 0.0, 1.0)
        dh += w * vh * 30.0
        ds += w * vs * 0.6
        dl += w * vl * 0.35

    h2 = (h + dh) % 360.0
    s2 = np.clip(s * (1.0 + ds), 0.0, 1.0)
    v2 = np.clip(v + dl, 0.0, 1.0)
    return _hsv_to_rgb(h2, s2, v2)


def _color_grading(rgb: np.ndarray, g) -> np.ndarray:
    zones = [
        (g.shadows, 0.16, 0.16),
        (g.midtones, 0.50, 0.20),
        (g.highlights, 0.84, 0.16),
    ]
    has_zone = any(z.sat > 1e-3 for z, _, _ in zones) or g.global_.sat > 1e-3
    if not has_zone:
        return rgb
    l = _luma(rgb)
    out = rgb.copy()
    for z, c, sig in zones:
        if z.sat <= 1e-3:
            continue
        w = _smooth_window(l, c, sig)[..., None] * z.sat * 0.5
        # 目标色相 → 加色向量
        th = math.radians(z.hue)
        tint = np.array([math.cos(th), math.cos(th - 2.0944), math.cos(th + 2.0944)], np.float32)
        tint = (tint - tint.mean()) * 0.5 + 0.5
        out = out * (1.0 - w) + (out + (tint - 0.5) * 0.6) * w
    if g.global_.sat > 1e-3:
        z = g.global_
        th = math.radians(z.hue)
        tint = np.array([math.cos(th), math.cos(th - 2.0944), math.cos(th + 2.0944)], np.float32)
        tint = (tint - tint.mean()) * 0.5 + 0.5
        w = z.sat * 0.35
        out = out * (1.0 - w) + (out + (tint - 0.5) * 0.5) * w
    return np.clip(out, 0.0, 1.0)


def _saturation(rgb: np.ndarray, saturation: float, vibrance: float) -> np.ndarray:
    if saturation == 0.0 and vibrance == 0.0:
        return rgb
    l = _luma(rgb)[..., None]
    out = rgb
    if saturation != 0.0:
        out = l + (out - l) * (1.0 + saturation)
    if vibrance != 0.0:
        h, s, v = _rgb_to_hsv(out)
        boost = vibrance * (1.0 - s)  # 低饱和优先
        _, s2, _ = _rgb_to_hsv(out)
        s2 = np.clip(s * (1.0 + boost * 1.2), 0.0, 1.0)
        out = _hsv_to_rgb(h, s2, v)
    return np.clip(out, 0.0, 1.0)


def _detail(rgb: np.ndarray, d) -> np.ndarray:
    if d.clarity == 0.0 and d.texture == 0.0 and d.sharpen == 0.0 and d.denoise == 0.0:
        return rgb
    out = rgb.astype(np.float32)
    if d.denoise > 0.0:
        out = cv2.bilateralFilter(out, d=5, sigmaColor=0.06 * d.denoise, sigmaSpace=4)
    if d.clarity != 0.0:
        base = cv2.GaussianBlur(out, (0, 0), 12.0)
        out = out + (out - base) * (d.clarity * 1.8)
    if d.texture != 0.0:
        base = cv2.GaussianBlur(out, (0, 0), 3.0)
        out = out + (out - base) * (d.texture * 1.4)
    if d.sharpen > 0.0:
        base = cv2.GaussianBlur(out, (0, 0), 1.2)
        out = out + (out - base) * (d.sharpen * 2.0)
    return np.clip(out, 0.0, 1.0)


def _vignette(rgb: np.ndarray, amount: float) -> np.ndarray:
    if abs(amount) < 1e-3:
        return rgb
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    r = np.sqrt(((xx - cx) / max(cx, 1)) ** 2 + ((yy - cy) / max(cy, 1)) ** 2)
    r = np.clip(r / 1.414, 0.0, 1.0)
    mask = r ** 2.2
    if amount > 0:
        factor = 1.0 - amount * 0.85 * mask
    else:
        factor = 1.0 + (-amount) * 0.6 * mask
    return np.clip(rgb * factor[..., None], 0.0, 1.0)


def _grain(rgb: np.ndarray, amount: float, seed: int = 0) -> np.ndarray:
    if amount <= 1e-3:
        return rgb
    rng = np.random.default_rng(seed)
    l = _luma(rgb)
    noise = rng.normal(0.0, 1.0, rgb.shape[:2]).astype(np.float32)
    # 中间调噪点最强
    w = _smooth_window(l, 0.5, 0.35)
    return np.clip(rgb + (noise * amount * 0.10 * w)[..., None], 0.0, 1.0)


# ---------------------------------------------------------------- 滤镜（3D LUT）

class FilterLut:
    """3D LUT（.cube）加载与三线性插值，对应 LUT_3D_256_16.frag。"""

    def __init__(self, table: np.ndarray):
        self.table = table.astype(np.float32)  # (R,G,B,3)
        self.size = table.shape[0]

    @classmethod
    def identity(cls, size: int = 33) -> "FilterLut":
        g = np.linspace(0.0, 1.0, size, dtype=np.float32)
        r, gg, b = np.meshgrid(g, g, g, indexing="ij")
        return cls(np.stack([r, gg, b], axis=-1))

    @classmethod
    def from_cube(cls, path: str) -> "FilterLut":
        title = ""
        size = 33
        data = []
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("LUT_3D_SIZE"):
                    size = int(line.split()[1])
                    continue
                if line.startswith("TITLE") or line.startswith("DOMAIN"):
                    continue
                parts = line.split()
                if len(parts) == 3:
                    data.append([float(x) for x in parts])
        arr = np.array(data, dtype=np.float32).reshape(size, size, size, 3)
        return cls(arr)

    def apply(self, rgb: np.ndarray, intensity: float = 1.0) -> np.ndarray:
        if intensity <= 1e-6:
            return rgb
        n = self.size - 1
        idx = np.clip(rgb, 0.0, 1.0) * n
        i0 = np.floor(idx).astype(np.int32)
        i1 = np.minimum(i0 + 1, n)
        t = (idx - i0).astype(np.float32)

        r0, g0, b0 = i0[..., 0], i0[..., 1], i0[..., 2]
        r1, g1, b1 = i1[..., 0], i1[..., 1], i1[..., 2]
        tr, tg, tb = t[..., 0], t[..., 1], t[..., 2]

        def corner(r, g, b):
            return self.table[r, g, b]

        c000, c001 = corner(r0, g0, b0), corner(r0, g0, b1)
        c010, c011 = corner(r0, g1, b0), corner(r0, g1, b1)
        c100, c101 = corner(r1, g0, b0), corner(r1, g0, b1)
        c110, c111 = corner(r1, g1, b0), corner(r1, g1, b1)

        c00 = c000 * (1 - tb) + c001 * tb
        c01 = c010 * (1 - tb) + c011 * tb
        c10 = c100 * (1 - tb) + c101 * tb
        c11 = c110 * (1 - tb) + c111 * tb
        c0 = c00 * (1 - tg) + c01 * tg
        c1 = c10 * (1 - tg) + c11 * tg
        out = c0 * (1 - tr)[..., None] + c1 * tr[..., None]
        return np.clip(rgb * (1.0 - intensity) + out * intensity, 0.0, 1.0)


# ---------------------------------------------------------------- 主入口

def _apply_chain(rgb: np.ndarray, p: AdjustParams, lut: FilterLut | None,
                 seed: int) -> np.ndarray:
    """sRGB float 0..1 上执行完整调色链（不含 RAW 线性域的 WB/曝光）。"""
    rgb = _white_balance(rgb, p.wb.temp, p.wb.tint)
    rgb = _tone_curve(rgb, p.tone)
    rgb = _levels_curve(rgb, p.levels)
    rgb = _curves(rgb, p.curves)
    rgb = _hsl_tuner(rgb, p.hsl)
    rgb = _color_grading(rgb, p.grading)
    rgb = _saturation(rgb, p.saturation, p.vibrance)
    if lut is not None and p.filter.id:
        rgb = lut.apply(rgb, p.filter.intensity)
    rgb = _detail(rgb, p.detail)
    rgb = _vignette(rgb, p.vignette)
    rgb = _grain(rgb, p.grain, seed)
    return rgb


def apply_adjust_float(img_bgr_float: np.ndarray, p: AdjustParams,
                       lut: FilterLut | None = None, seed: int = 0) -> np.ndarray:
    """float32 BGR 0..1 输入，返回 float32 BGR 0..1。"""
    rgb = cv2.cvtColor(np.asarray(img_bgr_float, np.float32), cv2.COLOR_BGR2RGB)
    rgb = _apply_chain(rgb, p, lut, seed)
    return cv2.cvtColor(np.clip(rgb, 0.0, 1.0), cv2.COLOR_RGB2BGR)


def apply_adjust_bgr(img_bgr: np.ndarray, p: AdjustParams, lut: FilterLut | None = None,
                     seed: int = 0) -> np.ndarray:
    """uint8 BGR 输入，返回 uint8 BGR。"""
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rgb = _apply_chain(rgb, p, lut, seed)
    out = (np.clip(rgb, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)


def develop_raw_bgr(img_bgr16: np.ndarray, p: AdjustParams,
                    lut: FilterLut | None = None, seed: int = 0) -> np.ndarray:
    """RAW 原生开发：uint16 线性 BGR → float32 sRGB BGR 0..1。

    白平衡与曝光作用在**线性光**域（保留高光余量），随后线性→sRGB gamma，
    剩余影调/色阶/HSL/… 交给常规链。返回前把 WB 与曝光从参数副本中清零，避免重复施加。
    """
    rgb = cv2.cvtColor(img_bgr16, cv2.COLOR_BGR2RGB).astype(np.float32) / 65535.0
    rgb = _white_balance(rgb, p.wb.temp, p.wb.tint)
    if p.tone.exposure != 0.0:
        rgb = np.clip(rgb * (2.0 ** p.tone.exposure), 0.0, 1.0)
    rgb = _linear_to_srgb(rgb)

    rest = p.model_copy(deep=True)
    rest.wb.temp = 0.0
    rest.wb.tint = 0.0
    rest.tone.exposure = 0.0
    rgb = _apply_chain(rgb, rest, lut, seed)
    return cv2.cvtColor(np.clip(rgb, 0.0, 1.0), cv2.COLOR_RGB2BGR)
