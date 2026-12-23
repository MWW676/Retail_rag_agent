import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getRuns, kbChunks, kbDocuments, replay } from '../../api/client.js'
import Architecture, { Icon } from './Architecture.jsx'
import { CASES, MODULES, RUNS } from './design.js'
import { Answer, Chunks, Documents, Index, Prompt, Retrieve } from './panels.jsx'
import { Evaluation, Generation, Ingestion, Retrieval } from './views.jsx'
import '../../styles/pipeline.css'

// The project from the outside in: the architecture on top, then the inside of the module that is open.
// Everything is drawn from the knowledge base, the index and one saved run; no model call.
const VIEWS = { ingestion: Ingestion, retrieval: Retrieval, generation: Generation, evaluation: Evaluation }
// The long tables and texts behind a module, folded away by default.
const FULL = {
  ingestion: [['Documents', Documents], ['Chunks', Chunks], ['Index', Index]],
  retrieval: [['Top 5', Retrieve, (d) => d.retrieved.length > 0]],
  generation: [['Prompt', Prompt], ['Model output', Answer, (d) => d.answer]],
}

function FullData({ module, props }) {
  const [open, setOpen] = useState(false)
  const [tab, setTab] = useState(0)
  const tabs = FULL[module]?.filter(([, , has]) => !has || has(props.d))
  if (!tabs) return <Link className="full-b" to="/evaluation">See all scores on the Evaluation page →</Link>
  if (!tabs.length) return null
  const Panel = tabs[tab][1]
  return (
    <div className="full">
      <button type="button" className="full-b" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide the full data ▴' : 'See the full data ▾'}</button>
      {open && (
        <div className="full-in">
          {tabs.length > 1 && <div className="jbar"><div className="jtabs" role="tablist">{tabs.map(([name], i) => <button key={name} type="button" role="tab" aria-selected={i === tab} className={i === tab ? 'on' : ''} onClick={() => setTab(i)}>{name}</button>)}</div></div>}
          <div className="pmain"><Panel {...props} /></div>
        </div>
      )}
    </div>
  )
}

export default function PipelinePage() {
  const [params, setParams] = useSearchParams()
  const [base, setBase] = useState(null) // { runs: { retrieved, full_kb }, kb }
  const [data, setData] = useState(null) // { key, d, chunks }
  const [err, setErr] = useState('')
  const open = params.get('m') in MODULES ? params.get('m') : 'ingestion'
  const cases = (CASES[open] || CASES.retrieval.slice(0, 1)).filter((c) => !base || base.runs[c.run])
  const at = Math.max(0, cases.findIndex((c, i) => String(i + 1) === params.get('c')))
  const { run, gid } = cases[at] || {}
  const key = `${run}-${gid}`
  const go = (m, c) => setParams(c ? { m, c } : { m }, { replace: true })

  useEffect(() => {
    let on = true
    const load = async () => {
      const [{ runs }, kb] = await Promise.all([getRuns(), kbDocuments()])
      const saved = Object.fromEntries(Object.entries(RUNS).map(([mode, prefix]) => [mode, runs.find((r) => r.run_id.startsWith(prefix))]))
      if (!saved.retrieved) throw new Error(`Saved run ${RUNS.retrieved}… is not in data/runs/runs.jsonl`)
      if (on) setBase({ runs: saved, kb })
    }
    load().catch((e) => on && setErr(e.message))
    return () => { on = false }
  }, [])

  useEffect(() => {
    if (!base) return undefined
    let on = true
    replay(base.runs[run].run_id, gid)
      .then(async (d) => {
        const chunks = await kbChunks(d.config.chunk_size)
        if (on) { setData({ key, d, chunks }); setErr('') }
      })
      .catch((e) => on && setErr(e.message))
    return () => { on = false }
  }, [base, run, gid]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!base) return err ? <div className="errbox">Cannot load the pipeline: {err}</div> : <div className="loading">Loading…</div>
  const ready = data?.key === key && !err
  const View = VIEWS[open]
  const mod = MODULES[open]
  const facts = {
    docs: `${base.kb.sources.length} files`, index: data ? `${data.chunks.n_chunks} chunks` : '', prompts: data ? `version ${data.d.config.prompt_version}` : '',
    question: 'from a customer', golden: 'known answers', log: 'every answer',
  }
  const props = data && { d: data.d, kb: base.kb, chunks: data.chunks, runId: base.runs[run].run_id, gid }
  return (
    <section className="stack pipe">
      <Architecture open={open} onOpen={(m) => go(m)} facts={facts} />
      <div className={`mod m-${open}`}>
        <div className="mod-h">
          <Icon name={open} size={44} />
          <div>
            <h2>{mod.title}</h2>
            <p>{mod.what}</p>
          </div>
          <span className="mod-f"><code>{mod.entry}</code><code>{mod.fn}</code></span>
        </div>
        {CASES[open] && (
          <div className="cases">
            <span>Example</span>
            <div role="group" aria-label="Example">{cases.map((c, i) => <button key={c.label} type="button" aria-pressed={i === at} onClick={() => go(open, i + 1)}>{c.label}</button>)}</div>
            {ready && open !== 'retrieval' && <q>{data.d.question}</q>}
          </div>
        )}
        {err && <div className="errbox">{err}</div>}
        {!err && !ready && <div className="loading">Loading…</div>}
        {ready && <View key={`${open}-${key}`} {...props} />}
        {ready && <FullData key={open} module={open} props={props} />}
      </div>
    </section>
  )
}
