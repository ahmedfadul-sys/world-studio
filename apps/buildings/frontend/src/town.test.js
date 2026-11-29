import { describe, expect, it } from 'vitest'
import { createGrid, buildPlot, cellsOf, planFromSite, DEFAULT_SPEC } from './cityplan.js'
import { generateTown, townOptions, isVeg, MIN_WALL_M } from './town.js'
import { isDebris } from './ruin.js'

const base = () => ({ id: 'p', units: { name: 'm' }, levels: [{ id: 'l0', name: 'Ground', elevation: 0, height: 3 }], elements: [], materials: [], guides: [], site: { shape: 'circle', diameter_m: 180 } })
const withPlan = () => createGrid(base(), { ...planFromSite({ shape: 'circle', diameter_m: 180 }) })

describe('round plot', () => {
  it('builds a ring smaller than the plot, one storey, dome roof', () => {
    const p = withPlan(); const c = cellsOf(p.city_plan).find((x) => x.w === 25 && x.d === 20)
    const r = buildPlot(p, c, { ...DEFAULT_SPEC, mode: 'auto', shape: 'round', floors: 4, roof: 'dome', setback_m: 1 })
    expect(r.error).toBeUndefined()
    expect(new Set(r.elements.map((e) => e.level_id)).size).toBe(1)
    const radius = Math.max(...r.footprint.map(([x, y]) => Math.hypot(x - r.footprint[0][0] + 0, y)))  // sanity: finite
    expect(Number.isFinite(radius)).toBe(true)
    const xs = r.footprint.map((q) => q[0]), ys = r.footprint.map((q) => q[1])
    expect(Math.max(...xs) - Math.min(...xs)).toBeLessThanOrEqual(20 + 1e-6)   // diameter < the 20 m side of the 25×20 plot
    expect(Math.max(...ys) - Math.min(...ys)).toBeLessThanOrEqual(20)
    expect(r.elements.some((e) => e.type === 'roof' && e.kind === 'dome')).toBe(true)
  })
  it('too small → error', () => {
    const p = withPlan(); const c = cellsOf(p.city_plan)[0]
    expect(buildPlot(p, c, { ...DEFAULT_SPEC, mode: 'auto', shape: 'round', setback_m: 40 }).error).toBe('plot_too_small')
  })
})

describe('town generator', () => {
  it('clamps options to sensible limits', () => {
    const o = townOptions({ minWall: 1, maxWall: 0.5, maxFloors: 999, decay: 5 })
    expect(o.minWall).toBe(MIN_WALL_M); expect(o.maxWall).toBeGreaterThanOrEqual(o.minWall); expect(o.maxFloors).toBe(12); expect(o.decay).toBe(1)
  })
  it('respects wall/floor limits and is deterministic', () => {
    const o = { seed: 5, minWall: 3, maxWall: 4.5, maxFloors: 3, abandoned: false, vegetation: 'none' }
    const a = generateTown(withPlan(), o), b = generateTown(withPlan(), o)
    expect(a.stats.buildings).toBeGreaterThan(20)
    const sig = (r) => r.project.elements.map((e) => `${e.type}:${JSON.stringify(e.a || e.pos || e.polygon || e.path)}:${e.height}`).join('|')
    expect(sig(a)).toBe(sig(b))
    const walls = a.project.elements.filter((e) => e.type === 'wall')
    expect(Math.min(...walls.map((w) => w.height))).toBeGreaterThanOrEqual(3 - 1e-9)
    expect(a.project.levels.length).toBeLessThanOrEqual(3)
    expect(a.stats.tallest).toBeLessThanOrEqual(3)
    expect(a.project.elements.some(isDebris)).toBe(false)
    expect(a.project.elements.some(isVeg)).toBe(false)
  })
  it('abandoned: ruins some walls, adds debris; vegetation option adds plants', () => {
    const clean = generateTown(withPlan(), { seed: 2, abandoned: false, vegetation: 'none' })
    const ruin = generateTown(withPlan(), { seed: 2, abandoned: true, decay: 0.9, vegetation: 'overgrown' })
    const nw = (r) => r.project.elements.filter((e) => e.type === 'wall').reduce((t, w) => t + Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]) * w.height, 0)   // wall area (ruin splits walls, so count by area)
    expect(nw(ruin)).toBeLessThan(nw(clean))
    expect(ruin.project.elements.some(isDebris)).toBe(true)
    expect(ruin.stats.vegetation).toBeGreaterThan(50)
    expect(ruin.project.materials.some((m) => m.id === 'mat_leaf')).toBe(true)
    const bush = generateTown(withPlan(), { seed: 2, abandoned: false, vegetation: 'bushes' })
    expect(bush.project.elements.filter(isVeg).every((e) => e.name !== 'Crown')).toBe(true)
  })
  it('regenerating replaces the old town instead of stacking', () => {
    const a = generateTown(withPlan(), { seed: 3, vegetation: 'trees' })
    const b = generateTown(a.project, { seed: 4, vegetation: 'trees' })
    expect(b.project.elements.length).toBeLessThan(a.project.elements.length * 1.6)
  })
})
