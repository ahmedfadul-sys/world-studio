import { useEffect, useState } from "react";
import { moodPresets, type MoodPreset } from "./api";
import type { Mood, Project } from "./types";

const Slider = ({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) => (
  <label className="field"><span>{label}: {Number.isInteger(step) ? value : value.toFixed(2)}</span><input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>
);

const QUICK: [string, number][] = [["فجر", 5.8], ["صباح", 9], ["ظهر", 12], ["عصر", 15.5], ["غروب", 18], ["ليل", 23]];
const clock = (h: number) => { const m = Math.round(h * 60) % 1440; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };

/** الأجواء: سماء إجرائية وغيوم تتبع الرياح وضباب ووقت اليوم، بأنماط جاهزة (واقعي، مظلم دائماً، بلون معيّن…). تحلّ محل سماء HDRI وتُصدَّر جاهزة إلى Godot. */
export default function MoodPanel({ project, set }: { project: Project; set: (fn: (p: Project) => void) => void }) {
  const M = project.mood;
  const [presets, setPresets] = useState<Record<string, MoodPreset>>({});
  useEffect(() => { moodPresets().then(setPresets).catch(() => undefined); }, []);
  const up = (patch: Partial<Mood>) => set((p) => { Object.assign(p.mood, patch); });
  const apply = (id: string) => { const { label: _l, ...v } = presets[id]; void _l; up({ ...v, preset: id, enabled: true }); };   // eslint-disable-line
  return (
    <section data-tab="look">
      <h2>الأجواء ووقت اليوم</h2>
      <label className="check"><input type="checkbox" checked={M.enabled} onChange={(e) => up({ enabled: e.target.checked })} /> سماء إجرائية بغيوم وضباب (تحلّ محل سماء HDRI)</label>
      {M.enabled && <>
        <label className="field"><span>نمط جاهز</span>
          <select value={presets[M.preset] ? M.preset : ""} onChange={(e) => e.target.value && apply(e.target.value)}>
            <option value="">— مخصّص —</option>{Object.entries(presets).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></label>
        <Slider label={`وقت اليوم ${clock(M.time_h)}`} value={M.time_h} min={0} max={24} step={0.1} onChange={(v) => up({ time_h: v })} />
        <div className="row">{QUICK.map(([n, h]) => <button key={n} onClick={() => up({ time_h: h })}>{n}</button>)}</div>
        <Slider label={M.cycle_minutes > 0 ? `دورة نهار وليل حيّة: اليوم كله = ${M.cycle_minutes} دقيقة` : "دورة نهار وليل حيّة: متوقفة (وقت ثابت)"} value={M.cycle_minutes} min={0} max={120} step={1} onChange={(v) => up({ cycle_minutes: v })} />
        {M.cycle_minutes > 0 && <p className="hint">تبدأ الدورة من «وقت اليوم» أعلاه. في معاينة المتصفح تُسرَّع الدورة (يوم كامل خلال 90 ثانية كحدّ أقصى) لتراها؛ في Godot تجري بالسرعة المحددة.</p>}
        <Slider label="كثافة الغيوم" value={M.cloud_cover} min={0} max={1} step={0.05} onChange={(v) => up({ cloud_cover: v })} />
        <Slider label="سرعة الغيوم (مع الرياح)" value={M.cloud_speed} min={0} max={5} step={0.1} onChange={(v) => up({ cloud_speed: v })} />
        <Slider label="قتامة الغيوم (عاصفة)" value={M.cloud_dark} min={0} max={1} step={0.05} onChange={(v) => up({ cloud_dark: v })} />
        <Slider label="كثافة الضباب" value={M.fog_mult} min={0} max={8} step={0.1} onChange={(v) => up({ fog_mult: v })} />
        <Slider label="غبش الأفق" value={M.haze} min={0} max={1} step={0.05} onChange={(v) => up({ haze: v })} />
        <Slider label="النجوم (ليلاً)" value={M.stars} min={0} max={1} step={0.05} onChange={(v) => up({ stars: v })} />
        <Slider label="قوة الإضاءة" value={M.light_mult} min={0} max={2} step={0.05} onChange={(v) => up({ light_mult: v })} />
        <label className="field"><span>لون الجو (للسماء والضباب والضوء والغيوم معاً)</span><input type="color" value={M.tint} onChange={(e) => up({ tint: e.target.value, tint_strength: M.tint_strength || 0.5 })} /></label>
        <Slider label="قوة اللون" value={M.tint_strength} min={0} max={1} step={0.05} onChange={(v) => up({ tint_strength: v })} />
        <p className="hint">الغيوم تنجرف باتجاه الرياح وقوتها (قسم الرياح). الجو الملوّن والمظلم يبقيان مقروءين ولا يصيران أسودين تماماً. الضباب الحجمي يعمل في الجودة العالية فقط، والباقي ضباب خفيف. كل شيء يُصدَّر جاهزاً في World_Game/sky ويُحمَّل من مشاهد المراحل دون إعداد يدوي.</p>
      </>}
    </section>
  );
}
