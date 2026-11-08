import React from "react";
import { Icon } from "./Icon";

export function TopBar({
  projectName, comfy, credits, onImport, onExport, onHelp,
}: {
  projectName: string;
  comfy: boolean;
  credits: number;
  onImport: () => void;
  onExport: () => void;
  onHelp: () => void;
}) {
  return (
    <header className="topbar">
      <div className="logo">R</div>
      <div className="search">
        <Icon name="search" size={13} />
        <span>搜索素材 / 预设</span>
      </div>
      <div className="mode-tabs">
        <div className="mode-tab"><Icon name="folder" size={14} /> 图库</div>
        <div className="mode-tab active"><Icon name="sliders" size={14} /> 精修</div>
        <div className="mode-tab"><Icon name="sparkle" size={14} /> 创意 <span className="badge-new">新</span></div>
      </div>
      <div className="account">
        <div className="promo">11.11 大促</div>
        <button className="ghost-btn" onClick={onImport}>导入图片</button>
        <button className="ghost-btn" onClick={onExport}>导出</button>
        <div className="credit" title="本地额度无限">
          <Icon name="sparkle" size={13} />
          <span>{credits}</span>
        </div>
        <button className="icon-btn" onClick={onHelp} title="帮助"><Icon name="help" size={15} /></button>
        <div className="avatar" title={projectName} />
        {typeof window !== "undefined" && (window as any).rea && (
          <div className="win-controls">
            <button onClick={() => (window as any).rea.minimize()} title="最小化"><Icon name="minus" size={14} /></button>
            <button onClick={() => (window as any).rea.maximize()} title="最大化"><Icon name="full" size={12} /></button>
            <button className="close" onClick={() => (window as any).rea.close()} title="关闭"><Icon name="close" size={14} /></button>
          </div>
        )}
      </div>
    </header>
  );
}

const TOOLS = [
  { id: "hand", icon: "hand", label: "抓手" },
  { id: "move", icon: "move", label: "移动" },
  { id: "magnify", icon: "magnify", label: "放大" },
  { id: "sep" },
  { id: "liquid", icon: "liquid", label: "液化" },
  { id: "spot", icon: "spot", label: "污点修复" },
  { id: "patch", icon: "patch", label: "修补" },
  { id: "clone", icon: "clone", label: "仿制图章" },
  { id: "sep" },
  { id: "select", icon: "select", label: "矩形选框" },
  { id: "circle", icon: "circle", label: "圆形选框" },
  { id: "lasso", icon: "lasso", label: "套索" },
  { id: "sep" },
  { id: "erase", icon: "erase", label: "智能消除", free: true },
  { id: "wand", icon: "wand", label: "AI 点修", free: true },
];

export function ToolRow({
  tool, setTool, zoom, setZoom, onFit,
}: {
  tool: string;
  setTool: (t: string) => void;
  zoom: number;
  setZoom: (z: number) => void;
  onFit: () => void;
}) {
  return (
    <div className="toolrow">
      <div className="zoom-box" onClick={onFit} title="缩放到合适">
        <span>{Math.round(zoom * 100)}%</span>
        <Icon name="chevron" size={11} />
      </div>
      <button className={`tool ${tool === "fit" ? "active" : ""}`} onClick={onFit}>
        <Icon name="fit" size={17} />合适
      </button>
      {TOOLS.map((t, i) =>
        t.id === "sep" ? (
          <div key={i} className="tool-sep" />
        ) : (
          <button key={t.id} className={`tool ${tool === t.id ? "active" : ""}`}
                  onClick={() => setTool(t.id!)}
                  onDoubleClick={() => setTool("hand")}>
            {t.free ? <span className="free">免费</span> : null}
            <Icon name={t.icon!} size={17} />
            {t.label}
          </button>
        ),
      )}
      <div style={{ flex: 1 }} />
      <button className="tool" onClick={() => setZoom(Math.max(0.2, zoom - 0.1))} title="缩小">
        <Icon name="minus" size={15} />
      </button>
      <button className="tool" onClick={() => setZoom(Math.min(4, zoom + 0.1))} title="放大">
        <Icon name="plus" size={15} />
      </button>
    </div>
  );
}
