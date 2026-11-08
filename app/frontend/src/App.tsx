import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, b64ToDataUrl, DEFAULT_ADJUST, normalizeAdjust, previewUrl } from "./api/client";
import type { AdjustParams, FilterGroup, ImageInfo, Layer, ProjectImage, SceneDef } from "./api/types";
import { CanvasView, StageToolbar } from "./components/CanvasView";
import { Filmstrip } from "./components/Filmstrip";
import { Icon } from "./components/Icon";
import { Inspector, Rail } from "./components/Inspector";
import { PresetPanel } from "./components/PresetPanel";
import { PRESET_GROUPS } from "./components/presets";
import { ToolRow, TopBar } from "./components/TopBar";

export default function App() {
  const [pid, setPid] = useState<string | null>(null);
  const [images, setImages] = useState<ImageInfo[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [img, setImg] = useState<ProjectImage | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [adjust, setAdjust] = useState<AdjustParams>(DEFAULT_ADJUST);
  const [moduleName, setModuleName] = useState("tone");
  const [tool, setTool] = useState("hand");
  const [zoom, setZoom] = useState(1);
  const [brush, setBrush] = useState(60);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scenes, setScenes] = useState<SceneDef[]>([]);
  const [filters, setFilters] = useState<FilterGroup[]>([]);
  const [comfy, setComfy] = useState(false);
  const [upscaleInfo, setUpscaleInfo] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const fileRef = useRef<HTMLInputElement>(null);
  const timer = useRef<number | null>(null);
  const imgRef = useRef<ProjectImage | null>(null);
  imgRef.current = img;

  // ---------------------------------------------------------------- 初始化
  useEffect(() => {
    (async () => {
      try {
        const [f, sc] = await Promise.all([api.filters(), api.scenes()]);
        setFilters(f); setScenes(sc);
      } catch (_) { /* 滤镜/场景失败不阻塞工程初始化 */ }
      try {
        const projects = await api.projects();
        let target = projects[0]?.id;
        if (!target) target = (await api.createProject("默认工程")).id;
        setPid(target);
        const list = await api.images(target);
        setImages(list);
        if (list[0]) setActiveId(list[0].id);
      } catch (e: any) {
        setError(`后端未就绪：${String(e.message || e)}`);
      }
    })();
    const t = window.setInterval(async () => {
      try { const h = await api.health(); setComfy(h.comfy); } catch { setComfy(false); }
    }, 8000);
    return () => window.clearInterval(t);
  }, []);

  useEffect(() => {
    if (!pid || !activeId) return;
    (async () => {
      setPreview(null);
      const meta = await api.image(pid, activeId);
      setImg(meta);
      setAdjust(normalizeAdjust(meta.adjust));
      setPreview(previewUrl(pid, activeId, 1600, String(Date.now())));
      setUpscaleInfo(null);
    })();
  }, [pid, activeId]);

  // ---------------------------------------------------------------- 工具函数
  const refreshMeta = useCallback(async () => {
    if (!pid || !activeId) return;
    const meta = await api.image(pid, activeId);
    setImg(meta);
    setImages((prev) => prev.map((i) => (i.id === meta.id ? { ...i, width: meta.width, height: meta.height } : i)));
  }, [pid, activeId]);

  const applyPatch = useCallback(
    async (next: AdjustParams, push: boolean, label: string) => {
      if (!pid || !activeId) return;
      try {
        const res = await api.patch(pid, activeId, {
          adjust: next, push_history: push, label, tool: moduleName, max_size: 1600,
        });
        setPreview(b64ToDataUrl(res.image));
        if (push) {
          setImg((prev) => prev ? { ...prev, history: res.history, cursor: res.cursor } : prev);
        }
      } catch (e: any) {
        setError(String(e.message || e));
      }
    },
    [pid, activeId, moduleName],
  );

  const onAdjust = useCallback((next: AdjustParams) => {
    setAdjust(next);
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => applyPatch(next, false, ""), 180);
  }, [applyPatch]);

  const onCommit = useCallback(() => {
    if (timer.current) window.clearTimeout(timer.current);
    const label = moduleName === "after" ? "后调色" : moduleName === "tone" ? "调色" : "调整";
    applyPatch(adjust, true, label).then(refreshMeta);
  }, [adjust, applyPatch, moduleName, refreshMeta]);

  const importFiles = useCallback(async (files: FileList | File[]) => {
    const arr = Array.from(files).filter((f) =>
      /\.(jpg|jpeg|png|tif|tiff|webp|bmp|cr3|cr2|crw|nef|nrw|arw|srf|sr2|dng|raf|orf|rw2|pef|srw|3fr|fff|iiq|mos|mrw|x3f)$/i.test(f.name));
    if (!arr.length) {
      setError("不支持的文件格式：请选择 JPG/PNG/TIFF/WebP 或 CR3/CR2/NEF/ARW/DNG 等 RAW");
      return;
    }
    setBusy(true); setError(null);
    try {
      let target = pid;
      if (!target) {
        target = (await api.createProject("默认工程")).id;
        setPid(target);
      }
      const added = await api.importImages(target, arr);
      setImages((prev) => [...prev, ...added]);
      if (added[0]) setActiveId(added[0].id);
    } catch (e: any) { setError(`导入失败：${String(e.message || e)}`); }
    finally { setBusy(false); }
  }, [pid]);

  const onMask = useCallback(async (maskDataUrl: string) => {
    if (!pid || !activeId) return;
    setBusy(true); setError(null);
    try {
      let res: any;
      if (tool === "spot" || tool === "patch") res = await api.heal(pid, activeId, maskDataUrl);
      else if (tool === "clone") res = await api.clone(pid, activeId, maskDataUrl, 0, -40);
      else if (tool === "wand") res = await api.erase(pid, activeId, maskDataUrl, "generative");
      else res = await api.erase(pid, activeId, maskDataUrl, "quick");
      setPreview(b64ToDataUrl(res.image));
      await refreshMeta();
    } catch (e: any) {
      setError(String(e.message || e));
    } finally { setBusy(false); }
  }, [pid, activeId, tool, refreshMeta]);

  const onImageOp = useCallback(async (op: string) => {
    if (!pid || !activeId) return;
    if (op === "bg_blur") { setError("背景虚化请在「局部」面板使用主体/背景分离后调节"); return; }
    setBusy(true); setError(null);
    try {
      const res = await api.imageOp(pid, activeId, op);
      setPreview(b64ToDataUrl(res.image));
      await refreshMeta();
    } catch (e: any) { setError(String(e.message || e)); }
    finally { setBusy(false); }
  }, [pid, activeId, refreshMeta]);

  const onUpscale = useCallback(async () => {
    if (!pid || !activeId) return;
    setBusy(true); setError(null);
    try {
      const res = await api.upscale(pid, activeId, 4);
      setPreview(b64ToDataUrl(res.image));
      setAdjust(DEFAULT_ADJUST);
      setUpscaleInfo(`${res.size[0]}×${res.size[1]} · ${res.engine}`);
      await refreshMeta();
    } catch (e: any) { setError(String(e.message || e)); }
    finally { setBusy(false); }
  }, [pid, activeId, refreshMeta]);

  const onScene = useCallback(async (sceneId: string) => {
    if (!pid || !activeId) return;
    setBusy(true); setError(null);
    try {
      if (!comfy) await api.comfyStart().catch(() => null);
      const res = await api.generateScene(pid, activeId, sceneId, 0.9);
      setPreview(b64ToDataUrl(res.image));
      await refreshMeta();
    } catch (e: any) { setError(String(e.message || e)); }
    finally { setBusy(false); }
  }, [pid, activeId, comfy, refreshMeta]);

  const onGenerate = useCallback(async (kind: string) => {
    if (kind === "erase-hint") { setTool("wand"); setError("已切换到生成式消除笔刷，在画布上涂抹对象后点「应用」"); return; }
    if (!pid || !activeId) return;
    setBusy(true); setError(null);
    try {
      const res = await api.outpaint(pid, activeId, 240, 240, 180, 180);
      setPreview(b64ToDataUrl(res.image));
      setAdjust(DEFAULT_ADJUST);
      await refreshMeta();
    } catch (e: any) { setError(String(e.message || e)); }
    finally { setBusy(false); }
  }, [pid, activeId, refreshMeta]);

  const onLocal = useCallback(async (maskId: "MainBody" | "Background", opacity: number) => {
    if (!pid || !activeId || !img) return;
    setBusy(true); setError(null);
    try {
      const locals = [...(img.locals || []), {
        id: `loc_${Date.now()}`, mask_id: maskId, visible: true, opacity, feather: 24, params: adjust,
      }];
      await api.patch(pid, activeId, { locals, push_history: true, label: `局部·${maskId}`, tool: "local", max_size: 1600 });
      setBusy(false);
      const meta = await api.image(pid, activeId);
      setImg(meta);
      setPreview(previewUrl(pid, activeId, 1600, String(Date.now())));
    } catch (e: any) { setError(String(e.message || e)); setBusy(false); }
  }, [pid, activeId, img, adjust]);

  const onRestore = useCallback(async (index: number) => {
    if (!pid || !activeId) return;
    setBusy(true);
    try {
      const res = await api.restore(pid, activeId, index);
      setPreview(b64ToDataUrl(res.image));
      setAdjust(normalizeAdjust(res.state.adjust));
      await refreshMeta();
    } catch (e: any) { setError(String(e.message || e)); }
    finally { setBusy(false); }
  }, [pid, activeId, refreshMeta]);

  const applyPreset = useCallback(async (group: string, id: string) => {
    const g = PRESET_GROUPS.find((x) => x.group === group);
    const item = g?.items.find((x) => x.id === id);
    if (!item) return;
    const next = normalizeAdjust(item.params);
    const effects = item.effects ?? [];
    const targetPid = pid;
    const targetIid = activeId;
    setAdjust(next);
    setBusy(true); setError(null);
    try {
      // 预设 = 调色参数 + 全幅光效层（替换旧特效层，不做抠图）
      await applyPatch(next, true, `预设·${item.name}`);
      if (!targetPid || !targetIid) return;
      if (!effects.length) {
        const res = await api.addEffect(targetPid, targetIid, { kind: "clear", replace: true },
                                        { push_history: false, label: `预设·${item.name}` });
        setPreview(b64ToDataUrl(res.image));
      } else {
        for (let i = 0; i < effects.length; i++) {
          const last = i === effects.length - 1;
          const res = await api.addEffect(targetPid, targetIid, effects[i], {
            replace: i === 0, push_history: last, label: `预设·${item.name}`,
          });
          if (last) setPreview(b64ToDataUrl(res.image));
        }
      }
      await refreshMeta();
    } catch (e: any) {
      setError(`预设失败：${String(e.message || e)}`);
    } finally { setBusy(false); }
  }, [pid, activeId, applyPatch, refreshMeta]);

  const exportImage = useCallback(async () => {
    if (!pid || !activeId) return;
    try {
      const isRaw = !!img?.raw;
      const blob = await api.exportBlob(pid, activeId, isRaw ? "tif16" : "jpg");
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${img?.name || "export"}_rea${isRaw ? ".tif" : ".jpg"}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e: any) { setError(String(e.message || e)); }
  }, [pid, activeId, img]);

  // 拖放导入
  useEffect(() => {
    const over = (e: DragEvent) => { e.preventDefault(); setDragging(true); };
    const leave = (e: DragEvent) => { if (e.relatedTarget === null) setDragging(false); };
    const drop = (e: DragEvent) => {
      e.preventDefault(); setDragging(false);
      if (e.dataTransfer?.files?.length) importFiles(e.dataTransfer.files);
    };
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [importFiles]);

  const layers: Layer[] = img?.layers || [];

  return (
    <div className="app">
      <TopBar projectName="默认工程" comfy={comfy} credits={9999}
              onImport={() => fileRef.current?.click()}
              onExport={exportImage}
              onHelp={() => setError("REA Studio：本地调色与生成式修图，全部算法在本机运行。")} />
      <ToolRow tool={tool} setTool={setTool} zoom={zoom} setZoom={setZoom} onFit={() => setZoom(1)} />

      <div className="workspace">
        <PresetPanel onApply={applyPreset}
                     onReset={() => { setAdjust(DEFAULT_ADJUST); applyPatch(DEFAULT_ADJUST, true, "重置"); }} />

        <section className="stage">
          <StageToolbar tool={tool} busy={busy} upscaleInfo={upscaleInfo} src={preview}
                        dims={img ? `${img.width}×${img.height}${img.raw ? " · RAW 16-bit" : ""}` : ""} />
          <div style={{ display: "flex", flex: 1, minHeight: 0, flexDirection: "column" }}>
            <CanvasView src={preview} tool={tool} brush={brush} busy={false}
                        hasImage={!!img} onCommitMask={onMask} onImport={() => fileRef.current?.click()} />
            <Filmstrip images={images} active={activeId} onSelect={setActiveId}
                       onImport={() => fileRef.current?.click()} />
          </div>
        </section>

        <Inspector
          module={moduleName} adjust={adjust} onAdjust={onAdjust} onCommit={onCommit}
          filters={filters} scenes={scenes} onScene={onScene} onUpscale={onUpscale}
          onImageOp={onImageOp} history={img?.history || []} cursor={img?.cursor ?? -1}
          onRestore={onRestore} layers={layers} busy={busy}
          onLocal={onLocal} onGenerate={onGenerate} />

        <Rail active={moduleName} setActive={setModuleName} />
      </div>

      <footer className="statusbar">
        <span className={comfy ? "ok" : "off"}>● 生成引擎{comfy ? "已就绪" : "未启动"}</span>
        <span className={busy ? "" : "ok"}>● 处理{busy ? "中" : "空闲"}</span>
        <span>笔刷 {brush}px</span>
        <span>{img ? `${img.width}×${img.height}` : "未选择图片"}</span>
        <span style={{ flex: 1 }} />
        {error && <span style={{ color: "var(--danger)" }}>{error}</span>}
        <span>{images.length} 张 · 本地无限额度</span>
      </footer>

      {dragging && <div className="dropzone">松开以导入图片</div>}
      <input ref={fileRef} type="file" multiple hidden
             accept="image/*,.cr3,.cr2,.crw,.nef,.nrw,.arw,.srf,.sr2,.dng,.raf,.orf,.rw2,.pef,.srw,.3fr,.fff,.iiq,.mos,.mrw,.x3f"
             onChange={(e) => e.target.files && importFiles(e.target.files)} />
    </div>
  );
}
