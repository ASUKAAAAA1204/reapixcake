"""FastAPI 服务：工程 / 调色 / 精修 / 生成 / 导出。"""
from __future__ import annotations

import base64
import json
import os
import time

import cv2
import numpy as np
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from . import comfy
from .comfy.generative import SCENES, generative_erase, outpaint, scene_replace
from .engine import retouch
from .engine.color import FilterLut
from .engine.effects import EFFECT_DEFAULTS, EFFECT_NAMES, build_effect
from .engine.luts import FILTER_TREE, get_filter
from .engine.render import compose, compute_subject_mask, render_preview, subject_mask
from .engine.upscale import upscale
from .schemas import AdjustParams, Layer, LocalAdjustment
from .store import image_info, store

APP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FRONTEND_DIST = os.path.join(APP_ROOT, "frontend", "dist")

app = FastAPI(title="PixCake REA Studio API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*", "http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- 基础

@app.get("/api/health")
def health():
    return {"ok": True, "ts": time.time(), "comfy": comfy.is_alive()}


@app.get("/api/filters")
def filters():
    return FILTER_TREE


@app.get("/media/{pid}/{path:path}")
def media(pid: str, path: str):
    full = os.path.abspath(os.path.join(store.project_dir(pid), path))
    root = os.path.abspath(store.project_dir(pid))
    if not full.startswith(root) or not os.path.isfile(full):
        raise HTTPException(404)
    return FileResponse(full)


# ---------------------------------------------------------------- 工程

@app.get("/api/projects")
def list_projects():
    return store.list_projects()


class CreateProject(BaseModel):
    name: str = "未命名工程"


@app.post("/api/projects")
def create_project(body: CreateProject):
    return store.create(body.name)


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    store.delete(pid)
    return {"ok": True}


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    p = store.load(pid)
    return {**p, "images": [image_info(pid, i).model_dump() for i in p["images"]]}


@app.post("/api/projects/{pid}/images")
async def upload_images(pid: str, files: list[UploadFile] = File(...)):
    payload = []
    for f in files:
        payload.append((f.filename or "image.jpg", await f.read()))
    added = store.import_images(pid, payload)
    return [image_info(pid, i).model_dump() for i in added]


@app.get("/api/projects/{pid}/images")
def list_images(pid: str):
    p = store.load(pid)
    return [image_info(pid, i).model_dump() for i in p["images"]]


@app.delete("/api/projects/{pid}/images/{iid}")
def delete_image(pid: str, iid: str):
    def mut(p):
        p["images"] = [i for i in p["images"] if i["id"] != iid]
    store.update_project(pid, mut)
    return {"ok": True}


# ---------------------------------------------------------------- 图像状态

@app.get("/api/projects/{pid}/images/{iid}")
def get_image(pid: str, iid: str):
    try:
        return store.get_image(pid, iid)
    except KeyError:
        raise HTTPException(404, "image not found")


@app.get("/api/projects/{pid}/images/{iid}/preview")
def preview(pid: str, iid: str, max_size: int = 1600):
    img = store.get_image(pid, iid)
    _, blob = render_preview(pid, img, max_size=max_size)
    return Response(blob, media_type="image/jpeg",
                    headers={"Cache-Control": "no-store"})


@app.patch("/api/projects/{pid}/images/{iid}")
def patch_image(pid: str, iid: str, body: dict = Body(...)):
    def mut(img):
        if "adjust" in body:
            img["adjust"] = AdjustParams.model_validate(body["adjust"]).model_dump(by_alias=True)
            # 背景层参数与 adjust 保持同步（compose 以背景层为准）
            for layer in img.get("layers", []):
                if layer.get("kind") == "background":
                    layer["params"] = img["adjust"]
        if "locals" in body:
            img["locals"] = [
                LocalAdjustment.model_validate(
                    {**x, "id": x.get("id") or f"loc_{int(time.time() * 1000)}_{i}"}
                ).model_dump()
                for i, x in enumerate(body["locals"])
            ]
        if "layers" in body:
            img["layers"] = [Layer.model_validate(x).model_dump() for x in body["layers"]]
    store.update_image(pid, iid, mut)
    if body.get("push_history", True):
        store.push_history(pid, iid, body.get("label", "调色"), body.get("tool", "tone"))
    img = store.get_image(pid, iid)
    _, blob = render_preview(pid, img, max_size=int(body.get("max_size", 1600)))
    return {"state": {"adjust": img["adjust"], "locals": img["locals"], "layers": img["layers"]},
            "history": img["history"], "cursor": img["cursor"],
            "image": base64.b64encode(blob).decode()}


@app.get("/api/projects/{pid}/images/{iid}/history")
def history(pid: str, iid: str):
    img = store.get_image(pid, iid)
    return {"history": img["history"], "cursor": img["cursor"]}


@app.post("/api/projects/{pid}/images/{iid}/history/restore")
def history_restore(pid: str, iid: str, body: dict = Body(...)):
    index = int(body.get("index", 0))
    img = store.restore(pid, iid, index)
    _, blob = render_preview(pid, img, max_size=1600)
    return {"state": {"adjust": img["adjust"], "locals": img["locals"], "layers": img["layers"]},
            "history": img["history"], "cursor": img["cursor"],
            "image": base64.b64encode(blob).decode()}


# ---------------------------------------------------------------- 蒙版工具

def _decode_mask(mask_b64: str, shape: tuple[int, int]) -> np.ndarray:
    raw = mask_b64.split(",", 1)[-1]
    arr = cv2.imdecode(np.frombuffer(base64.b64decode(raw), np.uint8), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise HTTPException(400, "invalid mask")
    if arr.ndim == 3:
        arr = cv2.cvtColor(arr[..., :3], cv2.COLOR_BGR2GRAY)
    if arr.shape[:2] != shape:
        arr = cv2.resize(arr, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)
    return arr


@app.post("/api/projects/{pid}/images/{iid}/subject-mask")
def build_subject_mask(pid: str, iid: str, body: dict = Body(default={})):
    img = store.get_image(pid, iid)
    force = bool(body.get("force", False))
    if force:
        path = os.path.join(store.project_dir(pid), "assets", f"subject_{iid}.png")
        if os.path.isfile(path):
            os.remove(path)
    base = compose(pid, img, max_size=None, include_layers=False)
    m = compute_subject_mask(pid, iid, base)
    ok, buf = cv2.imencode(".png", m)
    return {"mask": base64.b64encode(buf.tobytes()).decode(), "shape": list(m.shape[:2])}


# ---------------------------------------------------------------- 精修

def _base_composite(pid: str, iid: str) -> tuple[dict, np.ndarray]:
    img = store.get_image(pid, iid)
    return img, compose(pid, img, max_size=None)


def _add_overlay(pid: str, iid: str, layer_name: str, overlay_bgr: np.ndarray,
                 alpha: np.ndarray, tool: str, label: str) -> dict:
    rel = store.save_asset(pid, overlay_bgr, alpha)

    def mut(img):
        img["layers"].append({
            "id": f"l_{int(time.time()*1000)}", "type": 20, "name": layer_name, "kind": "retouch",
            "visible": True, "opacity": 1.0, "asset": rel, "mask": None,
            "params": AdjustParams().model_dump(),
        })
    store.update_image(pid, iid, mut)
    store.push_history(pid, iid, label, tool)
    img = store.get_image(pid, iid)
    _, blob = render_preview(pid, img, max_size=1600)
    return {"image": base64.b64encode(blob).decode(), "layers": img["layers"],
            "history": img["history"], "cursor": img["cursor"]}


@app.post("/api/projects/{pid}/images/{iid}/retouch/erase")
def do_erase(pid: str, iid: str, body: dict = Body(...)):
    img, cur = _base_composite(pid, iid)
    mask = _decode_mask(body["mask"], cur.shape[:2])
    mode = body.get("mode", "quick")
    if mode == "generative":
        comfy.start()
        new = generative_erase(cur, mask, body.get("prompt", ""), seed=int(body.get("seed", 0)))
        label = "生成式消除"
    else:
        new = retouch.erase(cur, mask, body.get("method", "telea"), int(body.get("feather", 3)))
        label = "快速消除"
    alpha = cv2.GaussianBlur(mask, (0, 0), 4)
    return _add_overlay(pid, iid, label, new, alpha, "erase", label)


@app.post("/api/projects/{pid}/images/{iid}/retouch/heal")
def do_heal(pid: str, iid: str, body: dict = Body(...)):
    img, cur = _base_composite(pid, iid)
    mask = _decode_mask(body["mask"], cur.shape[:2])
    new = retouch.spot_heal(cur, mask, int(body.get("radius", 3)))
    alpha = cv2.GaussianBlur(mask, (0, 0), 2)
    return _add_overlay(pid, iid, "污点修复", new, alpha, "heal", "污点修复")


@app.post("/api/projects/{pid}/images/{iid}/retouch/clone")
def do_clone(pid: str, iid: str, body: dict = Body(...)):
    img, cur = _base_composite(pid, iid)
    mask = _decode_mask(body["mask"], cur.shape[:2])
    new = retouch.clone(cur, mask, int(body.get("dx", 0)), int(body.get("dy", 0)))
    alpha = cv2.GaussianBlur(mask, (0, 0), 2)
    return _add_overlay(pid, iid, "仿制图章", new, alpha, "clone", "仿制图章")


@app.post("/api/projects/{pid}/images/{iid}/image-op")
def image_op(pid: str, iid: str, body: dict = Body(...)):
    img, cur = _base_composite(pid, iid)
    op = body.get("op")
    if op == "bg_clean":
        new = retouch.bg_clean(cur, float(body.get("strength", 0.5)))
        mask = np.full(cur.shape[:2], 255, np.uint8)
        return _add_overlay(pid, iid, "背景净化", new, mask, "bg_clean", "背景净化")
    if op == "de_moire":
        new = retouch.de_moire(cur, float(body.get("strength", 0.6)))
        mask = np.full(cur.shape[:2], 255, np.uint8)
        return _add_overlay(pid, iid, "去除摩尔纹", new, mask, "de_moire", "去除摩尔纹")
    if op == "bg_enhance":
        subj = subject_mask(pid, iid, cur)
        new = retouch.bg_enhance(cur, cv2.bitwise_not(subj),
                                 float(body.get("brightness", 0.12)),
                                 float(body.get("contrast", 0.10)),
                                 float(body.get("sat", 0.08)))
        mask = cv2.bitwise_not(subj)
        return _add_overlay(pid, iid, "背景增强", new, mask, "bg_enhance", "背景增强")
    raise HTTPException(400, f"unknown op {op}")


@app.post("/api/projects/{pid}/images/{iid}/effect")
def add_effect(pid: str, iid: str, body: dict = Body(...)):
    """叠加一层全幅光效（泛光/柔焦/漏光/光束）。

    直接在成片上做叠加，不涉及主体蒙版与背景分离；kind="clear" 或 replace=True 时先清掉旧特效层。
    """
    img = store.get_image(pid, iid)
    kind = str(body.get("kind") or "clear")
    replace = bool(body.get("replace", False)) or kind == "clear"
    removed = [l for l in img["layers"] if l.get("kind") == "effect"] if replace else []
    if removed:
        def drop(meta):
            meta["layers"] = [l for l in meta["layers"] if l.get("kind") != "effect"]
        store.update_image(pid, iid, drop)
        for l in removed:
            if l.get("asset"):
                path = store.asset_path(pid, l["asset"])
                if os.path.isfile(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass
        img = store.get_image(pid, iid)

    if kind != "clear":
        if kind not in EFFECT_DEFAULTS:
            raise HTTPException(400, f"unknown effect {kind}")
        # 光效是平滑层，按预览尺寸生成再放大，避免全幅 RAW 重复解码与超大 PNG
        base = compose(pid, img, max_size=1600, include_layers=True)
        spec = {k: v for k, v in body.items()
                if k in ("strength", "color", "angle", "width", "radius", "threshold", "reach")}
        overlay, alpha = build_effect(kind, base, spec)
        rel = store.save_asset(pid, overlay, alpha)
        mode = body.get("blend") or EFFECT_DEFAULTS[kind]["blend"]
        raw_op = body.get("opacity")
        opacity = float(EFFECT_DEFAULTS[kind]["opacity"] if raw_op is None else raw_op)

        def mut(meta):
            meta["layers"].append({
                "id": f"l_{int(time.time()*1000)}", "type": 20,
                "name": f"特效·{EFFECT_NAMES[kind]}", "kind": "effect",
                "visible": True, "opacity": max(0.0, min(1.0, opacity)), "blend": mode,
                "asset": rel, "mask": None, "effect": {"kind": kind, **spec},
                "params": AdjustParams().model_dump(),
            })
        store.update_image(pid, iid, mut)

    if body.get("push_history", True):
        store.push_history(pid, iid, body.get("label") or f"特效·{EFFECT_NAMES.get(kind, '清除')}", "effect")
    img = store.get_image(pid, iid)
    _, blob = render_preview(pid, img, max_size=1600)
    return {"image": base64.b64encode(blob).decode(), "layers": img["layers"],
            "history": img["history"], "cursor": img["cursor"]}


@app.post("/api/projects/{pid}/images/{iid}/upscale")
def do_upscale(pid: str, iid: str, body: dict = Body(default={})):
    img, cur = _base_composite(pid, iid)
    scale = int(body.get("scale", 4))
    new, engine = upscale(cur, scale, bool(body.get("face_restore", True)),
                          float(body.get("strength", 0.85)))
    rel = store.save_asset(pid, new)
    h, w = new.shape[:2]

    def mut(meta):
        meta.setdefault("orig_src", meta["src"])
        meta["src"] = rel
        meta["width"], meta["height"] = w, h
        # 超清后旧图层与旧蒙版失效，清空并重建背景层
        meta["layers"] = [{"id": f"l_{int(time.time()*1000)}", "type": 1, "name": "背景",
                           "kind": "background", "visible": True, "opacity": 1.0,
                           "asset": None, "mask": None, "params": AdjustParams().model_dump()}]
        meta["locals"] = []
        tw = 480
        thumb = cv2.resize(new, (tw, max(1, int(h * tw / w))), interpolation=cv2.INTER_AREA)
        thumb_rel = os.path.join("thumbs", f"{iid}.jpg")
        cv2.imwrite(store.asset_path(pid, thumb_rel), thumb, [cv2.IMWRITE_JPEG_QUALITY, 88])
        meta["thumb"] = thumb_rel
    store.update_image(pid, iid, mut)
    store.push_history(pid, iid, f"AI超清 {scale}x", "upscale")
    _, blob = render_preview(pid, store.get_image(pid, iid), max_size=1600)
    return {"image": base64.b64encode(blob).decode(), "engine": engine, "size": [w, h]}


# ---------------------------------------------------------------- 生成式

@app.get("/api/scenes")
def scenes():
    return SCENES


@app.get("/api/comfy/status")
def comfy_status():
    return {"alive": comfy.is_alive(), "url": comfy.client.COMFY_URL}


@app.post("/api/comfy/start")
def comfy_start():
    ok = comfy.start(wait=60.0)
    return {"alive": ok}


@app.post("/api/projects/{pid}/images/{iid}/generate/scene")
def generate_scene(pid: str, iid: str, body: dict = Body(...)):
    # 场景替换是「背景替换」而非叠加：先移除上一轮场景层，避免旧背景在主体边缘透出灰边
    prev = store.get_image(pid, iid)
    old = [l for l in prev["layers"] if l.get("kind") == "generative"]
    if old:
        def drop(meta):
            meta["layers"] = [l for l in meta["layers"] if l.get("kind") != "generative"]
        store.update_image(pid, iid, drop)
    img, cur = _base_composite(pid, iid)
    subj = subject_mask(pid, iid, cur)
    if not comfy.start(wait=120.0):
        if old:
            store.update_image(pid, iid, lambda meta: meta["layers"].extend(old))
        raise HTTPException(503, "ComfyUI 未就绪，请先启动生成引擎")
    scene_id = body.get("scene", "spring_cherry_blossom_weather")
    try:
        new = scene_replace(cur, subj, scene_id, float(body.get("denoise", 0.9)),
                            int(body.get("seed", 0)))
    except Exception:
        if old:
            store.update_image(pid, iid, lambda meta: meta["layers"].extend(old))
        raise
    for l in old:
        if l.get("asset"):
            path = store.asset_path(pid, l["asset"])
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
    mask = cv2.bitwise_not(subj)
    rel = store.save_asset(pid, new, mask)

    def mut(meta):
        meta["layers"].append({
            "id": f"l_{int(time.time()*1000)}", "type": 20,
            "name": f"场景·{scene_id}", "kind": "generative",
            "visible": True, "opacity": 1.0, "asset": rel, "mask": None,
            "params": AdjustParams().model_dump(),
        })
    store.update_image(pid, iid, mut)
    store.push_history(pid, iid, f"场景生成·{scene_id}", "generate")
    _, blob = render_preview(pid, store.get_image(pid, iid), max_size=1600)
    return {"image": base64.b64encode(blob).decode(),
            "layers": store.get_image(pid, iid)["layers"]}


@app.post("/api/projects/{pid}/images/{iid}/generate/outpaint")
def generate_outpaint(pid: str, iid: str, body: dict = Body(default={})):
    img, cur = _base_composite(pid, iid)
    if not comfy.start(wait=120.0):
        raise HTTPException(503, "ComfyUI 未就绪")
    l = int(body.get("left", 0)); r = int(body.get("right", 0))
    t = int(body.get("top", 0)); b = int(body.get("bottom", 0))
    new = outpaint(cur, l, r, t, b, body.get("prompt", "seamless natural extension"), int(body.get("seed", 0)))
    rel = store.save_asset(pid, new)

    def mut(meta):
        meta["src"] = rel
        meta["width"], meta["height"] = new.shape[1], new.shape[0]
        meta["layers"] = [{"id": f"l_{int(time.time()*1000)}", "type": 1, "name": "背景",
                           "kind": "background", "visible": True, "opacity": 1.0,
                           "asset": None, "mask": None, "params": AdjustParams().model_dump()}]
        meta["locals"] = []
        meta["layers"][0]["params"] = AdjustParams().model_dump()
    store.update_image(pid, iid, mut)
    store.push_history(pid, iid, "背景扩图", "outpaint")
    _, blob = render_preview(pid, store.get_image(pid, iid), max_size=1600)
    return {"image": base64.b64encode(blob).decode(), "size": [new.shape[1], new.shape[0]]}


# ---------------------------------------------------------------- 导出

@app.post("/api/projects/{pid}/images/{iid}/export")
def export_image(pid: str, iid: str, body: dict = Body(default={}),
                 format: str | None = None, quality: int = 95):
    img = store.get_image(pid, iid)
    fmt = (format or body.get("format", "jpg")).lower()
    if fmt in ("tif", "tiff", "tif16"):
        full = compose(pid, img, max_size=None, out_bps=16)
        ok, buf = cv2.imencode(".tiff", full, [cv2.IMWRITE_TIFF_COMPRESSION, 8])
        ext, mime = ".tif", "image/tiff"
    elif fmt == "png":
        full = compose(pid, img, max_size=None)
        ok, buf = cv2.imencode(".png", full)
        ext, mime = ".png", "image/png"
    else:
        full = compose(pid, img, max_size=None)
        ok, buf = cv2.imencode(".jpg", full, [cv2.IMWRITE_JPEG_QUALITY, quality])
        ext, mime = ".jpg", "image/jpeg"
    if not ok:
        raise HTTPException(500, "encode failed")
    fname = f"{img['name']}_rea{ext}"
    return Response(buf.tobytes(), media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ---------------------------------------------------------------- 前端静态资源

if os.path.isdir(FRONTEND_DIST):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="ui")
