import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getRuns, wbItem, wbQueue } from '../../api/client.js'
import JudgeAgreement from './JudgeAgreement.jsx'
import { GenerationLayer, RetrievalLayer } from './Layers.jsx'
import RunComparison from './RunComparison.jsx'
import Workbench from './Workbench.jsx'

// A question is "in range" by the time that matters for its state: when it was asked while it waits for a label,
// when it was labelled once it has one. Empty ends mean no limit (so no range = everything up to now).
const toMs = (v) => (typeof v === 'number' ? (v < 1e12 ? v * 1000 : v) : Date.parse(v))
const dayStart = (s) => (s ? new Date(`${s}T00:00:00`).getTime() : -Infinity)
const dayEnd = (s) => (s ? new Date(`${s}T23:59:59.999`).getTime() : Infinity)

// Filters: the golden-set ones are alternatives (both ticked = no filter); "judge differs" narrows on top of them.
const FILTERS = [
  { key: 'differs', label: 'Judge differs', tip: 'Labelled questions where the judge disagrees with your faithful label' },
  { key: 'not', label: 'Not in golden set', tip: 'Not added to the golden set yet' },
  { key: 'in', label: 'In golden set', tip: 'Already added to the golden set' },
]
const passes = (e, sel) => {
  const inGold = !!e.label?.golden_id
  if (sel.has('differs') && !(e.label && (e.label.faithful === 'Y' || e.label.faithful === 'N') && e.judge && e.judge !== e.label.faithful)) return false
  if (sel.has('in') !== sel.has('not')) return sel.has('in') ? inGold : !inGold
  return true
}

export default function EvaluationPage() {
  const [entries, setEntries] = useState(null) // every live question: unlabelled first, then labelled; fixed for the visit
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [currentId, setCurrentId] = useState(null)
  const [filters, setFilters] = useState(() => new Set())
  const [items, setItems] = useState({}) // live_id -> full item, loaded on demand
  const [err, setErr] = useState('')
  const [open, setOpen] = useState(true)
  const [runs, setRuns] = useState(null)
  const [runsErr, setRunsErr] = useState('')

  useEffect(() => {
    getRuns().then((r) => setRuns(r.runs)).catch((e) => setRunsErr(e.message))
  }, [])

  useEffect(() => {
    wbQueue()
      .then((q) => {
        setEntries([...q.unlabelled, ...q.labelled])
        setOpen(q.unlabelled.length > 0) // nothing to label: start folded. Only on load, so finishing the last one never closes it
      })
      .catch((e) => setErr(e.message))
  }, [])

  const inRange = (e) => {
    const ms = toMs(e.label ? e.label.labelled_at : e.timestamp)
    return (!Number.isFinite(ms) || (ms >= dayStart(from) && ms <= dayEnd(to))) && passes(e, filters)
  }
  const inList = entries ? entries.filter(inRange) : []
  const counts = { todo: inList.filter((e) => !e.label).length, done: inList.filter((e) => e.label).length }
  // the question on screen stays in the list even if saving its label moved it out of the range
  const visible = entries ? entries.filter((e) => e.live_id === currentId || inRange(e)) : []
  const current = visible.find((e) => e.live_id === currentId) || inList[0]
  const at = current ? visible.indexOf(current) : 0

  useEffect(() => {
    if (!current || items[current.live_id]) return
    wbItem(current.live_id)
      .then((it) => setItems((m) => ({ ...m, [current.live_id]: it })))
      .catch((e) => setErr(e.message))
  }, [current, items])

  const toggle = (key) => {
    setFilters((s) => { const n = new Set(s); if (n.has(key)) n.delete(key); else n.add(key); return n })
    setCurrentId(null)
  }

  const onSaved = (live_id, label, judge) => {
    setCurrentId(live_id) // keep this question on screen even if its new label time falls outside the range
    setEntries((es) => es.map((e) => (e.live_id === live_id ? { ...e, label, judge: judge?.faithful?.verdict ?? e.judge } : e)))
    setItems((m) => ({ ...m, [live_id]: { ...m[live_id], label, judge } }))
  }

  const onPromoted = (live_id, golden_id) => {
    const tag = (l) => ({ ...l, golden_id })
    setEntries((es) => es.map((e) => (e.live_id === live_id ? { ...e, label: tag(e.label) } : e)))
    setItems((m) => ({ ...m, [live_id]: { ...m[live_id], label: tag(m[live_id].label) } }))
  }

  if (err) return <div className="errbox">Cannot load the workbench: {err}</div>
  if (!entries) return <div className="loading">Loading the queue…</div>
  const item = current && items[current.live_id]
  return (
    <section className="stack">
      <div className="card strip">
        <div>
          <h3>LABELLING QUEUE</h3>
          <div className="strip-n">
            {inList.length > 0 && counts.todo === 0
              ? <><b className="all-done">All labelled</b> <span className="dim">· {counts.done} questions</span></>
              : <><b>{counts.todo}</b> unlabelled <span className="dim">· {counts.done} labelled</span></>}
          </div>
        </div>
        {entries.length > 0 && (
          <div className="strip-r">
            <div className="range" title="Pending questions count by when they were asked, labelled ones by when they were labelled. Empty = no limit.">
              <input type="date" aria-label="From" value={from} max={to || undefined} onChange={(e) => { setFrom(e.target.value); setCurrentId(null) }} />
              <span className="dim">–</span>
              <input type="date" aria-label="To" value={to} min={from || undefined} onChange={(e) => { setTo(e.target.value); setCurrentId(null) }} />
              {(from || to) && <button type="button" className="btn-s" onClick={() => { setFrom(''); setTo(''); setCurrentId(null) }}>Clear</button>}
            </div>
            <button type="button" className="btn-s" onClick={() => setOpen((o) => !o)}>{open ? 'Hide workbench ▴' : counts.todo > 0 ? 'Start labelling ▾' : 'Show workbench ▾'}</button>
          </div>
        )}
        {entries.length > 0 && (
          <div className="filters">
            <span className="mlabel">FILTER</span>
            {FILTERS.map((f) => (
              <button key={f.key} type="button" title={f.tip} aria-pressed={filters.has(f.key)}
                className={`fchip ${filters.has(f.key) ? 'on' : ''}`} onClick={() => toggle(f.key)}>{f.label}</button>
            ))}
          </div>
        )}
      </div>

      {entries.length === 0 && (
        <div className="card"><p className="wb-ans">No live questions yet. Ask one on the <Link to="/">Ask page</Link> and it appears here.</p></div>
      )}
      {entries.length > 0 && !current && (
        <div className="card"><p className="wb-ans">No questions match the range and filters.</p></div>
      )}
      {open && current && (item
        ? <Workbench key={item.live_id} d={item} index={at + 1} total={visible.length}
            onPrev={at > 0 ? () => setCurrentId(visible[at - 1].live_id) : null}
            onNext={at < visible.length - 1 ? () => setCurrentId(visible[at + 1].live_id) : null}
            onSaved={onSaved} onPromoted={onPromoted} />
        : <div className="loading">Loading the question…</div>)}

      {runsErr && <div className="errbox">Cannot load the runs: {runsErr}</div>}
      {runs && <RetrievalLayer runs={runs} />}
      {runs && <GenerationLayer runs={runs} />}
      <JudgeAgreement />
      {runs && <RunComparison runs={runs} />}
    </section>
  )
}
