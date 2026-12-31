import { describe, expect, it } from 'vitest'
import { applyPlot, buildPlot, cellsOf, clipConvex, hitCell, hitLine, insetConvex, lineSegment, makeGrid, outlineOf, perimeterPoints, planFromSite, syncStreets } from './cityplan.js'
import { polygonArea } from './model.js'

const proj = () => ({ units: { name: 'm' }, levels: [{ id: 'l0', name: 'Ground', elevation: 0, height: 3 }], elements: [] })
const circle = (over = {}) => { const p = { ...planFromSite({ shape: 'circle', diameter_m: 180 }), ...over }; p.lines = over.lines || makeGrid(p); return p }

describe('city plan grid', () => {
  it('lines every 25 m vertically and 20 m horizontally, centred on 0', () => {
    const p = circle()
    const xs = p.lines.filter((l) => l.axis === 'x').map((l) => l.pos), ys = p.lines.filter((l) => l.axis === 'y').map((l) => l.pos)
    expect(xs).toContain(0); expect(xs).toContain(25); expect(xs).toContain(-75)
    expect(xs.every((v) => Math.abs(v) < 90)).toBe(true)
    expect(ys).toContain(20); expect(ys).toContain(-80)
  })
  it('offset shifts the lines', () => {
    const p = circle({ offset_x_m: 5 }); p.lines = makeGrid(p)
    expect(p.lines.filter((l) => l.axis === 'x').map((l) => l.pos)).toContain(5)
  })
  it('plots are clipped to the circle: area never exceeds the circle and edge plots are partial', () => {
    const p = circle(), cells = cellsOf(p)
    const total = cells.reduce((s, c) => s + c.area, 0)
    expect(total).toBeLessThanOrEqual(Math.PI * 90 * 90 + 1)
    expect(total).toBeGreaterThan(Math.PI * 90 * 90 * 0.97)
    expect(cells.some((c) => c.partial)).toBe(true)
    expect(cells.some((c) => !c.partial && c.w === 25 && c.d === 20)).toBe(true)
    expect(new Set(cells.map((c) => c.key)).size).toBe(cells.length)
  })
  it('deleting a line merges the two neighbouring plots', () => {
    const p = circle(), before = cellsOf(p)
    const p2 = { ...p, lines: p.lines.filter((l) => !(l.axis === 'x' && l.pos === 25)) }
    const after = cellsOf(p2)
    expect(after.length).toBeLessThan(before.length)
    expect(after.some((c) => c.w === 50 && c.d === 20)).toBe(true)
  })
  it('a street pulls neighbouring plots back by half its width plus the sidewalk', () => {
    const p = circle(); p.lines = p.lines.map((l) => (l.axis === 'x' && l.pos === 0 ? { ...l, kind: 'street', width_m: 8, sidewalk_m: 2 } : l))
    const cells = cellsOf(p)
    expect(cells.every((c) => c.rect.x1 <= -6 + 1e-6 || c.rect.x0 >= 6 - 1e-6)).toBe(true)
  })
  it('rect site with rotation keeps plots inside the rotated outline', () => {
    const p = { ...planFromSite({ shape: 'rect', width_m: 100, length_m: 60, rotation_deg: 30 }) }; p.lines = makeGrid(p)
    const area = cellsOf(p).reduce((s, c) => s + c.area, 0)
    expect(area).toBeLessThanOrEqual(100 * 60 + 1)
    expect(area).toBeGreaterThan(100 * 60 * 0.97)
  })
})

describe('geometry helpers', () => {
  it('clipConvex / insetConvex', () => {
    expect(polygonArea(clipConvex([[0, 0], [10, 0], [10, 10], [0, 10]], [[5, -5], [15, -5], [15, 15], [5, 15]]))).toBeCloseTo(50)
    expect(polygonArea(insetConvex([[0, 0], [10, 0], [10, 10], [0, 10]], 1))).toBeCloseTo(64)
    expect(insetConvex([[0, 0], [2, 0], [2, 2], [0, 2]], 1.5)).toEqual([])
  })
  it('lineSegment clips to the circle and hit tests find lines and cells', () => {
    const p = circle(), l = p.lines.find((v) => v.axis === 'x' && v.pos === 0)
    const seg = lineSegment(p, l)
    expect(Math.abs(seg[0][1])).toBeCloseTo(90, 1)
    expect(hitLine(p, [0.3, 10], 1)).toBe(l.id)
    expect(hitLine(p, [12.5, 10], 1)).toBeNull()
    expect(hitCell(cellsOf(p), [12.5, 10])).not.toBeNull()
    expect(hitCell(cellsOf(p), [200, 0])).toBeNull()
  })
  it('perimeter columns: equal spacing around the footprint', () => {
    const pts = perimeterPoints([[0, 0], [11, 0], [11, 5.5], [0, 5.5]], 5.5)
    expect(pts.length).toBe(6)
    expect(pts[1][0]).toBeCloseTo(5.5)
  })
})

describe('streets and buildings', () => {
  it('streets become roads (one per street line) and re-sync does not duplicate', () => {
    const p = circle(); p.lines = p.lines.map((l) => (l.pos === 0 ? { ...l, kind: 'street' } : l))
    const a = syncStreets(proj(), p), b = syncStreets({ ...proj(), elements: a }, p)
    expect(a.filter((e) => e.type === 'road').length).toBe(2)
    expect(b.filter((e) => e.type === 'road').length).toBe(2)
    const r = a[0]; expect(r.width).toBe(8); expect(r.sidewalk).toBe(2)
  })
  it('auto building: walls, floors per storey, columns every 5.5 m, roof on top, one door', () => {
    const p = circle(), cell = cellsOf(p).find((c) => !c.partial)
    const spec = { mode: 'auto', floors: 2, wall_height_m: 3.2, columns: true, column_spacing_m: 5.5, roof: 'gable', setback_m: 1.5 }
    const r = buildPlot(proj(), cell, spec)
    expect(r.error).toBeUndefined()
    expect(r.levels.length).toBe(2)
    const by = (t) => r.elements.filter((e) => e.type === t)
    expect(by('wall').length).toBe(8); expect(by('floor').length).toBe(2); expect(by('roof').length).toBe(1); expect(by('door').length).toBe(1)
    expect(by('column').length).toBe(2 * 2 * (4 + 3)) // perimeter 22 x 17 m, spacing 5.5 => 4+3 per half, two floors... (checked below)
  })
  it('re-applying replaces the old building; mode none removes it; ids are unique and walls host the door', () => {
    const p = circle(), cell = cellsOf(p).find((c) => !c.partial)
    let pr = proj()
    pr = applyPlot(pr, cell, { mode: 'auto', floors: 1 })
    const n1 = pr.elements.length
    pr = applyPlot(pr, cell, { mode: 'auto', floors: 1, columns: true })
    expect(pr.elements.length).toBeGreaterThan(n1)
    expect(new Set(pr.elements.map((e) => e.id)).size).toBe(pr.elements.length)
    const door = pr.elements.find((e) => e.type === 'door')
    expect(pr.elements.find((e) => e.id === door.wall_id && e.type === 'wall')).toBeTruthy()
    pr = applyPlot(pr, cell, { mode: 'none' })
    expect(pr.elements.length).toBe(0)
  })
  it('a plot that is too small for the setback reports an error', () => {
    const cell = cellsOf(circle()).find((c) => !c.partial)
    expect(buildPlot(proj(), cell, { mode: 'auto', setback_m: 20 }).error).toBe('plot_too_small')
  })
  it('outline of a circle is a polygon of the right radius', () => {
    const o = outlineOf(circle()); expect(Math.hypot(...o[7])).toBeCloseTo(90, 3)
  })
})

describe('residential blocks', () => {
  it('builds attached rows with streets on all four sides', async () => {
    const { createBlocks, cellsOf } = await import('./cityplan.js')
    const r = createBlocks({ ...proj(), materials: [] }, { houses: 10, blocks_x: 1, blocks_y: 1 })
    expect(r.stats.houses).toBe(10)
    expect(r.stats.streets).toBe(4)
    expect(r.project.elements.filter((e) => e.type === 'road')).toHaveLength(4)
    const cells = cellsOf(r.project.city_plan)
    expect(cells).toHaveLength(10)
    for (let i = 1; i < cells.length; i++) expect(Math.abs(cells[i].rect.x0 - cells[i - 1].rect.x1) < 1e-6 || Math.abs(cells[i].rect.x1 - cells[i - 1].rect.x0) < 1e-6).toBe(true)
  })
})
