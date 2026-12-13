import { useEffect, useRef } from "react";
import type { Preview } from "./types";

const PAL = ["#e0a03c", "#4fb3d9", "#8bc34a", "#e56b6f", "#b388eb", "#f4a261", "#2ec4b6", "#ffd166"];

/** مخطط علوي (x,z) + قطاع ارتفاع (مسافة، y). النقر يحدد القطعة. */
export default function PlanView({ preview, selIndex, onPick, ids }: { preview: Preview | null; selIndex: number; onPick: (idx: number) => void; ids: string[] }) {
  const cv = useRef<HTMLCanvasElement>(null);
  const hit = useRef<{ plan: { x: number; y: number; p: number }[] }>({ plan: [] });

  useEffect(() => {
    const c = cv.current; if (!c) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1), W = c.clientWidth, H = c.clientHeight;
    c.width = W * dpr; c.height = H * dpr;
    const g = c.getContext("2d")!; g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const css = getComputedStyle(document.documentElement);
    g.fillStyle = css.getPropertyValue("--panel2") || "#222"; g.fillRect(0, 0, W, H);
    hit.current.plan = [];
    if (!preview || preview.samples.pos.length < 2) { g.fillStyle = css.getPropertyValue("--mute") || "#999"; g.font = "13px sans-serif"; g.fillText("أضف قطعاً لرؤية المخطط", 14, 24); return; }
    const sm = preview.samples, n = sm.pos.length;
    const planW = Math.floor(W * 0.58), pad = 14;
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const p of sm.pos) { x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); z0 = Math.min(z0, p[2]); z1 = Math.max(z1, p[2]); }
    const sc = Math.min((planW - 2 * pad) / Math.max(10, x1 - x0), (H - 2 * pad) / Math.max(10, z1 - z0));
    const ox = pad + (planW - 2 * pad - (x1 - x0) * sc) / 2, oy = pad + (H - 2 * pad - (z1 - z0) * sc) / 2;
    const P = (p: number[]) => [ox + (p[0] - x0) * sc, oy + (p[2] - z0) * sc];
    g.lineCap = "round"; g.lineJoin = "round";
    for (let i = 0; i < n - 1; i++) {
      const a = P(sm.pos[i]), b = P(sm.pos[i + 1]), pi = sm.piece[i];
      g.strokeStyle = sm.solid[i] ? PAL[pi % PAL.length] : "#888"; g.setLineDash(sm.solid[i] ? [] : [3, 4]);
      g.lineWidth = pi === selIndex ? 5 : Math.max(1.5, Math.min(5, sm.width[i] * sc * 0.6));
      g.globalAlpha = selIndex < 0 || pi === selIndex ? 1 : 0.55;
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
      if (i % 3 === 0) hit.current.plan.push({ x: a[0], y: a[1], p: pi });
    }
    g.globalAlpha = 1; g.setLineDash([]);
    const s0 = P(sm.pos[0]); g.fillStyle = "#2ecc71"; g.beginPath(); g.arc(s0[0], s0[1], 5, 0, 7); g.fill();
    const s1 = P(sm.pos[n - 1]); g.fillStyle = "#e74c3c"; g.beginPath(); g.arc(s1[0], s1[1], 5, 0, 7); g.fill();
    // قطاع الارتفاع
    const ex = planW + 10, ew = W - ex - pad, L = sm.s[n - 1] || 1;
    let y0 = Infinity, y1 = -Infinity; for (const p of sm.pos) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
    const ys = (H - 2 * pad) / Math.max(8, y1 - y0);
    g.strokeStyle = css.getPropertyValue("--line") || "#444"; g.lineWidth = 1; g.strokeRect(ex, pad, ew, H - 2 * pad);
    for (let i = 0; i < n - 1; i++) {
      g.strokeStyle = sm.solid[i] ? PAL[sm.piece[i] % PAL.length] : "#888"; g.lineWidth = sm.piece[i] === selIndex ? 4 : 2;
      g.globalAlpha = selIndex < 0 || sm.piece[i] === selIndex ? 1 : 0.55;
      g.beginPath(); g.moveTo(ex + (sm.s[i] / L) * ew, H - pad - (sm.pos[i][1] - y0) * ys); g.lineTo(ex + (sm.s[i + 1] / L) * ew, H - pad - (sm.pos[i + 1][1] - y0) * ys); g.stroke();
    }
    g.globalAlpha = 1; g.fillStyle = css.getPropertyValue("--mute") || "#999"; g.font = "11px sans-serif";
    g.fillText(`${L.toFixed(0)} م`, ex + 2, H - 2); g.fillText(`${(y1 - y0).toFixed(0)} م ↕`, ex + 2, pad - 3);
    void ids;
  }, [preview, selIndex, ids]);

  const click = (e: React.MouseEvent) => {
    const r = cv.current!.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = 1e9, bp = -1;
    for (const h of hit.current.plan) { const d = (h.x - x) ** 2 + (h.y - y) ** 2; if (d < best) { best = d; bp = h.p; } }
    if (bp >= 0 && best < 28 * 28) onPick(bp);
  };
  return <canvas ref={cv} className="plan" onClick={click} />;
}
