import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { renderImpostor } from "./impostor";
import { modelFetch, modelFileUrl, modelImpostorPut, modelImpostorUrl, modelSearch, type ModelHit, type ModelRecord } from "./api";
import type { ScatterKind } from "./types";

const CHIPS: Record<ScatterKind, string[]> = { tree: ["tree", "pine", "dead"], bush: ["bush", "plant", "fern"], rock: ["rock", "boulder", "stone"], grass: ["grass", "plant", "weed"], prop: ["log", "stump", "cactus"] };
const kb = (n: number) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.round(n / 1024)} KB`);

/** معاينة صغيرة للموديل المحسَّن مع اختيار درجة LOD (0 قريب، 2 بعيد). */
function ModelViewer({ id, quality, lod }: { id: string; quality: string; lod: number }) {
  const host = useRef<HTMLDivElement>(null);
  const lodRef = useRef(lod);
  const apply = useRef<(() => void) | null>(null);
  lodRef.current = lod;
  useEffect(() => { apply.current?.(); }, [lod]);
  useEffect(() => {
    const el = host.current; if (!el) return;
    const w = el.clientWidth || 260, h = 200;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(w, h); renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2)); renderer.toneMapping = THREE.AgXToneMapping;
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight(0xdbeaff, 0x5a5040, 1.6));
    const sun = new THREE.DirectionalLight(0xfff2dd, 2.4); sun.position.set(3, 5, 4); scene.add(sun);
    const camera = new THREE.PerspectiveCamera(40, w / h, 0.05, 500);
    const controls = new OrbitControls(camera, renderer.domElement); controls.autoRotate = true; controls.autoRotateSpeed = 2.5; controls.enableZoom = false;
    let root: THREE.Object3D | null = null, alive = true;
    const show = () => root?.traverse((o) => { if ((o as THREE.Mesh).isMesh) o.visible = o.name.startsWith(`lod${lodRef.current}_`) || !/^lod\d_/.test(o.name); });
    apply.current = show;
    new GLTFLoader().loadAsync(modelFileUrl(id, quality)).then((g) => {
      if (!alive) return;
      root = g.scene; scene.add(root); show();
      const box = new THREE.Box3().setFromObject(root), size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3());
      const r = Math.max(size.x, size.y, size.z) || 1;
      controls.target.copy(c); camera.position.set(c.x + r * 1.4, c.y + r * 0.6, c.z + r * 1.6); camera.near = r / 100; camera.far = r * 50; camera.updateProjectionMatrix();
    }).catch(() => undefined);
    renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
    return () => { alive = false; apply.current = null; renderer.setAnimationLoop(null); controls.dispose(); renderer.dispose(); el.removeChild(renderer.domElement); };
  }, [id, quality]);
  return <div ref={host} style={{ width: "100%", height: 200, borderRadius: 8, background: "rgba(255,255,255,.04)" }} aria-label="معاينة الموديل" />;
}

/** متصفح موديلات الطبيعة من Poly Haven (CC0): بحث ← اختيار ← تنزيل وتحسين تلقائي (LOD وخامات مصغّرة) لجودة المشروع. */
export default function ModelBrowser({ kind, current, quality, onPick, onClear }: { kind: ScatterKind; current: string | null; quality: string; onPick: (m: ModelRecord) => void; onClear: () => void }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<ModelHit[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rec, setRec] = useState<ModelRecord | null>(null);
  const [lod, setLod] = useState(0);

  useEffect(() => {          // وصف الموديل الحالي (من الكاش؛ يُنزَّل إن كان المشروع من جهاز آخر)
    if (!current) { setRec(null); return; }
    let ok = true;
    modelFetch(current, quality).then((r) => { if (ok) { setRec(r); setErr(null); } }).catch((e) => { if (ok) setErr(String((e as Error).message)); });
    return () => { ok = false; };
  }, [current, quality]);

  // صورة الأشجار والشجيرات البعيدة (Billboard): تُرسم تلقائياً مرة واحدة لكل موديل ثم تُصدَّر مع اللعبة
  const [imp, setImp] = useState<"idle" | "busy" | "ok" | "fail">("idle");
  useEffect(() => {
    if (!rec || (kind !== "tree" && kind !== "bush")) { setImp("idle"); return; }
    let ok = true; setImp("busy");
    (async () => {
      try {
        const have = await fetch(modelImpostorUrl(rec.id));
        if (!have.ok) { await modelImpostorPut(rec.id, await renderImpostor(rec.id, quality, rec.report.radius_m, rec.report.height_m)); }
        if (ok) setImp("ok");
      } catch { if (ok) setImp("fail"); }
    })();
    return () => { ok = false; };
  }, [rec?.id, kind, quality]); // eslint-disable-line

  const search = async (text = q) => { setErr(null); setBusy("search"); try { setHits((await modelSearch(text)).results); } catch (e) { setErr(String((e as Error).message)); setHits(null); } setBusy(null); };
  const pick = async (h: ModelHit) => {
    setErr(null); setBusy(h.id);
    try { const r = await modelFetch(h.id, quality, h.kind === "other" ? undefined : h.kind); setRec(r); onPick(r); } catch (e) { setErr(String((e as Error).message)); }
    setBusy(null);
  };
  const rp = rec?.report;
  return (
    <div className="modelbrowser">
      <div className="row">
        {CHIPS[kind].map((c) => <button key={c} onClick={() => { setQ(c); search(c); }}>{c}</button>)}
      </div>
      <div className="row">
        <input dir="ltr" style={{ minWidth: 0, flex: 1 }} placeholder="tree, rock, fern…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} aria-label="بحث عن موديل" />
        <button onClick={() => search()} disabled={busy === "search"}>{busy === "search" ? "…" : "بحث"}</button>
      </div>
      {err && <div className="msg error">{err}</div>}
      {hits && !hits.length && <p className="hint">لا نتائج.</p>}
      {hits && <div className="texgrid">{hits.map((h) => (
        <button key={h.id} className={"texcard" + (current === h.id ? " on" : "")} disabled={busy !== null} onClick={() => pick(h)} title={h.categories.join(" · ")}>
          {h.thumb ? <img src={h.thumb} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <span className="noimg">▦</span>}
          <span dir="ltr">{h.name}</span>{busy === h.id && <em>تنزيل وتحسين…</em>}
        </button>))}</div>}
      <p className="hint" dir="ltr">Models by Poly Haven — CC0</p>
      {current && rec && rp && <div className="msg">
        <b dir="ltr">{rec.name}</b> — {rp.kind}
        <ModelViewer id={current} quality={quality} lod={lod} />
        {(kind === "tree" || kind === "bush") && <p className="hint">صورة بعيدة (Billboard): {imp === "busy" ? "جارٍ الرسم…" : imp === "ok" ? "جاهزة وتُصدَّر مع اللعبة" : imp === "fail" ? "تعذّر رسمها (تُصدَّر المستويات فقط)" : "—"}</p>}
        <div className="row">{rp.lods.map((l) => <button key={l.lod} className={lod === l.lod ? "on" : ""} onClick={() => setLod(l.lod)}>LOD{l.lod}: {l.triangles.toLocaleString()} مثلث</button>)}</div>
        <p className="hint">الأصل {rp.source_triangles.toLocaleString()} مثلثاً ← {rp.lods[0].triangles.toLocaleString()} (قريب) · الحجم {rp.height_m} م × نصف قطر {rp.radius_m} م · خامات ≤ {rp.texture_max_px}px · الملف {kb(rp.glb_bytes)}</p>
        <button onClick={onClear}>إزالة الموديل</button>
      </div>}
    </div>
  );
}
