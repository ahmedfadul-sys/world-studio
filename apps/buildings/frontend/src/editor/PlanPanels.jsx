import { useState } from 'react'
import { Dialog } from './PlanDialogs.jsx'
import { clearVegetation, generateTown, MAX_FLOORS, MIN_WALL_M, TOWN_DEFAULTS, VEGETATION } from '../town.js'
import { useApp } from '../store.jsx'
import { Card, Field, NumField, Select, Toggle } from '../ui.jsx'
import { fromM } from '../model.js'
import { addLine, applyPlot, BLOCK_DEFAULTS, cellsOf, createBlocks, createGrid, DEFAULT_SPEC, patchLine, removeLine, ROOFS } from '../cityplan.js'

/** Options bar of the city-plan tool: site shape/size, spacing between lines, offsets, (re)create the grid. */
export function PlanBar() {
  const app = useApp()
  const { t, project } = app
  const plan = project.city_plan
  const base = plan || { bounds_shape: project.site?.shape === 'circle' ? 'circle' : 'rect', bounds_w_m: project.site?.diameter_m ?? project.site?.width_m ?? 200, bounds_l_m: project.site?.length_m ?? 150, spacing_x_m: 25, spacing_y_m: 20, offset_x_m: 0, offset_y_m: 0 }
  const [draft, setDraft] = useState({})
  const v = { ...base, ...draft }
  const up = (patch) => setDraft((d) => ({ ...d, ...patch }))
  const create = () => {
    if (plan && plan.lines.length && !window.confirm(t('cp_confirm_rebuild'))) return
    app.edit((p) => createGrid(p, { ...draft, ...(p.city_plan ? {} : { bounds_shape: v.bounds_shape, bounds_w_m: v.bounds_w_m, bounds_l_m: v.bounds_l_m }) }))
    app.set({ plotSel: {} })
    setDraft({})
  }
  return (
    <div className="opts road-opts" role="group" aria-label={t('cp_title')} data-testid="plan-bar">
      <strong>{t('cp_title')}</strong>
      <label className="optf"><span>{t('cp_spacing_x')}</span><NumField value={v.spacing_x_m} min={2} max={1000} onChange={(x) => up({ spacing_x_m: x })} /><em>m</em></label>
      <label className="optf"><span>{t('cp_spacing_y')}</span><NumField value={v.spacing_y_m} min={2} max={1000} onChange={(x) => up({ spacing_y_m: x })} /><em>m</em></label>
      <label className="optf"><span>{t('cp_offset_x')}</span><NumField value={v.offset_x_m} min={-1000} max={1000} onChange={(x) => up({ offset_x_m: x })} /><em>m</em></label>
      <label className="optf"><span>{t('cp_offset_y')}</span><NumField value={v.offset_y_m} min={-1000} max={1000} onChange={(x) => up({ offset_y_m: x })} /><em>m</em></label>
      {!project.site && !plan && (
        <>
          <Select value={v.bounds_shape} onChange={(x) => up({ bounds_shape: x })} options={[{ value: 'circle', label: t('cp_circle') }, { value: 'rect', label: t('cp_rect') }]} />
          <label className="optf"><span>{t('cp_size_w')}</span><NumField value={v.bounds_w_m} min={10} max={5000} onChange={(x) => up({ bounds_w_m: x })} /><em>m</em></label>
          {v.bounds_shape === 'rect' && <label className="optf"><span>{t('cp_size_l')}</span><NumField value={v.bounds_l_m} min={10} max={5000} onChange={(x) => up({ bounds_l_m: x })} /><em>m</em></label>}
        </>
      )}
      <button type="button" className="btn small primary" onClick={create} data-testid="plan-create">{plan ? t('cp_rebuild') : t('cp_create')}</button>
      <button type="button" className="btn small primary" onClick={() => app.set({ dialog: 'blocks' })} data-testid="plan-blocks">{t('bk_open')}</button>
      <button type="button" className="btn small" disabled={!plan} onClick={() => app.set({ dialog: 'town' })} data-testid="plan-town">{t('tw_open')}</button>
      <span className="opt-hint muted small">{t('hint_plots')}</span>
    </div>
  )
}

function LineCard({ line }) {
  const app = useApp()
  const { t } = app
  const set = (patch) => app.edit((p) => patchLine(p, line.id, patch), 'pl' + line.id)
  return (
    <Card title={`${t('cp_line')} ${line.axis === 'x' ? '│' : '─'}`}>
      <Select label={t('cp_kind')} value={line.kind} onChange={(kind) => set({ kind })} options={[{ value: 'line', label: t('cp_kind_line') }, { value: 'street', label: t('cp_kind_street') }]} />
      <Field label={t('cp_pos')}><NumField value={line.pos} min={-5000} max={5000} onChange={(pos) => set({ pos })} /></Field>
      {line.kind === 'street' && (
        <>
          <Field label={t('cp_street_w')}><NumField value={line.width_m} min={1} max={60} onChange={(width_m) => set({ width_m })} /></Field>
          <Field label={t('cp_street_sw')}><NumField value={line.sidewalk_m} min={0} max={20} onChange={(sidewalk_m) => set({ sidewalk_m })} /></Field>
        </>
      )}
      <button type="button" className="btn small danger" onClick={() => { app.edit((p) => removeLine(p, line.id)); app.set({ plotSel: {} }) }}>{t('cp_delete_line')}</button>
    </Card>
  )
}

function CellCard({ cell }) {
  const app = useApp()
  const { t, project } = app
  const plan = project.city_plan
  const spec = { ...DEFAULT_SPEC, ...(plan.plots[cell.key] || {}) }
  const [msg, setMsg] = useState('')
  const [target, setTarget] = useState('')
  const cells = cellsOf(plan)
  const setSpec = (patch) => app.edit((p) => ({ ...p, city_plan: { ...p.city_plan, plots: { ...p.city_plan.plots, [cell.key]: { ...DEFAULT_SPEC, ...(p.city_plan.plots[cell.key] || {}), ...patch } } } }), 'ps' + cell.key)
  const run = (c, sp) => (p) => {
    const r = applyPlot(p, c, sp)
    if (r.error) return p
    return { ...r, city_plan: { ...r.city_plan, plots: { ...r.city_plan.plots, [c.key]: sp } } }
  }
  const apply = () => {
    const sp = { ...spec, mode: 'auto' }
    const r = applyPlot(project, cell, sp)
    if (r.error) { setMsg(t('cp_too_small')); return }
    setMsg(''); app.edit(run(cell, sp))
  }
  const clear = () => { setMsg(''); app.edit(run(cell, { ...spec, mode: 'none' })) }
  const applyAll = () => {
    let n = 0
    app.edit((p) => cellsOf(p.city_plan).reduce((acc, c) => { const next = run(c, { ...spec, mode: 'auto' })(acc); if (next !== acc) n++; return next }, p))
    setMsg(t('cp_built'))
  }
  const copyTo = () => {
    const c = cells.find((x) => x.key === target)
    if (!c) return
    const sp = { ...spec, mode: 'auto' }
    if (applyPlot(project, c, sp).error) { setMsg(t('cp_too_small')); return }
    setMsg(''); app.edit(run(c, sp))
  }
  const drawInside = () => {
    setSpec({ mode: 'manual' })
    app.edit(run(cell, { ...spec, mode: 'manual' }))
    const el = document.querySelector('.canvas-wrap')
    const w = el?.clientWidth || 800, h = el?.clientHeight || 560
    const um = fromM(1, project.units.name)
    const cx = ((cell.rect.x0 + cell.rect.x1) / 2) * um, cy = ((cell.rect.y0 + cell.rect.y1) / 2) * um
    const scale = Math.min((w - 80) / (cell.w * um), (h - 80) / (cell.d * um))
    app.set({ tool: 'wall', view: { scale, x: w / 2 - cx * scale, y: h / 2 + cy * scale } })
  }
  return (
    <Card title={`${t('cp_plot')} ${cell.n}`}>
      <div className="muted small">{t('cp_plot_size')}: {Math.round(cell.w * 10) / 10} × {Math.round(cell.d * 10) / 10} m · {Math.round(cell.area)} m²{cell.partial ? ` · ${t('cp_partial')}` : ''}</div>
      <Select label={t('cp_mode')} value={spec.mode} onChange={(mode) => setSpec({ mode })} options={[{ value: 'none', label: t('cp_mode_none') }, { value: 'auto', label: t('cp_mode_auto') }, { value: 'manual', label: t('cp_mode_manual') }]} />
      <Select label={t('cp_shape')} value={spec.shape} onChange={(shape) => setSpec({ shape })} options={[{ value: 'rect', label: t('cp_shape_rect') }, { value: 'round', label: t('cp_shape_round') }]} />
      <Field label={t('cp_wall_h')}><NumField value={spec.wall_height_m} min={1} max={20} onChange={(wall_height_m) => setSpec({ wall_height_m })} /></Field>
      {spec.shape !== 'round' && <Field label={t('cp_floors')}><NumField value={spec.floors} min={1} max={30} step={1} decimals={0} onChange={(floors) => setSpec({ floors: Math.round(floors) })} /></Field>}
      <Field label={spec.shape === 'round' ? t('cp_setback_round') : t('cp_setback')}><NumField value={spec.setback_m} min={0} max={50} onChange={(setback_m) => setSpec({ setback_m })} /></Field>
      <Field label={t('cp_thick')}><NumField value={spec.wall_thickness_m} min={0.05} max={2} onChange={(wall_thickness_m) => setSpec({ wall_thickness_m })} /></Field>
      <Toggle checked={spec.columns} label={t('cp_columns')} onChange={(columns) => setSpec({ columns })} />
      {spec.columns && (
        <>
          <Field label={t('cp_col_spacing')}><NumField value={spec.column_spacing_m} min={1} max={50} onChange={(column_spacing_m) => setSpec({ column_spacing_m })} /></Field>
          <Field label={t('cp_col_size')}><NumField value={spec.column_size_m} min={0.1} max={2} onChange={(column_size_m) => setSpec({ column_size_m })} /></Field>
        </>
      )}
      <Select label={t('cp_roof')} value={spec.roof} onChange={(roof) => setSpec({ roof })} options={ROOFS.map((r) => ({ value: r, label: r === 'none' ? t('cp_roof_none') : t('v_' + r) }))} />
      <div className="row wrap">
        <button type="button" className="btn small primary" onClick={apply} data-testid="plot-apply">{t('cp_apply')}</button>
        <button type="button" className="btn small" onClick={applyAll}>{t('cp_apply_all')}</button>
        <button type="button" className="btn small" onClick={clear}>{t('cp_clear')}</button>
      </div>
      <button type="button" className="btn small" onClick={drawInside}>{t('cp_draw_inside')}</button>
      <div className="row wrap">
        <Select value={target} onChange={(v) => setTarget(v || '')} options={[{ value: '', label: t('cp_pick') }, ...cells.filter((c) => c.key !== cell.key).map((c) => ({ value: c.key, label: `${t('cp_plot')} ${c.n}` }))]} />
        <button type="button" className="btn small" onClick={copyTo} disabled={!target}>{t('cp_copy')}</button>
      </div>
      {msg && <div className="muted small" role="status">{msg}</div>}
    </Card>
  )
}

/** Side panel of the city-plan tool: selected line / selected plot / add lines. */
export default function PlotPanel() {
  const app = useApp()
  const { t, project } = app
  const plan = project.city_plan
  const sel = app.plotSel || {}
  if (!plan) return <Card title={t('cp_title')}><p className="muted small">{t('cp_none')}</p></Card>
  const line = plan.lines.find((l) => l.id === sel.line)
  const cell = sel.cell ? cellsOf(plan).find((c) => c.key === sel.cell) : null
  return (
    <div className="plot-panel" data-testid="plot-panel">
      {line && <LineCard line={line} />}
      {cell && <CellCard cell={cell} />}
      {!line && !cell && <Card title={t('cp_title')}><p className="muted small">{t('cp_pick_hint')}</p></Card>}
      <Card title={t('cp_lines')}>
        <div className="row wrap">
          <button type="button" className="btn small" onClick={() => app.edit((p) => addLine(p, 'x', 0))}>{t('cp_add_v')}</button>
          <button type="button" className="btn small" onClick={() => app.edit((p) => addLine(p, 'y', 0))}>{t('cp_add_h')}</button>
        </div>
        <div className="muted small">{plan.lines.length} · {cellsOf(plan).length} {t('cp_plot')}</div>
      </Card>
    </div>
  )
}

/** Random town / abandoned village generator (dialog). Limits keep it believable: walls >= 2.5 m, a floor cap, round buildings single-storey. */
export function TownDialog({ onClose }) {
  const app = useApp()
  const { t, project } = app
  const [o, setO] = useState({ ...TOWN_DEFAULTS, seed: Math.floor(Math.random() * 99999) })
  const [stats, setStats] = useState(null)
  const up = (patch) => setO((x) => ({ ...x, ...patch }))
  const pct = (k, label) => <Field label={`${label}: ${Math.round(o[k] * 100)}%`}><input type="range" min={0} max={1} step={0.05} value={o[k]} onChange={(e) => up({ [k]: +e.target.value })} /></Field>
  const run = (q = o) => {
    const r = generateTown(project, q)
    if (!r.stats) return
    app.edit(() => r.project)
    setStats(r.stats)
  }
  const reroll = () => { const q = { ...o, seed: Math.floor(Math.random() * 99999) }; setO(q); run(q) }
  return (
    <Dialog title={t('tw_title')} onClose={onClose} testid="town-dialog">
      <p className="muted small">{t('tw_hint')}</p>
      <div className="row wrap">
        <Field label={t('tw_min_wall')}><NumField value={o.minWall} min={MIN_WALL_M} max={12} onChange={(minWall) => up({ minWall })} /></Field>
        <Field label={t('tw_max_wall')}><NumField value={o.maxWall} min={MIN_WALL_M} max={15} onChange={(maxWall) => up({ maxWall })} /></Field>
        <Field label={t('tw_max_floors')}><NumField value={o.maxFloors} min={1} max={MAX_FLOORS} step={1} decimals={0} onChange={(maxFloors) => up({ maxFloors: Math.round(maxFloors) })} /></Field>
      </div>
      {pct('roundPct', t('tw_round'))}
      {pct('emptyPct', t('tw_empty'))}
      {pct('columnsPct', t('tw_columns'))}
      <Select label={t('tw_streets')} value={o.streets} onChange={(streets) => up({ streets })} options={[{ value: 'keep', label: t('tw_streets_keep') }, { value: 'all', label: t('tw_streets_all') }]} />
      <Toggle checked={o.abandoned} label={t('tw_abandoned')} onChange={(abandoned) => up({ abandoned })} />
      {o.abandoned && pct('decay', t('tw_decay'))}
      <Select label={t('tw_veg')} value={o.vegetation} onChange={(vegetation) => up({ vegetation })} options={VEGETATION.map((v) => ({ value: v, label: t('tw_veg_' + v) }))} />
      <div className="row wrap">
        <button type="button" className="btn primary" onClick={() => run()} data-testid="town-run">{t('tw_generate')}</button>
        <button type="button" className="btn" onClick={reroll}>🎲 {t('ru_reroll')}</button>
        <button type="button" className="btn small" onClick={() => app.edit((p) => ({ ...p, elements: clearVegetation(p.elements) }))}>{t('tw_clear_veg')}</button>
        <button type="button" className="btn small" onClick={app.undo}>{t('undo')}</button>
      </div>
      {stats && <p className="vl-sum" data-testid="town-stats">{stats.buildings} {t('tw_buildings')} · {stats.round} {t('tw_round_n')} · {stats.empty} {t('tw_empty_n')} · {stats.ruined} {t('tw_ruined_n')} · {stats.vegetation} {t('tw_veg_n')}</p>}
    </Dialog>
  )
}

/** Residential blocks: rows of attached houses with a street on every side of each block. */
export function BlocksDialog({ onClose }) {
  const app = useApp()
  const { t, project } = app
  const [o, setO] = useState({ ...BLOCK_DEFAULTS })
  const [stats, setStats] = useState(null)
  const up = (patch) => setO((x) => ({ ...x, ...patch }))
  const num = (k, label, min, max, step) => <Field label={label}><NumField value={o[k]} min={min} max={max} step={step} decimals={step === 1 ? 0 : undefined} onChange={(v) => up({ [k]: step === 1 ? Math.round(v) : v })} /></Field>
  const run = () => {
    if (project.city_plan?.lines?.length && !window.confirm(t('bk_confirm'))) return
    const r = createBlocks(project, o)
    app.edit(() => r.project)
    app.set({ plotSel: {} })
    setStats(r.stats)
  }
  return (
    <Dialog title={t('bk_title')} onClose={onClose} testid="blocks-dialog">
      <p className="muted small">{t('bk_hint')}</p>
      <div className="row wrap">
        {num('houses', t('bk_houses'), 1, 40, 1)}{num('rows', t('bk_rows'), 1, 4, 1)}
        {num('house_w_m', t('bk_house_w'), 3, 30)}{num('house_d_m', t('bk_house_d'), 4, 40)}
      </div>
      <div className="row wrap">{num('blocks_x', t('bk_blocks_x'), 1, 8, 1)}{num('blocks_y', t('bk_blocks_y'), 1, 8, 1)}{num('street_w_m', t('cp_street_w'), 3, 30)}{num('sidewalk_m', t('cp_street_sw'), 0, 6)}</div>
      <div className="row wrap">{num('floors', t('bk_floors'), 1, 6, 1)}<Select label={t('bk_roof')} value={o.roof} onChange={(roof) => up({ roof })} options={ROOFS.map((r) => ({ value: r, label: r }))} /></div>
      <div className="row wrap">
        <button type="button" className="btn primary" onClick={run} data-testid="blocks-run">{t('bk_generate')}</button>
        <button type="button" className="btn small" onClick={app.undo}>{t('undo')}</button>
      </div>
      {stats && <p className="vl-sum" data-testid="blocks-stats">{stats.blocks} {t('bk_blocks')} · {stats.houses} {t('tw_buildings')} · {stats.streets} {t('bk_streets')} · {stats.size_m[0]}×{stats.size_m[1]} m</p>}
    </Dialog>
  )
}
