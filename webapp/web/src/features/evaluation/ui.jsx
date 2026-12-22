// Small pieces shared by the Evaluation sections.
export const pct = (x) => (x == null ? '–' : `${(x * 100).toFixed(1)}%`)
export const frac = (num, den) => (den ? `${num}/${den}` : '–')

// One metric: the name is the title, the grey line says what it means, then the number and (when there is one) its fraction.
export function Tile({ label, desc, value, frac: fraction, tone }) {
  return (
    <div className={`tile ${tone || ''}`}>
      <div className="thead">
        <span className="tt">{label}</span>
        {desc && <span className="td">{desc}</span>}
      </div>
      <b>{value}</b>
      {fraction && <span className="tf">{fraction}</span>}
    </div>
  )
}

const when = (started) => {
  const ms = typeof started === 'number' ? (started < 1e12 ? started * 1000 : started) : Date.parse(started)
  return new Date(ms).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export const runLabel = (r) =>
  `${when(r.started)} · ${r.mode}${r.mode === 'retrieved' ? ` · cs${r.chunk_size} k${r.top_k}` : ''} · ${r.prompt_version} · ${r.n_items} questions${r.eval_grade ? '' : ' (partial)'}`

// Runs worth picking: they hold golden questions. The pseudo-run "live" (copies of promoted questions) is not a run of its own.
export const pickable = (runs, mode) => runs.filter((r) => r.n_items > 0 && r.run_id !== 'live' && (!mode || r.mode === mode))
// The newest run that covers the golden set (the list arrives newest first); else the newest run at all.
export const defaultRun = (options) => (options.find((r) => r.eval_grade) || options[0] || {}).run_id || ''

export function RunPicker({ options, value, onChange }) {
  return (
    <select className="pick" aria-label="Run" value={value} onChange={(e) => onChange(e.target.value)}>
      {options.map((r) => <option key={r.run_id} value={r.run_id}>{runLabel(r)}</option>)}
    </select>
  )
}
