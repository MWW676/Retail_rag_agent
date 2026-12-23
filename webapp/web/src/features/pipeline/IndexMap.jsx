import { useTip } from '../evaluation/Charts.jsx'
import { secText } from '../ask/derive.js'

const SIZE = [640, 400]
const SMALL = [380, 440]
const PAD = 26

// Ranked badges are bigger than points, so close ones would hide each other: push them apart until they no longer overlap.
const GAP = 25
function spread(spots, W, H) {
  const out = spots.map((s) => ({ ...s, bx: s.x, by: s.y }))
  for (let round = 0; round < 60; round += 1) {
    for (let i = 0; i < out.length; i += 1) for (let j = i + 1; j < out.length; j += 1) {
      const a = out[i]
      const b = out[j]
      const dx = b.bx - a.bx || 0.01 * (j - i)
      const dy = b.by - a.by || 0.01
      const dist = Math.hypot(dx, dy)
      if (dist < GAP) { const m = (GAP - dist) / 2 / dist; a.bx -= dx * m; a.by -= dy * m; b.bx += dx * m; b.by += dy * m }
    }
    out.forEach((s) => { s.bx = Math.min(W - 14, Math.max(14, s.bx)); s.by = Math.min(H - 14, Math.max(14, s.by)) })
  }
  return out
}

// Every chunk as a point (PCA to two dimensions, same scale on both axes). Shape and colour tell policy from article;
// the chunks retrieved for the example question carry their rank.
export default function IndexMap({ map, ranks, small }) {
  const { bind, node } = useTip()
  const [W, H] = small ? SMALL : SIZE
  const xs = map.points.map((p) => p.x)
  const ys = map.points.map((p) => p.y)
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const k = Math.min((W - 2 * PAD) / (x1 - x0 || 1), (H - 2 * PAD) / (y1 - y0 || 1))
  const at = (p) => [W / 2 + (p.x - (x0 + x1) / 2) * k, H / 2 - (p.y - (y0 + y1) / 2) * k]
  const tip = (p) => [secText(p.section), `${p.source}${ranks.has(p.id) ? ` · rank ${ranks.get(p.id)}` : ''}`]
  const r = small ? 9 : 6 // the small map is shown at half its size
  const plain = map.points.filter((p) => !ranks.has(p.id))
  const top = spread(map.points.filter((p) => ranks.has(p.id)).map((p) => { const [x, y] = at(p); return { p, x, y } }), W, H)
  return (
    <div className="cg">
      {!small && <div className="cg-legend pmap-l" aria-label="Legend">
        <span><svg width="12" height="12"><path d="M6 1L11 6L6 11L1 6Z" className="pt policy" /></svg>Policy chunk</span>
        <span><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" className="pt" /></svg>Help article chunk</span>
        <span><svg width="16" height="16"><circle cx="8" cy="8" r="7" className="pt top" /></svg>Retrieved for the question, with its rank</span>
      </div>}
      <svg className={`pmap ${small ? 'small' : ''}`} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Map of ${map.points.length} chunks${top.length ? `, ${top.length} of them retrieved for the question` : ''}`}>
        {plain.map((p) => {
          const [x, y] = at(p)
          return (
            <g key={p.id}>
              {p.doc_type === 'policy' ? <path d={`M${x} ${y - r}L${x + r} ${y}L${x} ${y + r}L${x - r} ${y}Z`} className="pt policy" /> : <circle cx={x} cy={y} r={r * 0.8} className="pt" />}
              <circle cx={x} cy={y} r="11" fill="transparent" {...bind(tip(p))} />
            </g>
          )
        })}
        {top.map(({ p, x, y, bx, by }) => Math.hypot(bx - x, by - y) > 3 && <g key={p.id} className="plead-l"><line x1={x} y1={y} x2={bx} y2={by} /><circle cx={x} cy={y} r="3" /></g>)}
        {top.map(({ p, bx, by }) => (
          <g key={p.id} tabIndex={0} className="ptop" {...bind(tip(p))}>
            <circle cx={bx} cy={by} r="11" className="pt top" /><text x={bx} y={by + 4} textAnchor="middle">{ranks.get(p.id)}</text>
          </g>
        ))}
      </svg>
      {node}
    </div>
  )
}
