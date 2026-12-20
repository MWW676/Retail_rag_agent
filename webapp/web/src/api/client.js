async function parse(res) {
  if (!res.ok) {
    const text = await res.text()
    let detail = null
    try { detail = JSON.parse(text).detail } catch { /* not JSON */ }
    throw new Error(typeof detail === 'string' ? detail : `${res.status} ${res.statusText}: ${text.slice(0, 200)}`)
  }
  return res.json()
}

export const getRuns = () => fetch('/api/runs').then(parse)
export const getGolden = () => fetch('/api/golden').then(parse)
export const replay = (run_id, golden_id) =>
  fetch('/api/search/replay', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ run_id, golden_id }),
  }).then(parse)

const post = (url, body) =>
  fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(parse)

export const liveStatus = () => fetch('/api/search/status').then(parse)
export const liveRetrieve = (question) => post('/api/live/retrieve', { question })
export const liveGenerate = (ret) =>
  post('/api/live/generate', {
    live_id: ret.live_id, question: ret.question, config: ret.config,
    retrieved: ret.retrieved.map((c) => [c.chunk_id, c.score]), retrieval_ms: ret.retrieval_ms,
  })
export const liveJudge = (live_id) => post('/api/live/judge', { live_id })

// Labelling workbench: live questions waiting for a human faithful label.
export const wbQueue = () => fetch('/api/workbench/queue').then(parse)
export const wbItem = (live_id) => fetch(`/api/workbench/item/${live_id}`).then(parse)
export const wbLabel = (live_id, faithful, note) => post('/api/workbench/label', { live_id, faithful, note })
export const wbGolden = (payload) => post('/api/workbench/golden', payload)
