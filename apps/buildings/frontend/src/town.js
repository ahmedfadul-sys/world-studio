// Random town / village generator for the city plan: every plot gets a believable random building (floors, wall height, shape, roof,
// columns), optionally "abandoned for decades" (geometric ruin per building + debris) and optional vegetation.
// Pure function over a project; everything it makes stays normal editable elements (Undo restores).
import { cellsOf, applyPlot, DEFAULT_SPEC, syncStreets } from './cityplan.js'
import { fromM, makeElement, pointInPolygon, toM } from './model.js'
import { ruinElements, rng, clearDebris } from './ruin.js'

export const MIN_WALL_M = 2.5            // no wall is ever lower than this
export const MAX_FLOORS = 12
export const VEGETATION = ['none', 'bushes', 'trees', 'overgrown']
export const TOWN_DEFAULTS = { seed: 1, minWall: 2.8, maxWall: 4, maxFloors: 3, roundPct: 0.15, emptyPct: 0.1, columnsPct: 0.2, abandoned: true, decay: 0.7, vegetation: 'trees', streets: 'keep' }

const r1 = (v) => Math.round(v * 10) / 10
const clamp = (v, a, b) => Math.max(a, Math.min(b, v))
export const isVeg = (e) => e.type === 'decor' && e.props && e.props.veg
export const clearVegetation = (elements) => elements.filter((e) => !isVeg(e))

const NATURE_MATS = [
  { id: 'mat_leaf', name: 'Foliage', color: '#4f7a3a', roughness: 0.95 },
  { id: 'mat_dry', name: 'Dry grass', color: '#8a8a4a', roughness: 1 },
  { id: 'mat_trunk', name: 'Trunk', color: '#5a4632', roughness: 1 },
]
function ensureNatureMaterials(materials) {
  const have = new Set(materials.map((m) => m.id))
  const add = NATURE_MATS.filter((m) => !have.has(m.id)).map((m) => ({ ...m, metallic: 0, texture: null, normal_texture: null, rough_texture: null, uv_scale: 1, lab: null }))
  return add.length ? [...materials, ...add] : materials
}

/** Sanitised options: sensible limits (walls >= 2.5 m, 1..12 floors, percentages 0..1). */
export function townOptions(o = {}) {
  const x = { ...TOWN_DEFAULTS, ...o }
  x.minWall = clamp(+x.minWall || MIN_WALL_M, MIN_WALL_M, 12)
  x.maxWall = clamp(+x.maxWall || x.minWall, x.minWall, 15)
  x.maxFloors = clamp(Math.round(+x.maxFloors || 1), 1, MAX_FLOORS)
  for (const k of ['roundPct', 'emptyPct', 'columnsPct', 'decay']) x[k] = clamp(+x[k] || 0, 0, 1)
  if (!VEGETATION.includes(x.vegetation)) x.vegetation = 'none'
  return x
}

/** Random spec of one plot. Multi-storey buildings use the town's storey height so floors stack exactly. */
function randomSpec(R, o, S, cell) {
  const small = cell.area < 150
  const floors = clamp(1 + Math.floor(Math.pow(R(), 1.7) * o.maxFloors), 1, small ? Math.min(o.maxFloors, 2) : o.maxFloors)
  const round = floors === 1 && R() < o.roundPct
  const h = floors > 1 ? S : r1(o.minWall + R() * (o.maxWall - o.minWall))
  const roofs = round ? ['dome', 'flat', 'hip'] : floors > 2 ? ['flat', 'flat', 'hip'] : ['gable', 'gable', 'hip', 'flat']
  return {
    ...DEFAULT_SPEC, mode: 'auto', shape: round ? 'round' : 'rect', floors: round ? 1 : floors, wall_height_m: Math.max(MIN_WALL_M, h),
    setback_m: r1(1 + R() * 2.5), wall_thickness_m: R() < 0.3 ? 0.3 : 0.2, columns: R() < o.columnsPct, column_spacing_m: R() < 0.5 ? 4 : 5.5,
    roof: roofs[Math.floor(R() * roofs.length)],
  }
}

function scatterVegetation(R, o, cells, foots, unit, levelId, plan) {
  const dens = { none: [0, 0], bushes: [3, 0], trees: [3, 1.4], overgrown: [9, 4.5] }[o.vegetation]   // [small, trees] per 100 m²
  if (!dens || (!dens[0] && !dens[1])) return []
  const k = (m) => fromM(m, unit)
  const out = []
  const mk = (p, z, size, shape, material, name) => makeElement('decor', levelId, unit, { pos: [fromM(p[0], unit), fromM(p[1], unit)], z: k(z), size: size.map(k), shape, rotation_deg: Math.round(R() * 360), material, name, props: { veg: true } })
  const inFoot = (p, key) => !o.abandoned && foots[key] && pointInPolygon(p, foots[key])
  let budget = 1500
  for (const c of cells) {
    const nSmall = Math.round((c.area / 100) * dens[0] * (0.6 + R() * 0.8)), nTree = Math.round((c.area / 100) * dens[1] * (0.6 + R() * 0.8))
    const pick = () => { for (let t = 0; t < 12; t++) { const p = [c.rect.x0 + R() * (c.rect.x1 - c.rect.x0), c.rect.y0 + R() * (c.rect.y1 - c.rect.y0)]; if (pointInPolygon(p, c.poly) && !inFoot(p, c.key)) return p } return null }
    for (let i = 0; i < nSmall && budget > 0; i++, budget--) {
      const p = pick(); if (!p) continue
      const s = 0.6 + R() * 1.2
      out.push(mk(p, 0, [s, s, 0.3 + R() * 0.7], R() < 0.5 ? 'cylinder' : 'box', R() < 0.35 ? 'mat_dry' : 'mat_leaf', 'Bush'))
    }
    for (let i = 0; i < nTree && budget > 1; i++, budget -= 2) {
      const p = pick(); if (!p) continue
      const trunkH = 1.8 + R() * 2.2, crown = 2 + R() * 2.2
      out.push(mk(p, 0, [0.35, 0.35, trunkH], 'cylinder', 'mat_trunk', 'Trunk'))
      if (!(o.abandoned && R() < 0.25)) out.push(mk(p, trunkH * 0.75, [crown, crown, crown * 0.9], 'cylinder', 'mat_leaf', 'Crown'))   // some trees are dead
    }
  }
  // weeds pushing through the streets
  for (const l of plan.lines) {
    if (l.kind !== 'street') continue
    const n = Math.round(((o.vegetation === 'overgrown' ? 0.5 : 0.18) * 100) / 10)
    for (let i = 0; i < n && budget > 0; i++, budget--) {
      const along = (R() * 2 - 1) * 70, side = (R() * 2 - 1) * l.width_m * 0.5
      const p = l.axis === 'x' ? [l.pos + side, along] : [along, l.pos + side]
      if (!inPlan(plan, p)) continue
      const s = 0.5 + R() * 0.9
      out.push(mk(p, 0, [s, s, 0.2 + R() * 0.3], 'box', 'mat_dry', 'Weeds'))
    }
  }
  return out
}
const inPlan = (plan, p) => (plan.bounds_shape === 'circle' ? Math.hypot(p[0], p[1]) <= plan.bounds_w_m / 2 : true)

/**
 * Generate the whole town. Returns {project, stats}. Replaces earlier plot buildings / vegetation / debris of the plan.
 */
export function generateTown(project, opts = {}) {
  const o = townOptions(opts)
  const plan0 = project.city_plan
  if (!plan0) return { project, stats: null }
  const R = rng(o.seed * 7919 + 13)
  const unit = project.units.name
  let plan = plan0
  if (o.streets === 'all') plan = { ...plan, lines: plan.lines.map((l) => ({ ...l, kind: 'street', width_m: l.kind === 'street' ? l.width_m : 6, sidewalk_m: l.kind === 'street' ? l.sidewalk_m : 1.5 })) }
  // storey height of the town: stacked floors must match the levels
  let levels = project.levels
  const S = levels.length === 1 ? r1(o.minWall + R() * (o.maxWall - o.minWall)) : Math.max(MIN_WALL_M, r1(toM(levels[0].height, unit)))
  if (levels.length === 1) levels = [{ ...levels[0], height: fromM(S, unit) }]
  let p = { ...project, city_plan: plan, levels, materials: ensureNatureMaterials(project.materials || []) }
  // start clean: previous vegetation, debris and the plots' own buildings
  p = { ...p, elements: clearVegetation(clearDebris(p.elements)) }
  p = { ...p, elements: syncStreets(p, plan) }
  const cells = cellsOf(plan)
  const plots = { ...(plan.plots || {}) }
  const foots = {}
  const stats = { buildings: 0, round: 0, empty: 0, tallest: 0, ruined: 0, vegetation: 0 }
  for (const c of cells) {
    if (R() < o.emptyPct || c.area < 60) { plots[c.key] = { ...DEFAULT_SPEC, ...(plots[c.key] || {}), mode: 'none' }; p = applyPlot(p, c, { mode: 'none' }); stats.empty++; continue }
    const spec = randomSpec(R, o, S, c)
    let q = applyPlot({ ...p, city_plan: { ...p.city_plan, plots } }, c, spec)
    if (q.error) { plots[c.key] = { ...DEFAULT_SPEC, mode: 'none' }; p = applyPlot(p, c, { mode: 'none' }); stats.empty++; continue }
    const before = new Set(p.elements.map((e) => e.id))
    const mine = new Set(q.elements.filter((e) => !before.has(e.id)).map((e) => e.id))
    p = { ...q, city_plan: p.city_plan }
    plots[c.key] = spec
    stats.buildings++; if (spec.shape === 'round') stats.round++
    stats.tallest = Math.max(stats.tallest, spec.floors)
    foots[c.key] = c.poly.length ? insetFoot(c, spec) : null
    if (o.abandoned && o.decay > 0.05) {
      const sev = clamp(o.decay * (0.55 + R() * 0.9), 0.12, 1)
      const r = ruinElements(p.elements, { unit, levels: p.levels, seed: 1 + Math.floor(R() * 1e6), severity: sev, cutAngle: null, cutOffset: -0.1 + R() * 0.5, jag: 0.4 + R() * 0.5, debris: 0.5 + R() * 0.6, ids: mine })
      p = { ...p, elements: r.elements }; stats.ruined++
    }
  }
  const veg = scatterVegetation(R, o, cells, foots, unit, p.levels[0].id, plan)
  stats.vegetation = veg.length
  p = { ...p, elements: [...p.elements, ...veg], city_plan: { ...p.city_plan, plots } }
  return { project: p, stats }
}
function insetFoot(c, spec) {
  const m = spec.setback_m
  const r = { x0: c.rect.x0 + m, y0: c.rect.y0 + m, x1: c.rect.x1 - m, y1: c.rect.y1 - m }
  return [[r.x0, r.y0], [r.x1, r.y0], [r.x1, r.y1], [r.x0, r.y1]]
}
