import type { Project } from "./types";

/** قواعد الخلط مطابقة لـ backend/app/audio.py (mix_levels, THUNDER_*). */
export const WIND_BASE = 0.12, WIND_GAIN = 0.88, WIND_STORM = 0.3, THUNDER_RAIN_MIN = 0.55, THUNDER_STORM_MIN = 0.6, THUNDER_GAP: [number, number] = [9, 26];
const c01 = (x: number) => Math.max(0, Math.min(1, x));
export function mixLevels(windStrength: number, rain: number, storm: number, day: number, snow: boolean) {
  return { wind: c01(WIND_BASE + WIND_GAIN * windStrength + WIND_STORM * storm), rain: c01(rain),
    birds: snow ? 0 : c01(day * (1 - rain) * (1 - 0.7 * storm)), crickets: snow ? 0 : c01((1 - day) * (1 - rain)) };
}

/** أصوات المعاينة (Web Audio): حلقات سلسة + رعد عشوائي مع وميض. تبدأ فقط بعد ضغطة المستخدم (قيد المتصفح). */
export class AmbienceFx {
  private ctx: AudioContext | null = null;
  private gains: Record<string, GainNode> = {};
  private thunder: AudioBuffer[] = [];
  private master!: GainNode;
  private nextThunder = 0;
  onFlash: (() => void) | null = null;
  running = false;

  async start() {
    if (this.running) return; this.running = true;
    const ctx = (this.ctx = new AudioContext()); this.master = ctx.createGain(); this.master.connect(ctx.destination);
    const load = async (n: string) => ctx.decodeAudioData(await (await fetch(`/api/audio/${n}.wav`)).arrayBuffer());
    for (const n of ["wind", "rain", "crickets", "birds"]) {
      try { const src = ctx.createBufferSource(); src.buffer = await load(n); src.loop = true; const g = ctx.createGain(); g.gain.value = 0; src.connect(g).connect(this.master); src.start(); this.gains[n] = g; } catch { /* صوت ناقص */ }
    }
    for (const n of ["thunder1", "thunder2", "thunder3"]) { try { this.thunder.push(await load(n)); } catch { /* */ } }
    this.nextThunder = performance.now() / 1000 + THUNDER_GAP[0] * 0.5;
  }

  stop() { this.running = false; void this.ctx?.close(); this.ctx = null; this.gains = {}; this.thunder = []; }

  /** يُستدعى بضع مرات في الثانية: day من الدورة الحيّة أو الحسابات الثابتة. */
  update(p: Project, day: number) {
    if (!this.ctx || !this.running) return;
    const A = p.ambience, W = p.weather, M = p.mood;
    const rain = A.rain && W.enabled && W.kind === "rain" ? W.intensity : 0, storm = M.enabled ? M.cloud_dark : 0, snow = W.enabled && W.kind === "snow";
    const lv = mixLevels(p.wind.enabled ? p.wind.strength : 0.1, rain, storm, day, snow);
    const on: Record<string, boolean> = { wind: A.wind, rain: A.rain, crickets: A.crickets, birds: A.birds };
    const t = this.ctx.currentTime; this.master.gain.setTargetAtTime(A.volume, t, 0.2);
    for (const n of Object.keys(this.gains)) this.gains[n].gain.setTargetAtTime(on[n] ? (lv as Record<string, number>)[n] : 0, t, 0.8);
    const now = performance.now() / 1000;
    if (A.thunder && this.thunder.length && (rain > THUNDER_RAIN_MIN || storm > THUNDER_STORM_MIN) && now >= this.nextThunder) {
      this.nextThunder = now + THUNDER_GAP[0] + Math.random() * (THUNDER_GAP[1] - THUNDER_GAP[0]);
      this.onFlash?.();
      const src = this.ctx.createBufferSource(); src.buffer = this.thunder[Math.floor(Math.random() * this.thunder.length)];
      const g = this.ctx.createGain(); g.gain.value = A.volume * (0.7 + 0.3 * Math.random()); src.connect(g).connect(this.ctx.destination);
      src.start(this.ctx.currentTime + 0.3 + Math.random() * 2.7);
    }
  }
}
