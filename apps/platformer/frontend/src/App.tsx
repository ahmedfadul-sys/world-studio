import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { applyTheme, autoBridges, toPoints, download, exportZip, fetchPreview, fetchSample, fetchSampleSpline, fetchThemes, textureUrl, texFetch, texSearch, type TexHit } from "./api";
import PlanEditor from "./PlanEditor";
import PlanView from "./PlanView";
import Viewport3D, { type Mode, type ViewApi } from "./Viewport3D";
import {
  DECOR_LABEL, KIND_ICON, KIND_LABEL, MARKER_LABEL, PATTERN_LABEL, SURFACES, ZONE_COLOR, ZONE_LABEL, defaultPiece, defaultZone,
  type DecorKind, type DecorLayer, type Marker, type Zone, type ZoneKind, type ZonePattern, type MarkerKind, type Piece, type Point, type PieceKind, type Preview, type Stage, type Style,
} from "./types";

const KEY = "pf_stage_v1";
type Tab = "path" | "zones" | "style" | "bg" | "marks" | "file";
const TABS: [Tab, string][] = [["path", "المسار"], ["zones", "المناطق"], ["style", "الأنماط"], ["bg", "الخلفية"], ["marks", "العلامات"], ["file", "الملف"]];

function Field({ label, children }: { label: string; children: React.ReactNode }) { return <label className="field"><span>{label}</span>{children}</label>; }
function Num({ value, onChange, min, max, step = 1 }: { value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number }) {
  const [txt, setTxt] = useState(String(value));
  useEffect(() => { setTxt(String(Math.round(value * 1000) / 1000)); }, [value]);
  return <input type="number" value={txt} min={min} max={max} step={step} onChange={(e) => { setTxt(e.target.value); const v = parseFloat(e.target.value); if (Number.isFinite(v)) onChange(Math.min(max ?? Infinity, Math.max(min ?? -Infinity, v))); }} />;
}
function Col({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) { return <label className="field"><span>{label}</span><input type="color" value={value} onChange={(e) => onChange(e.target.value)} /></label>; }
function Sel<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: [T, string][] }) {
  return <select value={value} onChange={(e) => onChange(e.target.value as T)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;
}
const uid = (prefix: string, used: string[]) => { let i = used.length + 1; while (used.includes(`${prefix}${i}`)) i++; return `${prefix}${i}`; };
const pieceSummary = (p: Piece) => p.kind === "arc" ? `${p.angle_deg > 0 ? "يسار" : "يمين"} ${Math.abs(p.angle_deg)}° · نق ${p.radius_m}م` : p.kind === "loop" ? `نق ${p.radius_m}م` : p.kind === "slope" ? `${p.pitch_deg > 0 ? "+" : ""}${p.pitch_deg}° · ${p.length_m}م` : `${p.length_m}م`;

export default function App() {
  const [stage, setStageRaw] = useState<Stage | null>(null);
  const [tab, setTab] = useState<Tab>("path");
  const [sel, setSel] = useState<string | null>(null);
  const [styleSel, setStyleSel] = useState("main");
  const [decorSel, setDecorSel] = useState<string | null>(null);
  const [markSel, setMarkSel] = useState<string | null>(null);
  const [zoneSel, setZoneSel] = useState<string | null>(null);
  const [zoneKind, setZoneKind] = useState<ZoneKind>("enemy");
  const [mode, setMode] = useState<Mode>("orbit");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [themes, setThemes] = useState<{ id: string; label: string }[]>([]);
  const [perf, setPerf] = useState("");
  const [showPlan, setShowPlan] = useState(true);
  const [layout, setLayout] = useState<"split" | "2d" | "3d">("split");
  const [selPt, setSelPt] = useState<string | null>(null);
  const [snap, setSnap] = useState(false);
  const api = useRef<ViewApi | null>(null);
  const hist = useRef<string[]>([]);

  useEffect(() => {
    (async () => {
      let s: Stage | null = null;
      try { const raw = localStorage.getItem(KEY); if (raw) s = JSON.parse(raw); } catch { /* ignore */ }
      setStageRaw(s ?? (await fetchSample()));
      setThemes(await fetchThemes());
    })().catch((e) => setErr(String(e)));
  }, []);

  const edit = useCallback((fn: (s: Stage) => void) => {
    setStageRaw((cur) => {
      if (!cur) return cur;
      hist.current.push(JSON.stringify(cur)); if (hist.current.length > 80) hist.current.shift(); redoStack.current = [];
      const n = structuredClone(cur); fn(n); return n;
    });
  }, []);
  const redoStack = useRef<string[]>([]);
  const cur = useRef<Stage | null>(null);
  const undo = useCallback(() => { const h = hist.current.pop(); if (h) { if (cur.current) redoStack.current.push(JSON.stringify(cur.current)); setStageRaw(JSON.parse(h)); } }, []);
  const redo = useCallback(() => { const h = redoStack.current.pop(); if (h) { if (cur.current) hist.current.push(JSON.stringify(cur.current)); setStageRaw(JSON.parse(h)); } }, []);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches("input,select,textarea") || !(e.ctrlKey || e.metaKey)) return;
      const z = e.key.toLowerCase();
      if (z === "z" && !e.shiftKey) { e.preventDefault(); undo(); } else if ((z === "z" && e.shiftKey) || z === "y") { e.preventDefault(); redo(); }
    };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [undo, redo]);
  const delRef = useRef<() => void>(() => {});
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.key === "Delete" || e.key === "Backspace") && !(e.target as HTMLElement).matches("input,select,textarea")) delRef.current(); };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, []);

  // معاينة من الخادم (مصدر واحد للهندسة) بعد تأخير قصير
  cur.current = stage;
  const key = useMemo(() => (stage ? JSON.stringify(stage) : ""), [stage]);
  useEffect(() => {
    if (!stage) return;
    try { localStorage.setItem(KEY, key); } catch { /* ignore */ }
    const ac = new AbortController();
    const t = setTimeout(async () => {
      setBusy(true);
      try { setPreview(await fetchPreview(stage, ac.signal)); setErr(null); }
      catch (e: any) { if (e?.name !== "AbortError") setErr(String(e.message ?? e)); }
      finally { setBusy(false); }
    }, 260);
    return () => { clearTimeout(t); ac.abort(); };
  }, [key]);

  const flash = (m: string) => { setMsg(m); setTimeout(() => setMsg(null), 5000); };
  if (!stage) return <div className="boot">{err ?? "جارٍ التحميل…"}</div>;
  const selIndex = stage.mode === "spline" ? stage.points.findIndex((p) => p.id === selPt) : stage.pieces.findIndex((p) => p.id === sel);
  const piece = (stage.mode === "pieces" ? stage.pieces[selIndex] : undefined) as Piece | undefined;
  const styleNames = Object.keys(stage.styles);
  const style = stage.styles[styleSel] ?? stage.styles[styleNames[0]];

  const addPiece = (kind: PieceKind, patch: Partial<Piece> = {}) => edit((s) => {
    const at = sel ? s.pieces.findIndex((p) => p.id === sel) + 1 : s.pieces.length;
    const prev = s.pieces[at - 1];
    const np = { ...defaultPiece(kind, uid("p", s.pieces.map((p) => p.id)), prev), ...patch };
    if (kind === "loop" && s.styles.loop) np.style = "loop";
    s.pieces.splice(at, 0, np); setSel(np.id);
  });
  const upd = (patch: Partial<Piece>) => edit((s) => { const p = s.pieces.find((x) => x.id === sel); if (p) Object.assign(p, patch); });
  const move = (d: number) => edit((s) => { const i = s.pieces.findIndex((p) => p.id === sel), j = i + d; if (i < 0 || j < 0 || j >= s.pieces.length) return; [s.pieces[i], s.pieces[j]] = [s.pieces[j], s.pieces[i]]; });
  const dup = () => edit((s) => { const i = s.pieces.findIndex((p) => p.id === sel); if (i < 0) return; const c = { ...s.pieces[i], id: uid("p", s.pieces.map((p) => p.id)) }; s.pieces.splice(i + 1, 0, c); setSel(c.id); });
  const del = () => edit((s) => { const i = s.pieces.findIndex((p) => p.id === sel); if (i < 0) return; s.pieces.splice(i, 1); s.markers = s.markers.filter((m) => s.pieces.some((p) => p.id === m.piece)); setSel(s.pieces[Math.min(i, s.pieces.length - 1)]?.id ?? null); });
  const spline = stage.mode === "spline";
  const segIds: [string, string][] = spline ? stage.points.map((p, i) => [p.id, p.name || `نقطة ${i + 1}`]) : stage.pieces.map((p, i) => [p.id, p.name || `${KIND_LABEL[p.kind]} ${i + 1}`]);
  const pt = stage.points.find((p) => p.id === selPt) as Point | undefined;
  const live = (fn: (s: Stage) => void) => setStageRaw((cur) => { if (!cur) return cur; const n = structuredClone(cur); fn(n); return n; });
  const begin = () => { hist.current.push(key); if (hist.current.length > 80) hist.current.shift(); redoStack.current = []; };
  const addPoint = (x: number, z: number, y: number, after: number | null) => edit((s) => {
    const base = s.points[after ?? s.points.length - 1];
    const np: Point = { id: uid("pt", s.points.map((p) => p.id)), name: "", x, z, y, width_m: base?.width_m ?? 10, bank_deg: 0, style: base?.style ?? "main", gap_after: false, loop: false, loop_radius_m: 12, loop_shift_m: 0, loop_style: "" };
    s.points.splice(after === null ? s.points.length : after + 1, 0, np); setSelPt(np.id);
  });
  delRef.current = () => { if (stage.mode === "spline" && selPt) delPt(); };
  /** قطع جاهزة: تُلحَق بنهاية المسار باتجاه آخر مقطع (أو +X إن لم يوجد). */
  const stamp = (kind: "straight" | "s" | "uturn" | "jump" | "loop" | "ramp" | "bank") => edit((s) => {
    const P = s.points;
    const mk = (x: number, z: number, y: number, patch: Partial<Point> = {}): Point => {
      const b = P[P.length - 1];
      return { id: uid("pt", P.map((p) => p.id)), name: "", x, z, y, width_m: b?.width_m ?? 10, bank_deg: 0, style: b?.style ?? "main", gap_after: false, loop: false, loop_radius_m: 12, loop_shift_m: 0, loop_style: "", ...patch };
    };
    if (!P.length) P.push(mk(0, 0, 0));
    const L = P[P.length - 1];
    let dx = 1, dz = 0;
    if (P.length >= 2) { const q = P[P.length - 2], n = Math.hypot(L.x - q.x, L.z - q.z) || 1; dx = (L.x - q.x) / n; dz = (L.z - q.z) / n; }
    const rx = -dz, rz = dx, ox = L.x, oz = L.z;
    const push = (f: number, r: number, dy = 0, patch: Partial<Point> = {}) => {
      const np = mk(ox + dx * f + rx * r, oz + dz * f + rz * r, P[P.length - 1].y + dy, patch); P.push(np); setSelPt(np.id);
    };
    if (kind === "straight") push(40, 0);
    else if (kind === "s") { push(25, 0); push(50, 14); push(75, 14); push(100, 0); }
    else if (kind === "uturn") { push(25, 0); push(45, 22); push(25, 44); push(0, 44); }
    else if (kind === "jump") { P[P.length - 1].gap_after = true; push(26, 0, 1.5); push(46, 0, 1.5); }
    else if (kind === "loop") { push(30, 0, 0, { loop: true, loop_radius_m: 14, loop_style: s.styles.loop ? "loop" : "" }); push(60, 0); }
    else if (kind === "ramp") { push(30, 0, 8); push(50, 0, 8); }
    else if (kind === "bank") { push(25, 0, 0, { bank_deg: 18 }); push(50, 18, 0, { bank_deg: 18 }); push(75, 36, 0, { bank_deg: 0 }); }
  });
  const updPt = (patch: Partial<Point>) => edit((s) => { const p = s.points.find((q) => q.id === selPt); if (p) Object.assign(p, patch); });
  const delPt = () => edit((s) => { const i = s.points.findIndex((p) => p.id === selPt); if (i < 0) return; s.points.splice(i, 1); s.markers = s.markers.filter((m) => s.points.some((p) => p.id === m.piece)); setSelPt(s.points[Math.min(i, s.points.length - 1)]?.id ?? null); });
  const switchPath = async (m: "pieces" | "spline") => { if (m === stage.mode) return; edit((s) => { s.mode = m; s.markers = []; }); setSelPt(null); setSel(null); if (m === "spline") setLayout("split"); };
  const bridges = async () => { try { begin(); setStageRaw(await autoBridges(stage)); flash("رُفعت المقاطع العلوية عند التقاطعات"); } catch (e: any) { setErr(String(e.message ?? e)); } };
  const badCross = preview?.crossings.filter((c) => c.bad).length ?? 0;
  const setStyle = (patch: Partial<Style>) => edit((s) => { Object.assign(s.styles[styleSel], patch); });

  const doExport = async () => {
    try { setBusy(true); const blob = await exportZip(stage); const p = await download(blob, `${stage.name}.zip`); if (p) flash(`تم الحفظ: ${p}`); }
    catch (e: any) { setErr(String(e.message ?? e)); } finally { setBusy(false); }
  };
  const saveProject = async () => { const p = await download(new Blob([JSON.stringify(stage, null, 1)], { type: "application/json" }), `${stage.name}.platformer.json`); if (p) flash(`تم الحفظ: ${p}`); };
  const openProject = (f: File) => f.text().then((t) => { const j = JSON.parse(t); if (!Array.isArray(j.pieces)) throw new Error("ملف غير صالح"); hist.current.push(key); setStageRaw(j); setSel(null); flash("تم فتح المشروع"); }).catch((e) => setErr(String(e.message ?? e)));
  const shot = async () => { const b = await api.current?.shot(); if (b) { const p = await download(b, `${stage.name}.png`); if (p) flash(`صورة محفوظة: ${p}`); } };

  const m = preview?.stats;
  return (
    <div className="app">
      <aside className="panel">
        <div className="brand"><h1>🌀 منصات ثلاثية</h1><span className="mute">{busy ? "جارٍ البناء…" : m ? `${m.length_m.toFixed(0)} م · ${((m.track_tris + m.decor_tris) / 1000).toFixed(0)}k مثلث` : ""}</span></div>
        <div className="tabs">{TABS.map(([id, l]) => <button key={id} className={tab === id ? "on" : ""} onClick={() => setTab(id)}>{l}</button>)}</div>
        <div className="panel-body">
          {err && <div className="err" onClick={() => setErr(null)}>{err}</div>}
          {msg && <div className="ok">{msg}</div>}
          {preview?.warnings.map((w, i) => <div className="warn" key={i}>{w}</div>)}

          {tab === "path" && <>
            {spline && <>
              <div className="row"><button onClick={undo} title="Ctrl+Z">↶ تراجع</button><button onClick={redo} title="Ctrl+Shift+Z">↷ إعادة</button><span className="mute">{m ? `طول المسار ${m.length_m.toFixed(0)} م` : ""}</span></div>
              <h3>قطع جاهزة (تُلحَق بنهاية المسار)</h3>
              <div className="adds">
                <button onClick={() => stamp("straight")}>مستقيم</button><button onClick={() => stamp("s")}>منحنى S</button><button onClick={() => stamp("uturn")}>دوران U</button>
                <button onClick={() => stamp("jump")}>فجوة قفز</button><button onClick={() => stamp("loop")}>حلقة</button><button onClick={() => stamp("ramp")}>منحدر صاعد</button><button onClick={() => stamp("bank")}>منعطف مائل</button>
              </div>
            </>}
            <div className="seg wide"><button className={!spline ? "on" : ""} onClick={() => switchPath("pieces")}>تركيب بالقطع</button><button className={spline ? "on" : ""} onClick={() => switchPath("spline")}>رسم 2D بالنقاط</button></div>
            {spline ? <>
              <h2>رسم المسار على اللوحة</h2>
              <p className="hint">انقر على اللوحة لوضع النقاط بالترتيب من البداية إلى النهاية؛ يمرّ بها منحنى ناعم ويتحول فوراً إلى 3D. اسحب النقطة لتحريكها، وانقر على المنحنى لإدراج نقطة. الارتفاع من القطاع السفلي (اسحب النقطة رأسياً) أو من الحقول هنا. العرض واللون لكل مقطع من خصائص نقطته.</p>
              <div className="adds">
                <button onClick={async () => { begin(); setStageRaw(await fetchSampleSpline()); setSelPt(null); }}>مثال مرسوم</button>
                <button className={badCross ? "danger" : ""} onClick={bridges}>جسور تلقائية{badCross ? ` (${badCross})` : ""}</button>
                <button onClick={() => edit((s) => { s.points = []; s.markers = []; setSelPt(null); })}>مسح الرسم</button>
              </div>
              <Field label="مسار مغلق (حلبة)"><input type="checkbox" checked={stage.closed} onChange={(e) => edit((s) => { s.closed = e.target.checked; })} /></Field>
              <Field label="محاذاة النقاط للشبكة (5 م)"><input type="checkbox" checked={snap} onChange={(e) => setSnap(e.target.checked)} /></Field>
              <ol className="plist">
                {stage.points.map((p, i) => <li key={p.id} className={p.id === selPt ? "on" : ""} onClick={() => setSelPt(p.id)}><span className="ic">{i + 1}</span><b>{p.name || `نقطة ${i + 1}`}</b><em>ارتفاع {p.y.toFixed(1)} م{p.gap_after ? " · فجوة" : ""}{p.loop ? " · حلقة" : ""}</em><span className="w">{p.width_m}م</span></li>)}
                {stage.points.length === 0 && <li className="empty">لا نقاط بعد. انقر على اللوحة.</li>}
              </ol>
              {pt && <div className="editor">
                <div className="row"><button className="danger" onClick={delPt}>حذف النقطة (Delete)</button></div>
                <Field label="الاسم"><input value={pt.name} onChange={(e) => updPt({ name: e.target.value })} /></Field>
                <Field label="الارتفاع y (م)"><Num value={pt.y} min={-2000} max={5000} step={0.5} onChange={(v) => updPt({ y: v })} /></Field>
                <Field label="x (م)"><Num value={pt.x} step={1} onChange={(v) => updPt({ x: v })} /></Field>
                <Field label="z (م)"><Num value={pt.z} step={1} onChange={(v) => updPt({ z: v })} /></Field>
                <Field label="عرض المسار (م)"><Num value={pt.width_m} min={1} max={200} step={0.5} onChange={(v) => updPt({ width_m: v })} /></Field>
                <Field label="ميلان جانبي (°)"><Num value={pt.bank_deg} min={-60} max={60} step={1} onChange={(v) => updPt({ bank_deg: v })} /></Field>
                <Field label="نمط المقطع التالي"><Sel value={pt.style} onChange={(v) => updPt({ style: v })} options={styleNames.map((n) => [n, n] as [string, string])} /></Field>
                <Field label="فجوة بعد هذه النقطة"><input type="checkbox" checked={pt.gap_after} onChange={(e) => updPt({ gap_after: e.target.checked })} /></Field>
                <Field label="حلقة رأسية عند هذه النقطة"><input type="checkbox" checked={pt.loop} onChange={(e) => updPt({ loop: e.target.checked, loop_style: e.target.checked && !pt.loop_style && stage.styles.loop ? "loop" : pt.loop_style })} /></Field>
                {pt.loop && <>
                  <Field label="نصف قطر الحلقة (م)"><Num value={pt.loop_radius_m} min={3} max={200} step={1} onChange={(v) => updPt({ loop_radius_m: v })} /></Field>
                  <Field label="إزاحة جانبية (م، 0 = تلقائي)"><Num value={pt.loop_shift_m} min={-200} max={200} step={0.5} onChange={(v) => updPt({ loop_shift_m: v })} /></Field>
                  <Field label="نمط الحلقة"><Sel value={pt.loop_style || pt.style} onChange={(v) => updPt({ loop_style: v })} options={styleNames.map((n) => [n, n] as [string, string])} /></Field>
                  <p className="hint">يدخل المسار الحلقة باتجاهه عند هذه النقطة ويخرج منها بنفس الاتجاه مزاحاً جانبياً، ويكمل بعدها نحو النقطة التالية. اجعل النقطة التالية بعيدة أمامها بنحو ضعف نصف القطر على الأقل.</p>
                </>}
                <div className="row"><button onClick={() => edit((s) => { for (const p of s.points) p.width_m = pt.width_m; })}>نفس العرض للكل</button><button onClick={() => edit((s) => { for (const p of s.points) p.style = pt.style; })}>نفس النمط للكل</button></div>
              </div>}
            </> : <>
            <h2>قطع المسار (من البداية إلى النهاية)</h2>
            <div className="adds"><button disabled={!stage.pieces.length} onClick={async () => { try { begin(); setStageRaw(await toPoints(stage)); setSel(null); setSelPt(null); setLayout("split"); flash("حُوِّل المسار إلى نقاط قابلة للسحب (العلامات مُسحت)"); } catch (e: any) { setErr(String(e.message ?? e)); } }}>تحويل إلى نقاط قابلة للرسم ←</button></div>
            <div className="adds">
              <button onClick={() => addPiece("straight")}>▬ مستقيم</button>
              <button onClick={() => addPiece("arc", { angle_deg: 90 })}>◜ قوس يسار</button>
              <button onClick={() => addPiece("arc", { angle_deg: -90 })}>◝ قوس يمين</button>
              <button onClick={() => addPiece("slope", { pitch_deg: 15 })}>◢ صعود</button>
              <button onClick={() => addPiece("slope", { pitch_deg: -15 })}>◣ هبوط</button>
              <button onClick={() => addPiece("loop")}>◯ حلقة</button>
              <button onClick={() => addPiece("gap")}>⋯ فجوة</button>
            </div>
            <p className="hint">تُضاف القطعة بعد المحددة (أو في النهاية). كل قطعة تبدأ حيث انتهت السابقة وبنفس الاتجاه، فتتصل المنحنيات بسلاسة. بعد «صعود» أضف «هبوط» بنفس الزاوية لتعود أفقياً.</p>
            <ol className="plist">
              {stage.pieces.map((p, i) => (
                <li key={p.id} className={p.id === sel ? "on" : ""} onClick={() => setSel(p.id)}>
                  <span className="ic">{KIND_ICON[p.kind]}</span><b>{p.name || `${KIND_LABEL[p.kind]} ${i + 1}`}</b><em>{pieceSummary(p)}</em>
                  <span className="w">{p.width_m}م</span>
                </li>
              ))}
              {stage.pieces.length === 0 && <li className="empty">لا قطع بعد. اضغط أحد أزرار الإضافة أعلاه.</li>}
            </ol>
            {piece && <div className="editor">
              <div className="row"><button onClick={() => move(-1)} title="أعلى">↑</button><button onClick={() => move(1)} title="أسفل">↓</button><button onClick={dup}>نسخ</button><button className="danger" onClick={del}>حذف</button></div>
              <Field label="الاسم"><input value={piece.name} onChange={(e) => upd({ name: e.target.value })} /></Field>
              <Field label="النوع"><Sel value={piece.kind} onChange={(v) => upd({ kind: v })} options={(Object.keys(KIND_LABEL) as PieceKind[]).map((k) => [k, KIND_LABEL[k]] as [PieceKind, string])} /></Field>
              {(piece.kind === "straight" || piece.kind === "slope" || piece.kind === "gap") && <Field label="الطول (م)"><Num value={piece.length_m} min={0.5} max={2000} step={2} onChange={(v) => upd({ length_m: v })} /></Field>}
              {(piece.kind === "arc" || piece.kind === "loop") && <Field label="نصف القطر (م)"><Num value={piece.radius_m} min={1} max={2000} step={1} onChange={(v) => upd({ radius_m: v })} /></Field>}
              {piece.kind === "arc" && <Field label="زاوية الدوران (°) + يسار / − يمين"><Num value={piece.angle_deg} min={-720} max={720} step={5} onChange={(v) => upd({ angle_deg: v })} /></Field>}
              {(piece.kind === "arc" || piece.kind === "slope" || piece.kind === "straight") && <Field label={piece.kind === "arc" ? "صعود/هبوط على طول القوس (°)" : "تغيّر الميل (°) + صعود"}><Num value={piece.pitch_deg} min={-89} max={89} step={1} onChange={(v) => upd({ pitch_deg: v })} /></Field>}
              {piece.kind === "loop" && <Field label="إزاحة جانبية (م، 0 = تلقائي)"><Num value={piece.shift_m} min={-200} max={200} step={0.5} onChange={(v) => upd({ shift_m: v })} /></Field>}
              {piece.kind !== "gap" && <>
                <Field label="العرض (م)"><Num value={piece.width_m} min={1} max={200} step={0.5} onChange={(v) => upd({ width_m: v })} /></Field>
                <Field label="عرض مختلف في النهاية"><input type="checkbox" checked={piece.width_end_m !== null} onChange={(e) => upd({ width_end_m: e.target.checked ? piece.width_m : null })} /></Field>
                {piece.width_end_m !== null && <Field label="العرض في النهاية (م)"><Num value={piece.width_end_m} min={1} max={200} step={0.5} onChange={(v) => upd({ width_end_m: v })} /></Field>}
                {piece.kind !== "loop" && <Field label="ميلان جانبي أقصى (°)"><Num value={piece.bank_deg} min={-60} max={60} step={1} onChange={(v) => upd({ bank_deg: v })} /></Field>}
                <Field label="النمط"><Sel value={piece.style} onChange={(v) => upd({ style: v })} options={styleNames.map((n) => [n, n] as [string, string])} /></Field>
              </>}
              {(piece.kind === "arc" || piece.kind === "slope") && <Field label="تنعيم بداية/نهاية الانحناء"><input type="checkbox" checked={piece.ease ?? piece.kind === "slope"} onChange={(e) => upd({ ease: e.target.checked })} /></Field>}
            </div>}
            </>}
          </>}

          {tab === "style" && <>
            <h2>أنماط السطح</h2>
            <div className="row"><Sel value={styleSel} onChange={setStyleSel} options={styleNames.map((n) => [n, n] as [string, string])} />
              <button onClick={() => edit((s) => { const n = uid("style", Object.keys(s.styles)); s.styles[n] = structuredClone(s.styles[styleSel]); setStyleSel(n); })}>نمط جديد (نسخة)</button>
              <button className="danger" disabled={styleNames.length < 2} onClick={() => edit((s) => { delete s.styles[styleSel]; const k = Object.keys(s.styles)[0]; for (const p of s.pieces) if (p.style === styleSel) p.style = k; setStyleSel(k); })}>حذف</button></div>
            <p className="hint">النمط يُسند لكل قطعة من تبويب «المسار». تعديل نمط يغيّر كل القطع التي تستعمله.</p>
            {style && <>
              <h3>سطح المسار</h3>
              <SurfacePick value={style.surface} a={style.color_a} b={style.color_b} onChange={(v) => setStyle({ surface: v })} />
              <PackPick value={style.pack} onChange={(pack) => setStyle({ pack })} />
              <Col label="اللون الأول" value={style.color_a} onChange={(v) => setStyle({ color_a: v })} /><Col label="اللون الثاني" value={style.color_b} onChange={(v) => setStyle({ color_b: v })} />
              <Field label="حجم تكرار الخامة (م)"><Num value={style.tile_m} min={0.25} max={40} step={0.25} onChange={(v) => setStyle({ tile_m: v })} /></Field>
              <Field label="خشونة"><Num value={style.roughness} min={0} max={1} step={0.05} onChange={(v) => setStyle({ roughness: v })} /></Field>
              <h3>الحافة (عشب/حجر على الجانبين)</h3>
              <Field label="عرض الحافة (م، 0 = بلا)"><Num value={style.lip_width_m} min={0} max={6} step={0.1} onChange={(v) => setStyle({ lip_width_m: v })} /></Field>
              <SurfacePick value={style.lip_surface} a={style.lip_color_a} b={style.lip_color_b} onChange={(v) => setStyle({ lip_surface: v })} />
              <PackPick value={style.lip_pack} onChange={(lip_pack) => setStyle({ lip_pack })} />
              <Col label="لون الحافة 1" value={style.lip_color_a} onChange={(v) => setStyle({ lip_color_a: v })} /><Col label="لون الحافة 2" value={style.lip_color_b} onChange={(v) => setStyle({ lip_color_b: v })} />
              <h3>الجدار الجانبي (سُمك الأرض)</h3>
              <Field label="العمق تحت السطح (م)"><Num value={style.wall_depth_m} min={0} max={40} step={0.5} onChange={(v) => setStyle({ wall_depth_m: v })} /></Field>
              <SurfacePick value={style.wall_surface} a={style.wall_color_a} b={style.wall_color_b} onChange={(v) => setStyle({ wall_surface: v })} />
              <PackPick value={style.wall_pack} onChange={(wall_pack) => setStyle({ wall_pack })} />
              <Col label="لون الجدار 1" value={style.wall_color_a} onChange={(v) => setStyle({ wall_color_a: v })} /><Col label="لون الجدار 2" value={style.wall_color_b} onChange={(v) => setStyle({ wall_color_b: v })} />
              <h3>سياج</h3>
              <Field label="ارتفاع السياج (م، 0 = بلا)"><Num value={style.rail_height_m} min={0} max={6} step={0.1} onChange={(v) => setStyle({ rail_height_m: v })} /></Field>
              <Col label="لون السياج" value={style.rail_color} onChange={(v) => setStyle({ rail_color: v })} />
            </>}
          </>}

          {tab === "bg" && <>
            <h2>قوالب جاهزة</h2>
            <div className="adds">{themes.map((t) => <button key={t.id} onClick={async () => { try { const n = await applyTheme(t.id, stage); hist.current.push(key); setStageRaw(n); setStyleSel("main"); setDecorSel(null); } catch (e: any) { setErr(String(e.message)); } }}>{t.label}</button>)}</div>
            <p className="hint">القالب يستبدل الأنماط والخلفية والسماء (المسار يبقى). عدّل بعده كما تشاء.</p>
            <h2>السماء والضوء</h2>
            <Col label="أعلى السماء" value={stage.sky.top} onChange={(v) => edit((s) => { s.sky.top = v; })} />
            <Col label="الأفق" value={stage.sky.horizon} onChange={(v) => edit((s) => { s.sky.horizon = v; })} />
            <Col label="لون الضباب" value={stage.sky.fog_color} onChange={(v) => edit((s) => { s.sky.fog_color = v; })} />
            <Field label="كثافة الضباب"><Num value={stage.sky.fog_density * 1000} min={0} max={30} step={0.2} onChange={(v) => edit((s) => { s.sky.fog_density = v / 1000; })} /></Field>
            <Field label="ارتفاع الشمس (°)"><Num value={stage.sky.sun_elevation_deg} min={2} max={90} step={1} onChange={(v) => edit((s) => { s.sky.sun_elevation_deg = v; })} /></Field>
            <Field label="اتجاه الشمس (°)"><Num value={stage.sky.sun_azimuth_deg} min={0} max={360} step={5} onChange={(v) => edit((s) => { s.sky.sun_azimuth_deg = v; })} /></Field>
            <Col label="لون الشمس" value={stage.sky.sun_color} onChange={(v) => edit((s) => { s.sky.sun_color = v; })} />
            <Field label="قوة الشمس"><Num value={stage.sky.sun_energy} min={0} max={4} step={0.05} onChange={(v) => edit((s) => { s.sky.sun_energy = v; })} /></Field>
            <h2>الأرض / البحر تحت المسار</h2>
            <Field label="النوع"><Sel value={stage.ground.kind} onChange={(v) => edit((s) => { s.ground.kind = v; })} options={[["none", "بلا"], ["ground", "أرض"], ["sea", "بحر"]]} /></Field>
            {stage.ground.kind !== "none" && <>
              <SurfacePick value={stage.ground.surface} a={stage.ground.color_a} b={stage.ground.color_b} onChange={(v) => edit((s) => { s.ground.surface = v; })} />
              <PackPick value={stage.ground.pack} onChange={(pack) => edit((s) => { s.ground.pack = pack; })} />
              <Col label="اللون 1" value={stage.ground.color_a} onChange={(v) => edit((s) => { s.ground.color_a = v; })} /><Col label="اللون 2" value={stage.ground.color_b} onChange={(v) => edit((s) => { s.ground.color_b = v; })} />
              <Field label="المنسوب (م، فارغ = تلقائي)"><input type="number" step={1} value={stage.ground.level_m ?? ""} placeholder="تلقائي" onChange={(e) => edit((s) => { s.ground.level_m = e.target.value === "" ? null : parseFloat(e.target.value); })} /></Field>
              <Field label="الامتداد حول المسار (م)"><Num value={stage.ground.margin_m} min={50} max={4000} step={50} onChange={(v) => edit((s) => { s.ground.margin_m = v; })} /></Field>
            </>}
            <h2>طبقات الخلفية</h2>
            <div className="row"><button onClick={() => edit((s) => { const l: DecorLayer = { id: uid("layer", s.decor.map((d) => d.id)), kind: "tree", side: "both", dist_min_m: 14, dist_max_m: 90, count: 50, height_m: 10, size_min: 0.8, size_max: 1.3, color: "#2f8f3a", color2: "#58c04e", anchor: "ground", y_offset_m: 0, seed: 1 }; s.decor.push(l); setDecorSel(l.id); })}>+ طبقة</button></div>
            <ol className="plist">{stage.decor.map((d) => <li key={d.id} className={d.id === decorSel ? "on" : ""} onClick={() => setDecorSel(d.id)}><b>{DECOR_LABEL[d.kind]}</b><em>{d.id} · {d.count}</em></li>)}</ol>
            {(() => { const d = stage.decor.find((x) => x.id === decorSel); if (!d) return null; const u = (patch: Partial<DecorLayer>) => edit((s) => { Object.assign(s.decor.find((x) => x.id === decorSel)!, patch); });
              return <div className="editor">
                <div className="row"><button className="danger" onClick={() => edit((s) => { s.decor = s.decor.filter((x) => x.id !== decorSel); setDecorSel(null); })}>حذف الطبقة</button></div>
                <Field label="النوع"><Sel value={d.kind} onChange={(v: DecorKind) => u({ kind: v })} options={(Object.keys(DECOR_LABEL) as DecorKind[]).map((k) => [k, DECOR_LABEL[k]] as [DecorKind, string])} /></Field>
                <Field label="الجانب"><Sel value={d.side} onChange={(v) => u({ side: v })} options={[["both", "الجانبان"], ["left", "يسار"], ["right", "يمين"], ["around", "حول المسار"]]} /></Field>
                <Field label="أقرب مسافة من المسار (م)"><Num value={d.dist_min_m} min={0} max={3000} step={2} onChange={(v) => u({ dist_min_m: v })} /></Field>
                <Field label="أبعد مسافة (م)"><Num value={d.dist_max_m} min={1} max={4000} step={5} onChange={(v) => u({ dist_max_m: v })} /></Field>
                <Field label="العدد"><Num value={d.count} min={0} max={400} step={5} onChange={(v) => u({ count: Math.round(v) })} /></Field>
                <Field label="الارتفاع الأساسي (م)"><Num value={d.height_m} min={0.2} max={600} step={0.5} onChange={(v) => u({ height_m: v })} /></Field>
                <Field label="تفاوت الحجم من"><Num value={d.size_min} min={0.1} max={5} step={0.05} onChange={(v) => u({ size_min: v })} /></Field>
                <Field label="إلى"><Num value={d.size_max} min={0.1} max={5} step={0.05} onChange={(v) => u({ size_max: v })} /></Field>
                <Col label="اللون (القاعدة)" value={d.color} onChange={(v) => u({ color: v })} /><Col label="اللون (القمة)" value={d.color2} onChange={(v) => u({ color2: v })} />
                <Field label="الارتكاز"><Sel value={d.anchor} onChange={(v) => u({ anchor: v })} options={[["ground", "على الأرض/البحر"], ["track", "بمستوى المسار"], ["sky", "في السماء"]]} /></Field>
                <Field label="إزاحة رأسية (م)"><Num value={d.y_offset_m} min={-500} max={1000} step={1} onChange={(v) => u({ y_offset_m: v })} /></Field>
                <Field label="بذرة التوزيع"><Num value={d.seed} min={1} max={9999} step={1} onChange={(v) => u({ seed: Math.round(v) })} /></Field>
              </div>; })()}
          </>}

          {tab === "zones" && <>
            <h2>مناطق اللعب</h2>
            {!spline ? <>
              <p className="hint">ارسم المناطق مباشرة على المخطط ثنائي الأبعاد: اسحب على المسار لتحديد موضع الأعداء أو العملات… حوّل المسار إلى نقاط أولاً.</p>
              <button onClick={() => switchPath("spline")}>تحويل إلى رسم 2D</button>
            </> : <>
              <p className="hint">اختر النوع ثم <b>اسحب على المسار في المخطط</b> لإنشاء منطقة. اسحب طرفيها لتغيير الطول. العدد والنمط يُضبطان هنا.</p>
              <div className="adds">{(Object.keys(ZONE_LABEL) as ZoneKind[]).map((k) => <button key={k} className={zoneKind === k ? "on" : ""} style={{ borderColor: ZONE_COLOR[k] }} onClick={() => setZoneKind(k)}>{ZONE_LABEL[k]}</button>)}</div>
            </>}
            <ol className="plist">{stage.zones.map((z) => <li key={z.id} className={z.id === zoneSel ? "on" : ""} onClick={() => setZoneSel(z.id)}><b style={{ color: ZONE_COLOR[z.kind] }}>{ZONE_LABEL[z.kind]}{z.label ? ` · ${z.label}` : ""}</b><em>{Math.round(z.s0_m)}–{Math.round(z.s1_m)}م · ×{z.count}</em></li>)}</ol>
            {!stage.zones.length && spline && <p className="mute">لا مناطق بعد — اسحب على المسار.</p>}
            {(() => { const z = stage.zones.find((q) => q.id === zoneSel); if (!z) return null; const u = (patch: Partial<Zone>) => edit((s) => { Object.assign(s.zones.find((q) => q.id === zoneSel)!, patch); });
              const len = m?.length_m ?? 0;
              return <div className="editor">
                <div className="row">
                  <button onClick={() => edit((s) => { const c = { ...z, id: uid("z", s.zones.map((q) => q.id)), s0_m: Math.min(len, z.s1_m + 4), s1_m: Math.min(len, z.s1_m + 4 + (z.s1_m - z.s0_m)) }; s.zones.push(c); setZoneSel(c.id); })}>نسخ</button>
                  <button className="danger" onClick={() => edit((s) => { s.zones = s.zones.filter((q) => q.id !== zoneSel); setZoneSel(null); })}>حذف</button>
                </div>
                <Field label="النوع"><Sel value={z.kind} onChange={(v) => u({ kind: v })} options={(Object.keys(ZONE_LABEL) as ZoneKind[]).map((k) => [k, ZONE_LABEL[k]] as [ZoneKind, string])} /></Field>
                <Field label="وسم"><input value={z.label} onChange={(e) => u({ label: e.target.value })} /></Field>
                {z.kind === "enemy" && <Field label="نوع العدو (اسم لمشهدك)"><input value={z.enemy_type} placeholder="crab" onChange={(e) => u({ enemy_type: e.target.value.replace(/[^A-Za-z0-9_-]/g, "_") })} /></Field>}
                <Field label="من (م على المسار)"><Num value={z.s0_m} min={0} max={Math.max(len, 1)} step={1} onChange={(v) => u({ s0_m: Math.min(v, z.s1_m - 1) })} /></Field>
                <Field label="إلى (م)"><Num value={z.s1_m} min={0} max={Math.max(len, 1)} step={1} onChange={(v) => u({ s1_m: Math.max(v, z.s0_m + 1) })} /></Field>
                <Field label="العدد"><Num value={z.count} min={1} max={200} step={1} onChange={(v) => u({ count: Math.round(v) })} /></Field>
                <Field label="النمط"><Sel<ZonePattern> value={z.pattern} onChange={(v) => u({ pattern: v })} options={(Object.keys(PATTERN_LABEL) as ZonePattern[]).map((k) => [k, PATTERN_LABEL[k]] as [ZonePattern, string])} /></Field>
                <Field label="انتشار عرضي (م)"><Num value={z.spread_m} min={0} max={30} step={0.5} onChange={(v) => u({ spread_m: v })} /></Field>
                <Field label="ارتفاع عن السطح (م)"><Num value={z.up_m} min={-5} max={50} step={0.5} onChange={(v) => u({ up_m: v })} /></Field>
                {z.pattern === "arc" && <Field label="ارتفاع القوس (م)"><Num value={z.arc_height_m} min={0} max={30} step={0.5} onChange={(v) => u({ arc_height_m: v })} /></Field>}
                {z.pattern === "patrol" && <Field label="مدى الدورية (م)"><Num value={z.patrol_m} min={1} max={60} step={1} onChange={(v) => u({ patrol_m: v })} /></Field>}
                <Field label="ارتفاع صندوق الكشف (م)"><Num value={z.height_m} min={1} max={60} step={1} onChange={(v) => u({ height_m: v })} /></Field>
                <Field label="بذرة"><Num value={z.seed} min={1} max={9999} step={1} onChange={(v) => u({ seed: Math.round(v) })} /></Field>
              </div>; })()}
          </>}

          {tab === "marks" && <>
            <h2>علامات المرحلة</h2>
            <p className="hint">تُصدَّر كعقد Marker3D (بداية، نهاية، نقاط حفظ، نوابض، عناصر…) تضع عندها كائنات لعبتك.</p>
            <div className="adds">{(Object.keys(MARKER_LABEL) as MarkerKind[]).map((k) => <button key={k} disabled={!segIds.length} onClick={() => edit((s) => { const cur = spline ? selPt : sel; const mk: Marker = { id: uid(k, s.markers.map((x) => x.id)), kind: k, piece: cur && segIds.some(([i]) => i === cur) ? cur : segIds[0][0], t: 0.5, lateral_m: 0, up_m: 0, label: "" }; s.markers.push(mk); setMarkSel(mk.id); })}>+ {MARKER_LABEL[k]}</button>)}</div>
            <ol className="plist">{stage.markers.map((x) => <li key={x.id} className={x.id === markSel ? "on" : ""} onClick={() => setMarkSel(x.id)}><b>{MARKER_LABEL[x.kind]}</b><em>{x.piece} @ {Math.round(x.t * 100)}%</em></li>)}</ol>
            {(() => { const x = stage.markers.find((q) => q.id === markSel); if (!x) return null; const u = (patch: Partial<Marker>) => edit((s) => { Object.assign(s.markers.find((q) => q.id === markSel)!, patch); });
              return <div className="editor">
                <div className="row"><button className="danger" onClick={() => edit((s) => { s.markers = s.markers.filter((q) => q.id !== markSel); setMarkSel(null); })}>حذف</button></div>
                <Field label="القطعة"><Sel value={x.piece} onChange={(v) => u({ piece: v })} options={segIds} /></Field>
                <Field label="الموضع على القطعة (%)"><Num value={Math.round(x.t * 100)} min={0} max={100} step={5} onChange={(v) => u({ t: v / 100 })} /></Field>
                <Field label="إزاحة جانبية (م)"><Num value={x.lateral_m} min={-200} max={200} step={0.5} onChange={(v) => u({ lateral_m: v })} /></Field>
                <Field label="ارتفاع عن السطح (م)"><Num value={x.up_m} min={-50} max={200} step={0.5} onChange={(v) => u({ up_m: v })} /></Field>
                <Field label="وسم"><input value={x.label} onChange={(e) => u({ label: e.target.value })} /></Field>
              </div>; })()}
          </>}

          {tab === "file" && <>
            <h2>المشروع</h2>
            <Field label="اسم المرحلة (لاتيني)"><input value={stage.name} onChange={(e) => edit((s) => { s.name = e.target.value.replace(/[^A-Za-z0-9_-]/g, "_"); })} /></Field>
            <div className="adds">
              <button onClick={async () => { hist.current.push(key); setStageRaw(await fetchSample()); setSel(null); }}>مرحلة تجريبية</button>
              <button onClick={() => { hist.current.push(key); setStageRaw({ ...stage, pieces: [], points: [], markers: [] }); setSel(null); setSelPt(null); }}>مسار فارغ</button>
              <button onClick={undo}>تراجع (Ctrl+Z)</button>
              <button onClick={saveProject}>حفظ المشروع</button>
              <label className="btn">فتح مشروع<input type="file" accept=".json" hidden onChange={(e) => e.target.files?.[0] && openProject(e.target.files[0])} /></label>
            </div>
            <h2>التصدير إلى Godot</h2>
            <button className="primary" disabled={busy || !segIds.length} onClick={doExport}>تصدير المرحلة (ZIP)</button>
            <p className="hint">يحتوي World_Game/platformer/{stage.name}/ : مشهد جاهز (.tscn) فيه المسار والتصادم (يُنشأ عند التشغيل) والسماء والضوء والخلفية والعلامات، وملف stage.json بنقاط المسار، و stage_loader.gd بدوال path_point(s) و closest_s(pos) لربط متحكم لاعبك. لا يحتوي project.godot: انسخ المجلد إلى مشروعك وافتح المشهد.</p>
            <button onClick={shot}>التقاط صورة للعرض الحالي</button>
          </>}
        </div>
      </aside>

      <main className="work">
        <div className="toolbar">
          <div className="seg"><button className={mode === "orbit" ? "on" : ""} onClick={() => setMode("orbit")}>عرض المصمم</button><button className={mode === "run" ? "on" : ""} onClick={() => setMode("run")} disabled={!preview?.samples.pos.length}>▶ تجربة اللعب</button></div>
          {spline && <div className="seg"><button className={layout === "2d" ? "on" : ""} onClick={() => setLayout("2d")}>رسم 2D</button><button className={layout === "split" ? "on" : ""} onClick={() => setLayout("split")}>مقسوم</button><button className={layout === "3d" ? "on" : ""} onClick={() => setLayout("3d")}>3D</button></div>}
          {mode === "orbit" && <><button onClick={() => api.current?.fit()}>إطار كامل</button><button onClick={() => api.current?.top()}>من أعلى</button><button onClick={() => api.current?.side()}>من الجانب</button></>}
          <button onClick={() => setShowPlan((v) => !v)}>{showPlan ? "إخفاء المخطط" : "إظهار المخطط"}</button>
          <span className="grow" /><span className="mute">{perf}</span>
        </div>
        <div className={`stack ${spline ? "l-" + layout : ""}`}>
          {spline && <div className="pe-wrap"><PlanEditor stage={stage} preview={preview} sel={selPt} snap={snap} onSelect={setSelPt} onBegin={begin}
            onMove={(id, x, z) => live((s) => { const p = s.points.find((q) => q.id === id); if (p) { p.x = x; p.z = z; } })} onMoveY={(id, y) => live((s) => { const p = s.points.find((q) => q.id === id); if (p) p.y = y; })} onAdd={addPoint}
            tool={tab === "zones" ? "zone" : "draw"} zoneSel={zoneSel} onZoneSelect={(id) => { setZoneSel(id); }}
            onZoneCreate={(s0, s1) => edit((s) => { const z = defaultZone(zoneKind, uid("z", s.zones.map((q) => q.id)), s0, s1); s.zones.push(z); setZoneSel(z.id); })}
            onZoneResize={(id, s0, s1) => live((s) => { const z = s.zones.find((q) => q.id === id); if (z) { z.s0_m = Math.min(s0, s1); z.s1_m = Math.max(s0, s1); } })} /></div>}
          <Viewport3D preview={preview} stage={stage} selIndex={selIndex} mode={mode} apiRef={api} onStats={setPerf} />
        </div>
        {showPlan && !spline && <PlanView preview={preview} selIndex={selIndex} ids={stage.pieces.map((p) => p.id)} onPick={(i) => { const p = stage.pieces[i]; if (p) { setSel(p.id); setTab("path"); } }} />}
      </main>
    </div>
  );
}

function SurfacePick({ value, a, b, onChange }: { value: Style["surface"]; a: string; b: string; onChange: (v: Style["surface"]) => void }) {
  return <div className="surfs">{SURFACES.map((s) => <button key={s.id} className={value === s.id ? "on" : ""} title={s.label} onClick={() => onChange(s.id)}><img src={textureUrl(s.id, a, b)} alt={s.label} /><span>{s.label}</span></button>)}</div>;
}

/** خامة واقعية CC0 من Poly Haven: بحث ← تنزيل مرة واحدة إلى الكاش ← تُطبَّق في المعاينة وتُضمَّن في تصدير GLB (لون + Normal + خشونة). */
function PackPick({ value, onChange }: { value?: string | null; onChange: (v: string | null) => void }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<TexHit[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const search = async (query: string) => {
    setErr(""); setBusy("search");
    try { setHits(await texSearch("polyhaven", query)); } catch (e) { setErr(String((e as Error).message)); } finally { setBusy(null); }
  };
  const pick = async (h: TexHit) => {
    setErr(""); setBusy(h.id);
    try { const r = await texFetch(h.provider, h.id); onChange(r.ref); setOpen(false); } catch (e) { setErr(String((e as Error).message)); } finally { setBusy(null); }
  };
  return <div className="packpick">
    <div className="row">
      <button onClick={() => { setOpen(!open); if (!open && !hits.length) void search(""); }}>{value ? "تغيير الخامة الواقعية" : "خامة واقعية (Poly Haven)"}</button>
      {value && <button className="danger" onClick={() => onChange(null)}>إزالة</button>}
    </div>
    {value && <p className="hint">الخامة الحالية: {value.replace("cc0:polyhaven/", "")}</p>}
    {open && <div className="packbox">
      <div className="row"><input value={q} placeholder="مثال: rock, grass, wood, brick" onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && void search(q)} /><button onClick={() => void search(q)}>بحث</button></div>
      {busy === "search" && <p className="hint">جارٍ البحث…</p>}
      {err && <p className="hint" style={{ color: "#e5484d" }}>{err}</p>}
      <div className="surfs">{hits.map((h) => <button key={h.id} title={h.name} disabled={busy !== null} onClick={() => void pick(h)}>{h.thumb && <img src={h.thumb} alt={h.name} />}<span>{busy === h.id ? "…" : h.name}</span></button>)}</div>
      <p className="hint">CC0 — تُنزَّل مرة واحدة وتعمل بعدها أوفلاين.</p>
    </div>}
  </div>;
}
