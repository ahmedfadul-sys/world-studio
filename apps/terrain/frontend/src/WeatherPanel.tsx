import { useEffect, useState } from "react";
import { weatherPresets, moodPresets, type WeatherPreset, type MoodPreset } from "./api";
import type { Project, Weather } from "./types";

const Slider = ({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) => (
  <label className="field"><span>{label}: {value.toFixed(2)}</span><input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>
);
const KIND_LABEL: Record<Weather["kind"], string> = { rain: "مطر", snow: "ثلج", sand: "غبار رملي" };

/** الطقس: مطر وثلج وعاصفة رملية. الجسيمات تتبع الكاميرا في المعاينة وفي Godot، والأرض تبتلّ أو تُغطّى بالثلج، والاتجاه من الرياح. */
export default function WeatherPanel({ project, set }: { project: Project; set: (fn: (p: Project) => void) => void }) {
  const W = project.weather;
  const [presets, setPresets] = useState<Record<string, WeatherPreset>>({});
  const [moods, setMoods] = useState<Record<string, MoodPreset>>({});
  useEffect(() => { weatherPresets().then(setPresets).catch(() => undefined); moodPresets().then(setMoods).catch(() => undefined); }, []);
  const up = (patch: Partial<Weather>) => set((p) => { Object.assign(p.weather, patch); });
  const apply = (id: string) => {
    const pr = presets[id]; if (!pr) return;
    set((p) => {
      const { label: _l, mood, ...v } = pr; void _l;
      Object.assign(p.weather, v, { preset: id, enabled: true });
      const mp = moods[mood];
      if (mp) { const { label: _m, ...mv } = mp; void _m; Object.assign(p.mood, mv, { preset: mood, enabled: true }); }      // سماء وضباب مناسبان للطقس
    });
  };
  return (
    <section data-tab="look">
      <h2>الطقس (مطر وثلج وعاصفة رملية)</h2>
      <label className="check"><input type="checkbox" checked={W.enabled} onChange={(e) => up({ enabled: e.target.checked })} /> تفعيل الطقس</label>
      {W.enabled && <>
        <label className="field"><span>نمط جاهز (يضبط السماء والضباب معه)</span>
          <select value={presets[W.preset] ? W.preset : ""} onChange={(e) => e.target.value && apply(e.target.value)}>
            <option value="">— مخصّص —</option>{Object.entries(presets).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></label>
        <label className="field"><span>النوع</span>
          <select value={W.kind} onChange={(e) => up({ kind: e.target.value as Weather["kind"], preset: "" })}>{(Object.keys(KIND_LABEL) as Weather["kind"][]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}</select></label>
        <Slider label="الشدة" value={W.intensity} min={0} max={1} step={0.05} onChange={(v) => up({ intensity: v })} />
        {W.kind === "rain" && <label className="check"><input type="checkbox" checked={W.wet_ground} onChange={(e) => up({ wet_ground: e.target.checked })} /> أرض مبللة (أغمق وألمع)</label>}
        {W.kind === "snow" && <Slider label="تغطية الثلج على الأرض" value={W.snow_cover} min={0} max={1} step={0.05} onChange={(v) => up({ snow_cover: v })} />}
        <p className="hint">الاتجاه والقوة من قسم الرياح، والسماء والضباب من قسم الأجواء. الأعداد صغيرة لأجهزة 4 جيجا وتقلّ مع الجودة المنخفضة. يُصدَّر سكربت جاهز يُوصَل تلقائياً من مشهد المرحلة (World_Game/tools/weather_setup.gd) دون إعداد يدوي.</p>
      </>}
    </section>
  );
}
