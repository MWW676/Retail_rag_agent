import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DEMO_RUN_PREFIX, SAMPLES } from '../../config.js'
import { getGolden, getRuns, liveGenerate, liveJudge, liveRetrieve, liveStatus, replay } from '../../api/client.js'
import Home from './Home.jsx'
import LivePending from './LivePending.jsx'
import Result from './Result.jsx'
import { asNewQuestion } from './derive.js'

const norm = (s) => s.trim().toLowerCase()

export default function AskPage() {
  const [params, setParams] = useSearchParams()
  const gid = params.get('g') // which golden question is shown; no param = home
  const asNew = params.get('preview') === 'new' // design preview: show the saved answer as if the question were not in the golden set
  const [boot, setBoot] = useState({ state: 'loading' })
  const [res, setRes] = useState({ gid: null, data: null, error: '' })
  const [notice, setNotice] = useState('')
  const [live, setLive] = useState(null) // a live question: { question, phase, ret, gen, judge, judgeState, error }
  const seq = useRef(0) // a newer question cancels the one still running
  const liveOn = params.get('live') === '1'

  // A reload loses the live result (it is only in memory); go back to the home page instead of showing nothing.
  useEffect(() => { if (liveOn && !live) setParams({}, { replace: true }) }, [liveOn, live, setParams])

  useEffect(() => {
    Promise.all([getRuns(), getGolden(), liveStatus().catch(() => ({ live_available: false }))])
      .then(([runs, golden, status]) => {
        const run = runs.runs.find((r) => r.run_id.startsWith(DEMO_RUN_PREFIX))
        if (!run) throw new Error(`Saved run ${DEMO_RUN_PREFIX}… is not in data/runs/runs.jsonl`)
        setBoot({ state: 'ready', run, golden: golden.items, liveOk: status.live_available })
      })
      .catch((e) => setBoot({ state: 'error', message: e.message }))
  }, [])

  useEffect(() => {
    if (boot.state !== 'ready' || !gid) return undefined
    let cancelled = false
    replay(boot.run.run_id, gid)
      .then((data) => {
        if (cancelled) return
        if (data.status !== 'SUCCESS') setRes({ gid, data: null, error: 'That run has no saved answer for this question (the call failed).' })
        else setRes({ gid, data, error: '' })
      })
      .catch((e) => { if (!cancelled) setRes({ gid, data: null, error: e.message }) })
    return () => { cancelled = true }
  }, [boot, gid])

  const open = (id) => { setNotice(''); seq.current += 1; setLive(null); setParams({ g: id }) }

  const runLive = async (question) => {
    const id = seq.current + 1
    seq.current = id
    const patch = (p) => { if (seq.current === id) setLive((s) => ({ ...s, ...p })) }
    setNotice('')
    setLive({ question, phase: 'retrieve', ret: null, gen: null, judge: null, judgeState: null, error: '' })
    setParams({ live: '1' })
    try {
      const ret = await liveRetrieve(question)
      if (ret.status !== 'SUCCESS') return patch({ phase: 'error', error: `The search failed: ${ret.error}` })
      patch({ phase: 'generate', ret })
      const gen = await liveGenerate(ret)
      if (gen.status !== 'SUCCESS') return patch({ phase: 'error', error: `The model call failed: ${gen.error}` })
      if (gen.answer?.refused) return patch({ phase: 'done', gen, judgeState: 'na' }) // refusals are not judged
      patch({ phase: 'judge', gen, judgeState: 'running' })
      liveJudge(ret.live_id)
        .then((j) => (j.status === 'SUCCESS'
          ? patch({ phase: 'done', judge: { model: j.model, faithful: j.faithful, correct: null }, judgeState: null })
          : patch({ phase: 'done', judgeState: 'error' })))
        .catch(() => patch({ phase: 'done', judgeState: 'error' }))
    } catch (e) {
      patch({ phase: 'error', error: e.message })
    }
    return undefined
  }
  const submit = (text) => {
    const t = norm(text)
    const byLabel = SAMPLES.find((s) => norm(s.label) === t)
    const byQuestion = boot.golden?.find((g) => norm(g.question) === t)
    const id = byLabel?.golden_id || byQuestion?.id
    if (id) return open(id)
    if (boot.liveOk) return runLive(text.trim())
    setNotice('Live questions need GEMINI_API_KEY in .env. Pick one of the three below, or type a golden-set question.')
    setParams({})
    return undefined
  }

  if (boot.state === 'error') {
    return <div className="errbox">Cannot load the saved runs: {boot.message}<br />Start the API from the repo root: uvicorn webapp.api.main:app --port 8000</div>
  }
  const ready = boot.state === 'ready'
  if (liveOn && live) {
    const retry = () => runLive(live.question)
    if (live.phase === 'error') {
      return (
        <section className="stack">
          <div className="errbox">{live.error}</div>
          <div><button className="btn-s" type="button" onClick={retry}>Try again</button></div>
        </section>
      )
    }
    if (live.phase === 'retrieve' || live.phase === 'generate') {
      return <LivePending question={live.question} phase={live.phase} ret={live.ret} config={live.ret?.config ?? { prompt_version: 'v3', chunk_size: 500 }} onSubmit={submit} />
    }
    const d = { ...live.gen, judge: live.judge, judge_state: live.judgeState }
    return <Result key={live.gen.live_id} d={d} onSubmit={submit} />
  }
  if (!gid) {
    const r = boot.run
    const cfgLine = r && `chunk ${r.chunk_size} chars · top-${r.top_k} · prompt ${r.prompt_version} · ${r.llm_model} · ${r.embedding_model}`
    return <Home cfgLine={cfgLine} notice={notice} disabled={!ready} onSubmit={submit} onPick={open} />
  }
  if (res.gid === gid && res.error) return <div className="errbox">{res.error}</div>
  if (res.gid !== gid || !res.data) return <div className="loading">Loading saved run…</div>
  return <Result key={`${gid}${asNew ? '-new' : ''}`} d={asNew ? asNewQuestion(res.data) : res.data} preview={asNew} onSubmit={submit} />
}
