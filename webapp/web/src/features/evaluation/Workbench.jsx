import { useMemo, useState } from 'react'
import { wbGolden, wbLabel } from '../../api/client.js'
import Chunks from '../ask/Chunks.jsx'
import { derive, secText, yn } from '../ask/derive.js'

const newFact = () => ({ id: Math.random().toString(36).slice(2), text: '', where: '' })

function Seg({ value, onChange, disabled }) {
  return (
    <div className="seg" role="group">
      {[['Y', 'Yes'], ['N', 'No']].map(([v, t]) => (
        <button key={v} type="button" disabled={disabled} className={value === v ? `on ${v}` : ''} onClick={() => onChange(v)}>{t}</button>
      ))}
    </div>
  )
}

function Verdict({ label, mine, judge }) {
  const j = judge?.verdict
  const same = j && mine === j
  return (
    <div className="vrow">
      <span className="mlabel">{label}</span>
      <span>you <b className={yn(mine)[1]}>{yn(mine)[0]}</b></span>
      <span>judge <b className={yn(j)[1]}>{yn(j)[0]}</b></span>
      <span className={`chip ${same ? 'ok' : 'miss'}`}>{same ? 'AGREE' : 'DIFFER'}</span>
      {judge?.reason && <span className="why">{judge.reason}</span>}
    </div>
  )
}

export default function Workbench({ d, index, total, onPrev, onNext, onSaved, onPromoted }) {
  const m = useMemo(() => derive(d), [d])
  // Where a required fact can live: the sections the answer was retrieved from first, then the rest of the knowledge base.
  const places = useMemo(() => {
    const key = (s) => `${s.source}||${s.section}`
    const seen = new Set(d.retrieved.map(key))
    return {
      retrieved: [...new Map(d.retrieved.map((r) => [key(r), r])).values()],
      rest: d.sections.filter((s) => !seen.has(key(s))),
    }
  }, [d])
  const applicable = d.faithful_applicable
  const [faithful, setFaithful] = useState(d.label?.faithful === 'Y' || d.label?.faithful === 'N' ? d.label.faithful : null)
  const [note, setNote] = useState(d.label?.note || '')
  const [saved, setSaved] = useState(!!d.label) // step 1 saved: judge verdict revealed
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [gold, setGold] = useState(false) // step 2 open
  const [goldId, setGoldId] = useState(d.label?.golden_id || null)
  const [goldErr, setGoldErr] = useState('')
  const [category, setCategory] = useState('')
  const [reference, setReference] = useState('')
  const [facts, setFacts] = useState([newFact()])
  const [correct, setCorrect] = useState(null)

  const save = (value) => {
    setBusy(true); setError('')
    wbLabel(d.live_id, value, note)
      .then((r) => { setSaved(true); onSaved(d.live_id, { ...r.label, faithful: value }, r.judge) })
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false))
  }
  const needFacts = category !== 'no_answer'
  const goldReady = saved && category && reference.trim() && correct
    && (!needFacts || (facts.length > 0 && facts.every((f) => f.text.trim() && f.where)))
  const promote = () => {
    setBusy(true); setGoldErr('')
    wbGolden({
      live_id: d.live_id, category, reference_answer: reference, correct,
      required_facts: needFacts ? facts.map((f) => { const [source, section] = f.where.split('||'); return { fact: f.text, source, section } }) : [],
    })
      .then((r) => { setGoldId(r.golden_id); onPromoted(d.live_id, r.golden_id) })
      .catch((e) => setGoldErr(e.message))
      .finally(() => setBusy(false))
  }
  const setFact = (id, patch) => setFacts((fs) => fs.map((f) => (f.id === id ? { ...f, ...patch } : f)))
  return (
    <section className="stack">
      <div className="card">
        <div className="card-head">
          <h3>LABELLING WORKBENCH</h3>
          <div className="wb-nav">
            <span className="mono dim">{index} of {total}</span>
            <button type="button" className="btn-s" disabled={!onPrev} onClick={onPrev}>← Previous</button>
            <button type="button" className="btn-s" disabled={!onNext} onClick={onNext}>Next →</button>
          </div>
        </div>
        <p className="wb-q">{d.question}</p>
        <div className="wb-sub">ASSISTANT ANSWER</div>
        <p className="wb-ans">{d.answer.answer}</p>
      </div>

      <Chunks d={d} m={m} focus="" variant="row" />

      <div className="card">
        <div className="card-head"><h3>STEP 1 · FAITHFUL</h3></div>
        {applicable ? (
          <>
            <div className="wb-field">
              <Seg value={faithful} onChange={setFaithful} disabled={saved || busy} />
              <span className="msub">every claim in the answer is supported by the retrieved chunks</span>
            </div>
            <input className="wb-note" value={note} disabled={saved || busy} onChange={(e) => setNote(e.target.value)} placeholder="note (optional)" />
            <div className="wb-actions">
              {!saved && <button type="button" className="btn" disabled={!faithful || busy} onClick={() => save(faithful)}>{busy ? 'Saving…' : 'Save and show judge'}</button>}
              {saved && <button type="button" className="btn-s" onClick={() => setSaved(false)}>Change label</button>}
              {goldId ? <span className="chip ok">IN GOLDEN SET · {goldId}</span>
                : <button type="button" className="btn-s" onClick={() => setGold((g) => !g)}>{gold ? '－ Cancel' : '＋ Add to golden set'}</button>}
            </div>
            {saved && (
              <div className="wb-reveal">
                {d.judge?.faithful
                  ? <Verdict label="FAITHFUL" mine={faithful} judge={d.judge.faithful} />
                  : <span className="msub">{d.judge?.status === 'UNAVAILABLE' ? 'The judge could not be called (no API key). Its verdict appears here once it has run.'
                    : d.judge?.status === 'ERROR' ? `The judge call failed: ${d.judge.error}` : 'No judge verdict is cached for this question yet.'}</span>}
              </div>
            )}
          </>
        ) : (
          <>
            <p className="msub">The assistant refused, so there is nothing to check for faithfulness (same as full-knowledge-base answers).</p>
            <input className="wb-note" value={note} disabled={saved || busy} onChange={(e) => setNote(e.target.value)} placeholder="note (optional)" />
            <div className="wb-actions">
              {saved ? <span className="chip ok">REVIEWED</span>
                : <button type="button" className="btn" disabled={busy} onClick={() => save('N/A')}>{busy ? 'Saving…' : 'Mark as reviewed'}</button>}
              {goldId ? <span className="chip ok">IN GOLDEN SET · {goldId}</span>
                : <button type="button" className="btn-s" onClick={() => setGold((g) => !g)}>{gold ? '－ Cancel' : '＋ Add to golden set'}</button>}
            </div>
          </>
        )}
        {error && <div className="errbox">Could not save: {error}</div>}
      </div>

      {gold && !goldId && (
        <div className="card">
          <div className="card-head"><h3>STEP 2 · GOLDEN-SET ENTRY</h3></div>
          <div className="wb-form">
            <div className="wb-row">
              <span className="mlabel">CATEGORY</span>
              <select className="wb-select" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">choose…</option>
                {d.categories.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div className="wb-row start">
              <span className="mlabel">REFERENCE ANSWER</span>
              <textarea className="wb-area" rows={3} value={reference} onChange={(e) => setReference(e.target.value)} placeholder="What a correct answer says, based on the knowledge base" />
            </div>
            <div className="wb-row start">
              <span className="mlabel">REQUIRED FACTS</span>
              <div className="wb-facts-edit">
                {!needFacts && <span className="msub">A no_answer item has no required facts: the right behaviour is to say the knowledge base does not cover it.</span>}
                {needFacts && facts.map((f) => (
                  <div className="wb-fact" key={f.id}>
                    <input className="wb-note" value={f.text} onChange={(e) => setFact(f.id, { text: e.target.value })} placeholder="fact" />
                    <select className="wb-select" value={f.where} onChange={(e) => setFact(f.id, { where: e.target.value })}>
                      <option value="">where it lives…</option>
                      <optgroup label="Retrieved for this question">
                        {places.retrieved.map((s) => <option key={`${s.source}||${s.section}`} value={`${s.source}||${s.section}`}>{s.source} › {secText(s.section)}</option>)}
                      </optgroup>
                      <optgroup label="Elsewhere in the knowledge base">
                        {places.rest.map((s) => <option key={`${s.source}||${s.section}`} value={`${s.source}||${s.section}`}>{s.source} › {secText(s.section)}</option>)}
                      </optgroup>
                    </select>
                    {facts.length > 1 && <button type="button" className="btn-s" onClick={() => setFacts((fs) => fs.filter((x) => x.id !== f.id))}>✕</button>}
                  </div>
                ))}
                {needFacts && <button type="button" className="btn-s wb-add" onClick={() => setFacts((fs) => [...fs, newFact()])}>＋ Add fact</button>}
              </div>
            </div>
            <div className="wb-row">
              <span className="mlabel">CORRECT</span>
              <div className="wb-field">
                <Seg value={correct} onChange={setCorrect} />
                <span className="msub">the assistant answer above matches the reference answer you wrote</span>
              </div>
            </div>
          </div>
          <div className="wb-actions">
            <button type="button" className="btn" disabled={!goldReady || busy} onClick={promote}>{busy ? 'Adding…' : 'Add to golden set'}</button>
            {!saved && <span className="msub">Save the faithful label first.</span>}
          </div>
          {goldErr && <div className="errbox">Could not add: {goldErr}</div>}
        </div>
      )}
    </section>
  )
}
