"""AI 超清（板块 5）：Real-ESRGAN x4 + 轻量人脸修复（无外置依赖，权重缺失时回落插值）。"""
from __future__ import annotations

import os

import cv2
import numpy as np

MODEL_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "models"))
_models: dict[str, object] = {}


def _torch():
    import torch

    return torch


class RRDBNet:
    """Real-ESRGAN 生成器（与官方 RRDBNet 结构一致，num_block=23）。"""

    def __new__(cls):
        torch = _torch()
        nn = torch.nn

        class ResidualDenseBlock(nn.Module):
            def __init__(self, nf=64, gc=32):
                super().__init__()
                self.conv1 = nn.Conv2d(nf, gc, 3, 1, 1)
                self.conv2 = nn.Conv2d(nf + gc, gc, 3, 1, 1)
                self.conv3 = nn.Conv2d(nf + 2 * gc, gc, 3, 1, 1)
                self.conv4 = nn.Conv2d(nf + 3 * gc, gc, 3, 1, 1)
                self.conv5 = nn.Conv2d(nf + 4 * gc, nf, 3, 1, 1)
                self.lrelu = nn.LeakyReLU(0.2, True)

            def forward(self, x):
                x1 = self.lrelu(self.conv1(x))
                x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
                x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
                x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
                x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
                return x5 * 0.2 + x

        class RRDB(nn.Module):
            def __init__(self, nf, gc=32):
                super().__init__()
                self.rdb1 = ResidualDenseBlock(nf, gc)
                self.rdb2 = ResidualDenseBlock(nf, gc)
                self.rdb3 = ResidualDenseBlock(nf, gc)

            def forward(self, x):
                return x + self.rdb3(self.rdb2(self.rdb1(x))) * 0.2

        class Net(nn.Module):
            def __init__(self, nf=64, nb=23):
                super().__init__()
                self.conv_first = nn.Conv2d(3, nf, 3, 1, 1)
                self.body = nn.Sequential(*[RRDB(nf) for _ in range(nb)])
                self.conv_body = nn.Conv2d(nf, nf, 3, 1, 1)
                self.conv_up1 = nn.Conv2d(nf, nf, 3, 1, 1)
                self.conv_up2 = nn.Conv2d(nf, nf, 3, 1, 1)
                self.conv_hr = nn.Conv2d(nf, nf, 3, 1, 1)
                self.conv_last = nn.Conv2d(nf, 3, 3, 1, 1)
                self.lrelu = nn.LeakyReLU(0.2, True)

            def forward(self, x):
                feat = self.conv_first(x)
                feat = feat + self.conv_body(self.body(feat))
                feat = self.lrelu(self.conv_up1(torch.nn.functional.interpolate(feat, scale_factor=2, mode="nearest")))
                feat = self.lrelu(self.conv_up2(torch.nn.functional.interpolate(feat, scale_factor=2, mode="nearest")))
                return self.conv_last(self.lrelu(self.conv_hr(feat)))

        return Net()


def _load_esrgan():
    torch = _torch()
    if "esrgan" in _models:
        return _models["esrgan"]
    path = next((p for p in (
        os.path.join(MODEL_DIR, "upscale_models", "RealESRGAN_x4plus.pth"),
        os.path.join(MODEL_DIR, "RealESRGAN_x4plus.pth"),
    ) if os.path.isfile(p)), "")
    if not path:
        return None
    net = RRDBNet()
    sd = torch.load(path, map_location="cpu", weights_only=True)
    sd = sd.get("params_ema", sd)
    net.load_state_dict(sd, strict=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net.to(device).eval()
    _models["esrgan"] = (net, device)
    return net, device


def _tiled_up4(img_bgr: np.ndarray, tile: int = 512) -> np.ndarray | None:
    loaded = _load_esrgan()
    if loaded is None:
        return None
    torch = _torch()
    net, device = loaded
    h, w = img_bgr.shape[:2]
    out = np.zeros((h * 4, w * 4, 3), np.uint8)
    with torch.no_grad():
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                crop = img_bgr[y:y + tile, x:x + tile]
                if crop.shape[0] < 8 or crop.shape[1] < 8:
                    continue
                rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
                t = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).to(device)
                r = net(t).clamp(0, 1)[0].permute(1, 2, 0).cpu().numpy()
                r = (r * 255.0 + 0.5).astype(np.uint8)
                out[y * 4:(y + crop.shape[0]) * 4, x * 4:(x + crop.shape[1]) * 4] = \
                    cv2.cvtColor(r, cv2.COLOR_RGB2BGR)
    return out


_CASCADE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "assets",
                                        "haarcascade_frontalface_default.xml"))


def _face_restore(img_bgr: np.ndarray) -> np.ndarray:
    """检测人脸并做局部细节修复（对应 EffectImage/FaceRestoration）。"""
    if not os.path.isfile(_CASCADE):
        return img_bgr
    cascade = cv2.CascadeClassifier(_CASCADE)
    if cascade.empty():
        return img_bgr
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, 1.15, 5, minSize=(48, 48))
    if len(faces) == 0:
        return img_bgr
    out = img_bgr.copy()
    for (x, y, w, h) in faces:
        pad = int(w * 0.18)
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(img_bgr.shape[1], x + w + pad), min(img_bgr.shape[0], y + h + pad)
        roi = img_bgr[y0:y1, x0:x1]
        smooth = cv2.bilateralFilter(roi, 9, 0.08, 7)
        sharp = cv2.detailEnhance(smooth, sigma_s=8, sigma_r=0.12)
        blend = cv2.addWeighted(roi, 0.35, sharp, 0.65, 0)
        mask = np.zeros(roi.shape[:2], np.uint8)
        cv2.ellipse(mask, (roi.shape[1] // 2, roi.shape[0] // 2),
                    (int(roi.shape[1] * 0.46), int(roi.shape[0] * 0.52)), 0, 0, 360, 255, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), max(3, w / 20))
        a = (mask.astype(np.float32) / 255.0)[..., None]
        out[y0:y1, x0:x1] = (blend.astype(np.float32) * a + roi.astype(np.float32) * (1 - a)).astype(np.uint8)
    return out


def upscale(img_bgr: np.ndarray, scale: int = 4, face_restore: bool = True,
            strength: float = 0.85) -> tuple[np.ndarray, str]:
    """返回 (结果图, 使用引擎名)。"""
    engine = "realesrgan-x4"
    base = _tiled_up4(img_bgr) if scale == 4 else None
    if base is None:
        engine = "lanczos"
        base = cv2.resize(img_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
    if face_restore:
        base = _face_restore(base)
    if strength < 1.0:
        blur = cv2.GaussianBlur(base, (0, 0), 1.2)
        base = cv2.addWeighted(base, strength, blur, 1 - strength, 0)
    return base, engine
