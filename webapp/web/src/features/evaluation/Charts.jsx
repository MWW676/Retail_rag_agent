import { useState } from 'react'
import { RESULT, orderTypes } from './kinds.js'
import { pct } from './ui.jsx'

// ---- shared bits -----------------------------------------------------------------------------------------------
// A tooltip that follows the pointer and also opens on keyboard focus. Text only: names come from data.
export function useTip() {
  const [tip, setTip] = useState(null)
  const at = (e, lines) => {
    const box = e.currentTarget.closest('.cg').getBoundingClientRect()
    const r = e.currentTarget.getBoundingClientRect()
    const x = e.type === 'focus' ? r.left + r.width / 2 : e.clientX
    const y = e.type === 'focus' ? r.top : e.clientY
    setTip({ x: x - box.left, y: y - box.top, lines })
  }
  const bind = (lines) => ({ onPointerMove: (e) => at(e, lines), onFocus: (e) => at(e, lines), onPointerLeave: () => setTip(null), onBlur: () => setTip(null) })
  const node = tip && (
    <div className="cg-tip" style={{ left: tip.x, top: tip.y }} role="tooltip">
      <b>{tip.lines[0]}</b>
      <span>{tip.lines[1]}</span>
    </div>
  )
  return { bind, node }
}

function ChartCard({ children, caption }) {
  return (
    <div className="cg">
      {caption && <p className="note cg-cap">{caption}</p>}
      {children}
    </div>
  )
}

const typesOf = (items, get) => orderTypes([...new Set(items.map(get))])

// ---- 1. result of every question, by question type: one 100% stacked bar per type ---------------------------------
const STATES = ['all', 'partial', 'missed'] // reading order: best to worst, so "missed" sits at the right end

function countBy(details, type) {
  const qs = type == null ? details : details.filter((q) => q.category === type)
  return { n: qs.length, ...Object.fromEntries(STATES.map((s) => [s, qs.filter((q) => q.status === s).length])) }
}

export function ResultBars({ details }) {
  const { bind, node } = useTip()
  const rows = [{ key: '', name: 'All questions', ...countBy(details, null) },
    ...typesOf(details, (q) => q.category).map((c) => ({ key: c, name: c, ...countBy(details, c) }))]
  const states = STATES.filter((s) => details.some((q) => q.status === s))
  return (
    <ChartCard caption="How each question ended up: every required section in the top results, some of them, or none.">
      <div className="cg-legend" aria-label="Legend">
        {states.map((s) => <span key={s} title={RESULT[s].hint}><i className={`sw ${s}`} />{RESULT[s].label}</span>)}
      </div>
      <div className="rbars">
        {rows.map((r, i) => (
          <div key={r.name} className={`rbar ${i === 0 ? 'first' : ''}`}>
            <span className="rname"><span className={i === 0 ? '' : 'mono'}>{r.name}</span> <span className="dim tsub">n = {r.n}</span></span>
            <div className="rtrack" role="img" aria-label={`${r.name}: ${states.map((s) => `${r[s]} ${RESULT[s].label.toLowerCase()}`).join(', ')} of ${r.n}`}>
              {states.filter((s) => r[s] > 0).map((s) => (
                <span key={s} tabIndex={0} className={`rseg ${s}`} style={{ flexGrow: r[s] }}
                  {...bind([`${r[s]} of ${r.n} questions`, `${r.name} · ${RESULT[s].label} · ${pct(r[s] / r.n)}`])}>
                  {r[s] / r.n >= 0.08 ? r[s] : ''}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
      {node}
    </ChartCard>
  )
}

// ---- 2. a k-indexed metric as a trend: x = k, y = value ---------------------------------------------------------------
const W = 360, H = 170, L = 44, R = 22, T = 24, B = 34
const PW = W - L - R, PH = H - T - B
const INSET = 30

export function TrendChart({ family, points }) {
  const { bind, node } = useTip()
  const base = T + PH
  const x = (i) => (points.length === 1 ? L + PW / 2 : L + INSET + ((PW - 2 * INSET) * i) / (points.length - 1)) // points sit inside the plot so their labels clear the y ticks
  const y = (v) => base - PH * v
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i)} ${y(p.v)}`).join('')
  return (
    <div className="cg trend">
      <div className="thead">
        <span className="tt">{family.label}</span>
        <span className="td">{family.desc}</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${family.label}: ${points.map((p) => `k=${p.k} ${pct(p.v)}`).join(', ')}`}>
        {[0, 0.5, 1].map((g) => (
          <g key={g}>
            <line className={g === 0 ? 'cg-axis' : 'cg-grid'} x1={L} x2={W - R} y1={y(g)} y2={y(g)} />
            <text className="cg-tick" x={L - 8} y={y(g) + 3.5} textAnchor="end">{Math.round(g * 100)}%</text>
          </g>
        ))}
        {points.length > 1 && <path className="cg-line" d={path} />}
        {points.map((p, i) => (
          <g key={p.k}>
            <circle className="cg-dot" cx={x(i)} cy={y(p.v)} r={5} />
            <text className="cg-val" x={x(i)} y={y(p.v) - 12} textAnchor="middle">{pct(p.v)}</text>
            <text className="cg-xl" x={x(i)} y={H - 16} textAnchor="middle">{p.k}</text>
            <circle className="cg-hit" tabIndex={0} cx={x(i)} cy={y(p.v)} r={16}
              aria-label={`${family.label.replace('@k', `@${p.k}`)}: ${pct(p.v)}${p.frac ? `, ${p.frac}` : ''}`}
              {...bind([p.frac || pct(p.v), `${family.label.replace('@k', `@${p.k}`)} · ${pct(p.v)}`])} />
          </g>
        ))}
        <text className="cg-xt" x={L + PW / 2} y={H - 2} textAnchor="middle">k (top results considered)</text>
      </svg>
      {node}
    </div>
  )
}
