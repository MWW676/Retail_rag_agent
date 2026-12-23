import { useEffect, useState } from 'react'
import { getAgreement, getItems, getMetrics, getRunJudge, indexMap } from '../../api/client.js'
import { fmtMs, nf, secText } from '../ask/derive.js'
import { pct } from '../evaluation/ui.jsx'
import Scene from './Scene.jsx'
import IndexMap from './IndexMap.jsx'

const share = (n, of) => (of ? n / of : 0)
const last = (section) => secText(section).split(' › ').pop()
const count = (list, fn) => list.filter(fn).length

// Loads once per key; { data, err }. Data of another key is never returned.
function useLoad(key, load) {
  const [s, setS] = useState({ key: null })
  useEffect(() => {
    let on = true
    load().then((data) => on && setS({ key, data })).catch((e) => on && setS({ key, err: e.message }))
    return () => { on = false }
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps
  return s.key === key ? s : {}
}
const Wait = ({ err }) => <p className={`note ${err ? 'bad' : ''}`}>{err ? `Cannot load this module: ${err}` : 'Loading…'}</p>

// ---- ingestion: build_index() --------------------------------------------------------------------------------------------
const isOld = (s) => s.updated_at && s.updated_at < '2026'
const Doc = ({ s }) => <span className={`v-doc ${s.doc_type === 'policy' ? 'policy' : ''} ${isOld(s) ? 'older' : ''}`} title={`${s.source}${isOld(s) ? ` · last updated ${s.updated_at}` : ''}`}><i /><i /><i /></span>

function Vectors({ points }) {
  const max = Math.max(...points.flatMap((p) => p.head.map(Math.abs)))
  return (
    <div className="v-vec" role="img" aria-label="The first 24 numbers of eight chunk vectors, as colours">
      {points.map((p) => (
        <div key={p.id} title={`${secText(p.section)}: ${p.head.slice(0, 4).join(', ')}, …`}>
          {p.head.map((v, i) => <i key={i} className={v < 0 ? 'neg' : ''} style={{ opacity: 0.12 + 0.88 * (Math.abs(v) / max) }} />)}
        </div>
      ))}
    </div>
  )
}

export function Ingestion({ kb, chunks, d }) {
  const { data: map, err } = useLoad(d.collection, () => indexMap(d.collection))
  if (!map) return <Wait err={err} />
  const policy = kb.sources.filter((s) => s.doc_type === 'policy')
  const articles = kb.sources.filter((s) => s.doc_type !== 'policy')
  const nSec = (list) => list.reduce((sum, s) => sum + s.n_sections, 0)
  const groups = new Map()
  chunks.chunks.forEach((c) => { const k = `${c.source}|${c.section}`; groups.set(k, [...(groups.get(k) || []), c]) })
  const whole = [...groups.values()].filter((g) => g.length === 1)
  const cut = [...groups.values()].filter((g) => g.length > 1)
  const pieces = cut.reduce((sum, g) => sum + g.length, 0)
  const longest = Math.max(...cut.map((g) => g.reduce((s, c) => s + c.chars, 0)))
  const some = map.points.filter((_, i) => i % Math.ceil(map.points.length / 8) === 0).slice(0, 8)
  const nodes = {
    policy: { x: 0, y: 30, w: 190, h: 136, fn: 'load_policy()', title: 'Read the policy', view: <div className="v-docs one">{policy.map((s) => <Doc key={s.source} s={s} />)}</div>, cap: `1 file → ${nSec(policy)} sections` },
    articles: { x: 0, y: 196, w: 190, h: 234, fn: 'load_articles()', title: 'Read the articles', view: <div className="v-docs">{articles.map((s) => <Doc key={s.source} s={s} />)}</div>, cap: `${articles.length} files → ${nSec(articles)} sections` },
    gate: { x: 250, y: 178, w: 170, h: 104, kind: 'gate', fn: '_split_by_lines()', title: `Longer than ${nf(chunks.chunk_size)} characters?` },
    whole: { x: 490, y: 30, w: 200, h: 170, fn: 'one piece', title: 'Keep it whole', view: <div className="v-bricks">{whole.map((g) => <i key={g[0].chunk_id} title={`${secText(g[0].section)} · ${g[0].chars} characters`} />)}</div>, cap: `${whole.length} sections → ${whole.length} chunks` },
    split: { x: 490, y: 238, w: 200, h: 192, fn: 'several pieces', title: 'Cut it between lines', view: <div className="v-cuts">{cut.map((g) => <div key={g[0].chunk_id} title={secText(g[0].section)} style={{ width: pct(share(g.reduce((s, c) => s + c.chars, 0), longest)) }}>{g.map((c) => <i key={c.chunk_id} style={{ flexGrow: c.chars }} />)}</div>)}</div>, cap: `${cut.length} sections → ${pieces} chunks` },
    embed: { x: 772, y: 30, w: 194, h: 214, fn: 'embed_documents()', title: 'Text into numbers', view: <Vectors points={some} />, cap: `${nf(map.dims)} numbers per chunk` },
    keep: { x: 772, y: 300, w: 194, h: 130, kind: 'pass', fn: 'chunks', title: 'Text stays as it is', view: <div className="v-tags"><span>text</span><span>source</span><span>section</span><span>type</span><span>date</span></div> },
    store: { x: 1010, y: 90, w: 180, h: 284, fn: 'store.reset(), add()', title: 'Rebuild the index', view: <IndexMap map={map} ranks={new Map()} small />, cap: `${map.points.length} chunks, similar ones close together` },
  }
  return (
    <Scene module="ingestion" top={18} height={434} nodes={nodes} edges={[
      { from: 'policy', to: 'gate', inShift: -14 }, { from: 'articles', to: 'gate', inShift: 14 },
      { from: 'gate', to: 'whole', label: 'no', at: [455, 170] }, { from: 'gate', to: 'split', label: 'yes', at: [455, 284] },
      { d: 'M690 115H702Q712 115 712 125V218Q712 228 722 228H738', plain: true }, { d: 'M690 334H702Q712 334 712 324V238Q712 228 722 228', plain: true },
      { d: 'M732 228Q742 228 742 218V147Q742 137 752 137H763' }, { d: 'M732 228Q742 228 742 238V355Q742 365 752 365H763' },
      { from: 'embed', to: 'store', inShift: -30 }, { from: 'keep', to: 'store', inShift: 60 },
    ]} />
  )
}

// ---- retrieval: retail_rag_agent() -----------------------------------------------------------------------------------------
const Bubble = ({ children, cls = '' }) => <div className={`v-bub ${cls}`}>{children}</div>
const Field = ({ chunks, rank }) => <div className="v-field">{chunks.map((c) => <span key={c.chunk_id} className={`${c.doc_type === 'policy' ? 'policy' : ''} ${rank?.has(c.chunk_id) ? 'hit' : ''}`} title={`${secText(c.section)} · ${c.source}`}>{rank?.get(c.chunk_id) || ''}</span>)}</div>

export function Retrieval({ chunks, d }) {
  const rank = new Map(d.retrieved.map((r) => [r.chunk_id, r.rank]))
  const all = d.context_mode === 'full_kb'
  const needs = (d.gold?.required_facts || []).length > 0
  const found = d.retrieved.some((r) => r.is_gold)
  const nodes = {
    q: { x: 0, y: 62, w: 186, h: 280, kind: 'plain', title: 'Question', view: <Bubble>{d.question}</Bubble> },
    gate: { x: 232, y: 154, w: 160, h: 96, kind: 'gate', fn: 'context_mode', title: 'Search or read all?' },
    embed: { x: 498, y: 48, w: 176, h: 150, off: all, fn: 'embed_query()', title: 'Question into numbers', view: <div className="v-qv"><b>?</b><em>→</em><span>{Array.from({ length: 16 }, (_, i) => <i key={i} />)}</span></div>, cap: 'same kind as the chunks' },
    search: { x: 716, y: 14, w: 220, h: 218, off: all, fn: `store.search(k=${d.config.top_k})`, title: 'Compare with every chunk', view: <Field chunks={chunks.chunks} rank={rank} />, cap: <><i className="k policy" /> policy <i className="k" /> article <i className="k hit" /> kept</> },
    all: { x: 716, y: 276, w: 220, h: 128, off: !all, fn: 'retriever.get_all()', title: 'Take every chunk', view: <div className="v-strip">{chunks.chunks.map((c) => <i key={c.chunk_id} />)}</div>, cap: `all ${chunks.n_chunks}, no ranking` },
    out: { x: 986, y: 14, w: 204, h: 390, kind: 'out', title: `${d.n_context_chunks} chunks for the prompt`, view: all ? <div className="v-strip big">{chunks.chunks.map((c) => <i key={c.chunk_id} className={c.doc_type === 'policy' ? 'policy' : ''} title={secText(c.section)} />)}</div> : <div className="v-rank">{d.retrieved.map((r) => (
      <div key={r.chunk_id} title={r.source} className={r.is_gold ? 'gold' : ''}><b>{r.rank}</b><span><em>{last(r.section)}</em><i style={{ width: pct(r.score) }} /></span><u>{r.score.toFixed(2)}</u></div>
    ))}</div>, cap: all ? 'The whole knowledge base, unranked' : found ? 'Green: text the answer needs' : needs ? 'The text the answer needs is not here' : 'No document answers this question' },
  }
  return (
    <Scene module="retrieval" height={408} nodes={nodes} edges={[
      { from: 'q', to: 'gate' }, { from: 'gate', to: 'embed', off: all, outShift: -10, label: '"retrieved"', at: [445, 156] }, { from: 'embed', to: 'search', off: all },
      { from: 'gate', to: 'all', outShift: 10, turn: 445, off: !all, label: '"full_kb"', at: [570, 340] },
      { from: 'search', to: 'out', inShift: -86, off: all }, { from: 'all', to: 'out', inShift: 131, off: !all },
    ]} />
  )
}

// ---- generation: generate_answer() -----------------------------------------------------------------------------------------
export function Generation({ d }) {
  if (!d.prompt) return <Wait err="the prompt of this answer cannot be rebuilt" />
  const ids = new Set(d.retrieved.map((r) => r.chunk_id))
  const failed = !d.answer
  const cited = d.answer?.cited_chunk_ids || []
  const bad = count(cited, (c) => !ids.has(c))
  const v = d.config.prompt_version
  const nodes = {
    system: { x: 0, y: 20, w: 200, h: 140, fn: 'render_prompt("system")', title: 'The rules', view: <div className="v-ing"><div className="p-rules"><b>Rules {v}</b></div><div className="p-rules"><b>Answer format</b></div></div> },
    user: { x: 0, y: 186, w: 200, h: 186, fn: 'render_prompt("user")', title: 'The question and its chunks', view: <div className="v-ing"><div className="p-q"><b>{d.question}</b></div><div className="p-c stackd"><b>{d.retrieved.length} chunks</b></div></div> },
    call: { x: 262, y: 74, w: 180, h: 244, fn: 'llm.generate_text()', title: 'Call the model', view: <div className="v-model"><div className="orb"><b>{fmtMs(d.timings.generation_ms)}</b></div></div>, cap: failed ? 'no reply' : d.usage ? `${nf(d.usage.input)} tokens in, ${nf(d.usage.output)} out` : d.config.llm_model },
    json: { x: 502, y: 148, w: 132, h: 96, off: failed, kind: 'gate', fn: 'json.loads()', title: 'Is it JSON?' },
    shape: { x: 672, y: 148, w: 132, h: 96, off: failed, kind: 'gate', fn: 'Answer(…)', title: 'All fields there?' },
    cite: { x: 842, y: 148, w: 132, h: 96, off: failed, kind: 'gate', fn: 'cited_chunk_ids', title: 'Citations real?' },
    out: { x: 1012, y: 20, w: 178, h: 352, kind: 'out', off: failed, title: failed ? 'No answer' : d.answer.refused ? 'Refusal' : 'Answer', view: !failed && <Bubble cls="ans">{d.answer.answer.replaceAll('**', '')}</Bubble>, cap: failed ? '' : cited.length ? `cites ${cited.length} chunk${cited.length > 1 ? 's' : ''}${bad ? `, ${bad} not real` : ''}` : 'cites nothing' },
    log: { x: 262, y: 420, w: 928, h: 56, kind: 'bar', fn: 'build_run_record()', title: 'Everything is saved, errors too', cap: failed ? `saved as ${d.status}: ${d.error_type}` : 'saved as SUCCESS' },
  }
  return (
    <Scene module="generation" height={486} nodes={nodes} edges={[
      { from: 'system', to: 'call', inShift: -30 }, { from: 'user', to: 'call', inShift: 30 },
      { d: 'M392 74V48Q392 34 378 34H326Q312 34 312 48V65', tone: 'warn', off: !failed, label: 'service failed: wait, try again (4 tries)', at: [352, 14] },
      { from: 'call', to: 'json', off: failed }, { from: 'json', to: 'shape', off: failed, label: 'yes', bare: true, at: [653, 182] }, { from: 'shape', to: 'cite', off: failed, label: 'yes', bare: true, at: [823, 182] }, { from: 'cite', to: 'out', off: failed || bad > 0, label: 'yes', bare: true, at: [993, 182] },
      { d: 'M568 244V411', tone: 'bad', off: true, label: 'no: error', at: [568, 322] }, { d: 'M738 244V411', tone: 'bad', off: true, label: 'no: error', at: [738, 322] },
      { d: 'M908 244V308Q908 320 920 320H1003', tone: 'warn', off: !bad, label: 'no: warning only', at: [908, 340] },
      { d: 'M352 318V411', tone: 'bad', off: !failed, label: 'still failing, or an empty reply: error', at: [352, 366] },
      { d: 'M1101 372V411', off: failed },
    ]} />
  )
}

// ---- evaluation: run_eval() and the three scripts that read its log ----------------------------------------------------------
const Ring = ({ v, label, of }) => (
  <div className="v-ring">
    <svg viewBox="0 0 80 80" aria-hidden="true"><circle cx="40" cy="40" r="33" /><circle cx="40" cy="40" r="33" className="on" pathLength="100" strokeDasharray={`${v * 100} 100`} transform="rotate(-90 40 40)" /></svg>
    <b>{Math.round(v * 100)}%</b><span>{label}<em>{of}</em></span>
  </div>
)
const Tick = ({ ok }) => <i className={`v-tick ${ok == null ? 'na' : ok ? 'ok' : 'no'}`}>{ok == null ? '–' : ok ? '✓' : '✕'}</i>

export function Evaluation({ runId, gid, d }) {
  const { data, err } = useLoad(runId, async () => {
    const [m, i, a, j] = await Promise.all([getMetrics(runId), getItems(runId), getAgreement({}), getRunJudge(runId)])
    return { m, a, j, items: i.items.filter((q) => q.refusal != null) }
  })
  if (!data) return <Wait err={err} />
  const { m, a, j, items } = data
  const q = items.find((x) => x.golden_id === gid)
  const labelled = items.filter((x) => x.correct === 'Y' || x.correct === 'N')
  const right = count(labelled, (x) => x.correct === 'Y')
  const ranked = m.retrieval.available
  const top = ranked ? Math.max(...m.retrieval.ks) : 0
  const hits = m.retrieval.rows || []
  const nHit = count(hits, (r) => r[`hit@${top}`])
  const scored = (d.gold?.required_facts || []).length > 0
  const okRefusal = (x) => x.refusal === 'answered' || x.refusal === 'correct_refusal'
  const okCite = (x) => !x.invalid_citations?.length
  const okLeak = (x) => !x.leaked_sources?.length
  const say = j.verdicts[gid]
  const human = q?.correct
  const yes = (v) => (v ? v.verdict === 'Y' : null)
  const { n_human_n: bad, matrix } = a.dev.correct
  const caught = matrix.nn
  const L = 262 // left edge of the lanes
  const lane = (i) => 14 + i * 178
  const nodes = {
    run: { x: 0, y: 114, w: 200, h: 326, fn: 'run_batch()', title: 'Ask every test question', view: <div className="v-field ans">{items.map((x) => <span key={x.golden_id} className={`${x.correct === 'N' ? 'bad' : x.correct === 'Y' ? 'good' : ''} ${x.golden_id === gid ? 'me' : ''}`} title={`${x.golden_id}: ${x.question}`} />)}</div>, cap: <>{right} of {labelled.length} correct, by hand-made labels.<br />Ring: the example.</> },
    match: { x: L + 200, y: lane(0) + 22, w: 360, h: 118, off: !ranked, fn: 'evaluate_retrieval()', title: 'Is a required section in the top 5?', view: <div className="v-slots">{d.retrieved.map((r) => <span key={r.chunk_id} className={r.is_gold ? 'ok' : ''} title={secText(r.section)}>{r.rank}</span>)}<em>{!ranked ? 'Skipped: this run did not search' : !scored ? 'nothing required' : q?.hit ? 'found' : 'not found'}</em></div> },
    sumA: { x: L + 616, y: lane(0) + 22, w: 294, h: 118, kind: 'plain', view: ranked ? <Ring v={share(nHit, hits.length)} label="found the right section" of={`${nHit} of ${hits.length} questions`} /> : <p className="v-none">No ranking to score</p> },
    refuse: { x: L + 200, y: lane(1) + 14, w: 360, h: 40, kind: 'row', fn: 'refusal_outcome()', title: 'Refused when needed?', view: <Tick ok={q && okRefusal(q)} /> },
    cites: { x: L + 200, y: lane(1) + 61, w: 360, h: 40, kind: 'row', fn: 'invalid_citations()', title: 'Citations real?', view: <Tick ok={q && okCite(q)} /> },
    leaks: { x: L + 200, y: lane(1) + 108, w: 360, h: 40, kind: 'row', fn: 'leaked_sources()', title: 'No file names shown?', view: <Tick ok={q && okLeak(q)} /> },
    sumB: { x: L + 616, y: lane(1) + 10, w: 294, h: 142, kind: 'plain', view: <div className="v-bars">{[['Refusal', okRefusal], ['Citations', okCite], ['No file names', okLeak]].map(([name, fn]) => <div key={name}><span>{name}</span><i><i style={{ width: pct(share(count(items, fn), items.length)) }} /></i><b>{count(items, fn)} of {items.length}</b></div>)}</div> },
    judges: { x: L + 200, y: lane(2) + 14, w: 360, h: 62, kind: 'row two', fn: 'judge_correct()', title: 'Sees the reference answer', view: <Tick ok={yes(say?.correct)} /> },
    judge2: { x: L + 200, y: lane(2) + 86, w: 360, h: 62, kind: 'row two', off: !ranked, fn: 'judge_faithful()', title: 'Sees the chunks', view: <Tick ok={yes(say?.faithful)} /> },
    report: { x: L + 616, y: lane(2) + 14, w: 294, h: 134, fn: 'judge_report.py', title: 'Compare with hand-made labels', view: <div className="v-judge"><div>{Array.from({ length: bad }, (_, i) => <span key={i} className={i < caught ? 'ok' : ''}>{i < caught ? '✓' : ''}</span>)}</div></div>, cap: <>caught {caught} of {bad} wrong answers in the dev set{human && say?.correct && <><br />this one: human {human === 'Y' ? '✓' : '✕'}, judge {say.correct.verdict === 'Y' ? '✓' : '✕'}</>}</> },
  }
  const areas = [['laneA', 'retrieval_eval.py', 'Was the right text found?'], ['laneB', 'generation_eval.py', 'Were the rules kept?'], ['laneC', 'judge_eval.py', 'Is the answer good?']]
    .map(([id, fn, title], i) => ({ id, fn, title, x: L, y: lane(i), w: 928, h: 162 }))
  const fan = (to, turn) => ({ from: 'run', to, turn })
  const mid = (i) => lane(i) + 81
  const branch = (i, to) => ({ d: `M${L + 170} ${mid(i)}H${L + 176}Q${L + 184} ${mid(i)} ${L + 184} ${mid(i) + Math.sign(to - mid(i)) * 8}V${to - Math.sign(to - mid(i)) * 6}Q${L + 184} ${to} ${L + 191} ${to}` })
  return (
    <Scene module="evaluation" height={536} nodes={nodes} areas={areas} edges={[
      { d: 'M136 114V88Q136 74 122 74H78Q64 74 64 88V105', tone: 'warn', label: 'failed ones again, up to 3 rounds', at: [104, 56] },
      fan('laneA', 231), fan('laneB', 231), fan('laneC', 231),
      { d: `M${L + 170} ${mid(0)}H${L + 191}`, off: !ranked }, { from: 'match', to: 'sumA', off: !ranked },
      branch(1, lane(1) + 34), { d: `M${L + 170} ${mid(1)}H${L + 191}` }, branch(1, lane(1) + 128),
      { from: 'refuse', to: 'sumB', inShift: -47 }, { from: 'cites', to: 'sumB' }, { from: 'leaks', to: 'sumB', inShift: 47 },
      branch(2, lane(2) + 45), branch(2, lane(2) + 117),
      { from: 'judges', to: 'report', inShift: -36 }, { from: 'judge2', to: 'report', inShift: 36, off: !ranked },
    ]} />
  )
}
