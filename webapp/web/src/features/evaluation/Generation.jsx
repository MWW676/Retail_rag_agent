import { Fragment, useEffect, useState } from 'react'
import { getItems, getRunJudge } from '../../api/client.js'
import { RESULT, orderTypes } from './kinds.js'
import { pct } from './ui.jsx'

// Three questions, in order: how many answers are right, which question types go wrong, and why each one did.
const PROBLEMS = {
  incorrect: { label: 'Not correct', chip: 'bad', test: (q) => q.correct === 'N' },
  unfaithful: { label: 'Not faithful', chip: 'bad', test: (q) => q.faithful === 'N' },
  missed_refusal: { label: 'Missed refusal', chip: 'bad', test: (q) => q.refusal === 'missed_refusal' },
  false_refusal: { label: 'False refusal', chip: 'miss', test: (q) => q.refusal === 'false_refusal' },
  citation: { label: 'Invalid citation', chip: 'miss', test: (q) => q.invalid_citations?.length > 0 },
  leak: { label: 'Leaked source', chip: 'miss', test: (q) => q.leaked_sources?.length > 0 },
}
const problemsOf = (q) => Object.keys(PROBLEMS).filter((key) => PROBLEMS[key].test(q))

// The same answers scored by the judge: its verdicts replace the human Y/N (kept aside for comparison). An answer the
// judge has not read has no verdict, so it leaves the correct and faithful numbers instead of counting as good.
const scoredByJudge = (items, verdicts) => items.map((q) => {
  const v = verdicts?.[q.golden_id]
  const reasons = ['correct', 'faithful'].filter((f) => v?.[f]?.verdict === 'N').map((f) => v[f].reason)
  return { ...q, human: { correct: q.correct, faithful: q.faithful }, correct: v?.correct?.verdict ?? null, faithful: v?.faithful?.verdict ?? null, reason: reasons.join(' ') }
})

// Every check is the share that passed, so higher is always better and runs compare line by line.
// Labels count only where the verdict is Y or N ("N/A" and "not labelled" are not verdicts).
const labelled = (items, field) => items.filter((q) => q[field] === 'Y' || q[field] === 'N')
const passed = (qs, ok) => ({ ok: qs.filter(ok).length, n: qs.length })

function checksOf(items, mode, judge) {
  return [
    { name: 'Faithful', desc: 'Supported by the retrieved chunks', by: judge ? `judge ${judge.version}` : 'your labels', ...passed(labelled(items, 'faithful'), (q) => q.faithful === 'Y'),
      none: mode !== 'retrieved' ? 'not scored for full_kb' : judge ? 'not judged yet' : 'not labelled yet' },
    { name: 'Right refusal decision', desc: 'Refused what the knowledge base cannot answer, answered the rest', by: 'code rule',
      ...passed(items, (q) => !PROBLEMS.missed_refusal.test(q) && !PROBLEMS.false_refusal.test(q)) },
    { name: 'Valid citations', desc: 'Cites only chunks that were retrieved', by: 'code rule', ...passed(items, (q) => !PROBLEMS.citation.test(q)) },
    { name: 'No leaked sources', desc: 'Does not name a source file', by: 'code rule', ...passed(items, (q) => !PROBLEMS.leak.test(q)) },
  ]
}

function Summary({ items, mode, nGolden, judge }) {
  const scored = labelled(items, 'correct')
  const c = passed(scored, (q) => q.correct === 'Y')
  const own = judge && passed(scored.filter((q) => q.human.correct === 'Y' || q.human.correct === 'N'), (q) => q.human.correct === 'Y')
  return (
    <div className="gsum">
      <div className="ghero">
        <span className="tt">Correct answers <span className="gby">{judge ? `judge ${judge.version}` : 'your labels'}</span></span>
        <b>{c.n ? pct(c.ok / c.n) : 'n/a'}</b>
        <span className="tf">{c.n ? `${c.ok} of ${c.n} answers` : judge ? 'not judged yet' : 'not labelled yet'}</span>
        {own?.n > 0 && <span className="tf">Your labels on {own.n === c.n ? 'the same' : ''} {own.n}: <strong>{pct(own.ok / own.n)}</strong> ({own.ok} of {own.n})</span>}
        {!judge && c.n > 0 && c.n < items.length && <span className="tf">{items.length - c.n} more not labelled</span>}
        {judge && c.n < items.length && <span className="tf">{items.length - c.n} left out{judge.nTest ? `: ${judge.nTest === items.length - c.n ? '' : `${judge.nTest} of them `}test split, not scored here` : ''}</span>}
        {c.n > 0 && judge?.recall.total > 0 && (
          <span className="tf">This judge caught {judge.recall.caught} of the {judge.recall.total} bad answers in <a href="#judge-calibration">calibration</a>, so its score can be too high.</span>
        )}
        {!judge && <span className="tf">Run covers {items.length} of {nGolden} golden questions</span>}
      </div>
      <table className="gchecks">
        <caption>Other checks</caption>
        <tbody>
          {checksOf(items, mode, judge).map((x) => (
            <tr key={x.name}>
              <th scope="row">{x.name}<span>{x.desc}</span></th>
              <td className="gby">{x.by}</td>
              <td className="gp">{x.n ? pct(x.ok / x.n) : 'n/a'}</td>
              <td className="gf">{x.n ? `${x.ok} of ${x.n}` : x.none}</td>
              <td className="gs">{x.n > 0 && x.ok < x.n && <span className="chip miss">{x.n - x.ok} failed</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function WrongByType({ items, judge }) {
  const scored = labelled(items, 'correct')
  if (!scored.length) return null
  const rows = orderTypes([...new Set(scored.map((q) => q.category))]).map((c) => {
    const qs = scored.filter((q) => q.category === c)
    return { c, n: qs.length, wrong: qs.filter((q) => q.correct === 'N').length }
  })
  const bad = rows.filter((r) => r.wrong).sort((a, b) => b.wrong / b.n - a.wrong / a.n || b.wrong - a.wrong)
  const clean = rows.filter((r) => !r.wrong)
  return (
    <section className="sub">
      <h4>Where answers go wrong</h4>
      <p className="note">Share of each question type {judge ? 'the judge' : 'you'} marked not correct. Types are small, so read this as where to look first.</p>
      <div className="gwrong">
        {bad.map((r) => (
          <div key={r.c} className="gw">
            <span className="mono">{r.c}</span>
            <i className="gtrack"><i style={{ width: pct(r.wrong / r.n) }} /></i>
            <span className="gn"><b>{pct(r.wrong / r.n)}</b> {r.wrong} of {r.n} wrong</span>
          </div>
        ))}
      </div>
      {clean.length > 0 && <p className="gclean">No wrong answers: {clean.map((r) => `${r.c} (${r.n})`).join(', ')}</p>}
    </section>
  )
}

// Judge view: what you had said about each thing the judge flagged on this answer.
function ownLabel(q) {
  const flagged = ['correct', 'faithful'].filter((f) => q[f] === 'N')
  if (!flagged.length) return <span className="dim">–</span>
  return flagged.map((f) => {
    const v = q.human[f]
    if (v !== 'Y' && v !== 'N') return <div key={f} className="dim">not labelled</div>
    return <div key={f} className="nowrap">{v === 'N' ? `not ${f}` : f}{v === 'Y' && <span className="dim"> (disagrees)</span>}</div>
  })
}

function Detail({ q }) {
  return (
    <div className="rdet">
      <div>
        <span className="mlabel">MODEL ANSWER</span>
        <p className="gtext">{q.answer || '–'}</p>
        {q.invalid_citations?.length > 0 && <p className="gtext dim">Cited but not retrieved: <span className="mono">{q.invalid_citations.join(', ')}</span></p>}
        {q.leaked_sources?.length > 0 && <p className="gtext dim">Source files named: <span className="mono">{q.leaked_sources.join(', ')}</span></p>}
      </div>
      <div>
        <span className="mlabel">REFERENCE ANSWER</span>
        <p className="gtext">{q.reference_answer || '–'}</p>
      </div>
    </div>
  )
}

function Review({ items, showRetrieval, judge }) {
  const [cat, setCat] = useState('')
  const [problem, setProblem] = useState('')
  const [open, setOpen] = useState(null)
  const flagged = items.map((q) => ({ ...q, problems: problemsOf(q) })).filter((q) => q.problems.length)
  const types = orderTypes([...new Set(flagged.map((q) => q.category))])
  const kinds = Object.keys(PROBLEMS).filter((key) => flagged.some((q) => q.problems.includes(key)))
  const first = (q) => Object.keys(PROBLEMS).indexOf(q.problems[0])
  const rows = flagged
    .filter((q) => (!cat || q.category === cat) && (!problem || q.problems.includes(problem)))
    .sort((a, b) => first(a) - first(b) || a.golden_id.localeCompare(b.golden_id))
  return (
    <section className="sub rq">
      <div className="qhead">
        <h4>Answers to review ({flagged.length})</h4>
        {flagged.length > 0 && (
          <div className="qfilters">
            <select className="pick" aria-label="Question type" value={cat} onChange={(e) => setCat(e.target.value)}>
              <option value="">All question types</option>
              {types.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select className="pick" aria-label="Problem" value={problem} onChange={(e) => setProblem(e.target.value)}>
              <option value="">All problems</option>
              {kinds.map((key) => <option key={key} value={key}>{PROBLEMS[key].label}</option>)}
            </select>
          </div>
        )}
      </div>
      {flagged.length === 0 && <p className="note">No problems found in this run.</p>}
      {flagged.length > 0 && rows.length === 0 && <p className="note">No answer matches these filters.</p>}
      {rows.length > 0 && (
        <div className="mx">
          <table className="tbl">
            <thead><tr><th>ID</th><th>Type</th><th>Question</th><th>Problem</th>{showRetrieval && <th>Required sections</th>}{judge && <><th>Judge&apos;s reason</th><th>Your label</th></>}{!judge && <th>Your note</th>}</tr></thead>
            <tbody>
              {rows.map((q) => {
                const isOpen = open === q.golden_id
                const r = RESULT[q.retrieval]
                return (
                  <Fragment key={q.golden_id}>
                    <tr className={`qrow ${isOpen ? 'open' : ''}`} onClick={() => setOpen(isOpen ? null : q.golden_id)}>
                      <td className="mono"><button type="button" className="lnk" aria-expanded={isOpen}>{q.golden_id}</button></td>
                      <td>{q.category}</td>
                      <td className="qwrap">{q.question}</td>
                      <td><div className="gchips">{q.problems.map((key) => <span key={key} className={`chip ${PROBLEMS[key].chip}`}>{PROBLEMS[key].label}</span>)}</div></td>
                      {showRetrieval && <td>{r ? <span className={`chip ${r.chip}`} title={r.hint}>{r.label}</span> : <span className="dim">none required</span>}</td>}
                      {judge ? (
                        <><td className="gnote">{q.reason || <span className="dim">–</span>}</td><td>{ownLabel(q)}</td></>
                      ) : <td className="gnote">{q.note || <span className="dim">–</span>}</td>}
                    </tr>
                    {isOpen && <tr className="qdet"><td colSpan={(showRetrieval ? 6 : 5) + (judge ? 1 : 0)}><Detail q={q} /></td></tr>}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function Source({ source, onSource }) {
  return (
    <div className="jsets gsrc">
      <span className="mlabel">SCORED BY</span>
      {[['human', 'Your labels'], ['judge', 'Judge']].map(([k, text]) => (
        <button key={k} type="button" className={`fchip ${source === k ? 'on' : ''}`} aria-pressed={source === k} onClick={() => onSource(k)}>{text}</button>
      ))}
    </div>
  )
}

// Mounted with key = run id, so no number, filter or open row carries over from another run. Who scores (`source`) is
// held by the layer, so it does survive a run switch: that is how two runs are compared under the same judge.
export default function GenerationBody({ d, source, onSource }) {
  const [items, setItems] = useState(null)
  const [verdicts, setVerdicts] = useState(null)
  const [err, setErr] = useState('')
  const [judgeErr, setJudgeErr] = useState('')
  useEffect(() => {
    let on = true
    getItems(d.run_id)
      .then((r) => on && setItems(r.items.filter((q) => q.refusal != null))) // null = no successful answer to score
      .catch((e) => on && setErr(e.message))
    getRunJudge(d.run_id).then((r) => on && setVerdicts(r)).catch((e) => on && setJudgeErr(e.message))
    return () => { on = false }
  }, [d.run_id])
  if (err) return <p className="note bad">Cannot load this run's answers: {err}</p>
  if (!items) return <p className="note">Loading…</p>
  if (!items.length) return <p className="note">This run has no successful answers to score.</p>

  const byJudge = source === 'judge'
  // One judge version, the newest: the ruler stays fixed here. Versions are compared in the calibration section.
  const judge = byJudge && verdicts?.version ? { version: verdicts.version, recall: verdicts.recall, nTest: verdicts.n_test } : null
  const shown = judge ? scoredByJudge(items, verdicts.verdicts) : items
  return (
    <>
      <Source source={source} onSource={onSource} />
      {byJudge && !judge && (
        judgeErr ? <p className="note bad">Cannot load the judge&apos;s verdicts: {judgeErr}</p>
          : <p className="note">{verdicts ? 'No judge results yet.' : 'Loading…'}</p>
      )}
      {(!byJudge || judge) && (
        <>
          <Summary items={shown} mode={d.mode} nGolden={d.n_golden} judge={judge} />
          <WrongByType items={shown} judge={judge} />
          <Review key={judge ? 'judge' : 'human'} items={shown} showRetrieval={d.retrieval.available} judge={judge} />
        </>
      )}
    </>
  )
}
