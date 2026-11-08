"""端到端冒烟：建工程 → 导入 → 调色 → 预览 → 精修 → 导出。"""
from __future__ import annotations

import base64
import io
import os
import sys

import httpx
import numpy as np

BASE = "http://127.0.0.1:8765"
IMG = os.environ.get("REA_TEST_IMG", r"d:\programss\REA\REA\exports\p3-ui\canvas-A.png")


def main() -> int:
    c = httpx.Client(base_url=BASE, timeout=120.0)
    print("health:", c.get("/api/health").json())

    proj = c.post("/api/projects", json={"name": "smoke"}).json()
    pid = proj["id"]
    with open(IMG, "rb") as f:
        imgs = c.post(f"/api/projects/{pid}/images", files=[("files", (os.path.basename(IMG), f.read(), "image/png"))]).json()
    iid = imgs[0]["id"]
    print("project:", pid, "image:", iid, imgs[0]["width"], "x", imgs[0]["height"])

    adjust = {
        "wb": {"temp": 0.25, "tint": -0.1},
        "tone": {"exposure": 0.3, "contrast": 0.15, "shadows": 0.2, "highlights": -0.2},
        "saturation": 0.1,
        "vibrance": 0.2,
        "hsl": {"orange": [0.1, -0.2, 0]},
        "filter": {"id": "japanese2", "intensity": 0.4},
    }
    r = c.patch(f"/api/projects/{pid}/images/{iid}",
                json={"adjust": adjust, "label": "调色", "max_size": 900}).json()
    print("adjust ok, cursor:", r["cursor"], "preview b64:", len(r["image"]))
    with open(os.path.join(os.path.dirname(__file__), "..", "..", "data", "smoke_out.jpg"), "wb") as f:
        f.write(base64.b64decode(r["image"]))

    # 快速消除：中间画一个矩形蒙版
    mask = np.zeros((imgs[0]["height"], imgs[0]["width"]), np.uint8)
    mask[60:130, 120:260] = 255
    ok, buf = __import__("cv2").imencode(".png", mask)
    r2 = c.post(f"/api/projects/{pid}/images/{iid}/retouch/erase",
                json={"mask": "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode(),
                      "mode": "quick"}).json()
    print("erase ok, layers:", len(r2["layers"]), "history:", len(r2["history"]))

    hist = c.get(f"/api/projects/{pid}/images/{iid}/history").json()
    print("history entries:", [h["label"] for h in hist["history"]])

    out = c.post(f"/api/projects/{pid}/images/{iid}/export", json={"format": "jpg"}).content
    print("export bytes:", len(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
