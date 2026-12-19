import { useCallback, useEffect, useRef, useState } from "react";
import { ZONE_COLOR, type Preview, type Stage } from "./types";

interface Props {
  stage: Stage; preview: Preview | null; sel: string | null; snap: boolean;
  onSelect: (id: string | null) => void; onBegin: () => void;
  onMove: (id: string, x: number, z: number) => void; onMoveY: (id: string, y: number) => void;
  onAdd: (x: number, z: number, y: number, afterIndex: number | null) => void;
  tool?: "draw" | "zone"; zoneSel?: string | null;
  onZoneSelect?: (id: string | null) => void; onZoneCreate?: (s0: number, s1: number) => void; onZoneResize?: (id: string, s0: number, s1: number) => void;
  single?: boolean; onSingleCreate?: (s: number, lat: number) => void; onSingleMove?: (id: string, s: number, lat: number) => void;
}
interface View { cx: number; cz: number; k: number }          // مركز العرض (م) وبكسل/م

/** لوحة رسم 2D للمسار: انقر لإضافة نقطة، اسحب نقطة لتحريكها، انقر على المنحنى لإدراج نقطة، عجلة = تكبير، سحب الخلفية/الزر الأيمن = تحريك. */
export default function PlanEditor({ stage, preview, sel, snap, onSelect, onBegin, onMove, onMoveY, onAdd, tool = "draw", zoneSel = null, onZoneSelect, onZoneCreate, onZoneResize, single = false, onSingleCreate, onSingleMove }: Props) {
  const plan = useRef<HTMLCanvasElement>(null), elev = useRef<HTMLCanvasElement>(null), box = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<View>({ cx: 0, cz: 0, k: 2 });
  const [size, setSize] = useState({ w: 600, h: 400, eh: 130 });
  const drag = useRef<{ kind: "pt" | "pan" | "ept" | "none" | "znew" | "zend" | "snew" | "zitem"; id?: string; x0: number; y0: number; moved: boolean; v0?: View; s0?: number; end?: 0 | 1 } | null>(null);
  const [ghost, setGhost] = useState<[number, number] | null>(null);
  const fitted = useRef(false);

  const css = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n) || "#888";
  const W2S = useCallback((x: number, z: number) => [size.w / 2 + (x - view.cx) * view.k, size.h / 2 + (z - view.cz) * view.k], [view, size]);
  const S2W = useCallback((sx: number, sz: number) => [view.cx + (sx - size.w / 2) / view.k, view.cz + (sz - size.h / 2) / view.k], [view, size]);

  useEffect(() => {
    const el = box.current!; const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: Math.max(50, el.clientHeight - 172), eh: 130 })); ro.observe(el);
    setSize({ w: el.clientWidth, h: Math.max(50, el.clientHeight - 172), eh: 130 }); return () => ro.disconnect();
  }, []);

  const fit = useCallback(() => {
    const pts = stage.points; if (!pts.length) { setView({ cx: 0, cz: 0, k: 2 }); return; }
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const p of pts) { x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); z0 = Math.min(z0, p.z); z1 = Math.max(z1, p.z); }
    const k = Math.min((size.w - 120) / Math.max(30, x1 - x0), (size.h - 120) / Math.max(30, z1 - z0));
    setView({ cx: (x0 + x1) / 2, cz: (z0 + z1) / 2, k: Math.max(0.05, Math.min(20, k)) });
  }, [stage.points, size]);
  useEffect(() => { if (!fitted.current && stage.points.length > 1 && size.w > 100) { fitted.current = true; fit(); } }, [stage.points.length, size, fit]);

  // ── الرسم ──
  useEffect(() => {
    const c = plan.current!, dpr = Math.min(2, window.devicePixelRatio || 1);
    c.width = size.w * dpr; c.height = size.h * dpr; const g = c.getContext("2d")!; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.direction = "ltr"; g.textAlign = "left";
    g.fillStyle = css("--panel2"); g.fillRect(0, 0, size.w, size.h);
    // شبكة بالمتر
    const target = 60 / view.k, mag = Math.pow(10, Math.floor(Math.log10(target))), step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= target) ?? mag * 10;
    const [wx0, wz0] = S2W(0, 0), [wx1, wz1] = S2W(size.w, size.h);
    g.lineWidth = 1; g.font = "10px sans-serif"; g.fillStyle = css("--mute");
    for (let x = Math.ceil(wx0 / step) * step; x <= wx1; x += step) { const [sx] = W2S(x, 0); g.strokeStyle = x === 0 ? css("--mute") : css("--line"); g.beginPath(); g.moveTo(sx, 0); g.lineTo(sx, size.h); g.stroke(); g.fillText(String(Math.round(x)), sx + 2, size.h - 3); }
    for (let z = Math.ceil(wz0 / step) * step; z <= wz1; z += step) { const [, sz] = W2S(0, z); g.strokeStyle = z === 0 ? css("--mute") : css("--line"); g.beginPath(); g.moveTo(0, sz); g.lineTo(size.w, sz); g.stroke(); g.fillText(String(Math.round(z)), 3, sz - 2); }
    g.fillStyle = css("--mute"); g.fillText(`شبكة ${step} م`, size.w - 70, 12);
    const sm = preview?.samples; const pts = stage.points;
    if (sm && sm.pos.length > 1) {
      // شريط المسار بعرضه الحقيقي ولون نمطه
      let i = 0;
      while (i < sm.pos.length - 1) {
        let j = i; const pc = sm.piece[i], solid = sm.solid[i];
        while (j + 1 < sm.pos.length && sm.piece[j + 1] === pc && sm.solid[j + 1] === solid) j++;
        if (j > i) {
          const st = stage.styles[stage.points[pc]?.style] ?? Object.values(stage.styles)[0];
          const L: number[][] = [], R: number[][] = [];
          for (let q = i; q <= j; q++) { const p = sm.pos[q], r = sm.r[q], w = sm.width[q] / 2; L.push(W2S(p[0] - r[0] * w, p[2] - r[2] * w)); R.push(W2S(p[0] + r[0] * w, p[2] + r[2] * w)); }
          if (solid) {
            g.beginPath(); L.forEach((p, n) => (n ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); for (let n = R.length - 1; n >= 0; n--) g.lineTo(R[n][0], R[n][1]); g.closePath();
            g.fillStyle = st.color_a; g.globalAlpha = 0.92; g.fill(); g.globalAlpha = 1;
            g.strokeStyle = st.lip_width_m > 0 ? st.lip_color_a : css("--line"); g.lineWidth = Math.max(1.5, st.lip_width_m * view.k);
            for (const E of [L, R]) { g.beginPath(); E.forEach((p, n) => (n ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.stroke(); }
          } else {
            g.setLineDash([5, 5]); g.strokeStyle = css("--mute"); g.lineWidth = 1.5;
            for (const E of [L, R]) { g.beginPath(); E.forEach((p, n) => (n ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.stroke(); } g.setLineDash([]);
          }
        }
        i = j + 1;
      }
      // الخط المركزي + أسهم الاتجاه
      g.strokeStyle = "#ffffffaa"; g.lineWidth = 1; g.setLineDash([4, 4]); g.beginPath();
      sm.pos.forEach((p, n) => { const [sx, sy] = W2S(p[0], p[2]); n ? g.lineTo(sx, sy) : g.moveTo(sx, sy); }); g.stroke(); g.setLineDash([]);
      let next = 0;
      for (let n = 0; n < sm.pos.length; n++) if (sm.s[n] >= next) {
        next += Math.max(30, 40 / view.k * 2); const [sx, sy] = W2S(sm.pos[n][0], sm.pos[n][2]), f = sm.f[n], a = Math.atan2(f[2], f[0]);
        g.fillStyle = "#fff"; g.beginPath(); g.moveTo(sx + Math.cos(a) * 7, sy + Math.sin(a) * 7); g.lineTo(sx + Math.cos(a + 2.5) * 5, sy + Math.sin(a + 2.5) * 5); g.lineTo(sx + Math.cos(a - 2.5) * 5, sy + Math.sin(a - 2.5) * 5); g.fill();
      }
    }
    for (const c2 of preview?.crossings ?? []) {                                   // تقاطعات: ✕ أحمر = ينقصه جسر، ✓ أخضر = جسر كافٍ
      const [sx, sy] = W2S(c2.x, c2.z); g.lineWidth = 3; g.strokeStyle = c2.bad ? "#ff4d4d" : "#47c98a";
      g.beginPath(); if (c2.bad) { g.moveTo(sx - 7, sy - 7); g.lineTo(sx + 7, sy + 7); g.moveTo(sx + 7, sy - 7); g.lineTo(sx - 7, sy + 7); } else { g.arc(sx, sy, 7, 0, 7); } g.stroke();
      g.fillStyle = g.strokeStyle; g.font = "11px sans-serif"; g.fillText(`${c2.dy.toFixed(1)}م`, sx + 9, sy - 6);
    }
    if (sm && sm.pos.length > 1) {                                                   // مناطق اللعب: شريط ملوّن على المسار + عناصرها
      const band = (s0: number, s1: number, col: string, w: number, alpha: number) => {
        g.strokeStyle = col; g.globalAlpha = alpha; g.lineWidth = w; g.lineCap = "round"; g.beginPath(); let first = true;
        for (let n = 0; n < sm.pos.length; n++) if (sm.s[n] >= s0 && sm.s[n] <= s1) { const [sx, sy] = W2S(sm.pos[n][0], sm.pos[n][2]); first ? g.moveTo(sx, sy) : g.lineTo(sx, sy); first = false; }
        g.stroke(); g.globalAlpha = 1;
      };
      for (const z of preview?.zones ?? []) {
        const on = z.id === zoneSel, col = ZONE_COLOR[z.kind];
        band(z.s0, z.s1, col, Math.max(10, 12 * Math.min(1.5, view.k / 2)), on ? 0.6 : 0.38);
        g.fillStyle = col; for (const it of z.items) { const [sx, sy] = W2S(it.pos[0], it.pos[2]); g.beginPath(); g.arc(sx, sy, on ? 4 : 3, 0, 7); g.fill(); g.strokeStyle = "#111"; g.lineWidth = 1; g.stroke(); }
        const mid = sm.s.findIndex((v) => v >= (z.s0 + z.s1) / 2);
        if (mid >= 0) { const [sx, sy] = W2S(sm.pos[mid][0], sm.pos[mid][2]); g.fillStyle = "#fff"; g.font = "bold 11px sans-serif"; g.fillText(z.label || z.id, sx + 8, sy - 10); }
      }
      if (tool === "zone" && ghost) band(ghost[0], ghost[1], "#ffffff", 14, 0.55);
      const zs = (preview?.zones ?? []).find((z) => z.id === zoneSel);
      if (zs) for (const sv of [zs.s0, zs.s1]) { const k = Math.max(0, sm.s.findIndex((v) => v >= sv)); const [sx, sy] = W2S(sm.pos[k][0], sm.pos[k][2]); g.beginPath(); g.arc(sx, sy, 8, 0, 7); g.fillStyle = "#fff"; g.fill(); g.strokeStyle = ZONE_COLOR[zs.kind]; g.lineWidth = 3; g.stroke(); }
    }
    pts.forEach((p, n) => {
      const [sx, sy] = W2S(p.x, p.z), on = p.id === sel, last = n === pts.length - 1;
      g.beginPath(); g.arc(sx, sy, on ? 9 : 7, 0, 7); g.fillStyle = on ? "#ffe066" : n === 0 ? "#2ecc71" : last ? "#e74c3c" : "#ffffff"; g.fill(); g.lineWidth = 2; g.strokeStyle = "#111"; g.stroke();
      g.fillStyle = "#111"; g.font = "bold 9px sans-serif"; g.textAlign = "center"; g.fillText(String(n + 1), sx, sy + 3); g.textAlign = "left";
      if (p.loop) { g.strokeStyle = "#ffb347"; g.lineWidth = 3; g.beginPath(); g.arc(sx, sy, 16, 0, 7); g.stroke(); g.fillStyle = "#ffb347"; g.font = "11px sans-serif"; g.fillText("حلقة", sx + 18, sy - 12); }
      if (p.gap_after && n < pts.length - 1) { const [nx, ny] = W2S(pts[n + 1].x, pts[n + 1].z); g.fillStyle = css("--mute"); g.font = "11px sans-serif"; g.fillText("فجوة", (sx + nx) / 2 + 4, (sy + ny) / 2 - 4); }
    });
    if (!pts.length) { g.fillStyle = css("--text"); g.font = "15px sans-serif"; g.textAlign = "center"; g.fillText("انقر لوضع نقاط المسار بالترتيب من البداية إلى النهاية", size.w / 2, size.h / 2); g.textAlign = "left"; }
  }, [stage, preview, sel, view, size, W2S, S2W, tool, zoneSel, ghost]);

  // قطاع الارتفاع (قابل للسحب رأسياً)
  const ePos = useCallback(() => {
    const sm = preview?.samples, pts = stage.points; if (!sm || sm.pos.length < 2 || pts.length < 2) return null;
    const L = sm.s[sm.s.length - 1] || 1; const px: number[] = [];
    const base = stage.closed ? pts.length : pts.length - 1; let lk = 0;
    pts.forEach((p, i) => { const k = p.loop && !(stage.closed && i === 0) ? sm.piece.indexOf(base + lk++) : sm.piece.indexOf(i); px.push(k >= 0 ? sm.s[k] : L); });
    let y0 = Infinity, y1 = -Infinity; for (const p of pts) { y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); } for (const p of sm.pos) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); }
    y0 -= 2; y1 += 2; if (y1 - y0 < 10) y1 = y0 + 10;
    const pad = 14, X = (s: number) => pad + (s / L) * (size.w - 2 * pad), Y = (y: number) => size.eh - pad - ((y - y0) / (y1 - y0)) * (size.eh - 2 * pad);
    return { sm, px, X, Y, L, y0, y1, pad };
  }, [preview, stage.points, size]);
  useEffect(() => {
    const c = elev.current!, dpr = Math.min(2, window.devicePixelRatio || 1); c.width = size.w * dpr; c.height = size.eh * dpr;
    const g = c.getContext("2d")!; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.direction = "ltr"; g.textAlign = "left"; g.fillStyle = css("--panel"); g.fillRect(0, 0, size.w, size.eh);
    const e = ePos(); g.fillStyle = css("--mute"); g.font = "11px sans-serif"; if (!e) { g.fillText("الارتفاع: يظهر عند وجود نقطتين أو أكثر", 12, 22); return; }
    g.fillText(`قطاع الارتفاع — اسحب النقاط رأسياً · ${e.y0.toFixed(0)} إلى ${e.y1.toFixed(0)} م`, 12, 12);
    g.strokeStyle = "#47c98a"; g.lineWidth = 2; g.beginPath(); e.sm.pos.forEach((p, n) => { const x = e.X(e.sm.s[n]), y = e.Y(p[1]); n ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke();
    for (const z of preview?.zones ?? []) { g.fillStyle = ZONE_COLOR[z.kind]; g.globalAlpha = z.id === zoneSel ? 0.9 : 0.55; g.fillRect(e.X(z.s0), size.eh - 9, Math.max(2, e.X(z.s1) - e.X(z.s0)), 7); g.globalAlpha = 1; }
    stage.points.forEach((p, i) => { g.beginPath(); g.arc(e.X(e.px[i]), e.Y(p.y), p.id === sel ? 8 : 6, 0, 7); g.fillStyle = p.id === sel ? "#ffe066" : "#fff"; g.fill(); g.strokeStyle = "#111"; g.lineWidth = 2; g.stroke(); });
  }, [ePos, stage.points, sel, size, preview, zoneSel]);

  const pointAt = (sx: number, sy: number) => { let best = 14 * 14, id: string | null = null; for (const p of stage.points) { const [px, py] = W2S(p.x, p.z), d = (px - sx) ** 2 + (py - sy) ** 2; if (d < best) { best = d; id = p.id; } } return id; };
  const rel = (e: React.PointerEvent, el: HTMLCanvasElement) => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const snapV = (v: number) => (snap ? Math.round(v / 5) * 5 : v);

  /** أقرب عيّنة على المسار لنقطة شاشة (ضمن tol بكسل) → المسافة s على المسار. */
  const sAt = (sx: number, sy: number, tol = 26) => {
    const sm = preview?.samples; if (!sm || sm.pos.length < 2) return null;
    let best = tol * tol, bs: number | null = null; sm.pos.forEach((p, i) => { const [px, py] = W2S(p[0], p[2]), q = (px - sx) ** 2 + (py - sy) ** 2; if (q < best) { best = q; bs = sm.s[i]; } });
    return bs;
  };
  /** أقرب عيّنة → (s، إزاحة جانبية موقّعة بالمتر نسبةً إلى الخط المركزي). */
  const sLat = (sx: number, sy: number, tol = 60) => {
    const sm = preview?.samples; if (!sm || sm.pos.length < 2) return null;
    let best = tol * tol, bi = -1; sm.pos.forEach((p, i) => { const [px, py] = W2S(p[0], p[2]), q = (px - sx) ** 2 + (py - sy) ** 2; if (q < best) { best = q; bi = i; } });
    if (bi < 0) return null;
    const [wx, wz] = S2W(sx, sy), p = sm.pos[bi], r = sm.r[bi], half = sm.width[bi] / 2;
    const lat = (wx - p[0]) * r[0] + (wz - p[2]) * r[2];
    return { s: sm.s[bi], lat: Math.max(-half, Math.min(half, lat)) };
  };
  const itemAt = (sx: number, sy: number) => (preview?.zones ?? []).find((z) => z.pattern === "single" && z.items[0] && (() => { const [px, py] = W2S(z.items[0].pos[0], z.items[0].pos[2]); return (px - sx) ** 2 + (py - sy) ** 2 < 11 * 11; })())?.id ?? null;
  const zoneAt = (s: number) => (preview?.zones ?? []).find((z) => s >= z.s0 - 0.5 && s <= z.s1 + 0.5)?.id ?? null;
  const down = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const [sx, sy] = rel(e, e.currentTarget); e.currentTarget.setPointerCapture(e.pointerId);
    if (e.button === 1 || e.button === 2) { drag.current = { kind: "pan", x0: sx, y0: sy, moved: true, v0: view }; return; }
    if (tool === "zone") {
      const sm = preview?.samples, zs = (preview?.zones ?? []).find((z) => z.id === zoneSel);
      if (zs && sm) for (const end of [0, 1] as const) {                                         // مقبضا طرفي المنطقة المحددة
        const sv = end ? zs.s1 : zs.s0, k = Math.max(0, sm.s.findIndex((v) => v >= sv)), [px, py] = W2S(sm.pos[k][0], sm.pos[k][2]);
        if ((px - sx) ** 2 + (py - sy) ** 2 < 12 * 12) { onBegin(); drag.current = { kind: "zend", id: zs.id, end, x0: sx, y0: sy, moved: false }; return; }
      }
      if (single) {
        const it = itemAt(sx, sy);
        if (it) { onBegin(); onZoneSelect?.(it); drag.current = { kind: "zitem", id: it, x0: sx, y0: sy, moved: false }; return; }
        drag.current = { kind: "snew", x0: sx, y0: sy, moved: false }; return;
      }
      const s = sAt(sx, sy);
      if (s === null) { drag.current = { kind: "none", x0: sx, y0: sy, moved: false, v0: view }; return; }
      drag.current = { kind: "znew", x0: sx, y0: sy, moved: false, s0: s }; return;
    }
    const id = pointAt(sx, sy);
    if (id) { onSelect(id); onBegin(); drag.current = { kind: "pt", id, x0: sx, y0: sy, moved: false }; } else drag.current = { kind: "none", x0: sx, y0: sy, moved: false, v0: view };
  };
  const moveP = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const d = drag.current; if (!d) return; const [sx, sy] = rel(e, e.currentTarget);
    if (Math.hypot(sx - d.x0, sy - d.y0) > 4) d.moved = true;
    if (d.kind === "zitem") { const q = sLat(sx, sy, 120); if (q) onSingleMove?.(d.id!, q.s, q.lat); return; }
    if (d.kind === "znew") { const s = sAt(sx, sy, 80); if (s !== null && d.moved) setGhost([Math.min(d.s0!, s), Math.max(d.s0!, s)]); return; }
    if (d.kind === "zend") {
      const s = sAt(sx, sy, 120), zs = (preview?.zones ?? []).find((z) => z.id === d.id); if (s === null || !zs) return;
      const a = d.end ? zs.s0 : s, b = d.end ? s : zs.s1; onZoneResize?.(d.id!, Math.min(a, b), Math.max(a, b)); return;
    }
    if (d.kind === "pt" && d.moved) { const [x, z] = S2W(sx, sy); onMove(d.id!, snapV(x), snapV(z)); }
    else if ((d.kind === "pan" || (d.kind === "none" && d.moved)) && d.v0) setView({ ...d.v0, cx: d.v0.cx - (sx - d.x0) / d.v0.k, cz: d.v0.cz - (sy - d.y0) / d.v0.k });
  };
  const up = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const d = drag.current; drag.current = null; setGhost(null);
    if (d?.kind === "snew") { if (!d.moved) { const [sx, sy] = rel(e, e.currentTarget), q = sLat(sx, sy, 40); if (q) onSingleCreate?.(q.s, q.lat); else onZoneSelect?.(null); } return; }
    if (d?.kind === "zitem") return;
    if (d?.kind === "znew") {
      const [sx, sy] = rel(e, e.currentTarget), s = sAt(sx, sy, 80);
      if (d.moved && s !== null && Math.abs(s - d.s0!) >= 3) onZoneCreate?.(Math.min(d.s0!, s), Math.max(d.s0!, s));
      else if (!d.moved) onZoneSelect?.(zoneAt(d.s0!));
      return;
    }
    if (d?.kind === "zend") return;
    if (tool === "zone") { if (d && d.kind === "none" && !d.moved) onZoneSelect?.(null); return; }
    if (!d || d.kind !== "none" || d.moved) return;
    const [sx, sy] = rel(e, e.currentTarget), sm = preview?.samples;
    // نقر على المنحنى نفسه: أدرج نقطة بين نقطتين
    if (sm && sm.pos.length > 1) {
      let best = 14 * 14, bi = -1; sm.pos.forEach((p, i) => { const [px, py] = W2S(p[0], p[2]), q = (px - sx) ** 2 + (py - sy) ** 2; if (q < best) { best = q; bi = i; } });
      if (bi >= 0) { const p = sm.pos[bi]; onAdd(snapV(p[0]), snapV(p[2]), p[1], sm.piece[bi]); return; }
    }
    const [x, z] = S2W(sx, sy); onAdd(snapV(x), snapV(z), stage.points.length ? stage.points[stage.points.length - 1].y : 0, null);
  };
  const wheel = (e: React.WheelEvent) => {
    const [sx, sy] = rel(e as unknown as React.PointerEvent, plan.current!), [wx, wz] = S2W(sx, sy), k = Math.max(0.05, Math.min(30, view.k * Math.exp(-e.deltaY * 0.0015)));
    setView({ k, cx: wx - (sx - size.w / 2) / k, cz: wz - (sy - size.h / 2) / k });
  };
  // رسم ارتفاع
  const edown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const ep = ePos(); if (!ep) return; const [sx, sy] = rel(e, e.currentTarget);
    let best = 14 * 14, id: string | null = null; stage.points.forEach((p, i) => { const d = (ep.X(ep.px[i]) - sx) ** 2 + (ep.Y(p.y) - sy) ** 2; if (d < best) { best = d; id = p.id; } });
    if (id) { onSelect(id); onBegin(); drag.current = { kind: "ept", id, x0: sx, y0: sy, moved: false }; e.currentTarget.setPointerCapture(e.pointerId); }
  };
  const emove = (e: React.PointerEvent<HTMLCanvasElement>) => { const d = drag.current, ep = ePos(); if (!d || d.kind !== "ept" || !ep) return; const [, sy] = rel(e, e.currentTarget); const y = ep.y0 + ((size.eh - ep.pad - sy) / (size.eh - 2 * ep.pad)) * (ep.y1 - ep.y0); onMoveY(d.id!, Math.round(y * 2) / 2); };

  return (
    <div className="pe" ref={box}>
      <div className="pe-tools"><button onClick={fit}>ملاءمة العرض</button><span className="mute">{tool === "zone" ? "اسحب على المسار لرسم منطقة · انقر منطقة لتحديدها · اسحب مقبضي طرفيها لتغيير المدى · عجلة: تكبير" : "انقر: نقطة جديدة"}</span>{tool === "draw" && <span className="mute"> انقر: نقطة جديدة · انقر على المنحنى: إدراج · اسحب نقطة: تحريك · عجلة: تكبير · اسحب الخلفية: تحريك</span>}</div>
      <canvas ref={plan} style={{ width: size.w, height: size.h, touchAction: "none" }} onPointerDown={down} onPointerMove={moveP} onPointerUp={up} onWheel={wheel} onContextMenu={(e) => e.preventDefault()} />
      <canvas ref={elev} style={{ width: size.w, height: size.eh, touchAction: "none" }} onPointerDown={edown} onPointerMove={emove} onPointerUp={() => { drag.current = null; }} />
    </div>
  );
}
