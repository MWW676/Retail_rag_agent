import { Fragment, useState } from 'react'
import { KINDS, RESULT, SEVERITY, orderTypes } from './kinds.js'
import { FAMILIES, describeMetric, formatMetric, fractionFor, orderKeys, splitFamilies } from './metrics.js'
import { pct } from './ui.jsx'
import { ResultBars, TrendChart } from './Charts.jsx'
import { Tile } from './ui.jsx'

const short = (section) => section.split('>').pop().trim()
function Sec({ source, section }) {
  return <span title={`${source} › ${section.replaceAll('>', ' › ')}`}><b>{short(section)}</b> <span className="dim">· {source}</span></span>
}

function Detail({ q, k }) {
  return (
    <div className="rdet">
      <div>
        <span className="mlabel">REQUIRED SECTIONS</span>
        {q.required.map((r, i) => (
          <p key={i} className="rline">
            <span className={`mk ${r.rank ? 'good' : 'bad'}`}>{r.rank ? `found at #${r.rank}` : `not in top ${k}`}</span>
            <Sec source={r.source} section={r.section} />
            <span className="dim rfact">{r.fact}</span>
          </p>
        ))}
      </div>
      <div>
        <span className="mlabel">WHAT CAME BACK (TOP {k})</span>
        {q.retrieved.map((c) => (
          <p key={c.rank} className="rline">
            <span className={`mk ${c.is_required ? 'good' : ''}`}>#{c.rank}</span>
            <Sec source={c.source} section={c.section} />
            <span className="dim mono">{c.score.toFixed(3)}</span>
            {c.is_required && <span className="dim"> · required</span>}
          </p>
        ))}
      </div>
    </div>
  )
}

const PREVIEW = 10
const FRACTION_KEY = /^(hit|coverage)@\d+$/
const RESULT_FILTERS = [['', 'All results'], ['all', 'All found'], ['partial', 'Partly found'], ['missed', 'Missed']]

// One line per distinct required section (two facts can sit in the same section).
const distinctRequired = (q) => {
  const seen = new Map()
  q.required.forEach((r) => {
    const key = `${r.source}|${r.section}`
    seen.set(key, { ...r, inTop: seen.get(key)?.inTop || r.rank != null })
  })
  return [...seen.values()]
}

function Questions({ details, k }) {
  const [cat, setCat] = useState('')
  const [result, setResult] = useState('')
  const [open, setOpen] = useState(null)
  const [all, setAll] = useState(false)
  const present = orderTypes([...new Set(details.map((q) => q.category))])
  const rows = details
    .filter((q) => (!cat || q.category === cat) && (!result || q.status === result))
    .sort((a, b) => (SEVERITY[a.status] ?? 3) - (SEVERITY[b.status] ?? 3) || a.golden_id.localeCompare(b.golden_id))
  const shown = all ? rows : rows.slice(0, PREVIEW)
  return (
    <section className="sub rq">
      <div className="qhead">
        <h4>Question details</h4>
        <div className="qfilters">
          <select className="pick" aria-label="Question type" value={cat} onChange={(e) => { setCat(e.target.value); setAll(false) }}>
            <option value="">All question types</option>
            {present.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select className="pick" aria-label="Result" value={result} onChange={(e) => { setResult(e.target.value); setAll(false) }}>
            {RESULT_FILTERS.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </select>
        </div>
      </div>
      {rows.length === 0 ? <p className="note">No question matches these filters.</p> : (
        <div className="mx">
          <table className="tbl">
            <thead><tr><th>ID</th><th>Type</th><th>Question</th><th>Result</th><th>No. of required sections</th><th>Required sections in top {k}</th></tr></thead>
            <tbody>
              {shown.map((q) => {
                const r = RESULT[q.status] || { label: q.status, chip: '', hint: '' }
                const isOpen = open === q.golden_id
                return (
                  <Fragment key={q.golden_id}>
                    <tr className={`qrow ${isOpen ? 'open' : ''}`} onClick={() => setOpen(isOpen ? null : q.golden_id)}>
                      <td className="mono"><button type="button" className="lnk" aria-expanded={isOpen}>{q.golden_id}</button></td>
                      <td>{q.category}</td>
                      <td className="qwrap">{q.question}</td>
                      <td><span className={`chip ${r.chip}`} title={r.hint}>{r.label}</span></td>
                      <td className="mono">{q.n_sections}</td>
                      <td>{distinctRequired(q).map((x, i) => (
                        <div key={i} className="reqline">
                          <span className={`mk ${x.inTop ? 'good' : 'bad'}`}>{x.inTop ? 'True' : 'False'}</span>
                          <Sec source={x.source} section={x.section} />
                        </div>
                      ))}</td>
                    </tr>
                    {isOpen && <tr className="qdet"><td colSpan={6}><Detail q={q} k={k} /></td></tr>}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
          {rows.length > PREVIEW && (
            <button type="button" className="more-rows" onClick={() => setAll(!all)}>
              {all ? 'Show fewer' : `Show all ${rows.length} questions`}
            </button>
          )}
        </div>
      )}
    </section>
  )
}

// The run's overall numbers: hit@k and coverage@k as a trend over k, every other metric as a card.
function Overall({ stats, rows, details, note }) {
  const fam = splitFamilies(stats)
  const trend = (name) => fam[name].length > 0 && (
    <TrendChart key={name} family={FAMILIES[name]}
      points={fam[name].map(({ k, key }) => ({ k, v: stats[key], frac: fractionFor(key, rows, details) }))} />
  )
  const rest = orderKeys(fam.rest)
  return (
    <section className="sub first">
    <h4>Overall</h4>
    <p className="note">{note}</p>
    <div className="ovr">
      {trend('hit')}
      {trend('coverage')}
      {rest.length > 0 && (
        <div className="ovr-rest">
          {rest.map((key) => {
            const m = describeMetric(key)
            return <Tile key={key} label={m.label} desc={m.desc} value={formatMetric(key, stats[key])} frac={fractionFor(key, rows, details)} />
          })}
        </div>
      )}
    </div>
    </section>
  )
}

export default function RetrievalBody({ d }) {
  const r = d.retrieval
  const s = r.summary
  const details = r.details || []
  const last = r.ks[r.ks.length - 1]
  const kinds = orderTypes(Object.keys(s.by_category))
  const unscored = d.n_golden - s.n_items
  const fam = splitFamilies(s.overall)
  const cols = [fam.hit.at(-1), fam.coverage.at(-1)].filter(Boolean).map((x) => x.key).concat(orderKeys(fam.rest))
  return (
    <>
      <Overall stats={s.overall} rows={r.rows} details={details} note={`${s.n_items} questions scored, top ${last} results considered.`} />

      <section className="sub">
        <h4>Metrics by question types</h4>
        <p className="note">Each question type on its own, at the largest k.</p>
        <div className="mx">
          <table className="tbl ktbl">
            <thead>
              <tr>
                <th>Type</th><th>Definition</th><th>Sample size</th>
                {cols.map((key) => <th key={key}>{describeMetric(key).label}</th>)}
              </tr>
            </thead>
            <tbody>
              {kinds.map((c) => {
                const x = s.by_category[c]
                return (
                  <tr key={c}>
                    <td className="mono kname">{c}</td>
                    <td className="kdef">{KINDS[c]?.what || 'Added later; no description yet.'}</td>
                    <td className="mono"><b>{x.n}</b></td>
                    {cols.map((key) => (
                      <td key={key} className="kval">
                        <b>{formatMetric(key, x[key])}</b>
                        {FRACTION_KEY.test(key) && typeof x[key] === 'number' && <i className="kbar"><i style={{ width: pct(x[key]) }} /></i>}
                      </td>
                    ))}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        {unscored > 0 && <p className="note">{unscored} questions have no required section (the no_answer type: the knowledge base should not answer them), so retrieval is not scored on them.</p>}
      </section>

      {details.length > 0 && (
        <section className="sub">
          <h4>Distribution</h4>
          <ResultBars details={details} />
        </section>
      )}

      {details.length > 0 && <Questions details={details} k={last} />}
    </>
  )
}
