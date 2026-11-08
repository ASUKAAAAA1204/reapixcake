import React, { useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";

const BRUSH_TOOLS = new Set(["erase", "spot", "patch", "clone", "wand", "liquid"]);

export function CanvasView({
  src, tool, brush, busy, onCommitMask, onImport, hasImage,
}: {
  src: string | null;
  tool: string;
  brush: number;
  busy: boolean;
  onCommitMask: (maskDataUrl: string) => void;
  onImport: () => void;
  hasImage: boolean;
}) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const imgRef = useRef<HTMLImageElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [fit, setFit] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState<{ x: number; y: number } | null>(null);
  const [painting, setPainting] = useState(false);
  const [dirty, setDirty] = useState(false);

  const isBrush = BRUSH_TOOLS.has(tool);

  useEffect(() => {
    const calc = () => {
      const wrap = wrapRef.current;
      const img = imgRef.current;
      if (!wrap || !img || !img.naturalWidth) return;
      const s = Math.min(wrap.clientWidth / img.naturalWidth, wrap.clientHeight / img.naturalHeight);
      setFit(s);
    };
    calc();
    const ro = new ResizeObserver(calc);
    if (wrapRef.current) ro.observe(wrapRef.current);
    const img = imgRef.current;
    if (img) img.addEventListener("load", calc);
    return () => ro.disconnect();
  }, [src]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") clearMask();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function clearMask() {
    const c = canvasRef.current;
    if (!c) return;
    c.getContext("2d")?.clearRect(0, 0, c.width, c.height);
    setDirty(false);
  }

  function pos(e: React.PointerEvent) {
    const c = canvasRef.current!;
    const r = c.getBoundingClientRect();
    return {
      x: (e.clientX - r.left) / r.width * c.width,
      y: (e.clientY - r.top) / r.height * c.height,
    };
  }

  function stroke(e: React.PointerEvent) {
    const c = canvasRef.current;
    const ctx = c?.getContext("2d");
    if (!c || !ctx) return;
    const p = pos(e);
    const r = (brush / 2) * (c.width / (imgRef.current?.getBoundingClientRect().width || c.width));
    ctx.fillStyle = "rgba(233, 76, 76, 0.55)";
    ctx.beginPath();
    ctx.arc(p.x, p.y, Math.max(2, r), 0, Math.PI * 2);
    ctx.fill();
    setDirty(true);
  }

  function onDown(e: React.PointerEvent) {
    if (isBrush && src) {
      (e.target as HTMLElement).setPointerCapture(e.pointerId);
      setPainting(true);
      stroke(e);
    } else {
      setDragging({ x: e.clientX - offset.x, y: e.clientY - offset.y });
      (e.target as HTMLElement).setPointerCapture(e.pointerId);
    }
  }

  function onMove(e: React.PointerEvent) {
    if (painting) stroke(e);
    else if (dragging) setOffset({ x: e.clientX - dragging.x, y: e.clientY - dragging.y });
  }

  function onUp() {
    setPainting(false);
    setDragging(null);
  }

  function commit() {
    const c = canvasRef.current;
    if (!c || !dirty) return;
    onCommitMask(c.toDataURL("image/png"));
    setTimeout(clearMask, 0);
  }

  const naturalW = imgRef.current?.naturalWidth || 1000;
  const naturalH = imgRef.current?.naturalHeight || 1000;
  const scale = fit * zoom;

  return (
    <div className={`canvas-wrap ${isBrush ? "painting" : ""}`}
         ref={wrapRef}
         onWheel={(e) => {
           if (!src) return;
           e.preventDefault();
           setZoom(Math.max(0.2, Math.min(6, zoom * (e.deltaY < 0 ? 1.1 : 0.9))));
         }}>
      {!hasImage && (
        <div className="stage-empty">
          <div style={{ fontSize: 26, letterSpacing: 2 }}>导入人像照片开始精修</div>
          <div>支持 JPG / PNG / TIFF，全部处理在本地完成</div>
          <button onClick={onImport}>选择图片</button>
        </div>
      )}
      {hasImage && !src && <div className="stage-empty">加载中…</div>}
      {src && (
        <div className="canvas-stack"
             style={{
               width: naturalW * scale, height: naturalH * scale,
               transform: `translate(${offset.x}px, ${offset.y}px)`,
             }}>
          <img ref={imgRef} src={src} alt="" draggable={false} style={{ width: "100%", height: "100%" }} />
          <canvas
            ref={canvasRef}
            className="paint"
            width={Math.max(2, Math.round(naturalW * scale))}
            height={Math.max(2, Math.round(naturalH * scale))}
            style={{ cursor: isBrush ? "crosshair" : "grab", pointerEvents: isBrush ? "auto" : "none" }}
            onPointerDown={onDown}
            onPointerMove={onMove}
            onPointerUp={onUp}
            onPointerLeave={onUp}
          />
        </div>
      )}
      {isBrush && (
        <div style={{ position: "absolute", bottom: 14, left: "50%", transform: "translateX(-50%)",
                      display: "flex", gap: 8, alignItems: "center", background: "rgba(28,28,32,.92)",
                      padding: "6px 10px", borderRadius: 6, border: "1px solid var(--line)" }}>
          <span style={{ color: "var(--text-2)" }}>笔刷</span>
          <span>{brush}px</span>
          <button className="btn primary" onClick={commit} disabled={!dirty || busy}>应用</button>
          <button className="btn ghost" onClick={clearMask}>清除</button>
          <span style={{ color: "var(--text-3)" }}>Esc 清除蒙版</span>
        </div>
      )}
      {busy && (
        <div className="busy">
          <div className="busy-card">
            <div className="spinner" />
            <div>本地处理中…</div>
          </div>
        </div>
      )}
    </div>
  );
}

function Histogram({ src }: { src: string | null }) {
  const [bins, setBins] = useState<number[]>([]);
  useEffect(() => {
    if (!src) { setBins([]); return; }
    const im = new Image();
    im.onload = () => {
      const w = 160, h = 96;
      const cv = document.createElement("canvas");
      cv.width = w; cv.height = h;
      const ctx = cv.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(im, 0, 0, w, h);
      const d = ctx.getImageData(0, 0, w, h).data;
      const arr = new Array(64).fill(0);
      for (let i = 0; i < d.length; i += 4) {
        const l = Math.round(0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]);
        arr[Math.min(63, Math.floor(l / 4))] += 1;
      }
      const max = Math.max(...arr, 1);
      setBins(arr.map((v) => v / max));
    };
    im.src = src;
  }, [src]);
  const pts = bins.map((v, i) => `${(i / 63) * 120},${30 - v * 26}`).join(" ");
  return (
    <div className="histo" title="亮度直方图（随调整实时更新）">
      <svg width={120} height={32} viewBox="0 0 120 32" preserveAspectRatio="none">
        {bins.length > 0 && (
          <>
            <polygon points={`0,32 ${pts} 120,32`} fill="rgba(78,124,255,.14)" />
            <polyline points={pts} fill="none" stroke="#7d9bff" strokeWidth={1} />
          </>
        )}
      </svg>
      <span className="histo-cap">RGB</span>
    </div>
  );
}

export function StageToolbar({
  tool, busy, upscaleInfo, src, dims,
}: { tool: string; busy: boolean; upscaleInfo: string | null; src: string | null; dims: string }) {
  return (
    <div className="stage-toolbar">
      <Histogram src={src} />
      <span className="chip on">{tool === "hand" ? "抓手" : tool === "erase" ? "智能消除" : tool === "spot" ? "污点修复" : tool === "clone" ? "仿制图章" : tool}</span>
      <span className="chip">原图</span>
      <span className="chip">AI 效果</span>
      <div style={{ flex: 1 }} />
      {busy && <span style={{ color: "var(--text-3)" }}><Icon name="sparkle" size={12} /> 处理中</span>}
      {dims && <span className="exif">{dims}</span>}
      {upscaleInfo && <span style={{ color: "var(--gold)" }}>{upscaleInfo}</span>}
    </div>
  );
}
