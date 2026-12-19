export type Surface = "checker" | "stripes" | "grass" | "stone" | "sand" | "wood" | "metal" | "ice" | "plain";
export const SURFACES: { id: Surface; label: string }[] = [
  { id: "checker", label: "مربعات (شطرنج)" }, { id: "stripes", label: "خطوط" }, { id: "grass", label: "عشب" }, { id: "stone", label: "حجر" },
  { id: "sand", label: "رمل" }, { id: "wood", label: "خشب" }, { id: "metal", label: "معدن" }, { id: "ice", label: "جليد" }, { id: "plain", label: "لون سادة" },
];
export type PieceKind = "straight" | "arc" | "slope" | "loop" | "gap";
export const KIND_LABEL: Record<PieceKind, string> = { straight: "مستقيم", arc: "قوس", slope: "منحدر", loop: "حلقة", gap: "فجوة" };
export const KIND_ICON: Record<PieceKind, string> = { straight: "▬", arc: "◜", slope: "◢", loop: "◯", gap: "⋯" };

export interface Style {
  surface: Surface; color_a: string; color_b: string; tile_m: number;
  lip_width_m: number; lip_surface: Surface; lip_color_a: string; lip_color_b: string;
  wall_surface: Surface; wall_color_a: string; wall_color_b: string; wall_depth_m: number;
  rail_height_m: number; rail_color: string; roughness: number;
}
export interface Piece {
  id: string; name: string; kind: PieceKind; length_m: number; radius_m: number; angle_deg: number; pitch_deg: number; shift_m: number;
  ease: boolean | null; width_m: number; width_end_m: number | null; bank_deg: number; style: string;
}
export interface Point { id: string; name: string; x: number; z: number; y: number; width_m: number; bank_deg: number; style: string; gap_after: boolean; loop: boolean; loop_radius_m: number; loop_shift_m: number; loop_style: string }
export type MarkerKind = "start" | "goal" | "checkpoint" | "spring" | "ring" | "enemy" | "hazard" | "item";
export const MARKER_LABEL: Record<MarkerKind, string> = { start: "بداية", goal: "نهاية", checkpoint: "نقطة حفظ", spring: "نابض", ring: "حلقات/عملات", enemy: "عدو", hazard: "خطر", item: "عنصر" };
export const MARKER_COLOR: Record<MarkerKind, number> = { start: 0x2ecc71, goal: 0xe74c3c, checkpoint: 0x3498db, spring: 0xf1c40f, ring: 0xffd54a, enemy: 0xc0392b, hazard: 0xe67e22, item: 0x9b59b6 };
export interface Marker { id: string; kind: MarkerKind; piece: string; t: number; lateral_m: number; up_m: number; label: string }
export type ZoneKind = "enemy" | "ring" | "hazard" | "spring" | "item" | "checkpoint";
export type ZonePattern = "line" | "random" | "zigzag" | "arc" | "patrol" | "single";
export const ZONE_LABEL: Record<ZoneKind, string> = { enemy: "أعداء", ring: "حلقات/عملات", hazard: "أخطار (أشواك…)", spring: "نوابض", item: "عناصر وصناديق", checkpoint: "نقاط حفظ" };
export const ZONE_COLOR: Record<ZoneKind, string> = { enemy: "#e5484d", ring: "#f5c518", hazard: "#f08c2b", spring: "#d6e84a", item: "#a66bf0", checkpoint: "#3fa9f5" };
export const PATTERN_LABEL: Record<ZonePattern, string> = { line: "صف على المسار", random: "عشوائي (ثابت)", zigzag: "متعرّج", arc: "قوس (فوق قفزة)", patrol: "دورية", single: "فردي (عنصر واحد)" };
export interface Zone {
  id: string; kind: ZoneKind; s0_m: number; s1_m: number; label: string; enemy_type: string; count: number; pattern: ZonePattern;
  spread_m: number; up_m: number; arc_height_m: number; patrol_m: number; height_m: number; seed: number; lateral_m: number;
}
export interface ZoneWorld { id: string; kind: ZoneKind; label: string; enemy_type: string; pattern: ZonePattern; s0: number; s1: number; count: number; outside: boolean; skipped: number;
  items: { pos: number[]; forward: number[]; up: number[]; patrol_m: number }[] }
/** افتراضات لكل نوع: النمط وعدد العناصر لكل متر. */
/** عنصر فردي (عدو/عملة/…) عند مسافة s وإزاحة جانبية lat. */
export function singleZone(kind: ZoneKind, id: string, s: number, lat: number): Zone {
  const z = defaultZone(kind, id, s, s);
  return { ...z, s0_m: s, s1_m: s, count: 1, pattern: "single", lateral_m: Math.round(lat * 10) / 10, spread_m: 0, patrol_m: kind === "enemy" ? 6 : 0 };
}
export function defaultZone(kind: ZoneKind, id: string, s0: number, s1: number): Zone {
  const len = Math.abs(s1 - s0);
  const d: Record<ZoneKind, Partial<Zone> & { per: number }> = {
    enemy: { pattern: "patrol", spread_m: 2, per: 1 / 14 }, ring: { pattern: "line", per: 1 / 2.5 }, hazard: { pattern: "line", per: 1 / 6 },
    spring: { pattern: "line", per: 1 / 40 }, item: { pattern: "random", spread_m: 3, per: 1 / 20 }, checkpoint: { pattern: "line", per: 1 / 80 },
  };
  const { per, ...rest } = d[kind];
  return { id, kind, s0_m: Math.min(s0, s1), s1_m: Math.max(s0, s1), label: "", enemy_type: "", count: Math.max(1, Math.min(200, Math.round(len * per))), pattern: "line", spread_m: 0, up_m: kind === "ring" ? 1.2 : 0, arc_height_m: 4, patrol_m: 8, height_m: 6, seed: 1, lateral_m: 0, ...rest };
}
export type DecorKind = "tree" | "palm" | "bush" | "rock" | "mountain" | "hill" | "cloud" | "pillar";
export const DECOR_LABEL: Record<DecorKind, string> = { tree: "أشجار صنوبر", palm: "نخيل", bush: "شجيرات", rock: "صخور", mountain: "جبال", hill: "تلال", cloud: "غيوم", pillar: "أعمدة/آثار" };
export interface DecorLayer {
  id: string; kind: DecorKind; side: "both" | "left" | "right" | "around"; dist_min_m: number; dist_max_m: number; count: number; height_m: number;
  size_min: number; size_max: number; color: string; color2: string; anchor: "ground" | "track" | "sky"; y_offset_m: number; seed: number;
}
export interface Ground { kind: "none" | "ground" | "sea"; surface: Surface; color_a: string; color_b: string; tile_m: number; level_m: number | null; margin_m: number; alpha: number }
export interface Sky { top: string; horizon: string; fog_color: string; fog_density: number; sun_elevation_deg: number; sun_azimuth_deg: number; sun_color: string; sun_energy: number; ambient: number }
export interface Stage { name: string; mode: "pieces" | "spline"; points: Point[]; closed: boolean; pieces: Piece[]; styles: Record<string, Style>; markers: Marker[]; zones: Zone[]; decor: DecorLayer[]; ground: Ground; sky: Sky }

export interface MatPayload { key: string; meta: { style: string; part: string; surface: Surface; a: string; b: string; tile: number; rough: number; alpha?: number }; pos: string; normal: string; uv: string; idx: string; n: number; tris: number }
export interface DecorPayload { id: string; kind: DecorKind; pos: string; color: string; idx: string; n: number; count: number }
export interface Samples { pos: number[][]; f: number[][]; u: number[][]; r: number[][]; width: number[]; piece: number[]; t: number[]; s: number[]; solid: boolean[] }
export interface MarkerWorld { id: string; kind: MarkerKind; label: string; piece: string; pos: number[]; forward: number[]; up: number[] }
export interface Crossing { x: number; z: number; y1: number; y2: number; dy: number; need: number; bad: boolean }
export interface Preview {
  crossings: Crossing[]; materials: MatPayload[]; decor: DecorPayload[]; samples: Samples; markers: MarkerWorld[]; zones: ZoneWorld[]; ground_y: number; warnings: string[];
  stats: { length_m: number; track_tris: number; decor_tris: number; samples: number; bbox_min: number[]; bbox_max: number[] };
}

export function defaultPiece(kind: PieceKind, id: string, prev?: Piece): Piece {
  const w = prev?.width_end_m ?? prev?.width_m ?? 10;
  const base: Piece = { id, name: "", kind, length_m: 24, radius_m: 30, angle_deg: 90, pitch_deg: 0, shift_m: 0, ease: null, width_m: w, width_end_m: null, bank_deg: 0, style: prev?.style ?? "main" };
  if (kind === "loop") return { ...base, radius_m: 14, style: base.style };
  if (kind === "slope") return { ...base, pitch_deg: 15, length_m: 28 };
  if (kind === "gap") return { ...base, length_m: 12 };
  return base;
}
