import * as THREE from "three";
import type { Water, Wind } from "./types";

/** (زاوية عن اتجاه الرياح rad، مضاعف التردد، سعة نسبية): مطابقة لـ backend/app/waterfx.py وشادر Godot. */
export const WAVES: [number, number, number][] = [[0.0, 1.0, 0.5], [0.7, 1.9, 0.3], [-0.9, 3.4, 0.15], [1.9, 7.0, 0.08]];

const WAVE_GLSL = `
uniform float uTime, uWH, uWSc, uWSp, uWS;
uniform vec2 uWD;
varying vec3 vWp;
vec2 tfWaves(vec2 p, float t) {
  vec2 g = vec2(0.0);
  const vec3 W[4] = vec3[4](${WAVES.map(([a, f, m]) => `vec3(${a.toFixed(3)}, ${f.toFixed(3)}, ${m.toFixed(3)})`).join(", ")});
  for (int i = 0; i < 4; i++) {
    float ca = cos(W[i].x), sa = sin(W[i].x);
    vec2 d = vec2(uWD.x * ca - uWD.y * sa, uWD.x * sa + uWD.y * ca);
    float f = W[i].y * 6.2832 / max(uWSc, 0.5);
    float ph = dot(d, p) * f + t * sqrt(9.8 * f) * uWSp;
    g += d * (W[i].z * f * cos(ph));
  }
  return g * uWH * (0.3 + 0.7 * uWS);
}
`;

/** ماء المعاينة: يعدّل خامة TF_Water (من GLB) لتتحرك أمواجها كـ Normal بنفس معادلة Godot، وتنعكس السماء من بيئة المشهد (HDRI).
 * الرغوة وتدرّج العمق عند الشاطئ تظهران في Godot فقط (تحتاجان نسيج العمق). */
export class WaterFx {
  private u = { uTime: { value: 0 }, uWH: { value: 0.5 }, uWSc: { value: 12 }, uWSp: { value: 0.5 }, uWS: { value: 0.5 }, uWD: { value: new THREE.Vector2(1, 0) } };
  private mats = new Set<THREE.MeshStandardMaterial>();

  attach(world: THREE.Object3D) {
    this.mats.clear();
    world.traverse((o) => {
      const m = o as THREE.Mesh; if (!m.isMesh) return;
      (Array.isArray(m.material) ? m.material : [m.material]).forEach((mt) => {
        if (mt.name === "TF_Water" && !this.mats.has(mt as THREE.MeshStandardMaterial)) { this.patch(mt as THREE.MeshStandardMaterial); this.mats.add(mt as THREE.MeshStandardMaterial); }
      });
    });
  }

  private patch(mat: THREE.MeshStandardMaterial) {
    const u = this.u;
    mat.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, u);
      sh.vertexShader = "varying vec3 vWp;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n  vWp = (modelMatrix * vec4(transformed, 1.0)).xyz;");
      sh.fragmentShader = WAVE_GLSL + sh.fragmentShader.replace("#include <normal_fragment_maps>",
        "#include <normal_fragment_maps>\n  { vec2 g = tfWaves(vWp.xz, uTime); vec3 nw = normalize(vec3(-g.x, 1.0, -g.y)); normal = normalize((viewMatrix * vec4(nw, 0.0)).xyz); }");
    };
    mat.customProgramCacheKey = () => "tfwater";
    mat.needsUpdate = true;
  }

  set(w: Water, wind: Wind) {
    const a = (wind.direction_deg * Math.PI) / 180;
    this.u.uWD.value.set(Math.sin(a), -Math.cos(a));
    this.u.uWS.value = wind.enabled ? wind.strength : 0.1;
    this.u.uWH.value = w.wave_height_m; this.u.uWSc.value = w.wave_scale_m; this.u.uWSp.value = w.wave_speed;
    const c = new THREE.Color(w.shallow_color).lerp(new THREE.Color(w.deep_color), 0.6);
    this.mats.forEach((m) => {
      m.visible = w.enabled; m.color.copy(c); m.roughness = Math.max(0.02, w.roughness); m.metalness = 0;
      m.opacity = 0.95 - 0.3 * (1 - Math.exp(-w.absorption_depth_m / 4)); m.transparent = true;
    });
  }
  tick(sec: number) { this.u.uTime.value = sec; }
}

/** أنماط جاهزة (نفس backend/app/waterfx.py PRESETS). */
export const WATER_PRESETS: Record<string, { label: string } & Partial<Water>> = {
  tropical: {"label": "بحر استوائي صافٍ", "shallow_color": "#3fb9b0", "deep_color": "#06406b", "absorption_depth_m": 7.0, "foam_amount": 0.7, "wave_height_m": 0.25, "wave_scale_m": 14.0, "roughness": 0.04},
  sea: {"label": "بحر عميق", "shallow_color": "#2f7f8f", "deep_color": "#082a45", "absorption_depth_m": 4.0, "foam_amount": 1.0, "wave_height_m": 0.6, "wave_scale_m": 22.0, "roughness": 0.06},
  lake: {"label": "بحيرة جبلية", "shallow_color": "#4c9c8e", "deep_color": "#0d3b4a", "absorption_depth_m": 5.0, "foam_amount": 0.3, "wave_height_m": 0.08, "wave_scale_m": 9.0, "roughness": 0.03},
  river: {"label": "نهر عكر", "shallow_color": "#8a7a55", "deep_color": "#4d4430", "absorption_depth_m": 1.2, "foam_amount": 0.8, "wave_height_m": 0.12, "wave_scale_m": 6.0, "roughness": 0.08},
  swamp: {"label": "مستنقع", "shallow_color": "#6b7a3a", "deep_color": "#2b3517", "absorption_depth_m": 0.8, "foam_amount": 0.1, "wave_height_m": 0.04, "wave_scale_m": 5.0, "roughness": 0.12},
};
