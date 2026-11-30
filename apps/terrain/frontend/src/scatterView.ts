import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { modelFileUrl, type ScatterPreviewSpecies } from "./api";
import type { Wind } from "./types";

/** مسافات التبديل بين مستويات التفاصيل (متر) وأقصى مدى للرسم، حسب نوع العنصر. فوق المدى الأخير لا يُرسم شيء. */
export const LOD_RANGES: Record<string, [number, number, number]> = {
  tree: [70, 200, 520], rock: [45, 130, 320], bush: [30, 80, 180], grass: [12, 35, 80], prop: [40, 120, 300],
};

/** (ارتفاع مرجعي م، معامل الاهتزاز): مطابق لـ backend/app/wind.py وشادر Godot. */
export const WIND_KIND: Record<string, [number, number]> = { tree: [10, 0.05], bush: [1.5, 0.12], grass: [0.6, 0.35] };
const WIND_GLSL = `
#ifdef USE_INSTANCING
{
  vec3 ip = vec3(instanceMatrix[3]);
  float h = max(transformed.y, 0.0) / uRef;
  float ph = ip.x * 0.13 + ip.z * 0.11;
  float t = uTime * uSpeed;
  float s = uStrength * (0.55 + 0.45 * sin(t + ph)) + uGust * 0.8 * max(0.0, sin(t * 0.37 + ph * 0.2)) + 0.12 * uStrength * sin(t * 2.3 + ph * 1.7);
  vec3 d = vec3(uDir.x, 0.0, uDir.y) * h * h * uRef * uAmp * s;
  mat3 R = mat3(instanceMatrix);
  transformed += (transpose(R) * d) / dot(R[0], R[0]);
}
#endif
`;
interface Part { mesh: THREE.InstancedMesh; lod: number }
interface Group { sp: ScatterPreviewSpecies; data: Float32Array; parts: Part[]; n: number; ranges: [number, number, number] }

const dummy = new THREE.Object3D();

/** عرض النثر بالنسخ المتعددة (InstancedMesh): ثلاث مستويات تفاصيل لكل نوع وحدّ مدى الرسم؛ ما بعده لا يكلّف شيئاً. */
export class ScatterView {
  readonly group = new THREE.Group();
  private groups: Group[] = [];
  private exag = 1;
  private lastCam = new THREE.Vector3(NaN, 0, 0);
  private lastExag = NaN;
  private lastT = 0;
  private forced = true;
  private range = 1;
  drawn = 0;
  total = 0;
  private cache = new Map<string, Promise<THREE.BufferGeometry[][] | null>>();
  private owned: { geo: THREE.BufferGeometry; mats: THREE.Material[] }[] = [];
  private shared: THREE.Object3D[] = [];
  private wu = { uTime: { value: 0 }, uDir: { value: new THREE.Vector2(0, 0) }, uStrength: { value: 0 }, uGust: { value: 0 }, uSpeed: { value: 1 } };
  private patched = new Map<THREE.Material, { kind: string; uRef: { value: number }; uAmp: { value: number } }>();
  private wind: Wind | null = null;

  constructor() { this.group.name = "Scatter"; }

  private async loadModel(id: string, quality: string): Promise<{ lods: { geo: THREE.BufferGeometry; mat: THREE.Material }[][] } | null> {
    try {
      const r = await fetch(modelFileUrl(id, quality));
      if (!r.ok) return null;
      const gltf = await new GLTFLoader().parseAsync(await r.arrayBuffer(), "");
      gltf.scene.updateMatrixWorld(true);
      this.shared.push(gltf.scene);
      const lods: { geo: THREE.BufferGeometry; mat: THREE.Material }[][] = [[], [], []];
      gltf.scene.traverse((n) => {
        const m = n as THREE.Mesh;
        if (!m.isMesh) return;
        let k = -1; let p: THREE.Object3D | null = m;
        while (p && k < 0) { const mt = /^lod([0-2])/i.exec(p.name); if (mt) k = Number(mt[1]); p = p.parent; }
        if (k < 0) k = 0;
        const g = m.geometry.clone(); g.applyMatrix4(m.matrixWorld);
        lods[k].push({ geo: g, mat: m.material as THREE.Material });
      });
      return lods[0].length ? { lods } : null;
    } catch { return null; }
  }

  private fallback(kind: string): THREE.BufferGeometry {
    if (kind === "tree") { const g = new THREE.ConeGeometry(2.2, 9, 7); g.translate(0, 4.5, 0); return g; }
    if (kind === "rock") { const g = new THREE.DodecahedronGeometry(0.9, 0); g.translate(0, 0.5, 0); return g; }
    if (kind === "bush") { const g = new THREE.IcosahedronGeometry(0.7, 0); g.translate(0, 0.5, 0); return g; }
    const g = new THREE.ConeGeometry(0.25, 0.6, 4); g.translate(0, 0.3, 0); return g;
  }

  async build(species: ScatterPreviewSpecies[], quality: string, exag: number, shadows: boolean, isCancelled: () => boolean) {
    this.exag = exag;
    const models = new Map<string, Awaited<ReturnType<ScatterView["loadModel"]>>>();
    for (const sp of species) if (sp.model && !models.has(sp.model)) models.set(sp.model, await this.loadModel(sp.model, quality));
    if (isCancelled()) return;
    const FALL_COLOR: Record<string, number> = { tree: 0x3f6b35, rock: 0x7d7a74, bush: 0x587a3c, grass: 0x7da34a, prop: 0x998877 };
    for (const sp of species) {
      if (!sp.count || !sp.data_b64) continue;
      const bin = atob(sp.data_b64); const u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      const data = new Float32Array(u8.buffer); const n = data.length / 5;
      const mod = sp.model ? models.get(sp.model) : null;
      const parts: Part[] = [];
      const lods = mod ? mod.lods : [[{ geo: this.fallback(sp.kind), mat: new THREE.MeshStandardMaterial({ color: FALL_COLOR[sp.kind] ?? 0x778877, roughness: 0.9, flatShading: true }) }]];
      lods.forEach((list, k) => {
        for (const { geo, mat } of list) {
          const im = new THREE.InstancedMesh(geo, mat, n);
          im.count = 0; im.frustumCulled = false; im.castShadow = shadows && k === 0; im.receiveShadow = k === 0;
          im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
          this.patch(mat, sp.kind);
          this.group.add(im); parts.push({ mesh: im, lod: k });
          this.owned.push({ geo, mats: mod ? [] : [mat] });
        }
      });
      this.groups.push({ sp, data, parts, n, ranges: LOD_RANGES[sp.kind] ?? LOD_RANGES.tree });
      this.total += n;
    }
    this.forced = true;
    if (this.wind) this.setWind(this.wind);
  }

  private patch(mat: THREE.Material, kind: string) {
    const k = WIND_KIND[kind];
    if (!k || this.patched.has(mat)) return;
    const rec = { kind, uRef: { value: k[0] }, uAmp: { value: k[1] } };
    this.patched.set(mat, rec);
    const wu = this.wu;
    mat.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, wu, { uRef: rec.uRef, uAmp: rec.uAmp });
      sh.vertexShader = "uniform float uTime, uStrength, uGust, uSpeed, uRef, uAmp; uniform vec2 uDir;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n" + WIND_GLSL);
    };
    mat.customProgramCacheKey = () => "tfwind";
    mat.needsUpdate = true;
  }

  /** إعدادات الرياح الحية (اتجاه = نحو؛ شرق = sin، شمال = cos، وفي three: z = −شمال). */
  setWind(w: Wind) {
    this.wind = w;
    const a = (w.direction_deg * Math.PI) / 180, on = w.enabled ? 1 : 0;
    this.wu.uDir.value.set(Math.sin(a), -Math.cos(a));
    this.wu.uStrength.value = w.strength * on; this.wu.uGust.value = w.gust * on; this.wu.uSpeed.value = w.speed;
    const mul: Record<string, number> = { tree: w.tree_sway, bush: w.bush_sway, grass: w.grass_sway };
    this.patched.forEach((r) => { r.uAmp.value = WIND_KIND[r.kind][1] * (mul[r.kind] ?? 1); });
  }
  setTime(sec: number) { this.wu.uTime.value = sec; }

  setExag(e: number) { this.exag = e; this.forced = true; }
  setRange(r: number) { this.range = r; this.forced = true; }
  setVisible(v: boolean) { this.group.visible = v; }

  /** يُستدعى كل إطار: يعيد توزيع النسخ على المستويات فقط إذا تحرّكت الكاميرا أكثر من ~2م (حدّ 4 مرات بالثانية). */
  tick(camera: THREE.Camera, now: number) {
    if (!this.groups.length || !this.group.visible) return;
    if (!this.forced && now - this.lastT < 250) return;
    const cp = camera.position;
    if (!this.forced && this.lastExag === this.exag && cp.distanceToSquared(this.lastCam) < 4) return;
    this.lastT = now; this.lastCam.copy(cp); this.lastExag = this.exag; this.forced = false;
    const fwd = new THREE.Vector3(); camera.getWorldDirection(fwd);
    const e = this.exag; let drawn = 0;
    for (const g of this.groups) {
      const r = g.ranges.map((v) => v * this.range) as [number, number, number];
      const cnt = [0, 0, 0]; const maxLod = Math.max(...g.parts.map((p) => p.lod));
      const d = g.data;
      for (let i = 0; i < g.n; i++) {
        const o = i * 5; const x = d[o], y = d[o + 2] * e, z = -d[o + 1];
        const dx = x - cp.x, dy = y - cp.y, dz = z - cp.z;
        const d2 = dx * dx + dy * dy + dz * dz;
        if (d2 > r[2] * r[2]) continue;
        const dist = Math.sqrt(d2);
        if (dist > 20 && dx * fwd.x + dy * fwd.y + dz * fwd.z < -dist * 0.35) continue;      // خلف الكاميرا بوضوح
        let k = dist < r[0] ? 0 : dist < r[1] ? 1 : 2;
        if (k > maxLod) k = maxLod;
        dummy.position.set(x, y, z); dummy.rotation.set(0, d[o + 3], 0); dummy.scale.setScalar(d[o + 4]); dummy.updateMatrix();
        for (const p of g.parts) if (p.lod === k) p.mesh.setMatrixAt(cnt[k], dummy.matrix);
        cnt[k]++; drawn++;
      }
      for (const p of g.parts) { p.mesh.count = cnt[p.lod]; p.mesh.instanceMatrix.needsUpdate = true; }
    }
    this.drawn = drawn;
  }

  dispose() {
    for (const g of this.groups) for (const p of g.parts) p.mesh.dispose();
    for (const o of this.owned) { o.geo.dispose(); o.mats.forEach((m) => m.dispose()); }
    for (const s of this.shared) s.traverse((n) => {
      const m = n as THREE.Mesh; if (!m.isMesh) return;
      (Array.isArray(m.material) ? m.material : [m.material]).forEach((mt) => {
        for (const v of Object.values(mt as unknown as Record<string, unknown>)) if (v instanceof THREE.Texture) v.dispose();
        mt.dispose();
      });
    });
    this.patched.clear(); this.group.clear(); this.groups = []; this.owned = []; this.shared = []; this.total = this.drawn = 0;
  }
}
