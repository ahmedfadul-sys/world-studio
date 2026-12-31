// مخطط المدينة: خطوط تقسيم رأسية/أفقية داخل حدود الموقع (دائرة أو مستطيل) → قطع، شوارع، ومبنى تلقائي لكل قطعة.
// كل الحسابات هنا بالمتر (إحداثيات محلية مركزها (0,0))؛ التحويل لوحدة المشروع يتم فقط عند إنشاء العناصر.
import { fromM, makeElement, polygonArea, pointInPolygon } from './model.js'
import { ensureLevels } from './tower.js'
import { ensureRoadMaterials, makeRoad } from './roads.js'

const r2 = (v) => Math.round(v * 100) / 100
const r6 = (v) => Math.round(v * 1e6) / 1e6
export const DEFAULT_SPEC = { mode: 'none', shape: 'rect', wall_height_m: 3.2, floors: 1, setback_m: 1.5, wall_thickness_m: 0.2, columns: false, column_spacing_m: 5.5, column_size_m: 0.3, roof: 'flat', name: '' }
export const ROOFS = ['flat', 'gable', 'hip', 'dome', 'none']

// ------------------------------------------------------------------ site outline
export function outlineOf(plan) {
  if (plan.bounds_shape === 'circle') {
    const R = plan.bounds_w_m / 2
    return Array.from({ length: 96 }, (_, i) => { const a = (i / 96) * 2 * Math.PI; return [r6(R * Math.cos(a)), r6(R * Math.sin(a))] })
  }
  const hw = plan.bounds_w_m / 2, hl = plan.bounds_l_m / 2
  const a = ((plan.bounds_rot_deg || 0) * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
  return [[-hw, -hl], [hw, -hl], [hw, hl], [-hw, hl]].map(([x, y]) => [r6(x * c - y * s), r6(x * s + y * c)])
}
export function extentsOf(outline) {
  const xs = outline.map((p) => p[0]), ys = outline.map((p) => p[1])
  return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) }
}

/** Plan defaults from the TerrainForge site (when the project was opened from one). */
export function planFromSite(site) {
  const base = { bounds_shape: 'circle', bounds_w_m: 180, bounds_l_m: 150, bounds_rot_deg: 0, spacing_x_m: 25, spacing_y_m: 20, offset_x_m: 0, offset_y_m: 0, lines: [], plots: {} }
  if (!site) return { ...base, bounds_shape: 'rect', bounds_w_m: 200, bounds_l_m: 150 }
  if (site.shape === 'circle') return { ...base, bounds_shape: 'circle', bounds_w_m: site.diameter_m }
  return { ...base, bounds_shape: 'rect', bounds_w_m: site.width_m, bounds_l_m: site.length_m, bounds_rot_deg: site.rotation_deg || 0 }
}

// ------------------------------------------------------------------ grid
/** New dividing lines every spacing_x (vertical) / spacing_y (horizontal) metres, clipped later to the outline. Replaces all lines. */
export function makeGrid(plan) {
  const e = extentsOf(outlineOf(plan))
  const lines = []
  const eps = 0.05
  const run = (axis, step, off, lo, hi) => {
    if (step <= 0) return
    const k0 = Math.ceil((lo + eps - off) / step), k1 = Math.floor((hi - eps - off) / step)
    for (let k = k0; k <= k1; k++) lines.push({ id: `g${axis}${k < 0 ? 'n' + -k : k}`, axis, pos: r2(off + k * step), kind: 'line', width_m: 8, sidewalk_m: 2 })
  }
  run('x', plan.spacing_x_m, plan.offset_x_m, e.x0, e.x1)
  run('y', plan.spacing_y_m, plan.offset_y_m, e.y0, e.y1)
  return lines
}

// ------------------------------------------------------------------ convex polygon helpers
const area2 = (p) => { let s = 0; for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1] } return s }
const ccw = (p) => (area2(p) < 0 ? [...p].reverse() : p)

/** Sutherland–Hodgman: `subject` clipped by a convex `clip` polygon. */
export function clipConvex(subject, clip) {
  let out = subject
  const C = ccw(clip)
  for (let i = 0; i < C.length && out.length; i++) {
    const a = C[i], b = C[(i + 1) % C.length]
    const inside = (p) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-9
    const cross = (p, q) => {
      const x1 = p[0], y1 = p[1], x2 = q[0], y2 = q[1], x3 = a[0], y3 = a[1], x4 = b[0], y4 = b[1]
      const d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
      const t = d === 0 ? 0 : ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
      return [x1 + t * (x2 - x1), y1 + t * (y2 - y1)]
    }
    const inp = out
    out = []
    for (let j = 0; j < inp.length; j++) {
      const p = inp[j], q = inp[(j + 1) % inp.length]
      if (inside(q)) { if (!inside(p)) out.push(cross(p, q)); out.push(q) } else if (inside(p)) out.push(cross(p, q))
    }
  }
  return out.map((p) => [r6(p[0]), r6(p[1])])
}

/** Move every edge of a convex polygon inwards by d (metres). Returns [] if it collapses. */
export function insetConvex(poly, d) {
  if (d <= 0) return poly
  let out = ccw(poly)
  const P = out
  for (let i = 0; i < P.length; i++) {
    const a = P[i], b = P[(i + 1) % P.length]
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1
    const nx = -(b[1] - a[1]) / L, ny = (b[0] - a[0]) / L     // inward normal for CCW
    const a2 = [a[0] + nx * d, a[1] + ny * d], b2 = [b[0] + nx * d, b[1] + ny * d]
    // keep the half-plane left of a2->b2: clip with a huge rectangle on that side
    const ex = [(b2[0] - a2[0]) / L, (b2[1] - a2[1]) / L], big = 1e5
    const half = [[a2[0] - ex[0] * big, a2[1] - ex[1] * big], [b2[0] + ex[0] * big, b2[1] + ex[1] * big], [b2[0] + ex[0] * big + nx * big, b2[1] + ex[1] * big + ny * big], [a2[0] - ex[0] * big + nx * big, a2[1] - ex[1] * big + ny * big]]
    out = clipConvex(out, half)
    if (out.length < 3) return []
  }
  return polygonArea(out) < 0.5 ? [] : out
}

// ------------------------------------------------------------------ cells
export const plotKey = (x0, y0, x1, y1) => `${r2(x0)}_${r2(y0)}_${r2(x1)}_${r2(y1)}`

/** Plots (cells between neighbouring lines) clipped to the outline; sides next to a street are pulled back by half its width + sidewalk. */
export function cellsOf(plan) {
  const outline = outlineOf(plan)
  const e = extentsOf(outline)
  const lines = plan.lines || []
  const xs = [{ pos: e.x0, edge: true }, ...lines.filter((l) => l.axis === 'x' && l.pos > e.x0 + 1e-6 && l.pos < e.x1 - 1e-6).sort((a, b) => a.pos - b.pos), { pos: e.x1, edge: true }]
  const ys = [{ pos: e.y0, edge: true }, ...lines.filter((l) => l.axis === 'y' && l.pos > e.y0 + 1e-6 && l.pos < e.y1 - 1e-6).sort((a, b) => a.pos - b.pos), { pos: e.y1, edge: true }]
  const pull = (l) => (l && l.kind === 'street' ? l.width_m / 2 + l.sidewalk_m : 0)
  const out = []
  for (let i = 0; i < xs.length - 1; i++) {
    for (let j = 0; j < ys.length - 1; j++) {
      const L = xs[i], R = xs[i + 1], B = ys[j], T = ys[j + 1]
      const x0 = L.pos + pull(L), x1 = R.pos - pull(R), y0 = B.pos + pull(B), y1 = T.pos - pull(T)
      if (x1 - x0 < 1 || y1 - y0 < 1) continue
      const rect = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
      const poly = clipConvex(rect, outline)
      if (poly.length < 3) continue
      const area = polygonArea(poly)
      if (area < 4) continue
      out.push({ key: plotKey(L.pos, B.pos, R.pos, T.pos), rect: { x0, y0, x1, y1 }, poly, area: r2(area), partial: area < (x1 - x0) * (y1 - y0) * 0.995, w: r2(x1 - x0), d: r2(y1 - y0) })
    }
  }
  // numbering: left→right, top→bottom (as the plan is read)
  out.sort((a, b) => (b.rect.y1 - a.rect.y1) || (a.rect.x0 - b.rect.x0))
  out.forEach((c, i) => { c.n = i + 1 })
  return out
}

// ------------------------------------------------------------------ lines
/** Segment of a line inside the outline (metres), or null. */
export function lineSegment(plan, line) {
  const outline = outlineOf(plan), e = extentsOf(outline)
  const seg = line.axis === 'x' ? [[line.pos, e.y0 - 1], [line.pos, e.y1 + 1]] : [[e.x0 - 1, line.pos], [e.x1 + 1, line.pos]]
  // clip the segment against the convex outline (parametric)
  const C = ccw(outline)
  let t0 = 0, t1 = 1
  const d = [seg[1][0] - seg[0][0], seg[1][1] - seg[0][1]]
  for (let i = 0; i < C.length; i++) {
    const a = C[i], b = C[(i + 1) % C.length]
    const n = [-(b[1] - a[1]), b[0] - a[0]]
    const num = n[0] * (seg[0][0] - a[0]) + n[1] * (seg[0][1] - a[1]), den = n[0] * d[0] + n[1] * d[1]
    if (Math.abs(den) < 1e-12) { if (num < 0) return null; continue }
    const t = -num / den
    if (den > 0) t0 = Math.max(t0, t); else t1 = Math.min(t1, t)
    if (t0 > t1) return null
  }
  return [[r6(seg[0][0] + d[0] * t0), r6(seg[0][1] + d[1] * t0)], [r6(seg[0][0] + d[0] * t1), r6(seg[0][1] + d[1] * t1)]]
}

/** Nearest line to p (metres) within tol, or null. */
export function hitLine(plan, p, tol) {
  let best = null
  for (const l of plan.lines || []) {
    const d = Math.abs((l.axis === 'x' ? p[0] : p[1]) - l.pos)
    if (d > tol) continue
    const seg = lineSegment(plan, l)
    if (!seg) continue
    const along = l.axis === 'x' ? p[1] : p[0], lo = Math.min(seg[0][l.axis === 'x' ? 1 : 0], seg[1][l.axis === 'x' ? 1 : 0]), hi = Math.max(seg[0][l.axis === 'x' ? 1 : 0], seg[1][l.axis === 'x' ? 1 : 0])
    if (along < lo - tol || along > hi + tol) continue
    if (!best || d < best.d) best = { id: l.id, d }
  }
  return best ? best.id : null
}
export const hitCell = (cells, p) => cells.find((c) => pointInPolygon(p, c.poly)) || null

// ------------------------------------------------------------------ elements: streets + plot buildings
const tag = (key) => 'cp' + [...key].reduce((h, ch) => ((h * 31 + ch.charCodeAt(0)) >>> 0), 7).toString(36)
export const plotPrefix = (key) => tag(key) + '_'
export const isPlotElement = (e, key) => e.id.startsWith(plotPrefix(key))
const isStreet = (e) => e.id.startsWith('cps_')

/** Replace every street road with one road per street line (ground level). Returns the new element list. */
export function syncStreets(project, plan) {
  const keep = project.elements.filter((e) => !isStreet(e))
  const unit = project.units.name
  const lvl = project.levels[0]?.id
  if (!lvl) return keep
  const roads = []
  for (const l of plan.lines || []) {
    if (l.kind !== 'street') continue
    const seg = lineSegment(plan, l)
    if (!seg) continue
    const r = makeRoad(seg.map(([x, y]) => [fromM(x, unit), fromM(y, unit)]), lvl, unit, { surface: 'asphalt', width: l.width_m, sidewalk: l.sidewalk_m })
    r.id = 'cps_' + l.id
    roads.push(r)
  }
  return [...keep, ...roads]
}

/** Points every ~spacing metres along the closed polygon (equal steps per edge, starting at each corner). */
export function perimeterPoints(poly, spacing) {
  const out = []
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length]
    const L = Math.hypot(b[0] - a[0], b[1] - a[1])
    const n = Math.max(1, Math.round(L / spacing))
    for (let k = 0; k < n; k++) out.push([r6(a[0] + ((b[0] - a[0]) * k) / n), r6(a[1] + ((b[1] - a[1]) * k) / n)])
  }
  return out
}

/** Largest circle around `c` that fits inside the convex polygon (distance to the nearest edge). */
export function inradiusAt(poly, c) {
  const P = ccw(poly)
  let r = Infinity
  for (let i = 0; i < P.length; i++) {
    const a = P[i], b = P[(i + 1) % P.length]
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1
    r = Math.min(r, ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / L)
  }
  return Math.max(0, r)
}
const centroidOf = (poly) => [poly.reduce((s, p) => s + p[0], 0) / poly.length, poly.reduce((s, p) => s + p[1], 0) / poly.length]
const ringPoints = (c, r, n) => Array.from({ length: n }, (_, i) => { const a = (i / n) * 2 * Math.PI; return [r6(c[0] + r * Math.cos(a)), r6(c[1] + r * Math.sin(a))] })

/** Auto building for one plot. Returns {levels, elements, footprint} or {error}. Round buildings are always one storey. */
export function buildPlot(project, cell, spec0) {
  const spec = { ...DEFAULT_SPEC, ...spec0 }
  const round = spec.shape === 'round'
  const floors = round ? 1 : spec.floors
  const unit = project.units.name
  const inset = insetConvex(cell.poly, spec.setback_m)
  if (inset.length < 3) return { error: 'plot_too_small' }
  let fp, edges
  if (round) {
    const c = centroidOf(inset), r = inradiusAt(inset, c)
    if (r < 1.5) return { error: 'plot_too_small' }
    fp = ringPoints(c, r, Math.min(48, Math.max(12, Math.ceil((2 * Math.PI * r) / 1.5))))
  } else fp = ccw(inset)
  edges = fp.map((a, i) => [a, fp[(i + 1) % fp.length]])
  const levels = ensureLevels(project.levels, floors, spec.wall_height_m, unit)
  const u = (m) => fromM(m, unit)
  const P = (p) => [u(p[0]), u(p[1])]
  const pre = plotPrefix(cell.key)
  let n = 0
  const id = () => `${pre}${(n++).toString(36)}`
  const elements = []
  const len = (e) => Math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1])
  const longest = round ? 0 : edges.reduce((m, e, i) => (len(e) > len(edges[m]) ? i : m), 0)
  levels.slice(0, floors).forEach((lv, li) => {
    edges.forEach(([a, b], i) => {
      const w = makeElement('wall', lv.id, unit, { a: P(a), b: P(b), thickness: u(spec.wall_thickness_m), height: u(spec.wall_height_m), material: 'mat_plaster' })
      w.id = id()
      elements.push(w)
      const L = len([a, b])
      if (li === 0 && i === longest && L > 2) elements.push(Object.assign(makeElement('door', lv.id, unit, { wall_id: w.id, offset: u(L / 2), width: u(Math.min(1.2, L * 0.6)), height: u(Math.min(2.2, spec.wall_height_m * 0.85)), material: 'mat_wood' }), { id: id() }))
    })
    elements.push(Object.assign(makeElement('floor', lv.id, unit, { polygon: fp.map(P), material: 'mat_concrete', thickness: u(0.2) }), { id: id() }))
    if (spec.columns) {
      const pts = round ? ringPoints(centroidOf(fp), len([centroidOf(fp), fp[0]]), Math.max(3, Math.round((2 * Math.PI * len([centroidOf(fp), fp[0]])) / spec.column_spacing_m))) : perimeterPoints(fp, spec.column_spacing_m)
      pts.forEach((q) => elements.push(Object.assign(makeElement('column', lv.id, unit, { pos: P(q), width: u(spec.column_size_m), depth: u(spec.column_size_m), height: u(spec.wall_height_m), material: 'mat_concrete' }), { id: id() })))
    }
    if (li === floors - 1 && spec.roof !== 'none') {
      const kind = round && (spec.roof === 'gable' || spec.roof === 'hip') ? 'cone' : spec.roof
      // the eave sits on the walls even when they are taller/shorter than the level's own height
      elements.push(Object.assign(makeElement('roof', lv.id, unit, { kind, polygon: fp.map(P), pitch_deg: kind === 'flat' ? 0 : 30, overhang: u(0.3), thickness: u(0.15), material: 'mat_roof', z_offset: r6(u(spec.wall_height_m) - lv.height) }), { id: id() }))
    }
  })
  return { levels, elements, footprint: fp }
}

/** Apply (or re-apply) the plot's spec: removes the plot's old elements, adds the new ones. */
export function applyPlot(project, cell, spec) {
  const old = project.elements.filter((e) => !isPlotElement(e, cell.key))
  if (spec.mode !== 'auto') return { ...project, elements: old }
  const r = buildPlot(project, cell, spec)
  if (r.error) return { error: r.error }
  return { ...project, levels: r.levels, elements: [...old, ...r.elements] }
}

/** Manual plots: the plot's own boundary as 4+ guide lines is not needed; the editor limits drawing to this polygon. */
export const plotBoundsUnits = (cell, unit) => cell.poly.map(([x, y]) => [fromM(x, unit), fromM(y, unit)])

// ------------------------------------------------------------------ plan edits (pure: project → project)
/** Set the dividing-line position and keep its street road in step. */
export function moveLine(project, id, pos) {
  const pl = project.city_plan
  const np = { ...pl, lines: pl.lines.map((l) => (l.id === id ? { ...l, pos: r2(pos) } : l)) }
  return { ...project, city_plan: np, elements: syncStreets(project, np) }
}
export function patchLine(project, id, patch) {
  const pl = project.city_plan
  const np = { ...pl, lines: pl.lines.map((l) => (l.id === id ? { ...l, ...patch } : l)) }
  return { ...project, city_plan: np, elements: syncStreets(project, np) }
}
/** Delete a line: its two neighbouring plots merge (cells are derived from the remaining lines). */
export function removeLine(project, id) {
  const pl = project.city_plan
  const np = { ...pl, lines: pl.lines.filter((l) => l.id !== id) }
  return { ...project, city_plan: np, elements: syncStreets(project, np) }
}
export function addLine(project, axis, pos) {
  const pl = project.city_plan
  const line = { id: `u${Math.random().toString(36).slice(2, 7)}`, axis, pos: r2(pos), kind: 'line', width_m: 8, sidewalk_m: 2 }
  return { ...project, city_plan: { ...pl, lines: [...pl.lines, line] } }
}
/** New plan (grid from the spacing / bounds); existing plot specs are kept. */
export function createGrid(project, patch = {}) {
  const base = project.city_plan || planFromSite(project.site)
  const plan = { ...base, ...patch }
  return { ...project, city_plan: { ...plan, lines: makeGrid(plan) }, elements: syncStreets(project, { ...plan, lines: [] }) }
}

// ------------------------------------------------------------------ residential blocks
export const BLOCK_DEFAULTS = { houses: 10, house_w_m: 8, house_d_m: 14, rows: 1, blocks_x: 2, blocks_y: 2, street_w_m: 8, sidewalk_m: 2, floors: 2, wall_height_m: 3.2, roof: 'flat' }

/**
 * Residential blocks: each block is `rows` rows of `houses` attached houses (no gap between them), and a street runs on all four sides
 * of every block (front, back, left, right). Replaces the whole plan (bounds, lines, houses) and builds the houses + streets.
 */
export function createBlocks(project, o0 = {}) {
  const o = { ...BLOCK_DEFAULTS, ...o0 }
  const pull = o.street_w_m / 2 + o.sidewalk_m
  const bw = o.houses * o.house_w_m, bd = o.rows * o.house_d_m
  const px = bw + 2 * pull, py = bd + 2 * pull          // distance between neighbouring street centre-lines
  const W = o.blocks_x * px + 2 * pull, L = o.blocks_y * py + 2 * pull   // outer streets sit one margin inside the edge
  const plan = { bounds_shape: 'rect', bounds_w_m: r2(W), bounds_l_m: r2(L), bounds_rot_deg: 0, spacing_x_m: r2(px), spacing_y_m: r2(py), offset_x_m: 0, offset_y_m: 0, lines: [], plots: {} }
  const lines = []
  const st = (axis, pos, id) => lines.push({ id, axis, pos: r2(pos), kind: 'street', width_m: o.street_w_m, sidewalk_m: o.sidewalk_m })
  const dv = (axis, pos, id) => lines.push({ id, axis, pos: r2(pos), kind: 'line', width_m: 8, sidewalk_m: 2 })
  const x0 = -W / 2 + pull, y0 = -L / 2 + pull          // first street centre-lines
  for (let i = 0; i <= o.blocks_x; i++) {
    const sx = x0 + i * px
    st('x', sx, `sx${i}`)
    if (i < o.blocks_x) for (let k = 1; k < o.houses; k++) dv('x', sx + pull + k * o.house_w_m, `hx${i}_${k}`)
  }
  for (let j = 0; j <= o.blocks_y; j++) {
    const sy = y0 + j * py
    st('y', sy, `sy${j}`)
    if (j < o.blocks_y) for (let k = 1; k < o.rows; k++) dv('y', sy + pull + k * o.house_d_m, `hy${j}_${k}`)
  }
  plan.lines = lines
  let p = { ...project, city_plan: plan, elements: syncStreets({ ...project, elements: project.elements.filter((e) => !String(e.id).startsWith('cp')) }, plan) }
  p = { ...p, materials: ensureRoadMaterials(p.materials || [], ['asphalt']) }
  const spec = { ...DEFAULT_SPEC, mode: 'auto', floors: o.floors, wall_height_m: o.wall_height_m, roof: o.roof, setback_m: 0 }
  const plots = {}
  let built = 0
  for (const c of cellsOf(plan)) {
    const q = applyPlot(p, c, spec)
    if (q.error) continue
    p = { ...q, city_plan: p.city_plan }
    plots[c.key] = spec
    built++
  }
  return { project: { ...p, city_plan: { ...p.city_plan, plots } }, stats: { blocks: o.blocks_x * o.blocks_y, houses: built, streets: lines.filter((l) => l.kind === 'street').length, size_m: [r2(W), r2(L)] } }
}
