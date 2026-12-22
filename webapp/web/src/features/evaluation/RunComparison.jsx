import { Fragment, useEffect, useState } from 'react'
import { getItems } from '../../api/client.js'
import { RESULT } from './kinds.js'
import { RunPicker, pct, pickable } from './ui.jsx'

// What changed between two runs, question by question. The generation layer gives each run's score; this shows which
// questions make up the difference. Only questions with a human verdict in both runs are compared.
const CELLS = {
  yy: { name: 'Both correct', tone: '' },
  yn: { name: 'Only B wrong', tone: 'bad' },
  ny: { name: 'Only A wrong', tone: 'good' },
  nn: { name: 'Both wrong', tone: 'warn' },
}
const verdict = (q) => (q?.correct === 'Y' || q?.correct === 'N' ? q.correct : null)
const cellOf = (r) => `${r.a.correct}${r.b.correct}`.toLowerCase()
const firstCell = (n) => ['ny', 'yn', 'nn', 'yy'].find((c) => n[c] > 0)

// The settings that differ. Chunk size and k mean nothing when the whole knowledge base is in the prompt.
function differences(a, b) {
  const both = a.mode === 'retrieved' && b.mode === 'retrieved'
  return [
    ['context', a.mode, b.mode], ['prompt', a.prompt_version, b.prompt_version],
    ...(both ? [['chunk size', a.chunk_size, b.chunk_size], ['k', a.top_k, b.top_k]] : []),
  ].filter(([, x, y]) => x !== y)
}

// Retrieved vs full_kb with nothing else changed is a test of retrieval itself, so a cell says where to look first.
function whereToLook(cell, a, b, diffs) {
  if (diffs.length !== 1 || diffs[0][0] !== 'context') return ''
  const retrievedOnly = a.mode === 'retrieved' ? 'ny' : 'yn'
  if (cell === 'nn') return 'Wrong even with the whole knowledge base in the prompt, so look at the prompt or the knowledge base before retrieval.'
  if (cell === retrievedOnly) return 'Right once the whole knowledge base is in the prompt, so check retrieval first.'
  return ''
}

// Items of the two runs; null until both are in, so a switch never pairs one run with the other's old answers.
function usePair(idA, idB) {
  const [s, setS] = useState({ key: '', a: null, b: null, err: '' })
  const key = `${idA}|${idB}`
  useEffect(() => {
    if (!idA || !idB) return undefined
    let on = true
    Promise.all([getItems(idA), getItems(idB)])
      .then(([a, b]) => on && setS({ key, a: a.items, b: b.items, err: '' }))
      .catch((e) => on && setS({ key, a: null, b: null, err: e.message }))
    return () => { on = false }
  }, [key, idA, idB])
  return s.key === key ? s : { a: null, b: null, err: '' }
}

function Answer({ side, run, q }) {
  const r = RESULT[q.retrieval]
  return (
    <div>
      <span className="mlabel">{side} · {run.mode}</span>
      <span className={`chip ${q.correct === 'Y' ? 'ok' : 'bad'} rcchip`}>{q.correct === 'Y' ? 'Correct' : 'Not correct'}</span>
      {r && <span className={`chip ${r.chip} rcchip`} title={r.hint}>Required sections: {r.label.toLowerCase()}</span>}
      <p className="gtext">{q.answer || '–'}</p>
    </div>
  )
}

function Questions({ rows, runA, runB, cell, hint }) {
  const [open, setOpen] = useState(null)
  const note = (q) => q.note || <span className="dim">–</span>
  return (
    <section className="sub">
      <h4>{CELLS[cell].name} ({rows.length})</h4>
      {hint && <p className="note">{hint}</p>}
      <div className="mx">
        <table className="tbl">
          <thead><tr><th>ID</th><th>Type</th><th>Question</th><th>Your note on A</th><th>Your note on B</th></tr></thead>
          <tbody>
            {rows.map(({ id, a, b }) => {
              const isOpen = open === id
              return (
                <Fragment key={id}>
                  <tr className={`qrow ${isOpen ? 'open' : ''}`} onClick={() => setOpen(isOpen ? null : id)}>
                    <td className="mono"><button type="button" className="lnk" aria-expanded={isOpen}>{id}</button></td>
                    <td>{a.category}</td>
                    <td className="qwrap">{a.question}</td>
                    <td className="gnote">{note(a)}</td>
                    <td className="gnote">{note(b)}</td>
                  </tr>
                  {isOpen && (
                    <tr className="qdet"><td colSpan={5}>
                      <div className="rcpair"><Answer side="A" run={runA} q={a} /><Answer side="B" run={runB} q={b} /></div>
                      <div className="rcref"><span className="mlabel">REFERENCE ANSWER</span><p className="gtext">{a.reference_answer || '–'}</p></div>
                    </td></tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Comparison({ a, b, runA, runB }) {
  const [picked, setPicked] = useState(null)
  const byId = new Map(b.map((q) => [q.golden_id, q]))
  const ids = [...new Set([...a, ...b].map((q) => q.golden_id))]
  const rows = a.filter((q) => verdict(q) && verdict(byId.get(q.golden_id)))
    .map((q) => ({ id: q.golden_id, a: q, b: byId.get(q.golden_id) })).sort((x, y) => x.id.localeCompare(y.id))
  const paired = new Set(rows.map((r) => r.id))
  const left = ids.filter((id) => !paired.has(id)).sort()
  if (!rows.length) return <p className="note">No question has your correctness label in both runs, so there is nothing to compare yet.</p>

  const n = Object.fromEntries(Object.keys(CELLS).map((c) => [c, rows.filter((r) => cellOf(r) === c).length]))
  const cell = picked && n[picked] ? picked : firstCell(n)
  const diffs = differences(runA, runB)
  const box = (c) => (
    <td>
      <button type="button" className={`mcell ${n[c] ? CELLS[c].tone : ''} ${cell === c ? 'on' : ''}`} aria-pressed={cell === c} disabled={!n[c]} onClick={() => setPicked(c)}>
        <b>{n[c]}</b><span>{CELLS[c].name}</span>
      </button>
    </td>
  )
  const okA = n.yy + n.yn
  const okB = n.yy + n.ny
  const line = (name, ok) => <tr><th scope="row">{name}</th><td className="gp">{pct(ok / rows.length)}</td><td className="gf">{ok} of {rows.length}</td></tr>
  return (
    <>
      <p className="note jnote">
        {diffs.length ? <>Changed from A to B: {diffs.map(([k, x, y]) => `${k} ${x} → ${y}`).join(', ')}.</> : 'Same settings in both runs, so any difference is run-to-run variation.'}
      </p>
      <div className="jgrid">
        <table className="cmx">
          <thead><tr><td /><th scope="col">B correct</th><th scope="col">B not correct</th></tr></thead>
          <tbody>
            <tr><th scope="row">A correct</th>{box('yy')}{box('yn')}</tr>
            <tr><th scope="row">A not correct</th>{box('ny')}{box('nn')}</tr>
          </tbody>
        </table>
        <div>
          <table className="gchecks">
            <caption>Correct answers, same {rows.length} questions</caption>
            <tbody>{line(`A · ${runA.mode}`, okA)}{line(`B · ${runB.mode}`, okB)}</tbody>
          </table>
          {left.length > 0 && (
            <p className="note rcleft" title={left.join(', ')}>{left.length} left out, without your label in both runs{left.length <= 6 ? `: ${left.join(', ')}` : ''}.</p>
          )}
        </div>
      </div>
      <Questions key={cell} rows={rows.filter((r) => cellOf(r) === cell)} runA={runA} runB={runB} cell={cell} hint={whereToLook(cell, runA, runB, diffs)} />
    </>
  )
}

export default function RunComparison({ runs }) {
  const options = pickable(runs)
  // Newest first, so the default reads "before -> after": A is the older of the two newest full runs.
  const [ids, setIds] = useState(() => {
    const full = options.filter((r) => r.eval_grade)
    const [b, a] = full.length > 1 ? full : options
    return { a: a?.run_id || '', b: b?.run_id || '' }
  })
  const { a, b, err } = usePair(ids.a, ids.b)
  const run = (id) => options.find((r) => r.run_id === id)
  const side = (k, other) => (
    <label className="rcside"><b>{k.toUpperCase()}</b>
      <RunPicker options={options.filter((r) => r.run_id !== ids[other])} value={ids[k]} onChange={(id) => setIds({ ...ids, [k]: id })} />
    </label>
  )
  return (
    <div className="card">
      <div className="card-head">
        <h3>RUN COMPARISON</h3>
        <span className="dim tsub">scored by your labels</span>
      </div>
      <p className="note jnote">Which questions got better or worse when the setup changed?</p>
      {options.length < 2 ? <p className="note">Two runs are needed to compare.</p> : (
        <>
          <div className="rcpick">{side('a', 'b')}{side('b', 'a')}</div>
          {err && <p className="note bad">Cannot load these runs: {err}</p>}
          {!a && !err && <p className="note">Loading…</p>}
          {a && <Comparison key={`${ids.a}|${ids.b}`} a={a} b={b} runA={run(ids.a)} runB={run(ids.b)} />}
        </>
      )}
    </div>
  )
}
