import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { packUrl, textureUrl } from "./api";
import { MARKER_COLOR, ZONE_COLOR, type Preview, type Stage } from "./types";

const b64 = (s: string) => { const bin = atob(s), u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u.buffer; };
const f32 = (s: string) => new Float32Array(b64(s));
const u32 = (s: string) => new Uint32Array(b64(s));

export interface ViewApi { fit(): void; top(): void; side(): void; shot(): Promise<Blob | null>; respawn(): void }
export type Mode = "orbit" | "run";
interface Props { preview: Preview | null; stage: Stage; selIndex: number; mode: Mode; apiRef: React.MutableRefObject<ViewApi | null>; onStats?: (s: string) => void }

const SKY_V = `varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`;
const SKY_F = `uniform vec3 uTop; uniform vec3 uHor; varying vec3 vD; void main(){ float h = clamp(vD.y,0.0,1.0); gl_FragColor = vec4(mix(uHor, uTop, pow(h,0.55)), 1.0); }`;

interface Run { s: number; lat: number; h: number; vh: number; speed: number; cam: "side" | "behind"; fall: boolean; keys: Set<string>; last: THREE.Vector3 }

function sampleAt(sm: Preview["samples"], s: number) {
  const ss = sm.s; let lo = 0, hi = ss.length - 1;
  s = Math.max(0, Math.min(ss[hi], s));
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (ss[m] <= s) lo = m; else hi = m; }
  const t = ss[hi] === ss[lo] ? 0 : (s - ss[lo]) / (ss[hi] - ss[lo]);
  const mix = (a: number[], b: number[]) => new THREE.Vector3(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t);
  return { pos: mix(sm.pos[lo], sm.pos[hi]), f: mix(sm.f[lo], sm.f[hi]).normalize(), u: mix(sm.u[lo], sm.u[hi]).normalize(), r: mix(sm.r[lo], sm.r[hi]).normalize(), w: sm.width[lo] + (sm.width[hi] - sm.width[lo]) * t, solid: sm.solid[lo] && sm.solid[hi] };
}

export default function Viewport3D({ preview, stage, selIndex, mode, apiRef, onStats }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const S = useRef<any>(null);
  const [hud, setHud] = useState("");

  useEffect(() => {
    const el = host.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
    renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.outputColorSpace = THREE.SRGBColorSpace;
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(55, 1, 0.3, 6000);
    camera.position.set(80, 60, 120);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true; controls.maxDistance = 3000;
    const hemi = new THREE.HemisphereLight(0xffffff, 0x556655, 0.8); scene.add(hemi);
    const sun = new THREE.DirectionalLight(0xffffff, 1.1); sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.15;
    scene.add(sun); scene.add(sun.target);
    const skyMat = new THREE.ShaderMaterial({ vertexShader: SKY_V, fragmentShader: SKY_F, side: THREE.BackSide, depthWrite: false, fog: false, uniforms: { uTop: { value: new THREE.Color() }, uHor: { value: new THREE.Color() } } });
    const sky = new THREE.Mesh(new THREE.SphereGeometry(4500, 24, 12), skyMat); scene.add(sky);
    const content = new THREE.Group(); scene.add(content);
    const player = new THREE.Group();
    const ball = new THREE.Mesh(new THREE.SphereGeometry(0.7, 20, 14), new THREE.MeshStandardMaterial({ color: 0x2f6df0, roughness: 0.35, metalness: 0.2 }));
    ball.castShadow = true; ball.position.y = 0.7; player.add(ball);
    const nose = new THREE.Mesh(new THREE.ConeGeometry(0.25, 0.7, 8), new THREE.MeshStandardMaterial({ color: 0xffd23f })); nose.rotation.z = -Math.PI / 2; nose.position.set(0.8, 0.7, 0); player.add(nose);
    player.visible = false; scene.add(player);
    const run: Run = { s: 0, lat: 0, h: 0, vh: 0, speed: 14, cam: "side", fall: false, keys: new Set(), last: new THREE.Vector3() };
    S.current = { renderer, scene, camera, controls, hemi, sun, skyMat, content, player, run, bbox: new THREE.Box3(new THREE.Vector3(-50, -5, -50), new THREE.Vector3(50, 30, 50)), mode: "orbit", preview: null, frames: 0, t0: performance.now(), fps: 0, sel: null as THREE.Object3D | null };

    const resize = () => { const w = el.clientWidth, h = el.clientHeight; renderer.setSize(w, h); camera.aspect = w / Math.max(1, h); camera.updateProjectionMatrix(); };
    const ro = new ResizeObserver(resize); ro.observe(el); resize();
    const kd = (e: KeyboardEvent) => { if (S.current.mode !== "run") return; if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "SELECT") return; run.keys.add(e.code); if (e.code === "Space" || e.code.startsWith("Arrow")) e.preventDefault(); if (e.code === "KeyV") run.cam = run.cam === "side" ? "behind" : "side"; if (e.code === "KeyR") respawn(); };
    const ku = (e: KeyboardEvent) => run.keys.delete(e.code);
    window.addEventListener("keydown", kd); window.addEventListener("keyup", ku);

    const respawn = () => { run.s = 0; run.lat = 0; run.h = 0; run.vh = 0; run.fall = false; };
    const fitBox = (dir: THREE.Vector3, up = new THREE.Vector3(0, 1, 0)) => {
      const b: THREE.Box3 = S.current.bbox, c = b.getCenter(new THREE.Vector3()), sz = b.getSize(new THREE.Vector3());
      const d = Math.max(sz.x, sz.y, sz.z, 30) * 1.15;
      camera.up.copy(up); camera.position.copy(c).addScaledVector(dir.normalize(), d); controls.target.copy(c); camera.lookAt(c); controls.update();
    };
    apiRef.current = {
      fit: () => fitBox(new THREE.Vector3(0.9, 0.7, 1)),
      top: () => fitBox(new THREE.Vector3(0, 1, 0.0001)),
      side: () => fitBox(new THREE.Vector3(0.05, 0.25, 1)),
      shot: () => new Promise((res) => { renderer.render(scene, camera); renderer.domElement.toBlob((b) => res(b), "image/png"); }),
      respawn,
    };

    let raf = 0, prev = performance.now();
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop);
      const dt = Math.min(0.05, (now - prev) / 1000); prev = now;
      const st = S.current;
      if (st.mode === "run" && st.preview) stepRun(dt);
      else controls.update();
      renderer.render(scene, camera);
      st.frames++;
      if (now - st.t0 > 700) {
        st.fps = Math.round(st.frames * 1000 / (now - st.t0)); st.frames = 0; st.t0 = now;
        const inf = renderer.info.render;
        const txt = `${st.fps} fps · ${(inf.triangles / 1000).toFixed(0)}k مثلث · ${inf.calls} رسمة`;
        setHud(txt); onStats?.(txt);
      }
    };
    const stepRun = (dt: number) => {
      const st = S.current, pv: Preview = st.preview, sm = pv.samples, k = run.keys;
      if (k.has("KeyW") || k.has("ArrowUp")) run.speed = Math.min(60, run.speed + 25 * dt);
      if (k.has("KeyS") || k.has("ArrowDown")) run.speed = Math.max(0, run.speed - 35 * dt);
      const p0 = sampleAt(sm, run.s);
      const slope = -p0.f.y;                                                     // نزول يسرّع قليلاً، صعود يبطّئ
      run.speed = Math.max(0, Math.min(70, run.speed + slope * 6 * dt));
      run.s += run.speed * dt;
      const L = sm.s[sm.s.length - 1];
      if (run.s >= L) { run.s = L; run.speed = 0; }
      const p = sampleAt(sm, run.s);
      const side = (k.has("KeyD") ? 1 : 0) - (k.has("KeyA") ? 1 : 0) + (k.has("ArrowRight") ? 1 : 0) - (k.has("ArrowLeft") ? 1 : 0);
      run.lat += side * 9 * dt;
      const onTrack = p.solid && Math.abs(run.lat) <= p.w / 2 - 0.2;
      if (k.has("Space") && !run.fall && run.h <= 0.01 && onTrack) run.vh = 11;
      run.vh -= 30 * dt; run.h += run.vh * dt;
      if (onTrack && run.h <= 0) { run.h = 0; run.vh = 0; run.fall = false; }
      else if (!onTrack && run.h <= 0 && !run.fall) { run.fall = true; }
      if (!onTrack) { if (run.h < 0) { run.fall = true; } } else if (run.h < 0) run.h = 0;
      if (run.h < -60) respawn();
      const q = sampleAt(sm, run.s);
      const pos = q.pos.clone().addScaledVector(q.r, run.lat).addScaledVector(q.u, run.h);
      st.player.position.copy(pos);
      const m = new THREE.Matrix4().makeBasis(q.f, q.u, q.r); st.player.quaternion.setFromRotationMatrix(m);
      const ball = st.player.children[0] as THREE.Mesh; ball.rotation.z -= run.speed * dt / 0.7;
      const want = run.cam === "side"
        ? pos.clone().addScaledVector(q.r, 22).addScaledVector(q.u, 6).addScaledVector(q.f, 4)
        : pos.clone().addScaledVector(q.f, -15).addScaledVector(q.u, 6.5);
      camera.up.copy(new THREE.Vector3(0, 1, 0));
      camera.position.lerp(want, 1 - Math.exp(-6 * dt));
      camera.lookAt(pos.clone().addScaledVector(q.f, 6));
      run.last.copy(pos);
      const d = sm.s.length;
      void d;
    };
    raf = requestAnimationFrame(loop);
    (window as any).__pf = localStorage.getItem("pf_debug") ? { S, apiRef } : undefined;
    return () => { cancelAnimationFrame(raf); ro.disconnect(); window.removeEventListener("keydown", kd); window.removeEventListener("keyup", ku); controls.dispose(); renderer.dispose(); el.removeChild(renderer.domElement); };
  }, []);

  // السماء والضباب والإضاءة
  useEffect(() => {
    const st = S.current; if (!st) return; const k = stage.sky;
    st.skyMat.uniforms.uTop.value.set(k.top); st.skyMat.uniforms.uHor.value.set(k.horizon);
    st.scene.fog = new THREE.FogExp2(new THREE.Color(k.fog_color), k.fog_density);
    st.hemi.color.set(k.horizon); st.hemi.groundColor.set(0x5b5040); st.hemi.intensity = 0.45 * k.ambient + 0.2;
    st.sun.color.set(k.sun_color); st.sun.intensity = k.sun_energy * 2.4;
    const az = (k.sun_azimuth_deg * Math.PI) / 180, el = (k.sun_elevation_deg * Math.PI) / 180;
    st.sunDir = new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el));
    placeSun(st);
  }, [stage.sky]);

  function placeSun(st: any) {
    if (!st.sunDir) return;
    const c = st.bbox.getCenter(new THREE.Vector3()), sz = st.bbox.getSize(new THREE.Vector3()), r = Math.max(sz.x, sz.z, 40) * 0.62 + 20;
    st.sun.target.position.copy(c); st.sun.position.copy(c).addScaledVector(st.sunDir, 600);
    const cam = st.sun.shadow.camera as THREE.OrthographicCamera; cam.left = -r; cam.right = r; cam.top = r; cam.bottom = -r; cam.near = 10; cam.far = 1500; cam.updateProjectionMatrix();
  }

  // محتوى المرحلة
  useEffect(() => {
    const st = S.current; if (!st || !preview) return;
    st.preview = preview;
    const g: THREE.Group = st.content;
    g.traverse((o: any) => { if (o.geometry) o.geometry.dispose(); if (o.material) { (Array.isArray(o.material) ? o.material : [o.material]).forEach((m: any) => { m.map?.dispose(); m.normalMap?.dispose(); m.roughnessMap?.dispose(); m.dispose(); }); } });
    g.clear();
    const loader = new THREE.TextureLoader();
    for (const m of preview.materials) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(f32(m.pos), 3)); geo.setAttribute("normal", new THREE.BufferAttribute(f32(m.normal), 3)); geo.setAttribute("uv", new THREE.BufferAttribute(f32(m.uv), 2));
      geo.setIndex(new THREE.BufferAttribute(u32(m.idx), 1));
      const tex = loader.load(textureUrl(m.meta.surface, m.meta.a, m.meta.b)); tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
      const sea = m.meta.part === "sea";
      const mat = new THREE.MeshStandardMaterial({ map: tex, roughness: m.meta.rough, metalness: m.meta.surface === "metal" ? 0.5 : 0, transparent: (m.meta.alpha ?? 1) < 1, opacity: m.meta.alpha ?? 1 });
      if (m.meta.pack) {                                  // خامة واقعية CC0: لون + Normal + خشونة (وإن لم تكن منزَّلة تبقى الإجرائية)
        const rep = (x: THREE.Texture, srgb: boolean) => { x.wrapS = x.wrapT = THREE.RepeatWrapping; x.anisotropy = 8; if (srgb) x.colorSpace = THREE.SRGBColorSpace; return x; };
        loader.load(packUrl(m.meta.pack, "albedo"), (x) => { mat.map = rep(x, true); mat.needsUpdate = true; }, undefined, () => { /* بلا خامة: نُبقي الإجرائية */ });
        loader.load(packUrl(m.meta.pack, "normal"), (x) => { mat.normalMap = rep(x, false); mat.needsUpdate = true; });
        loader.load(packUrl(m.meta.pack, "rough"), (x) => { mat.roughnessMap = rep(x, false); mat.roughness = 1; mat.needsUpdate = true; });
      }
      const mesh = new THREE.Mesh(geo, mat); mesh.castShadow = !sea && m.key !== "ground"; mesh.receiveShadow = true; g.add(mesh);
    }
    for (const d of preview.decor) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(f32(d.pos), 3)); geo.setAttribute("color", new THREE.BufferAttribute(f32(d.color), 3));
      geo.setIndex(new THREE.BufferAttribute(u32(d.idx), 1)); geo.computeVertexNormals();
      const mesh = new THREE.Mesh(geo, (d.kind === "cloud" ? new THREE.MeshBasicMaterial({ vertexColors: true, fog: true }) : new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: true, side: THREE.DoubleSide }))); mesh.receiveShadow = false; g.add(mesh);
    }
    for (const mk of preview.markers) {
      const col = MARKER_COLOR[mk.kind] ?? 0xffffff;
      const grp = new THREE.Group();
      const mat = new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.35, roughness: 0.5 });
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 4, 8), mat); pole.position.y = 2; grp.add(pole);
      const head = mk.kind === "ring" ? new THREE.Mesh(new THREE.TorusGeometry(0.9, 0.18, 8, 20), mat) : mk.kind === "spring" ? new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, 0.7, 12), mat) : new THREE.Mesh(new THREE.ConeGeometry(0.7, 1.2, 10), mat);
      head.position.y = mk.kind === "ring" ? 1.4 : mk.kind === "spring" ? 0.4 : 4.4; grp.add(head);
      const u = new THREE.Vector3(...mk.up), f = new THREE.Vector3(...mk.forward), r = new THREE.Vector3().crossVectors(f, u);
      grp.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(f, u, r)); grp.position.set(mk.pos[0], mk.pos[1], mk.pos[2]);
      g.add(grp);
    }
    for (const z of preview.zones ?? []) {                                          // مناطق اللعب: عنصر لكل موضع موزَّع
      const col = new THREE.Color(ZONE_COLOR[z.kind]); const mat = new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.4, roughness: 0.5 });
      for (const it of z.items) {
        const grp = new THREE.Group();
        const mesh = z.kind === "ring" ? new THREE.Mesh(new THREE.TorusGeometry(0.7, 0.16, 8, 18), mat)
          : z.kind === "enemy" ? new THREE.Mesh(new THREE.SphereGeometry(0.85, 14, 10), mat)
          : z.kind === "hazard" ? new THREE.Mesh(new THREE.ConeGeometry(0.6, 1.3, 6), mat)
          : z.kind === "spring" ? new THREE.Mesh(new THREE.CylinderGeometry(0.8, 0.8, 0.6, 12), mat)
          : z.kind === "item" ? new THREE.Mesh(new THREE.BoxGeometry(1.1, 1.1, 1.1), mat)
          : new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 4, 8), mat);
        mesh.position.y = z.kind === "ring" ? 0.9 : z.kind === "checkpoint" ? 2 : 0.8; if (z.kind === "ring") mesh.rotation.y = Math.PI / 2; grp.add(mesh);
        if (z.kind === "enemy" && it.patrol_m > 0) { const bar = new THREE.Mesh(new THREE.BoxGeometry(it.patrol_m, 0.05, 0.12), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.55 })); bar.position.y = 0.1; grp.add(bar); }
        const u = new THREE.Vector3(...(it.up as [number, number, number])), f = new THREE.Vector3(...(it.forward as [number, number, number])), r = new THREE.Vector3().crossVectors(f, u);
        grp.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(f, u, r)); grp.position.set(it.pos[0], it.pos[1], it.pos[2]); g.add(grp);
      }
    }
    const bb = preview.stats;
    st.bbox = new THREE.Box3(new THREE.Vector3(...bb.bbox_min).addScalar(-10), new THREE.Vector3(...bb.bbox_max).addScalar(10));
    placeSun(st);
    const diam = bb.bbox_max.reduce((a, m, i) => a + (m - bb.bbox_min[i]) ** 2, 0) ** 0.5;
    if (!st.fitted || diam > (st.fitDiam ?? 1) * 1.6 || diam < (st.fitDiam ?? 1) * 0.55) { st.fitted = true; st.fitDiam = Math.max(diam, 20); apiRef.current?.fit(); }
    if (preview.samples.pos.length) st.player.position.set(...(preview.samples.pos[0] as [number, number, number]));
  }, [preview]);

  // إبراز القطعة المحددة
  useEffect(() => {
    const st = S.current; if (!st) return;
    if (st.sel) { st.scene.remove(st.sel); st.sel.geometry.dispose(); st.sel = null; }
    if (!preview || selIndex < 0) return;
    const sm = preview.samples, pts: THREE.Vector3[] = [];
    for (let i = 0; i < sm.pos.length; i++) if (sm.piece[i] === selIndex) pts.push(new THREE.Vector3(...(sm.pos[i] as [number, number, number])).addScaledVector(new THREE.Vector3(...(sm.u[i] as [number, number, number])), 0.35));
    if (pts.length < 2) return;
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0xffe066, depthTest: false }));
    line.renderOrder = 10; st.scene.add(line); st.sel = line;
  }, [preview, selIndex]);

  useEffect(() => {
    const st = S.current; if (!st) return;
    st.mode = mode; st.player.visible = mode === "run"; st.controls.enabled = mode === "orbit";
    if (mode === "run") { st.run.s = 0; st.run.lat = 0; st.run.h = 0; st.run.vh = 0; st.run.speed = 14; st.run.fall = false; st.camera.up.set(0, 1, 0); }
    else { apiRef.current?.fit(); }
  }, [mode]);

  return <div className="vp" ref={host}><div className="hud">{hud}</div>{mode === "run" && <div className="keys">W/S سرعة · A/D جانباً · مسافة قفز · V الكاميرا · R إعادة</div>}</div>;
}
