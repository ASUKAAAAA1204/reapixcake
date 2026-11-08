import React, { useState } from "react";
import { Icon } from "./Icon";
import { PRESET_GROUPS } from "./presets";

export function PresetPanel({
  onApply, onReset,
}: {
  onApply: (group: string, id: string) => void;
  onReset: () => void;
}) {
  const [tab, setTab] = useState<"推荐" | "我的">("推荐");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const toggle = (g: string) => setCollapsed((s) => ({ ...s, [g]: !s[g] }));

  return (
    <aside className="presets">
      <div className="preset-tabs">
        {(["推荐", "我的"] as const).map((t) => (
          <button key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t}</button>
        ))}
        <span className="spacer" />
        <button className="icon-btn" onClick={onReset} title="重置全部调整">
          <Icon name="reset" size={14} />
        </button>
      </div>
      <div className="select-row">
        <span>全部预设</span>
        <Icon name="chevron" size={11} />
      </div>
      <div className="preset-list">
        {PRESET_GROUPS.map((g) => (
          <React.Fragment key={g.group}>
            <div className="preset-group" onClick={() => toggle(g.group)}>
              <span className="caret">{collapsed[g.group] ? "▸" : "▾"}</span>{g.group}
            </div>
            {!collapsed[g.group] && g.items.map((item) => (
              <div key={item.id} className="preset-group preset-sub"
                   onClick={() => onApply(g.group, item.id)}>
                {item.name}
              </div>
            ))}
          </React.Fragment>
        ))}
      </div>
    </aside>
  );
}
