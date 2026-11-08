"""图层合成与预览渲染（craft.json 图层栈的运行时等价）。"""
from __future__ import annotations

import os

import cv2
import numpy as np

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
os.environ.setdefault("U2NET_HOME", os.path.join(_ROOT, "models", "rembg"))
_SEG_MODEL = os.environ.get("REA_SEG_MODEL", "")
_SEG_CANDIDATES = (
    ("birefnet-general", "birefnet-general.onnx"),
    ("isnet-general-use", "isnet-general-use.onnx"),
    ("u2net_human_seg", "u2net_human_seg.onnx"),
)
_seg_session = None

from ..schemas import AdjustParams, LocalAdjustment
from ..store import store
from .color import FilterLut, apply_adjust_float, develop_raw_bgr
from .luts import get_filter


def load_image(path: str, max_size: int | None = None) -> np.ndarray:
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise IOError(path)
    if max_size and max(img.shape[:2]) > max_size:
        scale = max_size / max(img.shape[:2])
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return img


def _subject_mask_path(pid: str, iid: str) -> str:
    return store.asset_path(pid, os.path.join("assets", f"subject_{iid}.png"))


def subject_mask(pid: str, iid: str, img: np.ndarray) -> np.ndarray:
    """主体蒙版（人像/前景）。已缓存则直接读；否则 GrabCut 自动分割后缓存。"""
    path = _subject_mask_path(pid, iid)
    if os.path.isfile(path):
        m = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
        if m is not None and m.shape[:2] == img.shape[:2]:
            return m
        if m is not None:
            return cv2.resize(m, (img.shape[1], img.shape[0]))
    return compute_subject_mask(pid, iid, img)


def compute_subject_mask(pid: str, iid: str, img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    mask = _rembg_mask(img, mask.shape)
    if mask is None:
        mask = _grabcut_mask(img)
    cv2.imwrite(_subject_mask_path(pid, iid), mask)
    return mask


def _rembg_mask(img: np.ndarray, shape: tuple[int, int]) -> np.ndarray | None:
    """u2net_human_seg 人像抠图（主体 = 人物/前景）。失败则返回 None 走 GrabCut。"""
    global _seg_session
    home = os.environ["U2NET_HOME"]
    model = _SEG_MODEL
    if not model:
        model = next((n for n, f in _SEG_CANDIDATES
                      if os.path.isfile(os.path.join(home, f))
                      and os.path.getsize(os.path.join(home, f)) > 10 * 1024 * 1024), "")
    if not model:
        return None
    try:
        from rembg import new_session, remove
        from PIL import Image

        if _seg_session is None:
            _seg_session = new_session(model)
        h, w = shape
        scale = min(1.0, 1024.0 / max(h, w))
        small = cv2.resize(img, (max(8, int(w * scale)), max(8, int(h * scale))))
        pil = Image.fromarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        cut = remove(pil, session=_seg_session, only_mask=True)
        m = np.array(cut)
        m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        m = cv2.GaussianBlur(m, (0, 0), 3)
        return (m > 110).astype(np.uint8) * 255
    except Exception:
        return None


def _grabcut_mask(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    try:
        rect = (int(w * 0.12), int(h * 0.06), int(w * 0.76), int(h * 0.88))
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        sw = min(w, 720)
        sh = max(1, int(sw * h / w))
        small = cv2.resize(img, (sw, sh))
        r = (int(sw * 0.12), int(sh * 0.06), int(sw * 0.76), int(sh * 0.88))
        mask_small = np.zeros((sh, sw), np.uint8)
        cv2.grabCut(small, mask_small, r, bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
        m = np.where((mask_small == cv2.GC_FGD) | (mask_small == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
        mask = cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST)
        mask = cv2.GaussianBlur(mask, (0, 0), 6)
        mask = (mask > 96).astype(np.uint8) * 255
    except Exception:
        mask[:] = 255
    return mask


def _apply_params(img: np.ndarray, params: dict, raw: bool = False) -> np.ndarray:
    """raw=True 时 img 为 uint16 线性 BGR（RAW 原生数据），返回 float32 sRGB BGR。"""
    p = AdjustParams.model_validate(params)
    lut: FilterLut | None = get_filter(p.filter.id) if p.filter.id else None
    if raw:
        return develop_raw_bgr(img, p, lut)
    return apply_adjust_float(img, p, lut)


def _as_u8(img: np.ndarray) -> np.ndarray:
    if img.dtype == np.uint8:
        return img
    if img.dtype == np.uint16:
        return (img.astype(np.float32) / 257.0 + 0.5).astype(np.uint8)
    return (np.clip(img, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def _local_masks(pid: str, iid: str, locals_: list[dict], img: np.ndarray) -> list[tuple[np.ndarray, LocalAdjustment]]:
    out = []
    subj = subject_mask(pid, iid, _as_u8(img))
    for entry in locals_:
        la = LocalAdjustment.model_validate(entry)
        if not la.visible or la.opacity <= 1e-3:
            continue
        if la.mask_id == "MainBody":
            m = subj
        elif la.mask_id == "Background":
            m = cv2.bitwise_not(subj)
        else:
            continue
        out.append((_feather(m, la.feather), la))
    return out


def _blend(top: np.ndarray, base: np.ndarray, mode: str) -> np.ndarray:
    """图层混合（float32 BGR，0..1）。默认 normal，其余为像素级混合公式。"""
    if mode == "screen":
        return 1.0 - (1.0 - top) * (1.0 - base)
    if mode == "multiply":
        return top * base
    if mode == "overlay":
        return np.where(base <= 0.5, 2.0 * base * top,
                        1.0 - 2.0 * (1.0 - base) * (1.0 - top)).astype(np.float32)
    if mode == "soft-light":
        d = np.where(base <= 0.25,
                     ((16.0 * base - 12.0) * base + 4.0) * base,
                     np.sqrt(np.maximum(base, 0.0)))
        return np.where(top <= 0.5,
                        base - (1.0 - 2.0 * top) * base * (1.0 - base),
                        base + (2.0 * top - 1.0) * (d - base)).astype(np.float32)
    return top


def _feather(mask: np.ndarray, radius: float) -> np.ndarray:
    if radius <= 0:
        return (mask.astype(np.float32) / 255.0)[..., None]
    k = int(radius) | 1
    soft = cv2.GaussianBlur(mask, (k, k), max(1.0, radius / 3.0))
    return (soft.astype(np.float32) / 255.0)[..., None]


def compose(pid: str, img_meta: dict, max_size: int | None = None,
            include_layers: bool = True, apply_locals: bool = True,
            out_bps: int = 8) -> np.ndarray:
    base_path = store.asset_path(pid, img_meta["src"])
    canvas = load_image(base_path, max_size)
    if canvas.ndim == 3 and canvas.shape[2] == 4:
        canvas = cv2.cvtColor(canvas, cv2.COLOR_BGRA2BGR)
    ch, cw = canvas.shape[:2]

    layers = img_meta.get("layers", [])
    bg_layer = next((l for l in layers if l.get("kind") == "background"), None)
    bg_params = None
    if bg_layer is not None and bg_layer.get("visible", True):
        bg_params = bg_layer.get("params", img_meta["adjust"])

    is_raw = canvas.dtype == np.uint16
    if is_raw:
        # RAW：先在线性域完成白平衡/曝光，再转 sRGB float，后续全程保留浮点精度
        canvas = _apply_params(canvas, bg_params or img_meta["adjust"], raw=True)
    else:
        canvas = canvas.astype(np.float32) / 255.0
        if bg_params is not None:
            canvas = _apply_params(canvas, bg_params)

    if include_layers:
        for layer in layers:
            if layer.get("kind") == "background" or not layer.get("visible", True):
                continue
            asset = layer.get("asset")
            if not asset:
                continue
            path = store.asset_path(pid, asset)
            if not os.path.isfile(path):
                continue
            top = load_image(path)
            if top.shape[:2] != (ch, cw):
                top = cv2.resize(top, (cw, ch), interpolation=cv2.INTER_LANCZOS4)
            if top.ndim == 2:
                top = cv2.cvtColor(top, cv2.COLOR_GRAY2BGR)
            scale = 65535.0 if top.dtype == np.uint16 else 255.0
            alpha = None
            if top.shape[2] == 4:
                alpha = top[..., 3].astype(np.float32) / scale
                top = top[..., :3]
            top = top.astype(np.float32) / scale
            is_effect = layer.get("kind") == "effect"
            if not is_effect:
                top = _apply_params(top, layer.get("params", {}))
            blend = layer.get("opacity", 1.0)
            a = np.full((ch, cw), 1.0, np.float32) if alpha is None else alpha
            a = (a * blend)[..., None]
            if is_effect or layer.get("blend", "normal") != "normal":
                top = _blend(top, canvas, layer.get("blend", "normal"))
            canvas = top * a + canvas * (1 - a)

    if apply_locals and img_meta.get("locals"):
        for m, la in _local_masks(pid, img_meta["id"], img_meta["locals"], canvas):
            adjusted = _apply_params(canvas, la.params.model_dump())
            a = m * la.opacity
            canvas = adjusted * a + canvas * (1 - a)

    canvas = np.clip(canvas, 0.0, 1.0)
    if out_bps == 16:
        return (canvas * 65535.0 + 0.5).astype(np.uint16)
    return (canvas * 255.0 + 0.5).astype(np.uint8)


def render_preview(pid: str, img_meta: dict, max_size: int = 1600, quality: int = 90,
                   key: str | None = None) -> tuple[np.ndarray, bytes]:
    key = key or store.state_key(img_meta)
    cache = store.cache_path(pid, img_meta["id"], f"{key}_{max_size}")
    if os.path.isfile(cache):
        with open(cache, "rb") as f:
            blob = f.read()
        head = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_COLOR)
        if head is not None:
            return head, blob
    out = compose(pid, img_meta, max_size=max_size)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, quality])
    blob = buf.tobytes()
    with open(cache, "wb") as f:
        f.write(blob)
    return out, blob
