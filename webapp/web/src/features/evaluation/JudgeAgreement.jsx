import { Fragment, useEffect, useState } from 'react'
import { getAgreement } from '../../api/client.js'
import { pct } from './ui.jsx'

// What this section is for: pick one version of a judge's prompt and see how well its verdicts match answers whose
// right verdict is known. The judge is what is being tested here, not the assistant (that is the generation layer).
// The positive class is N, a bad answer, because finding those is the judge's job.
const JUDGES = {
  correct: { title: 'Correctness', good: 'correct', bad: 'not correct', label: 'correctness label' },
  faithful: { title: 'Faithfulness', good: 'faithful', bad: 'not faithful', label: 'faithfulness label' },
}
// Matrix key = known verdict + judge verdict, lower case (as the API names them).
const CELLS = {
  nn: { name: 'True positive', gloss: 'bad answer, caught', tone: 'good' },
  ny: { name: 'False negative', gloss: 'bad answer, missed', tone: 'bad' },
  yn: { name: 'False positive', gloss: 'good answer, flagged', tone: 'warn' },
  yy: { name: 'True negative', gloss: 'good answer, passed', tone: '' },
}
const cellOf = (i) => `${i.human}${i.judge}`.toLowerCase()
const countCells = (items) => Object.fromEntries(Object.keys(CELLS).map((c) => [c, items.filter((i) => cellOf(i) === c).length]))
// Open on what most needs reading: misses, then false alarms, then whatever there is.
const firstCell = (m) => ['ny', 'yn', 'nn', 'yy'].find((c) => m[c] > 0)

// The sets of answers a judge can be tested on. Each brings its own source of truth.
function setsOf(judge, d) {
  const w = JUDGES[judge]
  const own = { bad: `You: ${w.bad}`, good: `You: ${w.good}` }
  const dev = d.dev[judge]
  const sets = [{ key: 'labels', name: 'Your labelled answers', rows: own, items: dev.items, kappa: dev.kappa, full: true, truth: `your ${w.label}` }]
  if (judge === 'faithful') {
    if (d.injection) {
      sets.unshift({ key: 'planted', name: 'Planted errors', planted: true, items: d.injection.items, truth: 'known because the error was planted',
        rows: { bad: 'One fact changed', good: 'Original answer' } })
    }
    if (d.not_in_golden.faithful.n > 0) {
      sets.push({ key: 'live', name: 'Labelled live questions', rows: own, items: d.not_in_golden.faithful.items, kappa: d.not_in_golden.faithful.kappa, full: true, truth: `your ${w.label}` })
    }
  }
  return sets
}

function Matrix({ m, rows, judge, cell, onCell }) {
  const w = JUDGES[judge]
  const box = (c) => (
    <td>
      <button type="button" className={`mcell ${m[c] ? CELLS[c].tone : ''} ${cell === c ? 'on' : ''}`} aria-pressed={cell === c} disabled={!m[c]} onClick={() => onCell(c)}>
        <b>{m[c]}</b><span>{CELLS[c].name}<i>{CELLS[c].gloss}</i></span>
      </button>
    </td>
  )
  return (
    <table className="cmx">
      <thead><tr><td /><th scope="col">Judge: {w.bad}</th><th scope="col">Judge: {w.good}</th></tr></thead>
      <tbody>
        <tr><th scope="row">{rows.bad}<span>{m.nn + m.ny} answers</span></th>{box('nn')}{box('ny')}</tr>
        <tr><th scope="row">{rows.good}<span>{m.yn + m.yy} answers</span></th>{box('yn')}{box('yy')}</tr>
      </tbody>
    </table>
  )
}

function Metrics({ m, set }) {
  const bad = m.nn + m.ny
  const good = m.yn + m.yy
  const flagged = m.nn + m.yn
  const line = (name, desc, num, den, none) => (
    <tr><th scope="row">{name}<span>{desc}</span></th><td className="gp">{den ? pct(num / den) : 'n/a'}</td><td className="gf">{den ? `${num} of ${den}` : none}</td></tr>
  )
  return (
    <table className="gchecks">
      <tbody>
        {line('Recall', 'Of the bad answers, how many it caught (top row)', m.nn, bad, 'no bad answers')}
        {/* precision and agreement depend on the share of bad answers, which in the planted set is half by design */}
        {set.full && line('Precision', 'Of the answers it flagged, how many are bad (left column)', m.nn, flagged, 'none flagged')}
        {!set.full && line('False positive rate', 'Of the good answers, how many it flagged (bottom row)', m.yn, good, 'no good answers')}
        {set.full && line('Agreement', `Same verdict, all answers${bad + good ? `. Always saying "good": ${pct(good / (bad + good))}` : ''}`, m.nn + m.yy, bad + good, 'none compared')}
        {set.full && (
          <tr><th scope="row">Cohen&apos;s kappa<span>Agreement beyond chance: 0 = chance, 1 = perfect</span></th>
            <td className="gp">{set.kappa == null ? 'n/a' : set.kappa.toFixed(3)}</td><td className="gf">{set.kappa == null ? 'needs bad answers' : ''}</td></tr>
        )}
      </tbody>
    </table>
  )
}

const kindName = (t) => t.replaceAll('_', ' ')

function Answers({ set, judge, cell }) {
  const [open, setOpen] = useState(null)
  const w = JUDGES[judge]
  const word = (v) => (v === 'N' ? w.bad : w.good)
  const items = set.items.filter((i) => cellOf(i) === cell)
    .sort((a, b) => (a.golden_id || '~').localeCompare(b.golden_id || '~'))
  const changed = set.planted && cell[0] === 'n'
  const cols = set.planted ? (changed ? 5 : 2) : 6
  return (
    <section className="sub">
      <h4>{CELLS[cell].name}s ({items.length})</h4>
      <p className="note">
        {set.planted ? (changed ? 'One fact was changed' : 'Original answer, nothing changed') : <>Your {w.label}: <b>{word(cell[0].toUpperCase())}</b></>}
        {' · '}{w.title} judge: <b>{word(cell[1].toUpperCase())}</b>
      </p>
      <div className="mx">
        <table className="tbl">
          <thead>
            {set.planted
              ? <tr><th>ID</th>{changed && <><th>Kind of error</th><th>Original wording</th><th>Changed to</th></>}<th>Judge&apos;s reason</th></tr>
              : <tr><th>ID</th><th>Type</th><th>Run</th><th>Question</th><th>Judge&apos;s reason</th><th>Your note</th></tr>}
          </thead>
          <tbody>
            {items.map((i) => {
              const isOpen = open === i.sample_id
              return (
                <Fragment key={i.sample_id}>
                  <tr className={`qrow ${isOpen ? 'open' : ''}`} onClick={() => setOpen(isOpen ? null : i.sample_id)}>
                    <td className="mono"><button type="button" className="lnk" aria-expanded={isOpen}>{i.golden_id || 'live'}</button></td>
                    {set.planted ? (
                      changed && <><td>{kindName(i.inj_type)}</td><td className="gnote">{i.find}</td><td className="gnote">{/\w/.test(i.replace || '') ? i.replace : <span className="dim">(removed)</span>}</td></>
                    ) : (
                      <><td>{i.category || <span className="dim">–</span>}</td><td className="mono dim">{i.mode}</td><td className="gnote jq">{i.question}</td></>
                    )}
                    <td className="gnote">{i.reason}</td>
                    {!set.planted && <td className="gnote">{i.note || <span className="dim">–</span>}</td>}
                  </tr>
                  {isOpen && <tr className="qdet"><td colSpan={cols}><span className="mlabel">ANSWER THE JUDGE READ</span><p className="gtext">{i.answer || '–'}</p></td></tr>}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

// One judge, one prompt version. Remounted when either changes, so no cell or open row carries over.
function Calibration({ judge, d }) {
  const sets = setsOf(judge, d)
  const [setKey, setSetKey] = useState(sets[0].key)
  const [picked, setPicked] = useState(null)
  const set = sets.find((s) => s.key === setKey)
  const m = countCells(set.items)
  const cell = picked && m[picked] ? picked : firstCell(m)
  const version = d.selected[judge]
  const { n, n_not_judged: missing } = d.dev[judge]
  return (
    <>
      {sets.length > 1 && (
        <div className="jsets">
          <span className="mlabel">TESTED ON</span>
          {sets.map((s) => (
            <button key={s.key} type="button" className={`fchip ${s.key === setKey ? 'on' : ''}`} aria-pressed={s.key === setKey}
              onClick={() => { setSetKey(s.key); setPicked(null) }}>{s.name} ({s.items.length})</button>
          ))}
        </div>
      )}
      <p className="note jnote">
        {set.items.length} answers with a known verdict ({set.truth}).
        {set.planted && ' Errors planted by hand are usually easier to spot than natural ones, so read recall as an upper bound.'}
        {judge === 'faithful' && set.key === 'labels' && set.items.length > 0 && m.nn + m.ny === 0 && ' You marked none of them not faithful, so they cannot show whether the judge catches a bad answer.'}
        {judge === 'faithful' && !d.injection && ` Prompt ${version} was not run on the planted errors.`}
      </p>
      {set.key === 'labels' && missing > 0 && <p className="jwarn">Prompt {version} was run on only {n} of your {n + missing} labelled answers, so do not compare it with the other versions.</p>}
      {set.items.length > 0 && (
        <>
          <div className="jgrid">
            <Matrix m={m} rows={set.rows} judge={judge} cell={cell} onCell={setPicked} />
            <Metrics m={m} set={set} />
          </div>
          <Answers key={`${setKey}-${cell}`} set={set} judge={judge} cell={cell} />
        </>
      )}
    </>
  )
}

export default function JudgeAgreement() {
  const [judge, setJudge] = useState('correct')
  const [pick, setPick] = useState({})
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    let on = true
    getAgreement(pick)
      .then((d) => { if (on) { setData(d); setErr('') } })
      .catch((e) => on && setErr(e.message))
    return () => { on = false }
  }, [pick])

  const version = data?.selected[judge]
  return (
    <div className="card" id="judge-calibration">
      <div className="card-head">
        <h3>JUDGE CALIBRATION</h3>
        {data && <span className="dim tsub" title={`The test split (${data.test.n_samples} labelled) is looked at once, with the final prompts, from the command line.`}>{data.judge_model} · dev split, all runs</span>}
      </div>
      <p className="note jnote">Can the judge&apos;s scores be trusted? Pick a version of its prompt and see how well its verdicts match the known ones.</p>
      {err && <p className="note bad">Cannot load: {err}</p>}
      {!data && !err && <p className="note">Loading…</p>}
      {data && data.versions.length === 0 && <p className="note">No judge results yet. Run <span className="mono">scripts.judge.judge_eval</span>.</p>}
      {data && data.versions.length > 0 && (
        <>
          <div className="jbar">
            <div className="jtabs" role="tablist" aria-label="Judge">
              {Object.entries(JUDGES).map(([j, w]) => (
                <button key={j} type="button" role="tab" aria-selected={j === judge} className={j === judge ? 'on' : ''} onClick={() => setJudge(j)}>{w.title} judge</button>
              ))}
            </div>
            <select className="pick" aria-label="Judge prompt version" value={version} onChange={(e) => setPick({ ...data.selected, [judge]: e.target.value })}>
              {data.versions.map((v) => <option key={v} value={v}>judge prompt {v}</option>)}
            </select>
          </div>
          <Calibration key={`${judge}-${version}`} judge={judge} d={data} />
        </>
      )}
    </div>
  )
}
