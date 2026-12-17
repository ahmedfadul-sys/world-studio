import * as THREE from "three";
import type { MoodResolved } from "./types";

export interface CycleTable { n: number; light_dir: number[][]; light_color: string[]; light_energy: number[]; ambient_color: string[]; ambient_energy: number[]; exposure_ev: number[];
  fog_color: string[]; zenith: string[]; horizon: string[]; ground: string[]; sun_color: string[]; sun_dir: number[][]; sun_visible: number[]; cloud_lit: string[]; cloud_shade: string[]; stars: number[]; day_factor: number[] }

const C0 = new THREE.Color(), C1 = new THREE.Color();
const lc = (a: string[], i: number, j: number, k: number) => "#" + C0.set(a[i]).lerp(C1.set(a[j]), k).getHexString();
const lf = (a: number[], i: number, j: number, k: number) => a[i] + (a[j] - a[i]) * k;
const lv = (a: number[][], i: number, j: number, k: number) => { const v = new THREE.Vector3(...(a[i] as [number, number, number])).lerp(new THREE.Vector3(...(a[j] as [number, number, number])), k).normalize(); return v; };

/** استيفاء الجدول اليومي عند الساعة h (0..24): نفس ما يفعله day_cycle.gd في Godot. base يوفّر الحقول غير المتغيّرة (سحب، رياح، ضباب). */
export function atHour(t: CycleTable, h: number, base: MoodResolved): MoodResolved {
  const f = (((h / 24) % 1) + 1) % 1 * t.n, i = Math.floor(f) % t.n, j = (i + 1) % t.n, k = f - Math.floor(f);
  const ld = lv(t.light_dir, i, j, k), sd = lv(t.sun_dir, i, j, k);
  const az = ((Math.atan2(ld.x, -ld.z) * 180) / Math.PI + 360) % 360, el = (Math.asin(Math.max(-1, Math.min(1, ld.y))) * 180) / Math.PI;
  return { ...base, light_azimuth: az, light_elevation: el, light_color: lc(t.light_color, i, j, k), light_energy: lf(t.light_energy, i, j, k), ambient_energy: lf(t.ambient_energy, i, j, k),
    ambient_color: lc(t.ambient_color, i, j, k), exposure_ev: lf(t.exposure_ev, i, j, k), fog_color: lc(t.fog_color, i, j, k), zenith: lc(t.zenith, i, j, k), horizon: lc(t.horizon, i, j, k),
    ground: lc(t.ground, i, j, k), sun_color: lc(t.sun_color, i, j, k), sun_dir: [sd.x, sd.y, sd.z], sun_visible: lf(t.sun_visible, i, j, k), cloud_lit: lc(t.cloud_lit, i, j, k),
    cloud_shade: lc(t.cloud_shade, i, j, k), stars: lf(t.stars, i, j, k), day_factor: lf(t.day_factor, i, j, k) } as MoodResolved;
}
