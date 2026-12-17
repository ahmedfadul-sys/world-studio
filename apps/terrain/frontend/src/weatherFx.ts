import * as THREE from "three";
import type { Project, Weather } from "./types";

/** ثوابت مطابقة لـ backend/app/weather.py */
export const BASE_AMOUNT = { rain: 1500, snow: 900, sand: 700 } as const;
export const QUALITY_MULT = { low: 0.35, medium: 0.7, high: 1.0 } as const;
export const amount = (k: Weather["kind"], intensity: number, q: keyof typeof QUALITY_MULT) => Math.round(BASE_AMOUNT[k] * (0.25 + 0.75 * intensity) * QUALITY_MULT[q]);
const FALL = { rain: 17, snow: 1.6, sand: 0.2 } as const;

function disc(): THREE.Texture {
  const c = document.createElement("canvas"); c.width = c.height = 32;
  const g = c.getContext("2d")!; const gr = g.createRadialGradient(16, 16, 2, 16, 16, 15);
  gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = gr; g.fillRect(0, 0, 32, 32);
  return new THREE.CanvasTexture(c);
}

/** طقس المعاينة: مطر (خطوط) أو ثلج/رمل (نقاط) داخل صندوق حول الكاميرا، + سطح مبلل أو ثلجي على التضاريس (نفس فكرة Godot). */
export class WeatherFx {
  readonly group = new THREE.Group();
  private rain: THREE.LineSegments; private pts: THREE.Points;
  private st = new Float32Array(1500 * 3).map(() => Math.random());
  private tex = disc();
  private w: Weather | null = null; private wind = { dx: 1, dz: 0, s: 0.5 };
  private quality: keyof typeof QUALITY_MULT = "medium";
  private last = 0;
  private u = { uWet: { value: 0 }, uSnow: { value: 0 } };
  private mats = new Set<THREE.MeshStandardMaterial>();

  constructor() {
    this.group.name = "WeatherFx";
    const lg = new THREE.BufferGeometry(); lg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(1500 * 6), 3));
    this.rain = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ color: 0xb9c8d8, transparent: true, opacity: 0.55, depthWrite: false }));
    const pg = new THREE.BufferGeometry(); pg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(1500 * 3), 3));
    this.pts = new THREE.Points(pg, new THREE.PointsMaterial({ size: 0.4, map: this.tex, transparent: true, depthWrite: false, color: 0xffffff }));
    for (const o of [this.rain, this.pts]) { o.frustumCulled = false; o.visible = false; this.group.add(o); }
  }

  /** يُحقن في خامات التضاريس: تعتيم ولمعان عند البلل، وبياض على الأسطح المائلة للأعلى عند الثلج. */
  attach(world: THREE.Object3D) {
    this.mats.clear();
    world.traverse((o) => {
      const m = o as THREE.Mesh; if (!m.isMesh || !m.name.startsWith("Terrain")) return;
      (Array.isArray(m.material) ? m.material : [m.material]).forEach((mt) => { const sm = mt as THREE.MeshStandardMaterial; if (!this.mats.has(sm)) { this.patch(sm); this.mats.add(sm); } });
    });
  }
  private patch(mat: THREE.MeshStandardMaterial) {
    const u = this.u, prev = mat.onBeforeCompile;
    mat.onBeforeCompile = (sh, r) => {
      prev?.call(mat, sh, r);
      Object.assign(sh.uniforms, u);
      sh.fragmentShader = "uniform float uWet, uSnow;\n" + sh.fragmentShader
        .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\n  roughnessFactor *= (1.0 - 0.65 * uWet);")
        .replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n  { float up = smoothstep(0.78 - 0.5 * uSnow, 0.95 - 0.5 * uSnow, dot(normal, normalize((viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz)));\n    diffuseColor.rgb = mix(diffuseColor.rgb * (1.0 - 0.35 * uWet), vec3(0.93, 0.95, 1.0), up * (0.35 + 0.65 * uSnow) * step(0.001, uSnow)); }");
    };
    mat.customProgramCacheKey = () => (prevKey(mat) + "|tfweather");
    mat.needsUpdate = true;
  }

  set(w: Weather, p: Pick<Project, "wind" | "lighting">) {
    this.w = w; this.quality = p.lighting.quality;
    const a = (p.wind.direction_deg * Math.PI) / 180; this.wind = { dx: Math.sin(a), dz: -Math.cos(a), s: p.wind.enabled ? p.wind.strength : 0.1 };
    this.rain.visible = w.enabled && w.kind === "rain"; this.pts.visible = w.enabled && w.kind !== "rain";
    const m = this.pts.material as THREE.PointsMaterial;
    if (w.kind === "snow") { m.color.set(0xffffff); m.opacity = 0.9; } else { m.color.set(0xcfa968); m.opacity = 0.65; }
    this.u.uWet.value = w.enabled && w.wet_ground && w.kind === "rain" ? w.intensity : 0;
    this.u.uSnow.value = w.enabled && w.kind === "snow" ? w.snow_cover : 0;
  }

  /** center = موضع الكاميرا؛ span = أبعاد العالم (لتحجيم الصندوق ليظهر الطقس من مسافة المعاينة). */
  tick(now: number, center: THREE.Vector3, span: number, camDist: number) {
    const w = this.w; if (!w || !w.enabled) return;
    const dt = Math.min(0.1, Math.max(0, (now - this.last) / 1000)); this.last = now; if (dt === 0) return;
    const n = Math.min(1500, amount(w.kind, w.intensity, this.quality));
    const B = Math.min(span, Math.max(40, camDist * 0.8)), H = B * 0.6, sc = B / 46;           // مقياس: 1 في Godot (صندوق 46 م)
    const drift = (0.3 + this.wind.s * (w.kind === "rain" ? 2.5 : 4)) * sc;
    const fall = FALL[w.kind] * sc;
    const st = this.st;
    const target = (w.kind === "rain" ? this.rain.geometry : this.pts.geometry).attributes.position as THREE.BufferAttribute;
    (w.kind === "rain" ? this.rain.geometry : this.pts.geometry).setDrawRange(0, w.kind === "rain" ? n * 2 : n);
    for (let i = 0; i < n; i++) {
      const k = i * 3; let vx = this.wind.dx * drift, vz = this.wind.dz * drift;
      if (w.kind === "sand") { vx = this.wind.dx * (8 + 22 * this.wind.s) * sc; vz = this.wind.dz * (8 + 22 * this.wind.s) * sc; }
      if (w.kind !== "rain") { vx += Math.sin(now / 900 + i) * 0.6 * sc; vz += Math.cos(now / 1100 + i * 1.3) * 0.6 * sc; }
      st[k] = (st[k] + (vx * dt) / B + 1) % 1; st[k + 2] = (st[k + 2] + (vz * dt) / B + 1) % 1; st[k + 1] = (st[k + 1] - (fall * dt) / H + 1) % 1;
      const x = center.x + (st[k] - 0.5) * B, y = center.y + (w.kind === "sand" ? st[k + 1] * H * 0.35 : st[k + 1] * H - H * 0.4), z = center.z + (st[k + 2] - 0.5) * B;
      if (w.kind === "rain") { const L = 0.55 * sc; target.setXYZ(i * 2, x, y, z); target.setXYZ(i * 2 + 1, x + this.wind.dx * L * 0.15, y + L, z + this.wind.dz * L * 0.15); }
      else target.setXYZ(i, x, y, z);
    }
    target.needsUpdate = true;
    (this.pts.material as THREE.PointsMaterial).size = (w.kind === "snow" ? 0.18 : 0.26) * sc * 2;
  }

  dispose() { this.rain.geometry.dispose(); this.pts.geometry.dispose(); (this.rain.material as THREE.Material).dispose(); (this.pts.material as THREE.Material).dispose(); this.tex.dispose(); }
}

function prevKey(m: THREE.Material): string { return m.type; }
