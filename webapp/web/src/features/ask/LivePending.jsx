import Chunks from './Chunks.jsx'
import RunTrace from './RunTrace.jsx'
import SearchBar from './SearchBar.jsx'

const Skel = ({ lines }) => (
  <div className="skel">{Array.from({ length: lines }, (_, i) => <i key={i} style={{ width: `${92 - ((i * 17) % 40)}%` }} />)}</div>
)

// Shown while a live question is running: the trace lights up as each call returns, and the
// retrieved chunks appear as soon as the search is done, before the model has answered.
export default function LivePending({ question, phase, ret, config, onSubmit }) {
  const d = {
    status: 'RUNNING', config, usage: null, timings: { retrieval_ms: ret?.retrieval_ms ?? null, generation_ms: null },
    retrieved: ret?.retrieved ?? [], collection: config.chunk_size ? `policy_cs${config.chunk_size}` : 'policy_cs_full',
  }
  return (
    <section className="stack ask">
      <div className="res-top"><SearchBar initial={question} onSubmit={onSubmit} /></div>
      <div className="card glow"><div className="card-head"><h3>ANSWER</h3></div><Skel lines={3} /></div>
      <RunTrace d={d} live={phase} />
      <div className="grid">
        <div className="card"><div className="card-head"><h3>CHECKS</h3></div><Skel lines={6} /></div>
        {ret
          ? <Chunks d={d} m={{ n: ret.retrieved.length }} focus="" />
          : <div className="card"><div className="card-head"><h3>RETRIEVED CHUNKS</h3></div><Skel lines={6} /></div>}
      </div>
    </section>
  )
}
