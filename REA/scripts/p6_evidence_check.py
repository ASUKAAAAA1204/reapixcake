"""P6 出口核验：文档证据引用完整性。

扫描 report.md、specs/*.md、exports/*.md、scripts/README.md 与执行计划中的
`file:///` 链接和反引号内相对路径，逐一校验存在性，输出悬空清单。

只读，产物 exports/p6-evidence-check.json。
"""
import glob
import json
import os
import re
from urllib.parse import unquote

REA = r"D:\programss\REA\REA"
ROOT = r"D:\programss\REA"
OUT = os.path.join(REA, "exports", "p6-evidence-check.json")

DOCS = [os.path.join(REA, "report.md"),
        os.path.join(REA, "scripts", "README.md"),
        os.path.join(ROOT, "像素蛋糕REA_逆向执行计划.md")]
DOCS += sorted(glob.glob(os.path.join(REA, "specs", "*.md")))
DOCS += sorted(glob.glob(os.path.join(REA, "exports", "*.md")))

LINK = re.compile(r"\[[^\]]*\]\((file:///[^)\s]+)\)")
TICK = re.compile(r"`((?:exports|scripts|specs|artifacts|arch)/[^`\s]+)`")

# 例外：早期计划的“目标产物”命名（尚未产出或已改名）与已注明清理的旧日志。
# 这些不是证据引用，不计入悬空；改名对照见执行计划 §10.2。
EXEMPT = {
    "像素蛋糕REA_逆向执行计划.md": {
        "artifacts/00-baseline/die-*.png": "实际为 die-*.json",
        "exports/apk/device.md": "无 arm64 真机，未产出",
        "exports/apk/jadx/**": "已改用 exports/apk/decode-src/",
        "exports/apk/jni.md": "并入 specs/mobile-notes.md",
        "exports/apk/so-strings.txt": "并入 artifacts/mobile-strings.txt",
        "exports/dumps/*": "PE-sieve dump 未产出",
        "exports/flows/": "实际为 exports/p4-flows/",
        "exports/ghidra-notes.md": "未产出",
        "exports/har-web.har": "CDP 未生成 HAR",
        "exports/ipc-connect.log": "实际为 exports/worker-ipc/ipc-54668.jsonl",
        "exports/mcp-calls/*.json": "beta 门禁，未产出",
        "exports/mcp-python-env.json": "beta 门禁，未产出",
        "exports/p6-keystream-origin.json": "未产出",
        "exports/pixcook-access.log": "实际为 exports/capture-v2.jsonl",
        "exports/runtime-capture.jsonl": "早期产物已清理",
        "exports/shaders/index.md": "实际为 exports/p3-shader-index.json",
        "exports/validation/*": "未产出",
        "scripts/android-unpin.js": "未产出（改用 scripts/p4_unpin.js）",
        "scripts/pixcook_probe.py": "实际为 scripts/p2_pixcook_scan.py",
        "scripts/rcc_extract.py": "实际为 scripts/p2_rcc_extract.py",
        "scripts/unpin.js": "实际为 scripts/p4_unpin.js",
        "specs/models.md": "未产出",
        "specs/win-vs-android.md": "并入 specs/mobile-notes.md",
    },
    "REA/exports/runtime-hook-notes.md": {
        "exports/runtime-capture.jsonl": "文档正文已注明清理，样本见 captures-v2",
    },
}


def norm(p):
    p = unquote(p)
    p = p.split("#", 1)[0]
    if p.startswith("file:///"):
        p = p[8:]
    elif p.startswith("file://"):
        p = p[7:]
    return p


def exists(path):
    raw = path.replace("/", "\\")
    target = raw if os.path.isabs(raw) else os.path.join(REA, raw)
    if "*" in raw or "?" in raw:
        return bool(glob.glob(target)), target
    if "{" in raw:
        return True, target  # 展开式占位，视作说明性写法
    return os.path.exists(target) or os.path.isdir(target), target


report = {"docs": len(DOCS), "checked": [], "missing": [], "missing_docs": [], "exempt": []}

for d in DOCS:
    if not os.path.exists(d):
        report["missing_docs"].append(os.path.relpath(d, ROOT))
        continue
    text = open(d, encoding="utf-8", errors="ignore").read()
    uniq = set()
    for m in LINK.finditer(text):
        uniq.add(norm(m.group(1)))
    for m in TICK.finditer(text):
        uniq.add(m.group(1))
    for ref in sorted(uniq):
        ok, resolved = exists(ref)
        rec = {"doc": os.path.relpath(d, ROOT).replace("\\", "/"), "ref": ref,
               "resolved": os.path.relpath(resolved, ROOT).replace("\\", "/"), "ok": ok}
        reason = EXEMPT.get(rec["doc"], {}).get(ref)
        if not ok and reason:
            rec["ok"] = True
            rec["exempt"] = reason
            report["exempt"].append(rec)
        report["checked"].append(rec)
        if not rec["ok"]:
            report["missing"].append(rec)

json.dump(report, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("docs scanned:", report["docs"], "refs checked:", len(report["checked"]),
      "missing:", len(report["missing"]), "exempt:", len(report["exempt"]),
      "missing docs:", report["missing_docs"])
for r in report["missing"]:
    print("MISSING", r["doc"], "->", r["ref"])
print("->", OUT)
