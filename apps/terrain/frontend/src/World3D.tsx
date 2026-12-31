import { applyTerrainPbr } from "./pbrPreview";
import { useCallback, useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { HDRLoader } from "three/examples/jsm/loaders/HDRLoader.js";
import { hdriFetch, hdriFileUrl, moodResolve, moodTable, previewGlb, scatterPreview, type HdriRecord } from "./api";
import { ScatterView } from "./scatterView";
import { WindFx } from "./windFx";
import { WaterFx } from "./water";
import { SkyFx } from "./atmos";
import type { MoodResolved } from "./types";
import { WeatherFx } from "./weatherFx";
import { AmbienceFx } from "./ambience";
import { atHour, type CycleTable } from "./cycle";
import type { Project } from "./types";

interface Scene3D {
  renderer: THREE.WebGLRenderer; scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls; sun: THREE.DirectionalLight; hemi: THREE.HemisphereLight; env: THREE.Texture | null; bg: THREE.Texture | null;
  world: THREE.Group | null; pbrOff: (() => void) | null; markers: THREE.Group; terrain: THREE.Mesh | null; center: THREE.Vector3; span: number; scatter: ScatterView | null; fx: WindFx; water: WaterFx; sky: SkyFx; weather: WeatherFx;
}

function disposeTree(o: THREE.Object3D) {
  o.traverse((n) => {
    const m = n as THREE.Mesh;
    if (m.geometry) m.geometry.dispose();
    const mats = Array.isArray(m.material) ? m.material : m.material ? [m.material] : [];
    for (const mt of mats) {
      for (const v of Object.values(mt as unknown as Record<string, unknown>)) if (v instanceof THREE.Texture) v.dispose();
      mt.dispose();
    }
  });
}

/** نافذة معاينة العالم ثلاثياً: تعرض نفس ملف GLB الذي سيُصدَّر (بدقة أخفّ) فما تراه هو ما تحصل عليه. */
export default function World3D({ project, onClose }: { project: Project; onClose: () => void }) {
  const host = useRef<HTMLDivElement>(null);
  const S = useRef<Scene3D | null>(null);
  const loaded = useRef<Project | null>(null);
  const keyOf = (p: Project) => JSON.stringify({ ...p, wind: null, water: null, lighting: p.lighting.quality, mood: null, weather: null });        // الرياح والإضاءة تُطبَّق حيّاً دون إعادة بناء المعاينة
  const abort = useRef<AbortController | null>(null);
  const [res, setRes] = useState(257);
  const [tex, setTex] = useState(1024);
  const [exag, setExag] = useState(1);
  const [az, setAz] = useState(135);
  const [el, setEl] = useState(40);
  const [sea, setSea] = useState(true);
  const projRef = useRef(project); projRef.current = project;
  const dayRef = useRef(1);
  const flashRef = useRef(0);
  const ambRef = useRef<AmbienceFx | null>(null);
  const [sound, setSound] = useState(false);
  const cycleTimer = useRef<number | null>(null);
  const [wire, setWire] = useState(false);
  const [marks, setMarks] = useState(true);
  const [plants, setPlants] = useState(true);
  const [plantInfo, setPlantInfo] = useState<string>("");
  const [reach, setReach] = useState(1);
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "error">("idle");
  const [msg, setMsg] = useState<string | null>(null);
  const [info, setInfo] = useState<{ vertices: number; triangles: number } | null>(null);
  const [hover, setHover] = useState<string>("");
  const [stale, setStale] = useState(false);
  const exagRef = useRef(1), plantsRef = useRef(true), reachRef = useRef(1);
  const windRef = useRef(project.wind); windRef.current = project.wind;
  const waterRef = useRef(project.water); waterRef.current = project.water;
  const weatherRef = useRef(project.weather); weatherRef.current = project.weather;
  const lightRef = useRef(project.lighting); lightRef.current = project.lighting;
  exagRef.current = exag; plantsRef.current = plants; reachRef.current = reach;

  const placeSun = useCallback(() => {
    const s = S.current; if (!s) return;
    const a = (az * Math.PI) / 180, e = (el * Math.PI) / 180, r = s.span * 2;
    s.sun.position.set(s.center.x + r * Math.cos(e) * Math.sin(a), s.center.y + r * Math.sin(e), s.center.z - r * Math.cos(e) * Math.cos(a));
    s.sun.target.position.copy(s.center); s.sun.target.updateMatrixWorld();
  }, [az, el]);

  // ── إنشاء المشهد مرة واحدة ──
  useEffect(() => {
    const el0 = host.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el0.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x9ec7ee);
    const camera = new THREE.PerspectiveCamera(50, 1, 1, 1000);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true; controls.maxPolarAngle = Math.PI / 2 - 0.02;
    const hemi = new THREE.HemisphereLight(0xdbeaff, 0x5a5040, 0.5);
    scene.add(hemi);
    renderer.toneMapping = THREE.AgXToneMapping;
    const sun = new THREE.DirectionalLight(0xfff2dd, 2.2);
    scene.add(sun, sun.target);
    const markers = new THREE.Group(); scene.add(markers);
    const fx = new WindFx(); scene.add(fx.group); fx.setWind(windRef.current);
    S.current = { renderer, scene, camera, controls, sun, hemi, env: null, bg: null, world: null, pbrOff: null, markers, terrain: null, center: new THREE.Vector3(), span: 1000, scatter: null, fx, water: new WaterFx(), sky: new SkyFx(), weather: new WeatherFx() };
    scene.add(S.current.sky.dome, S.current.weather.group);
    try { if (localStorage.getItem("tf_debug")) (window as unknown as { __tf3d: unknown }).__tf3d = S.current; } catch { /* بلا تخزين */ }
    const fit = () => {
      const w = el0.clientWidth || 800, h = el0.clientHeight || 500;
      renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix();
    };
    fit();
    const ro = new ResizeObserver(fit); ro.observe(el0);
    renderer.setAnimationLoop((t) => { controls.update(); const st = S.current; if (st) { st.scatter?.setTime(t / 1000); st.scatter?.tick(camera, t); st.fx.tick(t, controls.target, st.span); st.water.tick(t / 1000); st.sky.tick(t / 1000, camera); st.weather.tick(t, camera.position, st.span, camera.position.distanceTo(controls.target));
      if (flashRef.current > 0.01) { const f = flashRef.current; st.hemi.intensity += 2.5 * f * f; flashRef.current *= 0.86; if (Math.random() < 0.08) flashRef.current = 1; } } renderer.render(scene, camera); });
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("keydown", key); ro.disconnect(); abort.current?.abort();
      renderer.setAnimationLoop(null); controls.dispose(); S.current?.env?.dispose(); S.current?.bg?.dispose();
      if (S.current?.world) disposeTree(S.current.world);
      if (S.current?.scatter) { S.current.scatter.dispose(); }
      S.current?.fx.dispose(); S.current?.sky.dispose(); S.current?.weather.dispose();
      disposeTree(markers); renderer.dispose(); renderer.domElement.remove(); S.current = null;
    };
  }, []); // eslint-disable-line

  // ── النباتات والصخور (نسخ متعددة + مستويات تفاصيل) ──
  const loadScatter = async (s: Scene3D, snap: Project, ac: AbortController) => {
    if (s.scatter) { s.scene.remove(s.scatter.group); s.scatter.dispose(); s.scatter = null; }
    setPlantInfo("");
    if (!snap.scatter.enabled || !snap.scatter.species.length) return;
    try {
      const r = await scatterPreview(snap, ac.signal);
      if (ac.signal.aborted || S.current !== s) return;
      const v = new ScatterView(); v.setWind(windRef.current);
      await v.build(r.species, snap.lighting.quality, exagRef.current, snap.lighting.quality !== "low", () => ac.signal.aborted || S.current !== s);
      if (ac.signal.aborted || S.current !== s) { v.dispose(); return; }
      v.setRange(reachRef.current); v.setVisible(plantsRef.current);
      s.scene.add(v.group); s.scatter = v;
      setPlantInfo(`${v.total.toLocaleString()} نسخة`);
    } catch { /* المعاينة تعمل بدون النباتات */ }
  };

  // ── تحميل/تحديث المعاينة ──
  const load = useCallback(async (first = false) => {
    const s = S.current; if (!s) return;
    abort.current?.abort(); const ac = new AbortController(); abort.current = ac;
    setStatus("loading"); setMsg(null);
    const snap = project;
    try {
      const r = await previewGlb(snap, res, tex, ac.signal);
      const gltf = await new GLTFLoader().parseAsync(r.data, "");
      if (ac.signal.aborted || S.current !== s) { disposeTree(gltf.scene); return; }
      if (s.world) { s.scene.remove(s.world); disposeTree(s.world); }
      disposeTree(s.markers); s.markers.clear();
      const world = gltf.scene as unknown as THREE.Group;
      s.world = world; s.scene.add(world); s.water.attach(world); s.weather.attach(world); s.weather.set(weatherRef.current, { wind: windRef.current, lighting: lightRef.current }); s.water.set(waterRef.current, windRef.current);
      const maxAniso = s.renderer.capabilities.getMaxAnisotropy();
      let terrain: THREE.Mesh | null = null;
      world.traverse((n) => {
        const m = n as THREE.Mesh;
        if (m.isMesh && m.name.startsWith("Terrain")) { terrain = m; const mt = m.material as THREE.MeshStandardMaterial; if (mt.map) mt.map.anisotropy = maxAniso; }
      });
      s.terrain = terrain;
      s.pbrOff?.(); s.pbrOff = null;
      if (terrain && r.pbrKey) applyTerrainPbr(terrain, r.pbrKey, maxAniso, ac.signal).then((off) => { if (S.current === s && s.terrain === terrain) s.pbrOff = off; else off?.(); }).catch(() => undefined);   // فشلها يُبقي الصورة المخبوزة
      const box = new THREE.Box3().setFromObject(world), size = box.getSize(new THREE.Vector3());
      s.span = Math.max(size.x, size.z, 1); box.getCenter(s.center);
      // علامات المنشآت ونقاط الاهتمام (العقد الفارغة في الملف) كمخاريط ملوّنة بحجم يتناسب مع العالم
      const mk = world.getObjectByName("Markers");
      const cone = new THREE.ConeGeometry(s.span / 260, s.span / 90, 10);
      mk?.children.forEach((c) => {
        const extras = (c.userData ?? {}) as { type?: string };
        const m = new THREE.Mesh(cone, new THREE.MeshStandardMaterial({ color: extras.type === "poi" ? 0xff4fa3 : 0xffa11f }));
        const p = new THREE.Vector3(); c.getWorldPosition(p);
        m.userData.base = p.clone(); m.position.copy(p).setY(p.y * exag + s.span / 180); m.rotation.x = Math.PI; s.markers.add(m);
      });
      if (mk) mk.visible = false;
      if (first || !loaded.current) {
        s.camera.near = s.span / 4000; s.camera.far = s.span * 30; s.camera.updateProjectionMatrix();
        s.controls.minDistance = s.span / 300; s.controls.maxDistance = s.span * 6;
        s.camera.position.set(s.center.x + s.span * 0.75, s.center.y + s.span * 0.65, s.center.z + s.span * 0.95);
        s.controls.target.copy(s.center); s.controls.update();
      }
      void loadScatter(s, snap, ac);
      loaded.current = snap; setStale(false); setInfo({ vertices: r.vertices, triangles: r.triangles }); setStatus("ready");
    } catch (e) {
      if (ac.signal.aborted) return;
      setStatus("error"); setMsg(String((e as Error).message));
    }
  }, [project, res, tex]); // eslint-disable-line

  useEffect(() => { void load(true); }, [res, tex]); // eslint-disable-line
  useEffect(() => { setStale(!!loaded.current && keyOf(loaded.current) !== keyOf(project)); }, [project]);
  useEffect(() => { // تحديث تلقائي بعد توقف التعديل: الخامات الجديدة تظهر دون ضغط «تحديث»
    if (!loaded.current || keyOf(loaded.current) === keyOf(project)) return;
    const h = setTimeout(() => { void load(false); }, 1200);
    return () => clearTimeout(h);
  }, [project]); // eslint-disable-line

  // ── تأثير الضوابط على المشهد ──
  useEffect(() => {
    const s = S.current; if (!s?.world) return;
    s.world.scale.y = exag; s.world.updateMatrixWorld(true);
    s.markers.children.forEach((m) => { const b = m.userData.base as THREE.Vector3; m.position.set(b.x, b.y * exag + s.span / 180, b.z); });
  }, [exag, status]);
  useEffect(() => { S.current?.scatter?.setExag(exag); }, [exag]);
  useEffect(() => { S.current?.water.set(project.water, project.wind); }, [project.water, project.wind, plantInfo]);
  useEffect(() => {          // أصوات الطبيعة (بعد ضغطة المستخدم) + وميض البرق
    if (!sound || !project.ambience.enabled) { ambRef.current?.stop(); ambRef.current = null; return; }
    const a = new AmbienceFx(); ambRef.current = a; void a.start();
    a.onFlash = () => { flashRef.current = 1; };
    const h = window.setInterval(() => a.update(projRef.current, projRef.current.mood.enabled ? dayRef.current : 1), 250);
    return () => { clearInterval(h); a.stop(); };
  }, [sound, project.ambience.enabled]); // eslint-disable-line
  useEffect(() => { S.current?.weather.set(project.weather, project); }, [project.weather, project.wind, project.lighting.quality, plantInfo, status]); // eslint-disable-line
  useEffect(() => { S.current?.scatter?.setWind(project.wind); S.current?.fx.setWind(project.wind); }, [project.wind, plantInfo]);
  useEffect(() => { S.current?.scatter?.setVisible(plants); }, [plants, plantInfo]);
  useEffect(() => { S.current?.scatter?.setRange(reach); }, [reach, plantInfo]);
  useEffect(() => { const s = S.current; if (!s?.world) return; for (const n of ["Sea", "Lakes", "Rivers"]) { const o = s.world.getObjectByName(n); if (o) o.visible = sea; } }, [sea, status]);
  useEffect(() => { const s = S.current; if (s?.terrain) (s.terrain.material as THREE.MeshStandardMaterial).wireframe = wire; }, [wire, status]);
  useEffect(() => { const s = S.current; if (s) s.markers.visible = marks; }, [marks, status]);
  useEffect(() => { placeSun(); }, [placeSun, status]);

  // ── الإضاءة: سماء HDRI + Tonemap + جودة (نفس إعدادات التصدير إلى Godot) ──
  const L = project.lighting, mood = project.mood;
  const [sky, setSky] = useState<HdriRecord | null>(null);
  const lightKey = `${L.hdri}|${L.quality}`;
  useEffect(() => {          // تحميل السماء (1K للمعاينة دائماً: خفيفة على الذاكرة)
    const s = S.current; if (!s) return;
    let ok = true;
    const drop = () => { s.env?.dispose(); s.bg?.dispose(); s.env = null; s.bg = null; s.scene.environment = null; s.scene.background = new THREE.Color(0x9ec7ee); };
    if (mood.enabled) { drop(); setSky(null); return; }            // الأجواء الإجرائية تحلّ محل HDRI
    if (!L.hdri) { drop(); setSky(null); s.hemi.intensity = 0.5; return; }
    (async () => {
      try {
        const rec = await hdriFetch(L.hdri!, "1k");
        const tex = await new HDRLoader().loadAsync(hdriFileUrl(L.hdri!, "1k"));
        if (!ok || S.current !== s) { tex.dispose(); return; }
        tex.mapping = THREE.EquirectangularReflectionMapping;
        const pm = new THREE.PMREMGenerator(s.renderer); const rt = pm.fromEquirectangular(tex); pm.dispose();
        s.env?.dispose(); s.bg?.dispose();
        s.env = rt.texture; s.bg = tex; s.scene.environment = rt.texture; s.scene.background = tex; s.hemi.intensity = 0;
        setSky(rec);
      } catch { if (ok) { drop(); setSky(null); } }
    })();
    return () => { ok = false; };
  }, [L.hdri, mood.enabled]); // eslint-disable-line
  useEffect(() => {          // تعريض، قوة السماء والدوران (يطابق Godot: sky_rotation = θ)
    const s = S.current; if (!s) return;
    s.renderer.toneMappingExposure = 2 ** L.exposure;
    if (mood.enabled) return;            // الأجواء تضبط الشمس والبيئة بنفسها (التأثير التالي)
    s.scene.environmentIntensity = L.ambient_energy; s.scene.backgroundIntensity = L.sky_energy;
    const rot = (L.hdri_rotation_deg * Math.PI) / 180 - Math.PI / 2;      // مُتحقَّق: اختلاف تخطيط equirect بين three.js وGodot ربع دورة؛ دوران +θ ينقل الشمس من سمت a إلى a-θ
    s.scene.environmentRotation.set(0, rot, 0); s.scene.backgroundRotation.set(0, rot, 0);
    s.sun.intensity = L.sun_energy * (sky && L.hdri && !sky.has_sun ? 0.8 : 2.2);
    if (sky && L.hdri && L.sun_from_hdri) { setAz((sky.sun_azimuth - L.hdri_rotation_deg + 360) % 360); setEl(Math.max(5, sky.sun_elevation)); }
  }, [L.exposure, L.sky_energy, L.ambient_energy, L.sun_energy, L.hdri_rotation_deg, L.sun_from_hdri, L.hdri, sky, mood.enabled]); // eslint-disable-line

  // ── الأجواء الإجرائية: سماء وغيوم وضباب وشمس من وقت اليوم (القيم من الخلفية، نفسها المصدَّرة إلى Godot) ──
  const applyMood = (r: MoodResolved) => {
    const s = S.current; if (!s) return;
    dayRef.current = r.day_factor;
    s.sky.set(r); s.sky.dome.visible = true; s.scene.background = new THREE.Color(r.horizon); s.scene.environment = null;
    s.env?.dispose(); s.bg?.dispose(); s.env = null; s.bg = null;
    const Lx = projRef.current.lighting;
    s.hemi.color.set(r.ambient_color); s.hemi.groundColor.set(r.ambient_color).multiplyScalar(0.55); s.hemi.intensity = 1.6 * r.ambient_energy;
    s.sun.color.set(r.light_color); s.sun.intensity = 2.2 * Lx.sun_energy * r.light_energy;
    s.renderer.toneMappingExposure = 2 ** (Lx.exposure + r.exposure_ev);
    const dens = Math.max(0.00001, Math.min(0.004, (0.3 / Math.max(s.span, 800)) * r.fog_mult));      // نفس معادلة moods.fog_density
    s.scene.fog = new THREE.FogExp2(r.fog_color, dens * 0.85);
    setAz(r.light_azimuth); setEl(Math.max(2.5, r.light_elevation));
  };
  const stopCycle = () => { if (cycleTimer.current !== null) { clearInterval(cycleTimer.current); cycleTimer.current = null; } };
  const startCycle = (base: MoodResolved) => {
    stopCycle(); const s = S.current; if (!s) return;
    const ac = new AbortController();
    moodTable(projRef.current, ac.signal).then((tbl: CycleTable) => {
      if (S.current !== s) return;
      const m = projRef.current.mood, daySec = Math.min(m.cycle_minutes * 60, 90), t0 = performance.now();
      cycleTimer.current = window.setInterval(() => applyMood(atHour(tbl, m.time_h + ((performance.now() - t0) / 1000 / daySec) * 24, base)), 100);
    }).catch(() => undefined);
  };
  useEffect(() => () => stopCycle(), []);
  const moodKey = JSON.stringify([project.mood, project.wind.enabled, project.wind.direction_deg, project.wind.strength, project.lighting.sun_energy, project.lighting.exposure, project.lighting.ambient_energy]);
  useEffect(() => {
    const s = S.current; if (!s) return;
    stopCycle();
    if (!mood.enabled) { s.sky.dome.visible = false; s.scene.fog = null; s.hemi.color.set(0xdbeaff); s.hemi.groundColor.set(0x5a5040); s.sun.color.set(0xfff2dd); return; }
    const ac = new AbortController();
    const h = setTimeout(() => {
      moodResolve(project.mood, project.wind, ac.signal).then((r) => {
        if (S.current !== s) return;
        applyMood(r);
        if (project.mood.cycle_minutes > 0) startCycle(r);
      }).catch(() => undefined);
    }, 120);
    return () => { clearTimeout(h); ac.abort(); };
  }, [moodKey, L.sun_energy, L.exposure, status]); // eslint-disable-line
  useEffect(() => {          // الجودة: الظلال ودقة الشاشة
    const s = S.current; if (!s) return;
    const shadows = L.quality !== "low";
    s.renderer.setPixelRatio(L.quality === "low" ? 1 : Math.min(window.devicePixelRatio, 2));
    s.renderer.shadowMap.enabled = shadows; s.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    s.sun.castShadow = shadows;
    const m = L.quality === "high" ? 4096 : 2048; s.sun.shadow.mapSize.set(m, m); s.sun.shadow.map?.dispose(); s.sun.shadow.map = null;
    const sp = s.span / 1.4; const c = s.sun.shadow.camera; c.left = -sp; c.right = sp; c.top = sp; c.bottom = -sp; c.near = s.span * 0.05; c.far = s.span * 5; c.updateProjectionMatrix();
    s.sun.shadow.bias = -0.0004; s.sun.shadow.normalBias = s.span / 4000;
    s.world?.traverse((n) => { const mm = n as THREE.Mesh; if (mm.isMesh) { mm.castShadow = shadows; mm.receiveShadow = shadows; const ms = Array.isArray(mm.material) ? mm.material : [mm.material]; ms.forEach((x) => { x.needsUpdate = true; }); } });
  }, [lightKey, status]); // eslint-disable-line

  // ── إحداثيات تحت المؤشر ──
  const lastHover = useRef(0);
  const onMove = (e: React.PointerEvent) => {
    const s = S.current; if (!s?.terrain || performance.now() - lastHover.current < 120) return;
    lastHover.current = performance.now();
    const r = s.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    const rc = new THREE.Raycaster(); rc.setFromCamera(ndc, s.camera);
    const hit = rc.intersectObject(s.terrain, false)[0];
    setHover(hit ? `X ${hit.point.x.toFixed(0)} · Y ${(-hit.point.z).toFixed(0)} · Z ${(hit.point.y / exag).toFixed(1)}` : "");
  };

  const topView = () => { const s = S.current; if (!s) return; s.camera.position.set(s.center.x, s.center.y + s.span * 1.4, s.center.z + 0.01); s.controls.target.copy(s.center); s.controls.update(); };
  const reset = () => { const s = S.current; if (!s) return; s.camera.position.set(s.center.x + s.span * 0.75, s.center.y + s.span * 0.65, s.center.z + s.span * 0.95); s.controls.target.copy(s.center); s.controls.update(); };
  const shot = () => {
    const s = S.current; if (!s) return;
    s.renderer.render(s.scene, s.camera);
    const a = document.createElement("a"); a.href = s.renderer.domElement.toDataURL("image/png"); a.download = "world_preview.png"; a.click();
  };

  return (
    <div className="modal3d" role="dialog" aria-modal="true" aria-label="معاينة العالم ثلاثية الأبعاد">
      <div className="m3d-bar">
        <strong>معاينة العالم</strong>
        <label>الدقة <select value={res} onChange={(e) => setRes(Number(e.target.value))}>{[129, 257, 513].map((v) => <option key={v} value={v}>{v}</option>)}</select></label>
        <label>الخامة <select value={tex} onChange={(e) => setTex(Number(e.target.value))}>{[512, 1024, 2048].map((v) => <option key={v} value={v}>{v}</option>)}</select></label>
        <label>تضخيم الارتفاع ×{exag.toFixed(1)} <input type="range" min={1} max={6} step={0.1} value={exag} onChange={(e) => setExag(Number(e.target.value))} /></label>
        <label>اتجاه الشمس <input type="range" min={0} max={360} value={az} onChange={(e) => setAz(Number(e.target.value))} /></label>
        <label>ارتفاعها <input type="range" min={2} max={85} value={el} onChange={(e) => setEl(Number(e.target.value))} /></label>
        {project.ambience.enabled && <label><input type="checkbox" checked={sound} onChange={(e) => setSound(e.target.checked)} /> صوت</label>}
        <label><input type="checkbox" checked={sea} onChange={(e) => setSea(e.target.checked)} /> الماء (بحر وبحيرات وأنهار)</label>
        <label><input type="checkbox" checked={plants} onChange={(e) => setPlants(e.target.checked)} /> النباتات والصخور</label>
        <label>مدى الرسم ×{reach.toFixed(1)} <input type="range" min={0.3} max={2} step={0.1} value={reach} onChange={(e) => setReach(Number(e.target.value))} /></label>
        <label><input type="checkbox" checked={marks} onChange={(e) => setMarks(e.target.checked)} /> العلامات</label>
        <label><input type="checkbox" checked={wire} onChange={(e) => setWire(e.target.checked)} /> شبكة</label>
        <button onClick={reset}>إعادة ضبط</button><button onClick={topView}>من الأعلى</button><button onClick={shot}>لقطة PNG</button>
        <button className="primary" disabled={status === "loading"} onClick={() => load(false)}>{stale ? "حدّث (المشروع تغيّر)" : "تحديث"}</button>
        <button className="danger" onClick={onClose} aria-label="إغلاق">✕</button>
      </div>
      <div className="m3d-stage" ref={host} onPointerMove={onMove} dir="ltr">
        {status === "loading" && <div className="m3d-note">جارٍ بناء المعاينة…</div>}
        {status === "error" && <div className="m3d-note error">{msg}</div>}
      </div>
      <div className="m3d-foot">
        <span dir="ltr">{hover}</span>
        {plantInfo && <span>{plantInfo}</span>}
        {info && <span>{info.vertices.toLocaleString()} رأس · {info.triangles.toLocaleString()} مثلث</span>}
        <span>السحب: تدوير · العجلة: تقريب · زر الفأرة الأيمن: إزاحة</span>
      </div>
    </div>
  );
}
