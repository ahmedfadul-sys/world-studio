import * as THREE from "three";
import type { Wind } from "./types";

const LEAF_COLORS = [0xa86a2a, 0xc08a30, 0x7a8a2c, 0x8c5a22, 0xb5782f].map((c) => new THREE.Color(c));

function disc(): THREE.Texture {
  const c = document.createElement("canvas"); c.width = c.height = 32;
  const g = c.getContext("2d")!; const gr = g.createRadialGradient(16, 16, 2, 16, 16, 15);
  gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = gr; g.fillRect(0, 0, 32, 32);
  return new THREE.CanvasTexture(c);
}

/** غبار وأوراق متساقطة حول هدف المعاينة (مركز المدار): حد أقصى 400 جسيم لكل نوع؛ تُحسب على المعالج وتلتف داخل صندوق صغير فلا تكلّف شيئاً. */
export class WindFx {
  readonly group = new THREE.Group();
  private leaves: THREE.Points; private dust: THREE.Points;
  private lv: Float32Array; private dv: Float32Array;
  private tex = disc();
  private box = 60;
  private w: Wind | null = null;
  private last = 0;

  constructor() {
    this.group.name = "WindFx";
    const mk = (n: number, size: number, opacity: number, colored: boolean) => {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
      if (colored) {
        const col = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) { const c = LEAF_COLORS[i % LEAF_COLORS.length]; col.set([c.r, c.g, c.b], i * 3); }
        geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
      }
      const m = new THREE.PointsMaterial({ size, map: this.tex, transparent: true, opacity, depthWrite: false, vertexColors: colored, color: colored ? 0xffffff : 0xd8c9a8, sizeAttenuation: true });
      const p = new THREE.Points(geo, m); p.frustumCulled = false; this.group.add(p); return p;
    };
    this.leaves = mk(400, 0.35, 0.95, true); this.dust = mk(400, 0.5, 0.35, false);
    this.lv = new Float32Array(400 * 3).map(() => Math.random()); this.dv = new Float32Array(400 * 3).map(() => Math.random());
  }

  setWind(w: Wind) { this.w = w; this.leaves.visible = w.enabled && w.leaves; this.dust.visible = w.enabled && w.dust; }

  /** span = أبعاد العالم (لتقدير مقياس الصندوق)؛ center = مركز الصندوق (هدف الكاميرا). */
  tick(now: number, center: THREE.Vector3, span: number) {
    const w = this.w; if (!w || !w.enabled) return;
    const dt = Math.min(0.1, Math.max(0, (now - this.last) / 1000)); this.last = now; if (dt === 0) return;
    this.box = Math.min(80, Math.max(30, span / 40));
    const a = (w.direction_deg * Math.PI) / 180, dx = Math.sin(a), dz = -Math.cos(a);
    const v = 0.6 + w.strength * 5 + w.gust * Math.max(0, Math.sin(now / 2700)) * 3;
    this.run(this.leaves, this.lv, Math.min(400, w.leaves_amount), dt, dx * v, dz * v, -0.9, 1.2, now, center);
    this.run(this.dust, this.dv, Math.min(400, w.dust_amount), dt, dx * v * 0.35, dz * v * 0.35, -0.02, 0.2, now, center);
  }

  private run(p: THREE.Points, st: Float32Array, n: number, dt: number, vx: number, vz: number, vy: number, wob: number, now: number, c: THREE.Vector3) {
    const pos = p.geometry.attributes.position as THREE.BufferAttribute; const B = this.box, H = B * 0.35;
    p.geometry.setDrawRange(0, n);
    for (let i = 0; i < n; i++) {
      const k = i * 3;
      // st = إحداثيات الجسيم النسبية (0..1) داخل الصندوق؛ تلتف عند الخروج
      st[k] = (st[k] + (vx + Math.sin(now / 900 + i) * wob * 0.5) * dt / B + 1) % 1;
      st[k + 2] = (st[k + 2] + (vz + Math.cos(now / 1100 + i * 1.3) * wob * 0.5) * dt / B + 1) % 1;
      st[k + 1] = (st[k + 1] + (vy + Math.sin(now / 700 + i * 0.7) * wob * 0.3) * dt / H + 1) % 1;
      pos.setXYZ(i, c.x + (st[k] - 0.5) * B, c.y + st[k + 1] * H, c.z + (st[k + 2] - 0.5) * B);
    }
    pos.needsUpdate = true;
  }

  dispose() { this.leaves.geometry.dispose(); this.dust.geometry.dispose(); (this.leaves.material as THREE.Material).dispose(); (this.dust.material as THREE.Material).dispose(); this.tex.dispose(); }
}
