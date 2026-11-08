"""工程与图层状态（对齐 craft.json 图层栈 + 历史回滚）。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
import uuid

import cv2
import numpy as np

from .engine.raw import develop_raw, is_raw, linear_to_srgb_u8
from .schemas import AdjustParams, ImageInfo, Layer

DATA_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
PROJECTS_DIR = os.path.join(DATA_ROOT, "projects")

_lock = threading.RLock()


def _now() -> float:
    return time.time()


def _new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def _atomic_write(path: str, text: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _safe_name(name: str) -> str:
    return "".join(c for c in name if c not in '\\/:*?"<>|').strip() or "image"


class Store:
    def __init__(self, root: str = PROJECTS_DIR):
        self.root = root
        os.makedirs(root, exist_ok=True)

    # ------------------------------------------------------------ 工程
    def project_dir(self, pid: str) -> str:
        return os.path.join(self.root, pid)

    def project_path(self, pid: str) -> str:
        return os.path.join(self.project_dir(pid), "project.json")

    def create(self, name: str = "未命名工程") -> dict:
        pid = _new_id("p_")
        pdir = self.project_dir(pid)
        for sub in ("images", "assets", "cache", "thumbs", "raw"):
            os.makedirs(os.path.join(pdir, sub), exist_ok=True)
        proj = {"id": pid, "name": name, "created": _now(), "updated": _now(), "images": []}
        self.save(proj)
        return proj

    def list_projects(self) -> list[dict]:
        out = []
        for pid in sorted(os.listdir(self.root)):
            path = self.project_path(pid)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    p = json.load(f)
                out.append({"id": p["id"], "name": p["name"], "created": p["created"],
                            "updated": p.get("updated", p["created"]),
                            "count": len(p.get("images", []))})
            except Exception:
                continue
        return out

    def load(self, pid: str) -> dict:
        path = self.project_path(pid)
        if not os.path.isfile(path):
            raise FileNotFoundError(pid)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def save(self, proj: dict) -> None:
        with _lock:
            proj["updated"] = _now()
            _atomic_write(self.project_path(proj["id"]),
                          json.dumps(proj, ensure_ascii=False, indent=1))

    def delete(self, pid: str) -> None:
        shutil.rmtree(self.project_dir(pid), ignore_errors=True)

    # ------------------------------------------------------------ 图片
    def import_images(self, pid: str, files: list[tuple[str, bytes]]) -> list[dict]:
        proj = self.load(pid)
        pdir = self.project_dir(pid)
        os.makedirs(os.path.join(pdir, "raw"), exist_ok=True)
        added = []
        for filename, blob in files:
            iid = _new_id("i_")
            ext = os.path.splitext(filename)[1].lower() or ".jpg"
            name = _safe_name(os.path.splitext(os.path.basename(filename))[0])
            raw = is_raw(ext)
            if raw:
                lin16 = develop_raw(blob)
                if lin16 is None:
                    continue
                img = linear_to_srgb_u8(lin16)
                h, w = lin16.shape[:2]
                # 原件留档；主数据是 16-bit 线性 TIFF，WB/曝光在线性域完成
                with open(os.path.join(pdir, "raw", f"{iid}{ext}"), "wb") as f:
                    f.write(blob)
                src_rel = os.path.join("images", f"{iid}.tif")
                if not cv2.imwrite(os.path.join(pdir, src_rel), lin16,
                                  [cv2.IMWRITE_TIFF_COMPRESSION, 8]):
                    cv2.imwrite(os.path.join(pdir, src_rel), lin16)
            else:
                img = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    continue
                h, w = img.shape[:2]
                src_rel = os.path.join("images", f"{iid}{ext}")
                with open(os.path.join(pdir, src_rel), "wb") as f:
                    f.write(blob)
            thumb_rel = os.path.join("thumbs", f"{iid}.jpg")
            tw = 480
            th = max(1, int(h * tw / w))
            cv2.imwrite(os.path.join(pdir, thumb_rel),
                        cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA),
                        [cv2.IMWRITE_JPEG_QUALITY, 88])
            entry = {
                "id": iid,
                "name": name,
                "ext": ext,
                "raw": raw,
                "bits": 16 if raw else 8,
                "width": w,
                "height": h,
                "src": src_rel,
                "thumb": thumb_rel,
                "mark": 0,
                "adjust": AdjustParams().model_dump(),
                "locals": [],
                "layers": [Layer(id=_new_id("l_"), type=1, name="背景", kind="background").model_dump()],
                "history": [],
                "cursor": -1,
            }
            proj["images"].append(entry)
            added.append(entry)
        self.save(proj)
        return added

    def update_project(self, pid: str, mutator) -> dict:
        with _lock:
            proj = self.load(pid)
            mutator(proj)
            self.save(proj)
            return proj

    def get_image(self, pid: str, iid: str) -> dict:
        proj = self.load(pid)
        for img in proj["images"]:
            if img["id"] == iid:
                return img
        raise KeyError(iid)

    def update_image(self, pid: str, iid: str, mutator) -> dict:
        with _lock:
            proj = self.load(pid)
            for img in proj["images"]:
                if img["id"] == iid:
                    mutator(img)
                    break
            else:
                raise KeyError(iid)
            self.save(proj)
            return img

    # ------------------------------------------------------------ 资源
    def asset_path(self, pid: str, rel: str) -> str:
        return os.path.join(self.project_dir(pid), rel)

    def save_asset(self, pid: str, img: np.ndarray, alpha: np.ndarray | None = None) -> str:
        aid = _new_id("a_")
        rel = os.path.join("assets", f"{aid}.png")
        path = self.asset_path(pid, rel)
        if alpha is None:
            cv2.imwrite(path, img)
        else:
            rgba = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
            rgba[..., 3] = alpha
            cv2.imwrite(path, rgba)
        return rel

    def save_mask(self, pid: str, mask: np.ndarray) -> str:
        mid = _new_id("m_")
        rel = os.path.join("assets", f"{mid}.png")
        cv2.imwrite(self.asset_path(pid, rel), mask)
        return rel

    # ------------------------------------------------------------ 历史
    def push_history(self, pid: str, iid: str, label: str, tool: str) -> dict:
        def mut(img: dict):
            snap = {
                "adjust": img["adjust"],
                "locals": img["locals"],
                "layers": img["layers"],
            }
            hist = img["history"][: img["cursor"] + 1]
            hist.append({"id": _new_id("h_"), "label": label, "tool": tool,
                         "ts": _now(), "state": json.loads(json.dumps(snap))})
            img["history"] = hist
            img["cursor"] = len(hist) - 1
        return self.update_image(pid, iid, mut)

    def restore(self, pid: str, iid: str, index: int) -> dict:
        def mut(img: dict):
            hist = img["history"]
            index2 = max(0, min(index, len(hist) - 1))
            state = hist[index2]["state"]
            img["adjust"] = state["adjust"]
            img["locals"] = state["locals"]
            img["layers"] = state["layers"]
            img["cursor"] = index2
        return self.update_image(pid, iid, mut)

    # ------------------------------------------------------------ 预览
    def cache_path(self, pid: str, iid: str, key: str, ext: str = "jpg") -> str:
        return os.path.join(self.project_dir(pid), "cache", f"{iid}_{key}.{ext}")

    @staticmethod
    def state_key(img: dict) -> str:
        raw = json.dumps({"adjust": img["adjust"], "locals": img["locals"],
                          "layers": img["layers"]}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def image_info(pid: str, img: dict) -> ImageInfo:
    base = f"/media/{pid}/"
    return ImageInfo(id=img["id"], name=img["name"], width=img["width"], height=img["height"],
                     src=base + img["src"].replace("\\", "/"),
                     thumb=base + img["thumb"].replace("\\", "/"),
                     mark=img.get("mark", 0),
                     raw=bool(img.get("raw", False)), bits=int(img.get("bits", 8)))


store = Store()
