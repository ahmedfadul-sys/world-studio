import { useEffect, useState, type ReactNode } from "react";
import { hdriFetch, hdriSearch, type HdriHit, type HdriRecord } from "./api";
import type { Lighting, Project } from "./types";

const Slider = ({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) => (
  <label className="field"><span>{label}: {Number.isInteger(step) ? value : value.toFixed(2)}</span><input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>
);
const Row = ({ children }: { children: ReactNode }) => <div className="row">{children}</div>;

const QUALITY_HINT: Record<Lighting["quality"], string> = {
  low: "Compatibility: أخف ما يعمل على أقدم الأجهزة (4 جيجا): ظل واحد قريب، بلا ضباب ولا تأثيرات شاشة، سماء 1K.",
  medium: "Mobile: ظلان متدرجان وضباب خفيف، سماء 1K. التوازن الموصى به لـ 4 جيجا.",
  high: "Forward+: ظلال بأربع طبقات، SSAO وتوهج وضباب، سماء 2K. يحتاج كرتاً أقوى.",
};

/** الإضاءة: سماء HDRI من Poly Haven (CC0) تعطي ضوء المحيط والانعكاس، والشمس تُشتق من موضعها في السماء. تُصدَّر جاهزة إلى Godot. */
export default function LightingPanel({ project, set }: { project: Project; set: (fn: (p: Project) => void) => void }) {
  const L = project.lighting;
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<HdriHit[] | null>(null);
  const [credit, setCredit] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rec, setRec] = useState<HdriRecord | null>(null);
  const up = (patch: Partial<Lighting>) => set((p) => { Object.assign(p.lighting, patch); });

  // وصف السماء المختارة (يُنزَّل عند الحاجة إن كان المشروع من جهاز آخر)
  useEffect(() => {
    if (!L.hdri) { setRec(null); return; }
    let ok = true;
    hdriFetch(L.hdri, "1k").then((r) => { if (ok) { setRec(r); setErr(null); } }).catch((e) => { if (ok) setErr(String((e as Error).message)); });
    return () => { ok = false; };
  }, [L.hdri]);

  const search = async () => { setErr(null); setBusy("search"); try { const r = await hdriSearch(q); setHits(r.results); setCredit(r.credit); } catch (e) { setErr(String((e as Error).message)); setHits(null); } setBusy(null); };
  const pick = async (id: string) => {
    setErr(null); setBusy(id);
    try { const r = await hdriFetch(id, "1k"); setRec(r); up({ hdri: id }); } catch (e) { setErr(String((e as Error).message)); }
    setBusy(null);
  };

  return (
    <section data-tab="look">
      <h2>الإضاءة والسماء (HDRI)</h2>
      <p className="hint">سماء حقيقية من Poly Haven (CC0) تُضيء العالم وتنعكس عليه، والشمس والظل يتبعان موضع الشمس فيها تلقائياً. تظهر في المعاينة ثلاثية الأبعاد وتُدمج في مجلد التصدير لتنسخه إلى لعبتك في Godot 4.7.</p>
      <Row>
        <input dir="ltr" style={{ minWidth: 0, flex: 1 }} placeholder="sunset, forest, overcast, desert…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} aria-label="بحث عن سماء" />
        <button onClick={search} disabled={busy === "search"}>{busy === "search" ? "…" : "بحث"}</button>
      </Row>
      {err && <div className="msg error">{err}</div>}
      {hits && !hits.length && <p className="hint">لا نتائج.</p>}
      {hits && <div className="texgrid">{hits.map((h) => (
        <button key={h.id} className={"texcard" + (L.hdri === h.id ? " on" : "")} disabled={busy !== null} onClick={() => pick(h.id)} title={h.categories.join(" · ")}>
          {h.thumb ? <img src={h.thumb} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <span className="noimg">▦</span>}
          <span dir="ltr">{h.name}</span>{busy === h.id && <em>جارٍ التنزيل…</em>}
        </button>))}</div>}
      {credit && <p className="hint" dir="ltr">{credit} · Powered by Poly Haven</p>}
      {L.hdri && <div className="msg">السماء الحالية: <b dir="ltr">{rec?.name ?? L.hdri}</b>{rec && <> — {rec.has_sun ? `شمس عند سمت ${rec.sun_azimuth.toFixed(0)}° وارتفاع ${rec.sun_elevation.toFixed(0)}°` : "سماء غائمة (ضوء ناعم)"}</>}
        <button onClick={() => up({ hdri: null })} style={{ marginInlineStart: 8 }}>إزالة</button></div>}
      <label className="field"><span>الجودة (تؤثر في المعاينة والتصدير)</span>
        <select value={L.quality} onChange={(e) => up({ quality: e.target.value as Lighting["quality"] })}>
          <option value="low">منخفضة — أجهزة ضعيفة</option><option value="medium">متوسطة — موصى بها لـ 4 جيجا</option><option value="high">عالية</option></select></label>
      <p className="hint">{QUALITY_HINT[L.quality]}</p>
      <Slider label="التعريض (EV)" value={L.exposure} min={-4} max={4} step={0.25} onChange={(v) => up({ exposure: v })} />
      {L.hdri && <>
        <Slider label="دوران السماء (°)" value={L.hdri_rotation_deg} min={-180} max={180} step={5} onChange={(v) => up({ hdri_rotation_deg: v })} />
        <Slider label="قوة السماء" value={L.sky_energy} min={0} max={3} step={0.05} onChange={(v) => up({ sky_energy: v })} />
        <label className="check"><input type="checkbox" checked={L.sun_from_hdri} onChange={(e) => up({ sun_from_hdri: e.target.checked })} /> الشمس من موضعها في السماء</label>
      </>}
      <Slider label="قوة الشمس" value={L.sun_energy} min={0} max={3} step={0.05} onChange={(v) => up({ sun_energy: v })} />
      <Slider label="الإضاءة المحيطة" value={L.ambient_energy} min={0} max={3} step={0.05} onChange={(v) => up({ ambient_energy: v })} />
      {(!L.hdri || !L.sun_from_hdri) && <p className="hint">زاوية الشمس اليدوية تُؤخذ من «ارتفاع الشمس/اتجاهها» في قسم الجو أدناه.</p>}
    </section>
  );
}
