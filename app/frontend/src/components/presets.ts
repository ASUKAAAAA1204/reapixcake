import { DEFAULT_ADJUST } from "../api/client";
import type { AdjustParams, EffectSpec } from "../api/types";

export interface PresetDef {
  id: string;
  group: string;
  name: string;
  params: Partial<AdjustParams>;
  filter?: { id: string; intensity: number };
  /** 全幅光效层（叠加在成片上，不抠图）。预设会把旧特效层替换为这一组。 */
  effects?: EffectSpec[];
}

const base = () => JSON.parse(JSON.stringify(DEFAULT_ADJUST)) as AdjustParams;

function look(patch: {
  temp?: number; tint?: number; exposure?: number; contrast?: number;
  highlights?: number; shadows?: number; sat?: number; vib?: number;
  clarity?: number; sharpen?: number; grain?: number; vignette?: number;
  filter?: string; intensity?: number;
}): Partial<AdjustParams> {
  const a = base();
  a.wb.temp = patch.temp ?? 0;
  a.wb.tint = patch.tint ?? 0;
  a.tone.exposure = patch.exposure ?? 0;
  a.tone.contrast = patch.contrast ?? 0;
  a.tone.highlights = patch.highlights ?? 0;
  a.tone.shadows = patch.shadows ?? 0;
  a.saturation = patch.sat ?? 0;
  a.vibrance = patch.vib ?? 0;
  a.detail.clarity = patch.clarity ?? 0;
  a.detail.sharpen = patch.sharpen ?? 0;
  a.grain = patch.grain ?? 0;
  a.vignette = patch.vignette ?? 0;
  a.filter = { id: patch.filter ?? null, intensity: patch.intensity ?? 0 };
  return a;
}

export const PRESET_GROUPS: { group: string; items: PresetDef[] }[] = [
  { group: "无", items: [{ id: "none", group: "无", name: "无（还原原始）", params: base(), effects: [] }] },
  { group: "肤质肤色", items: [
    { id: "skin-natural", group: "肤质肤色", name: "自然奶油肌", params: look({ exposure: 0.18, contrast: -0.05, shadows: 0.12, sat: 0.06, clarity: -0.1 }), effects: [{ kind: "softfocus", opacity: 0.2 }] },
    { id: "skin-warm", group: "肤质肤色", name: "暖调蜜肌", params: look({ temp: 0.18, exposure: 0.1, sat: 0.12 }) },
    { id: "skin-clean", group: "肤质肤色", name: "清透冷白", params: look({ temp: -0.12, exposure: 0.25, highlights: -0.15, sat: -0.04 }), effects: [{ kind: "bloom", opacity: 0.2 }] },
  ]},
  { group: "婚纱", items: [
    { id: "wedding-soft", group: "婚纱", name: "柔光婚纱", params: look({ exposure: 0.3, contrast: -0.08, highlights: -0.2, shadows: 0.2, sat: -0.05, vignette: 0.1 }), effects: [{ kind: "bloom", opacity: 0.42 }, { kind: "softfocus", opacity: 0.3 }] },
    { id: "wedding-air", group: "婚纱", name: "空气感", params: look({ exposure: 0.35, contrast: -0.12, shadows: 0.25, sat: 0.02, filter: "cool01", intensity: 0.2 }), effects: [{ kind: "bloom", opacity: 0.52 }, { kind: "leak", opacity: 0.16, color: [190, 215, 255], angle: -40 }] },
  ]},
  { group: "婚礼跟拍", items: [
    { id: "reportage", group: "婚礼跟拍", name: "纪实暖光", params: look({ temp: 0.22, contrast: 0.1, shadows: 0.1, sat: 0.05, grain: 0.1 }), effects: [{ kind: "leak", opacity: 0.26, angle: 30 }] },
    { id: "ceremony", group: "婚礼跟拍", name: "仪式感", params: look({ exposure: 0.05, contrast: 0.14, highlights: -0.15, sat: -0.02 }), effects: [{ kind: "beam", opacity: 0.22, angle: 32, width: 0.16 }] },
  ]},
  { group: "胶片", items: [
    { id: "film-01", group: "胶片", name: "胶片 01", params: look({ contrast: 0.08, sat: -0.06, grain: 0.22, filter: "film01", intensity: 0.5 }), effects: [{ kind: "leak", opacity: 0.18, angle: 210, color: [255, 150, 90] }, { kind: "softfocus", opacity: 0.22 }] },
    { id: "film-02", group: "胶片", name: "胶片 02", params: look({ temp: 0.06, contrast: 0.05, shadows: 0.16, grain: 0.18, filter: "warm01", intensity: 0.35 }), effects: [{ kind: "leak", opacity: 0.16, angle: -25 }] },
  ]},
  { group: "儿童", items: [
    { id: "kid-bright", group: "儿童", name: "明亮童趣", params: look({ exposure: 0.3, contrast: -0.04, sat: 0.16, vibrance: 0.1 } as any), effects: [{ kind: "bloom", opacity: 0.24 }] },
  ]},
  { group: "新生儿", items: [
    { id: "newborn-soft", group: "新生儿", name: "柔糯奶调", params: look({ exposure: 0.2, contrast: -0.1, highlights: -0.2, shadows: 0.18, sat: -0.05 }), effects: [{ kind: "softfocus", opacity: 0.32 }, { kind: "bloom", opacity: 0.22 }] },
  ]},
  { group: "孕妇", items: [
    { id: "maternity-warm", group: "孕妇", name: "温润孕姿", params: look({ temp: 0.15, exposure: 0.12, shadows: 0.15, sat: 0.04 }), effects: [{ kind: "softfocus", opacity: 0.2 }] },
    { id: "maternity-natural", group: "孕妇", name: "孕妇-自然通用", params: look({ exposure: 0.1, contrast: 0.02, sat: 0.03 }) },
    { id: "maternity-shape", group: "孕妇", name: "孕妇-身型美化", params: look({ exposure: 0.08, contrast: 0.04, clarity: 0.12, sharpen: 0.1 }) },
  ]},
  { group: "全家福", items: [
    { id: "family", group: "全家福", name: "全家福暖调", params: look({ temp: 0.12, exposure: 0.15, shadows: 0.14, sat: 0.05 }), effects: [{ kind: "bloom", opacity: 0.16 }] },
  ]},
  { group: "写真", items: [
    { id: "portrait-jp", group: "写真", name: "日系写真", params: look({ temp: -0.06, exposure: 0.28, contrast: -0.1, sat: -0.06, filter: "japanese2", intensity: 0.5 }), effects: [{ kind: "bloom", opacity: 0.38 }, { kind: "softfocus", opacity: 0.22 }] },
    { id: "portrait-mood", group: "写真", name: "情绪影调", params: look({ exposure: -0.1, contrast: 0.2, shadows: -0.12, sat: -0.1, vignette: 0.2 }), effects: [{ kind: "leak", opacity: 0.14, angle: 200, color: [150, 190, 255] }] },
  ]},
  { group: "旅拍", items: [
    { id: "travel-vivid", group: "旅拍", name: "旅拍通透", params: look({ exposure: 0.18, contrast: 0.16, sat: 0.18, clarity: 0.15, sharpen: 0.12 }) },
  ]},
  { group: "毕业", items: [
    { id: "grad", group: "毕业", name: "青春毕业", params: look({ exposure: 0.2, contrast: 0.06, sat: 0.14, vib: 0.1 }), effects: [{ kind: "bloom", opacity: 0.18 }] },
  ]},
  { group: "证件照", items: [
    { id: "id-photo", group: "证件照", name: "标准证件", params: look({ exposure: 0.12, contrast: 0.1, sat: 0.02, sharpen: 0.18 }) },
  ]},
];
