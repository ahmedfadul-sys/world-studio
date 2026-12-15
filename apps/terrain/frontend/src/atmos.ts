import * as THREE from "three";
import { moodSkyGlsl } from "./api";
import type { MoodResolved } from "./types";

/** سماء المعاينة: قبة تُرسم بنفس دالة GLSL التي يستعملها شادر سماء Godot (تُجلب من الخلفية، فلا نسخة ثانية).
 *  الغيوم تنجرف مع اتجاه الرياح وقوتها؛ الضباب والإضاءة المحيطة تأتي من القيم المحسوبة نفسها. */
export class SkyFx {
  readonly dome = new THREE.Mesh<THREE.SphereGeometry, THREE.Material>(new THREE.SphereGeometry(1, 32, 16), new THREE.MeshBasicMaterial());
  private u: Record<string, { value: unknown }> = {
    zenith_col: { value: new THREE.Color() }, horizon_col: { value: new THREE.Color() }, ground_col: { value: new THREE.Color() }, sun_col: { value: new THREE.Color() },
    cloud_lit: { value: new THREE.Color() }, cloud_shade: { value: new THREE.Color() }, sun_dir: { value: new THREE.Vector3(0, 1, 0) }, wind_dir: { value: new THREE.Vector2(1, 0) },
    wind_strength: { value: 0.5 }, sun_vis: { value: 1 }, cloud_cover: { value: 0.3 }, cloud_speed: { value: 1 }, stars: { value: 0 }, haze: { value: 0.3 }, uTime: { value: 0 },
  };
  private ready = false;
  private onReady: (() => void) | null = null;

  constructor() {
    this.dome.frustumCulled = false; this.dome.renderOrder = -10; this.dome.visible = false;
    void moodSkyGlsl().then((g) => {
      const mat = new THREE.ShaderMaterial({
        uniforms: this.u, side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false, toneMapped: true,
        vertexShader: "varying vec3 vDir;\nvoid main() { vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: `precision highp float;\nvarying vec3 vDir;\nuniform float uTime;\n${g.uniforms}\n${g.fn}\n` +
          `void main() { gl_FragColor = vec4(tf_sky(normalize(vDir), uTime, 5), 1.0);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}`,
      });
      this.dome.material.dispose(); this.dome.material = mat; this.ready = true; this.onReady?.();
    }).catch(() => undefined);
  }

  /** يُنفَّذ عند تجهيز الشادر (قد يصل بعد أول ضبط). */
  whenReady(fn: () => void) { if (this.ready) fn(); else this.onReady = fn; }

  set(r: MoodResolved) {
    const u = this.u, c = (k: string, hex: string) => (u[k].value as THREE.Color).set(hex);
    c("zenith_col", r.zenith); c("horizon_col", r.horizon); c("ground_col", r.ground); c("sun_col", r.sun_color); c("cloud_lit", r.cloud_lit); c("cloud_shade", r.cloud_shade);
    (u.sun_dir.value as THREE.Vector3).set(r.sun_dir[0], r.sun_dir[1], r.sun_dir[2]);
    (u.wind_dir.value as THREE.Vector2).set(r.wind_dir[0], r.wind_dir[1]);
    u.wind_strength.value = r.wind_strength; u.sun_vis.value = r.sun_visible; u.cloud_cover.value = r.cloud_cover; u.cloud_speed.value = r.cloud_speed; u.stars.value = r.stars; u.haze.value = r.haze;
  }

  tick(t: number, camera: THREE.Camera) {
    this.u.uTime.value = t;
    this.dome.position.copy(camera.position);
    const far = (camera as THREE.PerspectiveCamera).far || 1000;
    this.dome.scale.setScalar(far * 0.9);
  }

  dispose() { this.dome.geometry.dispose(); (this.dome.material as THREE.Material).dispose(); }
}
