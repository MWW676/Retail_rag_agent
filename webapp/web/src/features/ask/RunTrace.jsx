import { useEffect, useState } from 'react'
import { fmtMs, nf } from './derive.js'

// live: undefined for a saved run (timed animation, replay button); 'retrieve' | 'generate' | 'done' for a live question,
// where the stages light up as the real calls return.
export default function RunTrace({ d, live }) {
  const [active, setActive] = useState(0) // saved run: how many stages are lit
  const [nonce, setNonce] = useState(0)   // bump to replay the animation
  const [secs, setSecs] = useState(0)     // live: seconds spent in the current call
  useEffect(() => {
    if (live) return undefined
    setActive(0)
    const timers = [0, 1, 2, 3].map((i) => setTimeout(() => setActive(i + 1), 250 + i * 380))
    return () => timers.forEach(clearTimeout)
  }, [nonce, live])
  useEffect(() => {
    setSecs(0)
    if (live !== 'retrieve' && live !== 'generate') return undefined
    const t = setInterval(() => setSecs((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [live])

  const act = live ? { retrieve: 0, generate: 2, done: 4 }[live] : active
  const running = live === 'retrieve' || live === 'generate'
  const cfg = d.config
  const u = d.usage
  const scores = d.retrieved.map((r) => r.score)
  const totalMs = (d.timings?.retrieval_ms ?? 0) + (d.timings?.generation_ms ?? 0)
  const stages = [
    ['Embed question', '1 query vector'],
    ['Retrieve', `${scores.length} chunks · top score ${scores.length ? Math.max(...scores).toFixed(3) : '–'}`],
    ['Build prompt', u ? `prompt ${cfg.prompt_version} · input ${nf(u.input)} tokens` : `prompt ${cfg.prompt_version}`],
    ['Generate', u ? `thinking ${nf(u.thinking)} · output ${nf(u.output)} tokens` : 'token counts not saved'],
  ]
  return (
    <div className="card">
      <div className="card-head">
        <h3>RUN TRACE</h3>
        <div className="runstat">
          {live === 'done' || !live ? <><b>{d.status}</b><span>{fmtMs(totalMs)} total</span></> : <span>{d.status}</span>}
          {!live && <button className="btn-s" type="button" onClick={() => setNonce((n) => n + 1)}>↻ Replay run</button>}
        </div>
      </div>
      <div className="flow">
        {stages.map(([title, meta], i) => {
          const busy = running && (i === act || i === act + 1)
          return (
            <div key={title} className={`stage ${act > i ? 'on' : ''} ${act > i + 1 ? 'done' : ''} ${busy ? 'running' : ''}`}>
              <div className="rail">
                <div className="dot">{i + 1}</div>
                {i < 3 && <div className="line"><i /></div>}
              </div>
              <div className="st-body">
                <div className="st-title">{title}</div>
                {busy ? <div className="st-run">Running… {secs}s</div> : <div className="st-ok">✓ Success</div>}
                <div className="st-meta">{act > i ? meta : ''}</div>
              </div>
            </div>
          )
        })}
        <div className={`brace ${act >= 2 ? 'on' : ''}`} style={{ gridColumn: '1 / span 2' }}>
          <div className="lb">Time taken</div><div className="tm">{act >= 2 ? fmtMs(d.timings.retrieval_ms) : '–'}</div>
        </div>
        <div className={`brace ${act >= 4 ? 'on' : ''}`} style={{ gridColumn: '3 / span 2', marginRight: 0 }}>
          <div className="lb">Time taken</div><div className="tm">{act >= 4 ? fmtMs(d.timings.generation_ms) : '–'}</div>
        </div>
      </div>
    </div>
  )
}
