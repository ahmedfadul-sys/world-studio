import type { Project, Ambience } from "./types";

/** أصوات الطبيعة: رياح، مطر، رعد (مع وميض)، صراصير ليلاً، طيور نهاراً. مولَّدة بالكود (CC0)، وتتبع الطقس ووقت اليوم والرياح تلقائياً. */
export default function AmbiencePanel({ project, set }: { project: Project; set: (fn: (p: Project) => void) => void }) {
  const A = project.ambience;
  const up = (patch: Partial<Ambience>) => set((p) => { Object.assign(p.ambience, patch); });
  const chk = (k: "wind" | "rain" | "thunder" | "crickets" | "birds", label: string) => <label className="check"><input type="checkbox" checked={A[k]} onChange={(e) => up({ [k]: e.target.checked })} /> {label}</label>;
  return (
    <section data-tab="look">
      <h2>أصوات الطبيعة</h2>
      <label className="check"><input type="checkbox" checked={A.enabled} onChange={(e) => up({ enabled: e.target.checked })} /> تفعيل الأصوات</label>
      {A.enabled && <>
        <label className="field"><span>مستوى الصوت: {A.volume.toFixed(2)}</span><input type="range" min={0} max={1} step={0.05} value={A.volume} onChange={(e) => up({ volume: Number(e.target.value) })} /></label>
        {chk("wind", "رياح (تقوى مع قوة الرياح والعاصفة)")}
        {chk("rain", "مطر (مع طقس المطر)")}
        {chk("thunder", "رعد مع وميض برق (مطر غزير أو غيوم عاصفة)")}
        {chk("crickets", "صراصير ليلاً")}
        {chk("birds", "طيور نهاراً")}
        <p className="hint">للتجربة افتح المعاينة ثلاثية الأبعاد واضغط «صوت» (المتصفح يمنع الصوت قبل ضغطة منك). تُصدَّر الأصوات إلى World_Game/audio ويخلطها tools/ambience.gd تلقائياً، حتى أثناء دورة النهار.</p>
      </>}
    </section>
  );
}
