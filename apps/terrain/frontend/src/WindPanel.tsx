import type { Project, Wind } from "./types";

const Slider = ({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) => (
  <label className="field"><span>{label}: {Number.isInteger(step) ? value : value.toFixed(2)}</span><input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>
);
const COMPASS = ["شمال", "شمال شرق", "شرق", "جنوب شرق", "جنوب", "جنوب غرب", "غرب", "شمال غرب"];

/** الرياح: اهتزاز الأشجار والأعشاب (شادر)، وغبار وأوراق متساقطة حول اللاعب. تظهر حيّة في معاينة 3D وتُصدَّر جاهزة إلى Godot (مجلد wind). */
export default function WindPanel({ project, set }: { project: Project; set: (fn: (p: Project) => void) => void }) {
  const W = project.wind;
  const up = (patch: Partial<Wind>) => set((p) => { Object.assign(p.wind, patch); });
  return (
    <section className="late" data-tab="look">
      <h2>الرياح والغبار والأوراق</h2>
      <label className="check"><input type="checkbox" checked={W.enabled} onChange={(e) => up({ enabled: e.target.checked })} /> تفعيل الرياح</label>
      {W.enabled && <>
        <Slider label={`الاتجاه (نحو ${COMPASS[Math.round(W.direction_deg / 45) % 8]})`} value={W.direction_deg} min={0} max={360} step={5} onChange={(v) => up({ direction_deg: v })} />
        <Slider label="القوة" value={W.strength} min={0} max={1} step={0.05} onChange={(v) => up({ strength: v })} />
        <Slider label="العصفات" value={W.gust} min={0} max={1} step={0.05} onChange={(v) => up({ gust: v })} />
        <Slider label="سرعة الاهتزاز" value={W.speed} min={0.1} max={4} step={0.1} onChange={(v) => up({ speed: v })} />
        <Slider label="تمايل الأشجار" value={W.tree_sway} min={0} max={3} step={0.1} onChange={(v) => up({ tree_sway: v })} />
        <Slider label="تمايل الشجيرات" value={W.bush_sway} min={0} max={3} step={0.1} onChange={(v) => up({ bush_sway: v })} />
        <Slider label="تمايل الأعشاب" value={W.grass_sway} min={0} max={3} step={0.1} onChange={(v) => up({ grass_sway: v })} />
        <label className="check"><input type="checkbox" checked={W.leaves} onChange={(e) => up({ leaves: e.target.checked })} /> أوراق متساقطة</label>
        {W.leaves && <Slider label="عدد الأوراق" value={W.leaves_amount} min={10} max={400} step={10} onChange={(v) => up({ leaves_amount: v })} />}
        <label className="check"><input type="checkbox" checked={W.dust} onChange={(e) => up({ dust: e.target.checked })} /> غبار</label>
        {W.dust && <Slider label="كمية الغبار" value={W.dust_amount} min={10} max={400} step={10} onChange={(v) => up({ dust_amount: v })} />}
        <p className="hint">الأعداد صغيرة عمداً لأجهزة 4 جيجا. تحتاج موديلات في مكتبة الطبيعة لتتمايل (الأشكال البديلة تتمايل أيضاً). تظهر في معاينة 3D وتُصدَّر في World_Game/wind.</p>
      </>}
    </section>
  );
}
