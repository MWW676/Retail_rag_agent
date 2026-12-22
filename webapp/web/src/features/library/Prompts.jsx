import { useEffect, useState } from 'react'
import { libCheckPrompt, libDeletePrompt, libPrompts, libSavePrompt } from '../../api/client.js'
import Editor from './Editor.jsx'
import { Dialog, Diff, day } from './ui.jsx'

const KINDS = {
  assistant: { title: 'Assistant', what: 'Writes the answers customers see.', parts: { system: 'SYSTEM PROMPT', user: 'USER PROMPT' } },
  correct: { title: 'Correctness judge', what: 'Scores whether an answer is correct, against the reference answer.', parts: { prompt: 'PROMPT' }, other: 'faithfulness' },
  faithful: { title: 'Faithfulness judge', what: 'Scores whether an answer stays within the retrieved chunks.', parts: { prompt: 'PROMPT' }, other: 'correctness' },
}

function EditImpact({ kind, base, next, current }) {
  return (
    <ul>
      <li>You start from v{base}. Your changes are saved as <b>v{next}</b>, and v{base} is not changed.</li>
      {kind === 'assistant' ? (
        <>
          <li>The assistant keeps using <b>v{current}</b>. To use v{next}, a run config has to name it.</li>
          <li>Saved answers, labels and scores do not change. Answers written with v{next} need a new run and new labels before you can compare them.</li>
        </>
      ) : (
        <>
          <li>Scores stay on <b>v{current}</b> until you run <span className="mono">judge_eval</span> with v{next}. That run calls the model.</li>
          <li>After that run, the Evaluation page scores with v{next} by itself, because it always uses the newest judged version.</li>
          <li>Both judges share version numbers, so the {KINDS[kind].other} prompt is copied to v{next} unchanged.</li>
        </>
      )}
      <li>Keep the parts in <span className="mono">{'{{ }}'}</span> and <span className="mono">{'{% %}'}</span>: the code fills them in. They are checked before saving.</li>
    </ul>
  )
}

function Version({ kind, v, versions, next, onEdit, onDelete }) {
  const older = versions.filter((x) => x.version < v.version)
  const prev = older[older.length - 1]
  const [diff, setDiff] = useState(false)
  const spec = KINDS[kind]
  const same = prev && Object.keys(spec.parts).every((k) => prev.parts[k] === v.parts[k])
  return (
    <div className="card">
      <div className="lhead">
        <div>
          <h4>{spec.title} prompt v{v.version}</h4>
          <p className="lmeta">{v.in_use && <span className="chip ok">IN USE</span>}<span>{day(v.saved_at)}</span>{v.used_by && <span>Used for {v.used_by}</span>}{v.note && <span>{v.note}</span>}</p>
        </div>
        <div className="lact">
          <button type="button" className="btn-m" onClick={onEdit}>Edit as v{next}</button>
          <button type="button" className="btn-s" disabled={!v.can_delete} title={v.can_delete ? '' : `Kept because it ${v.in_use ? 'is in use' : `has ${v.used_by}`}`} onClick={onDelete}>Delete</button>
        </div>
      </div>
      <div className="jbar"><div className="jtabs" role="tablist">
        <button type="button" role="tab" aria-selected={!diff} className={diff ? '' : 'on'} onClick={() => setDiff(false)}>Full text</button>
        {prev && <button type="button" role="tab" aria-selected={diff} className={diff ? 'on' : ''} onClick={() => setDiff(true)}>Changes from v{prev.version}</button>}
      </div></div>
      {diff && same && <p className="note">Same text as v{prev.version}.</p>}
      {!(diff && same) && Object.entries(spec.parts).map(([k, label]) => (
        <div key={k} className="ed-part lpart">
          {(!diff || Object.keys(spec.parts).length > 1) && <span className="mlabel">{label}</span>}
          {diff ? <Diff before={prev.parts[k]} after={v.parts[k]} /> : <pre className="ptext">{v.parts[k]}</pre>}
        </div>
      ))}
    </div>
  )
}

export default function Prompts({ kind, onKind, guard, onDirty }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [picked, setPicked] = useState(null)
  const [ask, setAsk] = useState('') // '' | 'edit' | 'delete'
  const [editing, setEditing] = useState(false)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let on = true
    setPicked(null); setEditing(false); setMsg(''); setErr('')
    libPrompts(kind).then((d) => on && setData(d)).catch((e) => on && setErr(e.message))
    return () => { on = false }
  }, [kind])
  const spec = KINDS[kind]
  const ready = data?.kind === kind
  const versions = ready ? data.versions : []
  const v = versions.find((x) => x.version === picked) || versions[versions.length - 1]
  const next = ready ? data.next : 0
  const current = versions.filter((x) => x.in_use).map((x) => x.version).pop()
  const remove = async () => {
    setBusy(true)
    setErr('')
    try { setData(await libDeletePrompt(kind, v.version)); setPicked(null); setMsg(`v${v.version} deleted.`) } catch (e) { setErr(e.message) }
    setBusy(false)
    setAsk('')
  }
  return (
    <div className="lgrid">
      <div className="card llist">
        <div className="card-head"><h3>PROMPTS</h3></div>
        <div className="lrows">
          {Object.entries(KINDS).map(([k, s]) => (
            <button key={k} type="button" className={`lrow ${k === kind ? 'on' : ''}`} aria-current={k === kind} onClick={() => guard(() => onKind(k))}>
              <span className="lt">{s.title}</span><span className="ls plain">{s.what}</span>
            </button>
          ))}
        </div>
        {ready && (
          <>
            <div className="mgroup lgone">VERSIONS · {spec.title.toUpperCase()}</div>
            <div className="lrows">
              {[...versions].reverse().map((x) => (
                <button key={x.version} type="button" className={`lrow vers ${x === v ? 'on' : ''}`} aria-current={x === v} onClick={() => guard(() => { setEditing(false); setMsg(''); setPicked(x.version) })}>
                  <b className="mono">v{x.version}</b><span className="ls plain">{day(x.saved_at)}</span>{x.in_use && <span className="chip ok">IN USE</span>}
                </button>
              ))}
            </div>
          </>
        )}
      </div>
      <div>
        {msg && <p className="lmsg" role="status">{msg}</p>}
        {err && <p className="ed-err" role="alert">{err}</p>}
        {!ready && !err && <div className="loading">Loading…</div>}
        {ready && v && (editing ? (
          <div className="card">
            <Editor key={v.version} heading={`${spec.title} prompt, from v${v.version}`} saveLabel={`Save as v${next}`}
              parts={Object.entries(spec.parts).map(([k, label]) => ({ key: k, label, text: v.parts[k] }))}
              check={(t) => libCheckPrompt(kind, t)} onDirty={onDirty} onExit={() => setEditing(false)}
              save={async (t, note) => { const d = await libSavePrompt(kind, { parts: t, note, base: v.version }); setData(d); setPicked(d.latest); setEditing(false); setMsg(`Saved as v${d.latest}. v${current} is still in use.`) }} />
          </div>
        ) : <Version key={`${kind}-${v.version}`} kind={kind} v={v} versions={versions} next={next} onEdit={() => setAsk('edit')} onDelete={() => setAsk('delete')} />)}
      </div>
      {ask === 'edit' && <Dialog title={`Edit the ${spec.title.toLowerCase()} prompt?`} confirm="Start editing" onClose={() => setAsk('')} onConfirm={() => { setAsk(''); setMsg(''); setErr(''); setEditing(true) }}><EditImpact kind={kind} base={v.version} next={next} current={current} /></Dialog>}
      {ask === 'delete' && (
        <Dialog title={`Delete v${v.version}?`} confirm="Delete" tone="danger" busy={busy} onClose={() => setAsk('')} onConfirm={remove}>
          <ul>
            <li>Nothing was ever run with this version, so no result is affected.</li>
            {spec.other && <li>The {spec.other} prompt v{v.version} is deleted with it, because both judges share version numbers.</li>}
            <li>This page cannot bring it back. The text stays in <span className="mono">data/library/prompts.jsonl</span>.</li>
          </ul>
        </Dialog>
      )}
    </div>
  )
}
