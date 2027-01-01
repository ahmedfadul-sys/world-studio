import type { Preview, Stage } from "./types";

async function post(url: string, body: unknown, signal?: AbortSignal) {
  const r = await fetch(url, { method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail).slice(0, 300); } catch { /* ignore */ }
    throw new Error(msg);
  }
  return r;
}
export const fetchSample = async (): Promise<Stage> => (await fetch("/api/sample")).json();
export const fetchSampleSpline = async (): Promise<Stage> => (await fetch("/api/sample_spline")).json();
export const toPoints = async (stage: Stage): Promise<Stage> => (await post("/api/to_points", stage)).json();
export const autoBridges = async (stage: Stage): Promise<Stage> => (await post("/api/autobridges", stage)).json();
export const fetchThemes = async (): Promise<{ id: string; label: string }[]> => (await fetch("/api/themes")).json();
export const applyTheme = async (theme: string, stage: Stage): Promise<Stage> => (await post(`/api/theme/${theme}`, stage)).json();
export const fetchPreview = async (stage: Stage, signal: AbortSignal): Promise<Preview> => (await post("/api/preview", stage, signal)).json();
export const exportZip = async (stage: Stage): Promise<Blob> => (await post("/api/export", stage)).blob();
export const textureUrl = (surface: string, a: string, b: string) => `/api/texture?surface=${surface}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`;

/** حفظ ملف: نافذة «حفظ باسم» أصلية إن أمكن، وإلا تنزيل المتصفح. */
export async function download(blob: Blob, name: string): Promise<string | null> {
  try {
    const pk = await (await fetch("/api/save/pick", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }) })).json();
    if (pk.cancelled) return null;
    if (pk.token) {
      const r = await fetch(`/api/save/write?token=${pk.token}`, { method: "POST", body: blob });
      if (r.ok) return (await r.json()).path as string;
    }
  } catch { /* ننزل عبر المتصفح */ }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  return "مجلد التنزيلات في المتصفح";
}

// ── خامات واقعية CC0 (Poly Haven) ──
export interface TexHit { provider: string; id: string; name: string; categories: string[]; thumb: string | null; page: string }
export async function texSearch(provider: string, q: string): Promise<TexHit[]> {
  const r = await fetch(`/api/textures/search?provider=${encodeURIComponent(provider)}&q=${encodeURIComponent(q)}&limit=30`);
  if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail as string) ?? `${r.status}`);
  return (await r.json()).results;
}
export async function texFetch(provider: string, asset_id: string): Promise<{ ref: string; name: string }> { return (await post("/api/textures/fetch", { provider, asset_id })).json(); }
export const packUrl = (ref: string, kind: "albedo" | "normal" | "rough") => { const m = /^cc0:([a-z0-9]+)\/(.+)$/.exec(ref); return m ? `/api/pack/${m[1]}/${m[2]}/${kind}` : ""; };
