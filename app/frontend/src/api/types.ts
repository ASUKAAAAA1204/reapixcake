export type Curve = [number, number][];

export interface AdjustParams {
  wb: { temp: number; tint: number };
  tone: {
    exposure: number; contrast: number; highlights: number;
    shadows: number; whites: number; blacks: number;
  };
  levels: {
    black: number; white: number; gamma: number;
    r_black: number; r_white: number; g_black: number; g_white: number;
    b_black: number; b_white: number;
  };
  curves: { luma: Curve; red: Curve; green: Curve; blue: Curve };
  hsl: Record<string, number[]>;
  grading: {
    shadows: { hue: number; sat: number; luma: number };
    midtones: { hue: number; sat: number; luma: number };
    highlights: { hue: number; sat: number; luma: number };
    global: { hue: number; sat: number; luma: number };
    blending: number; balance: number;
  };
  detail: { clarity: number; texture: number; sharpen: number; denoise: number };
  saturation: number;
  vibrance: number;
  filter: { id: string | null; intensity: number };
  vignette: number;
  grain: number;
}

export type BlendMode = "normal" | "screen" | "soft-light" | "overlay" | "multiply";

export interface EffectSpec {
  kind: "bloom" | "softfocus" | "leak" | "beam";
  opacity?: number;
  blend?: BlendMode;
  strength?: number;
  angle?: number;
  color?: number[];
  width?: number;
  radius?: number;
  threshold?: number;
  reach?: number;
}

export interface Layer {
  id: string;
  type: number;
  name: string;
  kind: "background" | "retouch" | "generative" | "effect";
  visible: boolean;
  opacity: number;
  blend?: BlendMode;
  asset: string | null;
  mask: string | null;
  effect?: { kind: string } & Record<string, any>;
  params: AdjustParams;
}

export interface HistoryEntry {
  id: string;
  label: string;
  tool: string;
  ts: number;
}

export interface ImageInfo {
  id: string;
  name: string;
  width: number;
  height: number;
  src: string;
  thumb: string;
  mark: number;
  raw?: boolean;
  bits?: number;
}

export interface ProjectImage extends ImageInfo {
  adjust: AdjustParams;
  locals: any[];
  layers: Layer[];
  history: HistoryEntry[];
  cursor: number;
}

export interface Project {
  id: string;
  name: string;
  created: number;
  images: ImageInfo[];
}

export interface SceneDef {
  id: string;
  name: string;
  prompt: string;
  negative: string;
}

export interface FilterGroup {
  group: string;
  items: { id: string; name: string }[];
}

export interface PatchResult {
  state: { adjust: AdjustParams; locals: any[]; layers: Layer[] };
  history: HistoryEntry[];
  cursor: number;
  image: string;
}
