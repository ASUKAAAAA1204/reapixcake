import React, { useState } from "react";
import type { AdjustParams, FilterGroup, HistoryEntry, Layer, SceneDef } from "../api/types";
import { Icon } from "./Icon";
import { Slider } from "./Slider";

function setPath(obj: any, path: string, value: any) {
  const keys = path.split(".");
  let cur = obj;
  for (let i = 0; i < keys.length - 1; i++) cur = cur[keys[i]];
  cur[keys[keys.length - 1]] = value;
}

const HSL_NAMES: [string, string][] = [
  ["red", "红"], ["orange", "橙"], ["yellow", "黄"], ["green", "绿"],
  ["aqua", "青"], ["blue", "蓝"], ["purple", "紫"], ["magenta", "洋红"],
];

function Section({
  title, badge, children, defaultOpen = false, extra,
}: {
  title: string; badge?: string; children: React.ReactNode; defaultOpen?: boolean; extra?: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="section">
      <div className="section-head" onClick={() => setOpen(!open)}>
        <span className="caret">{open ? "▾" : "▸"}</span>
        <span>{title}</span>
        {badge && <span className="free">{badge}</span>}
        <span style={{ flex: 1 }} />
        {extra}
      </div>
      {open && <div className="section-body">{children}</div>}
    </div>
  );
}

export function Inspector({
  module, adjust, onAdjust, onCommit, filters, scenes,
  onScene, onUpscale, onImageOp, history, cursor, onRestore, layers,
  busy, onLocal, onGenerate,
}: {
  module: string;
  adjust: AdjustParams;
  onAdjust: (a: AdjustParams) => void;
  onCommit: () => void;
  filters: FilterGroup[];
  scenes: SceneDef[];
  onScene: (id: string) => void;
  onUpscale: () => void;
  onImageOp: (op: string) => void;
  history: HistoryEntry[];
  cursor: number;
  onRestore: (i: number) => void;
  layers: Layer[];
  busy: boolean;
  onLocal: (maskId: "MainBody" | "Background", opacity: number) => void;
  onGenerate: (kind: string) => void;
}) {
  const upstream = (path: string) => (v: any) => {
    const next = JSON.parse(JSON.stringify(adjust)) as AdjustParams;
    setPath(next, path, v);
    onAdjust(next);
  };
  const [filterTab, setFilterTab] = useState(0);

  const titleMap: Record<string, string> = {
    tone: "调色", local: "局部", portrait: "人像", image: "图像",
    creative: "创意", history: "历史", after: "后调色",
  };

  return (
    <aside className="inspector">
      <div className="panel-head">
        <span>{titleMap[module] || "调色"}</span>
        <span className="spacer" />
        <button className="icon-btn" title="撤销上一调整" onClick={() => onRestore(Math.max(0, cursor - 1))}>
          <Icon name="undo" size={14} />
        </button>
      </div>
      <div className="inspector-body">

        {module === "tone" && (
          <>
            <Section title="AI 色彩" badge="免费" defaultOpen
              extra={<span style={{ color: "var(--text-3)", fontSize: 10 }}>质感光影01</span>}>
              <Slider label="程度" value={adjust.detail.clarity} onChange={upstream("detail.clarity")} onCommit={onCommit} />
              <Slider label="通透" value={adjust.detail.texture} onChange={upstream("detail.texture")} onCommit={onCommit} />
              <Slider label="锐化" value={adjust.detail.sharpen} min={0} max={1} onChange={upstream("detail.sharpen")} onCommit={onCommit} />
              <Slider label="降噪" value={adjust.detail.denoise} min={0} max={1} onChange={upstream("detail.denoise")} onCommit={onCommit} />
            </Section>

            <Section title="白平衡">
              <Slider label="色温" value={adjust.wb.temp} onChange={upstream("wb.temp")} onCommit={onCommit} />
              <Slider label="色调" value={adjust.wb.tint} onChange={upstream("wb.tint")} onCommit={onCommit} />
            </Section>

            <Section title="影调">
              <Slider label="曝光" value={adjust.tone.exposure} min={-3} max={3} step={0.05}
                      scale={1} onChange={upstream("tone.exposure")} onCommit={onCommit} />
              <Slider label="对比度" value={adjust.tone.contrast} onChange={upstream("tone.contrast")} onCommit={onCommit} />
              <Slider label="高光" value={adjust.tone.highlights} onChange={upstream("tone.highlights")} onCommit={onCommit} />
              <Slider label="阴影" value={adjust.tone.shadows} onChange={upstream("tone.shadows")} onCommit={onCommit} />
              <Slider label="白色" value={adjust.tone.whites} onChange={upstream("tone.whites")} onCommit={onCommit} />
              <Slider label="黑色" value={adjust.tone.blacks} onChange={upstream("tone.blacks")} onCommit={onCommit} />
            </Section>

            <Section title="色阶">
              <Slider label="黑场" value={adjust.levels.black} min={0} max={0.5} onChange={upstream("levels.black")} onCommit={onCommit} scale={200} />
              <Slider label="白场" value={adjust.levels.white} min={0.5} max={1} onChange={upstream("levels.white")} onCommit={onCommit} scale={200} />
              <Slider label="中间调" value={adjust.levels.gamma} min={0.5} max={2} step={0.01}
                      scale={100} unit="" onChange={upstream("levels.gamma")} onCommit={onCommit} />
            </Section>

            <Section title="HSL" >
              <div className="mini-tabs">
                {["色相", "饱和度", "明度"].map((t, i) => (
                  <div key={t} className={`mini-tab ${i === 0 ? "active" : ""}`}>{t}</div>
                ))}
              </div>
              {HSL_NAMES.map(([key, name]) => (
                <Slider key={key} label={name}
                        value={adjust.hsl[key]?.[0] ?? 0}
                        onChange={(v) => {
                          const arr = [...(adjust.hsl[key] || [0, 0, 0])];
                          arr[0] = v;
                          const next = JSON.parse(JSON.stringify(adjust)) as AdjustParams;
                          next.hsl[key] = arr;
                          onAdjust(next);
                        }} onCommit={onCommit} />
              ))}
            </Section>

            <Section title="色彩分级">
              {(["shadows", "midtones", "highlights"] as const).map((zone, i) => (
                <React.Fragment key={zone}>
                  <div style={{ color: "var(--text-2)", margin: "6px 0 2px" }}>
                    {["阴影", "中间调", "高光"][i]}
                  </div>
                  <Slider label="色相" value={adjust.grading[zone].hue} min={0} max={360} step={1} scale={1}
                          onChange={upstream(`grading.${zone}.hue`)} onCommit={onCommit} />
                  <Slider label="饱和" value={adjust.grading[zone].sat} min={0} max={1}
                          onChange={upstream(`grading.${zone}.sat`)} onCommit={onCommit} />
                </React.Fragment>
              ))}
            </Section>

            <Section title="滤镜" defaultOpen>
              <div className="mini-tabs">
                {["推荐", "我的"].map((t, i) => (
                  <div key={t} className={`mini-tab ${filterTab === i ? "active" : ""}`}
                       onClick={() => setFilterTab(i)}>{t}</div>
                ))}
              </div>
              {(filters[0]?.items || []).map((f) => (
                <div key={f.id} className={`filter-cell ${adjust.filter.id === f.id ? "active" : ""}`}
                     style={{ display: "inline-block", width: "31%", margin: "2%", textAlign: "center", lineHeight: "26px" }}
                     onClick={() => {
                       const next = JSON.parse(JSON.stringify(adjust)) as AdjustParams;
                       next.filter = { id: f.id, intensity: adjust.filter.id === f.id ? 0 : 0.5 };
                       onAdjust(next); onCommit();
                     }}>
                  {f.name}
                </div>
              ))}
              {adjust.filter.id && (
                <>
                  <div style={{ marginTop: 8 }} />
                  <Slider label="强度" value={adjust.filter.intensity} min={0} max={1}
                          onChange={upstream("filter.intensity")} onCommit={onCommit} />
                </>
              )}
            </Section>

            <Section title="饱和度与控制">
              <Slider label="饱和度" value={adjust.saturation} onChange={upstream("saturation")} onCommit={onCommit} />
              <Slider label="自然饱和" value={adjust.vibrance} onChange={upstream("vibrance")} onCommit={onCommit} />
              <Slider label="暗角" value={adjust.vignette} onChange={upstream("vignette")} onCommit={onCommit} />
              <Slider label="颗粒" value={adjust.grain} min={0} max={1} onChange={upstream("grain")} onCommit={onCommit} />
            </Section>
          </>
        )}

        {module === "local" && (
          <Section title="局部调整" defaultOpen>
            <div style={{ color: "var(--text-3)", lineHeight: 1.7, marginBottom: 8 }}>
              按主体/背景自动分离，实现分区独立调色。
            </div>
            <div className="btn-row">
              <button className="btn" disabled={busy} onClick={() => onLocal("MainBody", 0.5)}>主体提亮</button>
              <button className="btn" disabled={busy} onClick={() => onLocal("Background", 0.35)}>背景压暗</button>
            </div>
            <div className="btn-row">
              <button className="btn" disabled={busy} onClick={() => onLocal("Background", 0.45)}>背景虚化</button>
              <button className="btn" disabled={busy} onClick={() => onLocal("MainBody", 0.7)}>主体增强</button>
            </div>
          </Section>
        )}

        {module === "portrait" && (
          <Section title="人像精修" defaultOpen>
            <Slider label="磨皮" value={adjust.detail.denoise} min={0} max={1}
                    onChange={upstream("detail.denoise")} onCommit={onCommit} />
            <Slider label="质感" value={adjust.detail.texture}
                    onChange={upstream("detail.texture")} onCommit={onCommit} />
            <Slider label="清晰度" value={adjust.detail.clarity}
                    onChange={upstream("detail.clarity")} onCommit={onCommit} />
            <Slider label="锐化" value={adjust.detail.sharpen} min={0} max={1}
                    onChange={upstream("detail.sharpen")} onCommit={onCommit} />
            <div className="danger-note" style={{ marginTop: 10 }}>
              液化、祛痘与人像蒙版可在工具行选择后直接在画布上笔刷操作。
            </div>
          </Section>
        )}

        {module === "image" && (
          <>
            <Section title="背景" defaultOpen>
              <div className="btn-row">
                <button className="btn" disabled={busy} onClick={() => onImageOp("bg_clean")}>背景净化</button>
                <button className="btn" disabled={busy} onClick={() => onImageOp("de_moire")}>去摩尔纹</button>
              </div>
              <div className="btn-row">
                <button className="btn" disabled={busy} onClick={() => onImageOp("bg_enhance")}>背景增强</button>
                <button className="btn" disabled={busy} onClick={() => onImageOp("bg_blur")}>背景虚化</button>
              </div>
            </Section>
            <Section title="超清" defaultOpen>
              <div style={{ color: "var(--text-3)", lineHeight: 1.7, marginBottom: 8 }}>
                Real-ESRGAN x4 + 人脸细节修复，本地 GPU 加速。
              </div>
              <button className="btn primary" style={{ width: "100%" }}
                      disabled={busy} onClick={onUpscale}>AI 超清 4×</button>
            </Section>
          </>
        )}

        {module === "creative" && (
          <>
            <Section title="场景生成" badge="免费" defaultOpen>
              <div style={{ color: "var(--text-3)", lineHeight: 1.7, marginBottom: 8 }}>
                本地 SDXL 扩散模型，主体保持不变，仅重绘背景。
              </div>
              <div className="scene-grid">
                {scenes.map((s) => (
                  <button key={s.id} className="scene-card" disabled={busy} onClick={() => onScene(s.id)}>
                    <span className="ico">{s.id.includes("cherry") ? "🌸" : s.id.includes("beach") ? "🌊" : s.id.includes("autumn") ? "🍂" : s.id.includes("winter") ? "❄️" : "🎬"}</span>
                    {s.name}
                  </button>
                ))}
              </div>
            </Section>
            <Section title="生成式工具" defaultOpen>
              <button className="btn" style={{ width: "100%", marginBottom: 6 }} disabled={busy}
                      onClick={() => onGenerate("outpaint")}>背景扩图</button>
              <button className="btn" style={{ width: "100%" }} disabled={busy}
                      onClick={() => onGenerate("erase-hint")}>生成式消除（用智能消除笔刷）</button>
            </Section>
            {layers.filter((l) => l.kind === "generative").length > 0 && (
              <Section title="生成图层" defaultOpen>
                {layers.filter((l) => l.kind !== "background").map((l) => (
                  <div key={l.id} style={{ color: "var(--text-2)", padding: "4px 0" }}>
                    · {l.name}
                  </div>
                ))}
              </Section>
            )}
          </>
        )}

        {module === "history" && (
          <div className="history-list">
            {history.length === 0 && <div className="preset-empty">暂无操作记录</div>}
            {history.map((h, i) => (
              <div key={h.id} className={`history-item ${i === cursor ? "active" : ""}`} onClick={() => onRestore(i)}>
                <span className="dot" />
                <span style={{ flex: 1 }}>{h.label}</span>
                <span style={{ color: "var(--text-3)", fontSize: 10 }}>
                  {new Date(h.ts * 1000).toLocaleTimeString("zh-CN", { hour12: false })}
                </span>
              </div>
            ))}
          </div>
        )}

        {module === "after" && (
          <Section title="后调色" defaultOpen>
            <div style={{ color: "var(--text-3)", lineHeight: 1.7 }}>
              后调色与主调色共用参数链，可在局部模式下叠加到主体或背景。
            </div>
            <Slider label="色温" value={adjust.wb.temp} onChange={upstream("wb.temp")} onCommit={onCommit} />
            <Slider label="对比度" value={adjust.tone.contrast} onChange={upstream("tone.contrast")} onCommit={onCommit} />
            <Slider label="饱和度" value={adjust.saturation} onChange={upstream("saturation")} onCommit={onCommit} />
          </Section>
        )}
      </div>
    </aside>
  );
}

export function Rail({ active, setActive }: { active: string; setActive: (m: string) => void }) {
  const items = [
    ["tone", "tone", "调色"],
    ["local", "local", "局部"],
    ["portrait", "portrait", "人像"],
    ["image", "image", "图像"],
    ["creative", "sparkle", "创意"],
    ["after", "aftertone", "后调色"],
    ["history", "history", "历史"],
  ];
  return (
    <nav className="rail">
      {items.map(([id, icon, label]) => (
        <button key={id} className={`rail-item ${active === id ? "active" : ""}`} onClick={() => setActive(id)}>
          <Icon name={icon} size={19} />
          {label}
        </button>
      ))}
    </nav>
  );
}
