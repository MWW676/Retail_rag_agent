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

// Evaluation page: per-run metrics, judge calibration over the whole label store, one run scored by the judge.
export const getMetrics = (run_id) => fetch(`/api/runs/${encodeURIComponent(run_id)}/metrics`).then(parse)
export const getAgreement = (versions = {}) => {
  const q = new URLSearchParams(Object.entries(versions).filter(([, v]) => v)).toString()
  return fetch(`/api/evaluation/agreement${q ? `?${q}` : ''}`).then(parse)
}
export const getItems = (run_id) => fetch(`/api/runs/${encodeURIComponent(run_id)}/items`).then(parse)
export const getRunJudge = (run_id) => fetch(`/api/evaluation/run_judge/${encodeURIComponent(run_id)}`).then(parse)

// Library page: documents and prompts, with their version history. Nothing here changes what the assistant uses now.
const lib = (path) => `/api/library/${path}`
export const libDocs = () => fetch(lib('docs')).then(parse)
export const libDoc = (name) => fetch(lib(`docs/${encodeURIComponent(name)}`)).then(parse)
export const libCheckDoc = (name, text) => post(lib('check-doc'), { name, text })
export const libCreateDoc = (text, note) => post(lib('docs'), { text, note })
export const libSaveDoc = (name, body) => post(lib(`docs/${encodeURIComponent(name)}/versions`), body)
export const libDocState = (name, action) => post(lib(`docs/${encodeURIComponent(name)}/${action}`), {}) // 'delete' | 'recover'
export const libPrompts = (kind) => fetch(lib(`prompts/${kind}`)).then(parse)
export const libCheckPrompt = (kind, parts) => post(lib(`prompts/${kind}/check`), { parts })
export const libSavePrompt = (kind, body) => post(lib(`prompts/${kind}`), body)
export const libDeletePrompt = (kind, version) => post(lib(`prompts/${kind}/${version}/delete`), {})

// Pipeline page: what each step works on. Read-only, no model call.
export const kbDocuments = () => fetch('/api/kb/documents').then(parse)
export const kbChunks = (size) => fetch(`/api/kb/chunks?chunk_size=${size || 0}`).then(parse)
export const indexMap = (collection) => fetch(`/api/index/map?collection=${encodeURIComponent(collection)}`).then(parse)
