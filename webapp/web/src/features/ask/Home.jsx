import { SAMPLES } from '../../config.js'
import SearchBar from './SearchBar.jsx'

export default function Home({ cfgLine, notice, disabled, onSubmit, onPick }) {
  return (
    <section className="home">
      <div className="kicker">RETRIEVAL · GENERATION · EVALUATION</div>
      <h1>Ask the policy.<br /><span>Check the evidence.</span></h1>
      <p className="lead">A retail customer-service assistant that answers from policy and help articles, and shows which chunks every answer was built from.</p>
      <SearchBar placeholder="Ask a customer-service question…" disabled={disabled} onSubmit={onSubmit} />
      {notice && <div className="notice">{notice}</div>}
      <div className="chiprow">
        {SAMPLES.map((s) => (
          <button key={s.golden_id} className="qchip" disabled={disabled} onClick={() => onPick(s.golden_id)}>{s.label}</button>
        ))}
      </div>
      {cfgLine && <div className="cfgline">{cfgLine}</div>}
    </section>
  )
}
