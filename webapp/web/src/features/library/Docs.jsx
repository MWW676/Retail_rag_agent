import { useCallback, useEffect, useState } from 'react'
import { libCheckDoc, libCreateDoc, libDoc, libDocs, libDocState, libSaveDoc } from '../../api/client.js'
import Editor from './Editor.jsx'
import { Dialog, Diff, MdView, day } from './ui.jsx'

const isOlder = (d) => d.updated_at && d.updated_at < '2026' // same rule as the chunk tags on the Ask page
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`
const newDoc = () => `# \n\nLast updated: ${new Date().toLocaleDateString('en-CA')}\n\n`

function UseChip({ d }) {
  if (d.in_use == null) return <span className="chip miss">NOT IN USE</span>
  if (d.in_use !== d.latest) return <span className="chip miss">v{d.latest} NOT IN USE</span>
  return <span className="chip ok">v{d.latest} IN USE</span>
}

function List({ docs, picked, onPick, onNew }) {
  const [q, setQ] = useState('')
  const [type, setType] = useState('')
  const words = q.trim().toLowerCase()
  const match = (d) => (!type || d.doc_type === type) && (!words || `${d.name} ${d.title} ${d.text}`.toLowerCase().includes(words))
  const live = docs.filter((d) => !d.deleted && match(d))
  const gone = docs.filter((d) => d.deleted && match(d))
  const row = (d) => (
    <button key={d.name} type="button" className={`lrow ${picked === d.name ? 'on' : ''}`} aria-current={picked === d.name} onClick={() => onPick(d.name)}>
      <span className="lt">{d.title}</span>
      <span className="ls">{d.name} · v{d.latest}</span>
      {(d.doc_type === 'policy' || isOlder(d) || (!d.deleted && d.in_use !== d.latest)) && (
        <span className="lc">
          {d.doc_type === 'policy' && <span className="tag cited">POLICY</span>}
          {isOlder(d) && <span className="tag old">OLDER</span>}
          {!d.deleted && d.in_use !== d.latest && <span className="tag old">v{d.latest} NOT IN USE</span>}
        </span>
      )}
    </button>
  )
  return (
    <div className="card llist">
      <div className="card-head"><h3>DOCUMENTS · {docs.filter((d) => !d.deleted).length}</h3><button type="button" className="btn-s" onClick={onNew}>＋ New document</button></div>
      <div className="lfind">
        <input className="wb-note" type="search" aria-label="Search documents" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="pick" aria-label="Document type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option><option value="policy">Policy</option><option value="help_article">Help articles</option>
        </select>
      </div>
      <div className="lrows scroll">
        {live.map(row)}
        {live.length === 0 && <p className="note">No document matches.</p>}
        {gone.length > 0 && <><div className="mgroup lgone">DELETED · {gone.length}</div>{gone.map(row)}</>}
      </div>
    </div>
  )
}

// What an edit of this document means, said before edit mode opens.
function EditImpact({ d, from }) {
  const n = d.golden_ids.length
  return (
    <ul>
      <li>Your changes are saved as <b>v{d.latest + 1}</b>. {d.latest > 1 ? `v1 to v${d.latest} stay` : 'v1 stays'} in the history, unchanged.{from && ` You start from the text of v${from}.`}</li>
      <li>{d.in_use == null ? 'The assistant does not use this document yet, and saving does not change that.'
        : <>The assistant keeps answering from <b>v{d.in_use}</b>. A new version is used only after the index is rebuilt, which this page does not do.</>}</li>
      <li>Saved runs, your labels and the judge&apos;s verdicts do not change.</li>
      {n > 0 && <li><b>{plural(n, 'golden question')}</b> {n === 1 ? 'takes a required fact' : 'take required facts'} from this document. Once the new version is in use, check their reference answers, and do not compare new scores with the old ones.</li>}
    </ul>
  )
}

function History({ d, onRestore }) {
  const [open, setOpen] = useState(null) // { version, how: 'view' | 'compare' }
  const latest = d.versions[d.versions.length - 1]
  const toggle = (version, how) => setOpen(open?.version === version && open.how === how ? null : { version, how })
  return (
    <div className="hist">
      {[...d.versions].reverse().map((v) => {
        const how = open?.version === v.version ? open.how : ''
        return (
          <div key={v.version} className="hrow">
            <div className="htop">
              <b className="mono">v{v.version}</b>
              <span className="hnote">{v.note || <span className="dim">No note</span>}<span className="dim"> · {day(v.saved_at)}</span></span>
              {v.version === d.in_use && <span className="chip ok">IN USE</span>}
              <span className="hact">
                <button type="button" className="btn-s" aria-expanded={how === 'view'} onClick={() => toggle(v.version, 'view')}>View</button>
                {v !== latest && <button type="button" className="btn-s" aria-expanded={how === 'compare'} onClick={() => toggle(v.version, 'compare')}>Compare with v{latest.version}</button>}
                {v !== latest && !d.deleted && <button type="button" className="btn-s" onClick={() => onRestore(v)}>Restore</button>}
              </span>
            </div>
            {how === 'view' && <div className="ed-prev"><MdView text={v.text} /></div>}
            {how === 'compare' && <Diff before={v.text} after={latest.text} />}
          </div>
        )
      })}
    </div>
  )
}

function Doc({ d, onChange, onDirty }) {
  const [tab, setTab] = useState('content')
  const [mode, setMode] = useState('view') // view | edit
  const [ask, setAsk] = useState(null) // 'edit' | 'delete' | a version to restore
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const latest = d.versions[d.versions.length - 1]

  const act = async (fn, done) => {
    setBusy(true)
    setErr('')
    try { onChange(await fn()); setMsg(done) } catch (e) { setErr(e.message) }
    setBusy(false)
    setAsk(null)
  }
  const saved = (h) => `Saved as v${h.latest}. ${h.in_use === h.latest ? 'Its text is what the assistant uses now.' : h.in_use ? `The assistant still uses v${h.in_use}.` : 'The assistant does not use this document yet.'}`

  if (mode === 'edit') {
    return (
      <div className="card">
        <Editor heading={d.title} saveLabel={`Save as v${d.latest + 1}`} parts={[{ key: 'text', label: 'MARKDOWN', text: latest.text }]} preview
          check={(t) => libCheckDoc(d.name, t.text)} onDirty={onDirty} onExit={() => setMode('view')}
          save={async (t, note) => { const h = await libSaveDoc(d.name, { text: t.text, note, base: d.latest }); onChange(h); setMsg(saved(h)); setMode('view'); setTab('content') }} />
      </div>
    )
  }
  return (
    <div className="card">
      <div className="lhead">
        <div>
          <h4>{d.title}</h4>
          <p className="lmeta"><span className="mono">{d.name}</span>{d.updated_at && <span>Last updated {d.updated_at}</span>}{isOlder(d) && <span className="tag old">OLDER</span>}<UseChip d={d} /></p>
        </div>
        <div className="lact">
          {d.deleted
            ? <button type="button" className="btn-s" disabled={busy} onClick={() => act(() => libDocState(d.name, 'recover'), 'Recovered.')}>Recover</button>
            : <><button type="button" className="btn-m" onClick={() => setAsk('edit')}>Edit</button>
              {d.doc_type !== 'policy' && <button type="button" className="btn-s" onClick={() => setAsk('delete')}>Delete</button>}</>}
        </div>
      </div>
      {msg && <p className="lmsg" role="status">{msg}</p>}
      {err && <p className="ed-err" role="alert">{err}</p>}
      {d.deleted && <p className="jwarn">Deleted.{d.in_use ? ` The assistant still uses v${d.in_use} until the index is rebuilt.` : ''}</p>}
      <div className="jbar"><div className="jtabs" role="tablist">
        {[['content', 'Content'], ['history', `History (${d.versions.length})`]].map(([k, text]) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{text}</button>
        ))}
      </div></div>
      {tab === 'content' ? <MdView text={latest.text} /> : <History d={d} onRestore={setAsk} />}

      {ask === 'edit' && <Dialog title={`Edit “${d.title}”?`} confirm="Start editing" onClose={() => setAsk(null)} onConfirm={() => { setAsk(null); setMsg(''); setErr(''); setMode('edit') }}><EditImpact d={d} /></Dialog>}
      {ask === 'delete' && (
        <Dialog title={`Delete “${d.title}”?`} confirm="Delete" tone="danger" busy={busy} onClose={() => setAsk(null)} onConfirm={() => act(() => libDocState(d.name, 'delete'), '')}>
          <ul>
            <li>It moves to Deleted. You can recover it, with its whole history.</li>
            {d.in_use != null && <li>The assistant keeps using <b>v{d.in_use}</b> until the index is rebuilt, which this page does not do.</li>}
            <li>Saved runs, your labels and the judge&apos;s verdicts do not change.</li>
            {d.golden_ids.length > 0 && <li><b>{plural(d.golden_ids.length, 'golden question')}</b> {d.golden_ids.length === 1 ? 'takes a required fact' : 'take required facts'} from it ({d.golden_ids.join(', ')}). Without this document, those facts are no longer in the knowledge base.</li>}
          </ul>
        </Dialog>
      )}
      {ask?.version && (
        <Dialog title={`Restore v${ask.version}?`} confirm={`Save as v${d.latest + 1}`} busy={busy} onClose={() => setAsk(null)}
          onConfirm={() => act(async () => { const h = await libSaveDoc(d.name, { text: ask.text, note: `Restored from v${ask.version}`, base: d.latest }); setTab('history'); return h }, `v${ask.version} restored as v${d.latest + 1}.`)}>
          <EditImpact d={d} from={ask.version} />
        </Dialog>
      )}
    </div>
  )
}

export default function Docs({ picked, onPick, guard, onDirty }) {
  const [docs, setDocs] = useState(null)
  const [doc, setDoc] = useState(null)
  const [err, setErr] = useState('')
  const [askNew, setAskNew] = useState(false)
  const [creating, setCreating] = useState(false)
  const load = useCallback(() => libDocs().then((r) => setDocs(r.docs)).catch((e) => setErr(e.message)), [])
  useEffect(() => { load() }, [load])
  const name = picked || docs?.[0]?.name
  useEffect(() => {
    if (!name) return undefined
    let on = true
    libDoc(name).then((d) => { if (on) { setDoc(d); setErr('') } }).catch((e) => on && setErr(e.message))
    return () => { on = false }
  }, [name])
  if (!docs) return err ? <div className="errbox">Cannot load the documents: {err}</div> : <div className="loading">Loading…</div>
  const changed = (d) => { setDoc(d); load() }
  return (
    <div className="lgrid">
      <List docs={docs} picked={creating ? '' : name} onNew={() => guard(() => { setCreating(false); setAskNew(true) })} onPick={(n) => guard(() => { setCreating(false); onPick(n) })} />
      <div>
        {creating ? (
          <div className="card">
            <Editor heading="New document" saveLabel="Save as v1" parts={[{ key: 'text', label: 'MARKDOWN', text: newDoc() }]} preview isNew
              check={(t) => libCheckDoc(null, t.text)} onDirty={onDirty} onExit={() => setCreating(false)}
              save={async (t, note) => { const d = await libCreateDoc(t.text, note); await load(); setDoc(d); setCreating(false); onPick(d.name) }} />
          </div>
        ) : err ? <div className="errbox">{err}</div>
          : doc?.name === name ? <Doc key={doc.name} d={doc} onChange={changed} onDirty={onDirty} /> : <div className="loading">Loading…</div>}
      </div>
      {askNew && (
        <Dialog title="Add a document?" confirm="Start writing" onClose={() => setAskNew(false)} onConfirm={() => { setAskNew(false); setCreating(true) }}>
          <ul>
            <li>It is added as a help article, and the title becomes its file name.</li>
            <li>The assistant does not use it until the index is rebuilt, which this page does not do.</li>
            <li>Saved runs, your labels and the judge&apos;s verdicts do not change.</li>
            <li>Once it is in use it competes with the other documents for the top results, so retrieval can change for every question.</li>
          </ul>
        </Dialog>
      )}
    </div>
  )
}
