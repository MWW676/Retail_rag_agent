import { useEffect, useState } from 'react'
import { getMetrics } from '../../api/client.js'
import GenerationBody from './Generation.jsx'
import RetrievalBody from './Retrieval.jsx'
import { RunPicker, defaultRun, pickable } from './ui.jsx'

// Metrics of one run; `data` is null while loading, so a switch never shows the previous run's numbers.
function useMetrics(runId) {
  const [s, setS] = useState({ runId: null, data: null, err: '' })
  useEffect(() => {
    if (!runId) return undefined
    let on = true
    getMetrics(runId)
      .then((data) => on && setS({ runId, data, err: '' }))
      .catch((e) => on && setS({ runId, data: null, err: e.message }))
    return () => { on = false }
  }, [runId])
  return s.runId === runId ? s : { runId, data: null, err: '' }
}

function Layer({ title, mode, runs, children }) {
  const options = pickable(runs, mode)
  const [runId, setRunId] = useState(() => defaultRun(options))
  const { data, err } = useMetrics(runId)
  return (
    <div className="card">
      <div className="card-head">
        <h3>{title}</h3>
        {options.length > 0 && <RunPicker options={options} value={runId} onChange={setRunId} />}
      </div>
      {options.length === 0 && <p className="note">No runs to show yet.</p>}
      {err && <p className="note bad">Cannot load this run: {err}</p>}
      {options.length > 0 && !data && !err && <p className="note">Loading…</p>}
      {data && children(data)}
    </div>
  )
}

export function RetrievalLayer({ runs }) {
  return (
    <Layer title="RETRIEVAL LAYER" mode="retrieved" runs={runs}>
      {(d) => (d.retrieval.available ? <RetrievalBody d={d} /> : <p className="note">{d.retrieval.reason}</p>)}
    </Layer>
  )
}

export function GenerationLayer({ runs }) {
  const [source, setSource] = useState('human') // who scores the answers: 'human' | 'judge'
  return (
    <Layer title="GENERATION LAYER" runs={runs}>
      {(d) => <GenerationBody key={d.run_id} d={d} source={source} onSource={setSource} />}
    </Layer>
  )
}
