import { useMemo, useState } from 'react'
import Checks from './Checks.jsx'
import Chunks from './Chunks.jsx'
import RunTrace from './RunTrace.jsx'
import SearchBar from './SearchBar.jsx'
import { derive } from './derive.js'

export default function Result({ d, onSubmit, preview }) {
  const m = useMemo(() => derive(d), [d])
  const [open, setOpen] = useState(m.cited.length ? 'citations' : 'behaviour')
  // Opening a check focuses the matching chunks on the right (dim the rest), but only if there are any.
  const focus = (open === 'citations' && d.retrieved.some((r) => r.is_cited)) ? 'citations'
    : (open === 'gold' && d.retrieved.some((r) => r.is_gold)) ? 'gold' : ''
  return (
    <section className="stack ask">
      <div className="res-top"><SearchBar initial={d.question} onSubmit={onSubmit} /></div>
      {preview && <div className="previewbar">DESIGN PREVIEW · this saved answer is shown as if the question were not in the golden set.</div>}

      <div className={`card glow ${open === 'faithful' ? 'hl-faith' : ''}`}>
        <div className="card-head"><h3>ANSWER</h3>{d.mode === 'live' && <span className="mono dim">live run</span>}</div>
        <p className="answer"><mark>{d.answer.answer}</mark></p>
        <div className="ans-note">✓ Faithfulness is judged on the whole answer against all {m.n} retrieved chunks.</div>
      </div>

      <RunTrace d={d} live={d.mode === 'live' ? 'done' : undefined} />

      <div className="grid">
        <Checks d={d} m={m} open={open} setOpen={setOpen} />
        <Chunks d={d} m={m} focus={focus} />
      </div>
    </section>
  )
}
