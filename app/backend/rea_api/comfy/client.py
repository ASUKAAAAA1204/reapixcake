"""ComfyUI 客户端与本地生成工作流（替代原版云端 AIGC，板块 11/12）。"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
from typing import Any

import cv2
import httpx
import numpy as np

APP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
COMFY_DIR = os.path.join(APP_ROOT, "third_party", "ComfyUI")
MODEL_DIR = os.path.join(APP_ROOT, "models")
COMFY_URL = os.environ.get("REA_COMFY_URL", "http://127.0.0.1:8188")

_proc: subprocess.Popen | None = None


def _client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(base_url=COMFY_URL, timeout=timeout)


def is_alive() -> bool:
    try:
        with _client(3.0) as c:
            return c.get("/system_stats").status_code == 200
    except Exception:
        return False


def start(wait: float = 300.0) -> bool:
    """启动 ComfyUI 子进程（已运行则复用）。"""
    global _proc
    if is_alive():
        return True
    if _proc is not None and _proc.poll() is None:
        pass
    else:
        py = os.path.join(COMFY_DIR, ".venv", "Scripts", "python.exe")
        if not os.path.isfile(py):
            py = sys.executable
        log = open(os.path.join(APP_ROOT, "data", "comfy.log"), "ab")
        cmd = [py, "main.py", "--listen", "127.0.0.1", "--port", "8188",
               "--extra-model-paths-config", os.path.join(APP_ROOT, "data", "extra_models.yaml")]
        _proc = subprocess.Popen(cmd, cwd=COMFY_DIR, stdout=log, stderr=log,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.time() + wait
    while time.time() < deadline:
        if is_alive():
            return True
        time.sleep(3)
    return False


def stop() -> None:
    global _proc
    if _proc is not None and _proc.poll() is None:
        _proc.terminate()
    _proc = None


def upload_image(img: np.ndarray, name: str) -> str:
    ok, buf = cv2.imencode(".png", img)
    files = {"image": (name, buf.tobytes(), "image/png"), "overwrite": (None, "true")}
    with _client(60.0) as c:
        r = c.post("/upload/image", files=files)
        r.raise_for_status()
        data = r.json()
    return data["name"] if not data.get("subfolder") else f"{data['subfolder']}/{data['name']}"


def run(workflow: dict[str, Any], timeout: float = 900.0, log_fn=None) -> list[np.ndarray]:
    with _client(timeout) as c:
        r = c.post("/prompt", json={"prompt": workflow, "client_id": "rea-app"})
        if r.status_code >= 400:
            raise RuntimeError(f"ComfyUI 拒绝工作流: {r.status_code} {r.text[:800]}")
        pid = r.json()["prompt_id"]
        deadline = time.time() + timeout
        while time.time() < deadline:
            h = c.get(f"/history/{pid}").json()
            if pid in h:
                entry = h[pid]
                status = entry.get("status", {})
                if status.get("status_str") == "error" or status.get("completed") is False:
                    if status.get("status_str") == "error":
                        raise RuntimeError(f"生成失败: {json.dumps(status)[:800]}")
                outs = entry.get("outputs", {})
                images = []
                for node_out in outs.values():
                    for im in node_out.get("images", []):
                        params = {"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                  "type": im.get("type", "output")}
                        resp = c.get("/view", params=params)
                        arr = cv2.imdecode(np.frombuffer(resp.content, np.uint8), cv2.IMREAD_COLOR)
                        if arr is not None:
                            images.append(arr)
                if images:
                    return images
            if log_fn:
                log_fn("生成中…")
            time.sleep(2.0)
    raise TimeoutError("ComfyUI 生成超时")


# ---------------------------------------------------------------- 工作流

def _ckpt_name() -> str:
    name = "sd_xl_base_1.0.safetensors"
    if os.path.exists(os.path.join(MODEL_DIR, "checkpoints", name)):
        return name
    ck = os.path.join(MODEL_DIR, "checkpoints")
    if os.path.isdir(ck):
        for f in os.listdir(ck):
            if f.endswith(".safetensors") or f.endswith(".ckpt"):
                return f
    return "sd_xl_base_1.0.safetensors"


def sdxl_inpaint_workflow(image_name: str, mask_name: str, positive: str, negative: str,
                          denoise: float = 0.62, steps: int = 28, cfg: float = 6.5,
                          seed: int = 0, size: tuple[int, int] | None = None,
                          filename_prefix: str = "rea/out") -> dict[str, Any]:
    """SDXL + SetLatentNoiseMask：只重绘蒙版区域，其余保持原图。

    不用 VAEEncodeForInpaint——它会把蒙版区填成中灰色，denoise 不足时灰底残留。
    """
    w = size[0] if size else 1024
    h = size[1] if size else 1024
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": _ckpt_name()}},
        "2": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "3": {"class_type": "LoadImage", "inputs": {"image": mask_name}},
        "4": {"class_type": "ImageScale", "inputs": {
            "image": ["2", 0], "upscale_method": "lanczos", "width": w, "height": h, "crop": "disabled"}},
        "5": {"class_type": "ImageScale", "inputs": {
            "image": ["3", 0], "upscale_method": "nearest-exact", "width": w, "height": h, "crop": "disabled"}},
        "6": {"class_type": "ImageToMask", "inputs": {"image": ["5", 0], "channel": "red"}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": positive, "clip": ["1", 1]}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
        "9": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["1", 2]}},
        "9b": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["9", 0], "mask": ["6", 0]}},
        "10": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["7", 0], "negative": ["8", 0], "latent_image": ["9b", 0],
            "seed": seed, "steps": steps, "cfg": cfg, "sampler_name": "dpmpp_2m",
            "scheduler": "karras", "denoise": denoise}},
        "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["1", 2]}},
        "12": {"class_type": "ImageScale", "inputs": {
            "image": ["11", 0], "upscale_method": "lanczos",
            "width": w, "height": h, "crop": "disabled"}},
        "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": filename_prefix}},
    }
