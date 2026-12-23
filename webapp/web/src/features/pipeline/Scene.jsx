import { useEffect, useRef, useState } from 'react'
import { NOTES, TAGS } from './design.js'

const W = 1190
const R = 12

// Where an edge touches a node: side l/r/t/b, `shift` moves the point along that side.
function point(n, side, shift = 0) {
  if (side === 'l') return [n.x, n.y + n.h / 2 + shift]
  if (side === 'r') return [n.x + n.w, n.y + n.h / 2 + shift]
  if (side === 't') return [n.x + n.w / 2 + shift, n.y]
  return [n.x + n.w / 2 + shift, n.y + n.h]
}
// Right-angled path with rounded corners: out sideways, turn halfway (or at `turn`), in sideways. Vertical edges are straight.
function route(e, nodes) {
  if (e.d) return e.d
  const [ax, ay] = point(nodes[e.from], e.out || 'r', e.outShift)
  const [bx0, by] = point(nodes[e.to], e.in || 'l', e.inShift)
  if (e.out === 'b' || e.out === 't') return `M${ax} ${ay}V${by + (by > ay ? -9 : 9)}`
  const bx = bx0 - 9
  if (Math.abs(ay - by) < 1) return `M${ax} ${ay}H${bx}`
  const mid = e.turn || (ax + bx0) / 2
  const s = by > ay ? 1 : -1
  const r = Math.min(R, Math.abs(by - ay) / 2)
  return `M${ax} ${ay}H${mid - r}Q${mid} ${ay} ${mid} ${ay + s * r}V${by - s * r}Q${mid} ${by} ${mid + r} ${by}H${bx}`
}

// A module drawn as its code runs. `nodes`: { id: { x, y, w, h, fn, title, kind, off, view } } on a canvas 1190 wide;
// `edges` connect them; `areas` are labelled backgrounds. The canvas shrinks to the space there is.
export default function Scene({ module, height, nodes, edges, areas = [], top = 0 }) {
  const box = useRef(null)
  const [scale, setScale] = useState(1)
  const [hot, setHot] = useState('')
  useEffect(() => {
    const fit = () => setScale(Math.min(1.12, Math.max(0.62, box.current.clientWidth / W)))
    fit()
    const ro = new ResizeObserver(fit)
    ro.observe(box.current)
    return () => ro.disconnect()
  }, [])
  const notes = NOTES[module]
  const pins = (id) => notes.map((n, i) => (n.node === id ? i + 1 : 0)).filter(Boolean)
  const all = Object.fromEntries([...Object.entries(nodes), ...areas.map((a) => [a.id, a])])
  return (
    <>
      <div className="flow-wrap" ref={box}>
        <div style={{ width: W * scale, height: (height - top) * scale }}>
          <div className="flow" style={{ width: W, height, transform: `translateY(${-top * scale}px) scale(${scale})` }}>
            {areas.map((a) => (
              <div key={a.id} className={`farea ${hot === a.id ? 'hot' : ''}`} style={{ left: a.x, top: a.y, width: a.w, height: a.h }}>
                <code>{a.fn}</code><b>{a.title}</b>
                {pins(a.id).map((p) => <i key={p} className="fpin">{p}</i>)}
              </div>
            ))}
            <svg width={W} height={height} aria-hidden="true">
              <defs><marker id="fh" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6.500" markerHeight="6.500" orient="auto-start-reverse"><path d="M1 1L8 5L1 9" fill="none" stroke="context-stroke" strokeWidth="1.800" strokeLinecap="round" /></marker></defs>
              {edges.map((e, i) => <path key={i} d={route(e, all)} className={`fedge ${e.off ? 'off' : ''} ${e.tone || ''}`} markerEnd={e.plain ? undefined : 'url(#fh)'} />)}
            </svg>
            {edges.filter((e) => e.label).map((e, i) => <span key={i} className={`flabel ${e.tone || ''} ${e.off ? 'off' : ''} ${e.bare ? 'bare' : ''}`} style={{ left: e.at[0], top: e.at[1] }}>{e.label}</span>)}
            {Object.entries(nodes).map(([id, n], i) => (
              <div key={id} data-id={id} className={`fnode ${n.kind || ''} ${n.off ? 'off' : ''} ${hot === id ? 'hot' : ''}`} style={{ left: n.x, top: n.y, width: n.w, height: n.h, '--i': i }}>
                {n.fn && <code>{n.fn}</code>}
                {n.title && <b className="ft">{n.title}</b>}
                {n.view && <div className="fv">{n.view}</div>}
                {n.cap && <span className="fcap">{n.cap}</span>}
                {pins(id).length > 0 && <span className="fpins">{pins(id).map((p) => <i key={p} className="fpin">{p}</i>)}</span>}
              </div>
            ))}
          </div>
        </div>
      </div>
      <ul className="dnotes">
        {notes.map((n, i) => (
          <li key={n.title} className={`t-${n.tag}`} onMouseEnter={() => setHot(n.node)} onMouseLeave={() => setHot('')}>
            <span className="dn-h"><i className="fpin">{i + 1}</i>{TAGS[n.tag]}</span>
            <b>{n.title}</b>
            <p>{n.text}</p>
          </li>
        ))}
      </ul>
    </>
  )
}
