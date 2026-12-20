import { useLayoutEffect, useRef, useState } from 'react'
import Md from './Md.jsx'
import { secText } from './derive.js'

function Chunk({ r, bar }) {
  const [open, setOpen] = useState(false)
  const [clip, setClip] = useState(false) // true when the one-line preview hides text
  const textRef = useRef(null)
  useLayoutEffect(() => {
    const el = textRef.current
    const measure = () => { if (!open) setClip(el.scrollHeight > el.clientHeight + 1) }
    measure()
    window.addEventListener('resize', measure)
    document.fonts?.ready.then(measure)
    return () => window.removeEventListener('resize', measure)
  }, [open, r.text])

  const cls = ['chunk', r.is_cited && 'is-cited', r.is_gold && 'is-gold', open && 'open', clip && 'clip'].filter(Boolean).join(' ')
  return (
    <div className={cls} onClick={() => { if (clip || open) setOpen((o) => !o) }}>
      <div className="rank">{r.rank}</div>
      <div className="cbody">
        <div className="crow1">
          <span className="csrc" title={r.source}>{r.source}</span>
          <span className="score">{r.score.toFixed(3)}<span className="bar"><i style={{ width: `${bar.toFixed(0)}%` }} /></span></span>
        </div>
        <div className="crow2">
          <span className="csec">{secText(r.section)}</span>
          {r.is_cited && <span className="tag cited">CITED</span>}
          {r.is_gold && <span className="tag gold">GOLD</span>}
          {r.updated_at < '2026' ? <span className="tag old">OLDER · {r.updated_at}</span> : <span className="tag">{r.updated_at}</span>}
        </div>
        <div className="crow3">
          <div className="ctext" ref={textRef}><Md text={r.text} /></div>
          <span className="more"><span className="m1">more ▾</span><span className="m2">less ▴</span></span>
        </div>
      </div>
    </div>
  )
}

export default function Chunks({ d, m, focus, variant }) {
  const row = variant === 'row' // workbench: bare header, chunks side by side
  const bar = (s) => 25 + 75 * (m.maxScore === m.minScore ? 1 : (s - m.minScore) / (m.maxScore - m.minScore))
  return (
    <div className="card">
      <div className="card-head">
        {row ? <h3>RETRIEVED CHUNKS</h3> : <><h3>RETRIEVED CHUNKS · TOP {m.n}</h3><span className="mono dim">{d.collection}</span></>}
      </div>
      <div className={`chunks ${row ? 'row' : ''}`} data-focus={focus}>
        {d.retrieved.map((r) => <Chunk key={r.chunk_id} r={r} bar={bar(r.score)} />)}
      </div>
      {!row && <div className="legend">CITED = used by the answer · GOLD = holds a required fact</div>}
    </div>
  )
}
