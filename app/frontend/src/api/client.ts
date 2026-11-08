import type {
  AdjustParams, EffectSpec, FilterGroup, ImageInfo, PatchResult, Project, ProjectImage, SceneDef,
} from "./types";

const BASE = (import.meta as any).env?.VITE_API ?? "";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    headers: init?.body instanceof FormData ? init?.headers : { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${text.slice(0, 300)}`);
  }
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : (res as any)) as T;
}

export const api = {
  health: () => req<{ ok: boolean; comfy: boolean }>("/api/health"),
  projects: () => req<{ id: string; name: string; count: number }[]>("/api/projects"),
  createProject: (name: string) =>
    req<Project>("/api/projects", { method: "POST", body: JSON.stringify({ name }) }),
  project: (pid: string) => req<Project>(`/api/projects/${pid}`),
  deleteProject: (pid: string) => req(`/api/projects/${pid}`, { method: "DELETE" }),

  importImages: (pid: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return req<ImageInfo[]>(`/api/projects/${pid}/images`, { method: "POST", body: fd });
  },
  images: (pid: string) => req<ImageInfo[]>(`/api/projects/${pid}/images`),
  image: (pid: string, iid: string) => req<ProjectImage>(`/api/projects/${pid}/images/${iid}`),
  deleteImage: (pid: string, iid: string) =>
    req(`/api/projects/${pid}/images/${iid}`, { method: "DELETE" }),

  patch: (pid: string, iid: string, body: Record<string, any>) =>
    req<PatchResult>(`/api/projects/${pid}/images/${iid}`, {
      method: "PATCH", body: JSON.stringify(body),
    }),
  history: (pid: string, iid: string) =>
    req<{ history: PatchResult["history"]; cursor: number }>(`/api/projects/${pid}/images/${iid}/history`),
  restore: (pid: string, iid: string, index: number) =>
    req<PatchResult>(`/api/projects/${pid}/images/${iid}/history/restore`, {
      method: "POST", body: JSON.stringify({ index }),
    }),

  subjectMask: (pid: string, iid: string, force = false) =>
    req<{ mask: string }>(`/api/projects/${pid}/images/${iid}/subject-mask`, {
      method: "POST", body: JSON.stringify({ force }),
    }),

  erase: (pid: string, iid: string, mask: string, mode: "quick" | "generative", prompt?: string) =>
    req<any>(`/api/projects/${pid}/images/${iid}/retouch/erase`, {
      method: "POST", body: JSON.stringify({ mask, mode, prompt }),
    }),
  heal: (pid: string, iid: string, mask: string) =>
    req<any>(`/api/projects/${pid}/images/${iid}/retouch/heal`, {
      method: "POST", body: JSON.stringify({ mask }),
    }),
  clone: (pid: string, iid: string, mask: string, dx: number, dy: number) =>
    req<any>(`/api/projects/${pid}/images/${iid}/retouch/clone`, {
      method: "POST", body: JSON.stringify({ mask, dx, dy }),
    }),
  imageOp: (pid: string, iid: string, op: string, extra: Record<string, any> = {}) =>
    req<any>(`/api/projects/${pid}/images/${iid}/image-op`, {
      method: "POST", body: JSON.stringify({ op, ...extra }),
    }),
  addEffect: (pid: string, iid: string, spec: EffectSpec | { kind: "clear"; replace?: boolean },
              extra: Record<string, any> = {}) =>
    req<any>(`/api/projects/${pid}/images/${iid}/effect`, {
      method: "POST", body: JSON.stringify({ ...spec, ...extra }),
    }),
  upscale: (pid: string, iid: string, scale = 4) =>
    req<any>(`/api/projects/${pid}/images/${iid}/upscale`, {
      method: "POST", body: JSON.stringify({ scale }),
    }),

  filters: () => req<FilterGroup[]>("/api/filters"),
  scenes: () => req<SceneDef[]>("/api/scenes"),
  generateScene: (pid: string, iid: string, scene: string, denoise = 0.9) =>
    req<any>(`/api/projects/${pid}/images/${iid}/generate/scene`, {
      method: "POST", body: JSON.stringify({ scene, denoise }),
    }),
  outpaint: (pid: string, iid: string, l: number, r: number, t: number, b: number) =>
    req<any>(`/api/projects/${pid}/images/${iid}/generate/outpaint`, {
      method: "POST", body: JSON.stringify({ left: l, right: r, top: t, bottom: b }),
    }),
  comfyStatus: () => req<{ alive: boolean; url: string }>("/api/comfy/status"),
  comfyStart: () => req<{ alive: boolean }>("/api/comfy/start", { method: "POST" }),

  exportBlob: async (pid: string, iid: string, format = "jpg") => {
    const res = await fetch(`${BASE}/api/projects/${pid}/images/${iid}/export?format=${format}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });
    if (!res.ok) throw new Error(`${res.status} ${(await res.text()).slice(0, 200)}`);
    return res.blob();
  },
};

export const previewUrl = (pid: string, iid: string, max = 1600, key = "") =>
  `${BASE}/api/projects/${pid}/images/${iid}/preview?max_size=${max}${key ? `&k=${key}` : ""}`;

export function b64ToDataUrl(b64: string) {
  return `data:image/jpeg;base64,${b64}`;
}

export function normalizeAdjust(input: any): AdjustParams {
  const merge = (base: any, extra: any): any => {
    if (!extra || typeof extra !== "object") return base;
    const out = Array.isArray(base) ? [...base] : { ...base };
    for (const k of Object.keys(extra)) {
      const b = (base as any)?.[k];
      const e = (extra as any)[k];
      out[k] = b && typeof b === "object" && !Array.isArray(b) && e && typeof e === "object" && !Array.isArray(e)
        ? merge(b, e) : e;
    }
    return out;
  };
  return merge(JSON.parse(JSON.stringify(DEFAULT_ADJUST)), input || {}) as AdjustParams;
}

export const DEFAULT_ADJUST: AdjustParams = {
  wb: { temp: 0, tint: 0 },
  tone: { exposure: 0, contrast: 0, highlights: 0, shadows: 0, whites: 0, blacks: 0 },
  levels: { black: 0, white: 1, gamma: 1, r_black: 0, r_white: 1, g_black: 0, g_white: 1, b_black: 0, b_white: 1 },
  curves: { luma: [], red: [], green: [], blue: [] },
  hsl: {
    red: [0, 0, 0], orange: [0, 0, 0], yellow: [0, 0, 0], green: [0, 0, 0],
    aqua: [0, 0, 0], blue: [0, 0, 0], purple: [0, 0, 0], magenta: [0, 0, 0],
  },
  grading: {
    shadows: { hue: 0, sat: 0, luma: 0 }, midtones: { hue: 0, sat: 0, luma: 0 },
    highlights: { hue: 0, sat: 0, luma: 0 }, global: { hue: 0, sat: 0, luma: 0 },
    blending: 0.5, balance: 0,
  },
  detail: { clarity: 0, texture: 0, sharpen: 0, denoise: 0 },
  saturation: 0, vibrance: 0,
  filter: { id: null, intensity: 0 },
  vignette: 0, grain: 0,
};
