"""生成式能力编排（板块 11/12）：场景替换、扩图、生成式消除、风格化。"""
from __future__ import annotations

import cv2
import numpy as np

from ..store import store
from .client import run, sdxl_inpaint_workflow, start, upload_image

SCENES = [
    {"id": "spring_cherry_blossom_weather", "name": "春日樱花",
     "prompt": "spring cherry blossom park, pink sakura petals falling, soft sunlight, "
               "shallow depth of field, cinematic photography, high detail, natural colors",
     "negative": "blurry, lowres, watermark, text, distorted, oversaturated, cartoon"},
    {"id": "summer_beach", "name": "夏日海边",
     "prompt": "sunny summer beach, turquoise ocean, clear blue sky, soft sand, cinematic photo",
     "negative": "blurry, lowres, watermark, text, deformed, oversaturated"},
    {"id": "autumn_forest", "name": "秋日森林",
     "prompt": "autumn forest, golden maple leaves, warm backlight, soft haze, cinematic photo",
     "negative": "blurry, lowres, watermark, text, deformed, cartoon"},
    {"id": "winter_snow", "name": "冬日雪景",
     "prompt": "snowy winter street, falling snowflakes, soft blue hour light, bokeh, cinematic photo",
     "negative": "blurry, lowres, watermark, text, deformed, oversaturated"},
    {"id": "studio_backdrop", "name": "纯色影棚",
     "prompt": "clean studio backdrop, soft gradient background, professional portrait lighting",
     "negative": "blurry, cluttered, text, watermark, distorted"},
]


def _get_scene(scene_id: str) -> dict:
    for s in SCENES:
        if s["id"] == scene_id:
            return s
    return SCENES[0]


def _prep(image: np.ndarray, mask: np.ndarray, max_side: int = 1024) -> tuple[np.ndarray, np.ndarray]:
    h, w = image.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1.0:
        nw, nh = int(w * scale), int(h * scale)
        nw -= nw % 8
        nh -= nh % 8
        image = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA)
        mask = cv2.resize(mask, (nw, nh), interpolation=cv2.INTER_NEAREST)
    else:
        nh, nw = h - h % 8, w - w % 8
        image = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA)
        mask = cv2.resize(mask, (nw, nh), interpolation=cv2.INTER_NEAREST)
    return image, mask


def _blend_back(original: np.ndarray, generated: np.ndarray, mask: np.ndarray,
                feather: int = 12) -> np.ndarray:
    gen = cv2.resize(generated, (original.shape[1], original.shape[0]), interpolation=cv2.INTER_LANCZOS4)
    m = cv2.GaussianBlur(mask, (0, 0), feather).astype(np.float32)[..., None] / 255.0
    return (gen.astype(np.float32) * m + original.astype(np.float32) * (1 - m)).astype(np.uint8)


def scene_replace(base: np.ndarray, subject_mask: np.ndarray, scene_id: str,
                  denoise: float = 0.95, seed: int = 0, progress=None) -> np.ndarray:
    """把主体外的背景替换为目标场景（对应 spring_cherry_blossom_weather 等工具）。"""
    scene = _get_scene(scene_id)
    bg_mask = cv2.bitwise_not(subject_mask)
    gen_mask = cv2.dilate(bg_mask, np.ones((5, 5), np.uint8))
    img_small, mask_small = _prep(base, gen_mask)
    # ComfyUI 蒙版语义：白色为重绘区
    name_img = upload_image(img_small, f"rea_in_{int(seed)}.png")
    name_mask = upload_image(mask_small, f"rea_mask_{int(seed)}.png")
    wf = sdxl_inpaint_workflow(name_img, name_mask, scene["prompt"], scene["negative"],
                               denoise=denoise, steps=26, cfg=6.0, seed=seed,
                               size=(img_small.shape[1], img_small.shape[0]))
    if progress:
        progress(0.1, "提交生成任务")
    images = run(wf)
    if progress:
        progress(0.9, "融合回原图")
    # 融合时蒙版内缩，避免生成内容渗到主体边缘形成白边
    blend = cv2.erode(bg_mask, np.ones((3, 3), np.uint8))
    return _blend_back(base, images[0], blend, feather=6)


def generative_erase(base: np.ndarray, mask: np.ndarray, prompt: str = "",
                     denoise: float = 0.75, seed: int = 0) -> np.ndarray:
    """生成式消除：对应 AIEraseNativeProcessByCloud（用 inpaint 补全被移除对象）。"""
    pos = ("clean empty background, seamless continuation, photorealistic, natural texture, "
           "consistent lighting" + (f", {prompt}" if prompt else ""))
    neg = "object, person, artifact, blur, lowres, text, watermark"
    img_small, mask_small = _prep(base, mask)
    name_img = upload_image(img_small, f"rea_er_{seed}.png")
    name_mask = upload_image(mask_small, f"rea_erm_{seed}.png")
    wf = sdxl_inpaint_workflow(name_img, name_mask, pos, neg, denoise=denoise,
                               steps=24, cfg=6.0, seed=seed,
                               size=(img_small.shape[1], img_small.shape[0]))
    images = run(wf)
    return _blend_back(base, images[0], mask, feather=8)


def outpaint(base: np.ndarray, left: int, right: int, top: int, bottom: int,
             prompt: str = "seamless natural extension, same scene, same lighting",
             seed: int = 0) -> np.ndarray:
    """背景扩图 / 画布外扩。"""
    h, w = base.shape[:2]
    canvas = cv2.copyMakeBorder(base, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(0, 0, 0))
    mask = np.zeros(canvas.shape[:2], np.uint8)
    mask[:] = 255
    mask[top:top + h, left:left + w] = 0
    img_small, mask_small = _prep(canvas, mask, max_side=1024)
    name_img = upload_image(img_small, f"rea_op_{seed}.png")
    name_mask = upload_image(mask_small, f"rea_opm_{seed}.png")
    wf = sdxl_inpaint_workflow(name_img, name_mask, prompt,
                               "blurry, lowres, text, watermark, deformed", denoise=0.9,
                               steps=26, cfg=6.5, seed=seed,
                               size=(img_small.shape[1], img_small.shape[0]))
    images = run(wf)
    return cv2.resize(images[0], (canvas.shape[1], canvas.shape[0]),
                      interpolation=cv2.INTER_LANCZOS4)


def ensure_backend() -> bool:
    return start()
