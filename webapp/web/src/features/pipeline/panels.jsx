import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { indexMap } from '../../api/client.js'
import { fmtMs, nf, secText } from '../ask/derive.js'
import { pct } from '../evaluation/ui.jsx'
import IndexMap from './IndexMap.jsx'

const Rank = ({ n }) => (n ? <span className="tag cited">RANK {n}</span> : null)

export function Documents({ kb, d }) {
  const inTop = (source) => d.retrieved.filter((r) => r.source === source).map((r) => r.rank)
  return (
    <div className="mx">
      <table className="tbl">
        <thead><tr><th>Document</th><th>Type</th><th>Last updated</th><th>Sections</th><th>Retrieved for this question</th></tr></thead>
        <tbody>
          {kb.sources.map((s) => {
            const ranks = inTop(s.source)
            return (
              <tr key={s.source}>
                <td><Link className="plink" to={`/library?doc=${encodeURIComponent(s.source)}`} title="Open in the Library">{s.source}</Link></td>
                <td>{s.doc_type === 'policy' ? <span className="tag gold">POLICY</span> : <span className="nowrap">Help article</span>}</td>
                <td>{s.updated_at || <span className="dim">–</span>} {s.updated_at && s.updated_at < '2026' && <span className="tag old">OLDER</span>}</td>
                <td className="mono">{s.n_sections}</td>
                <td>{ranks.length ? `Rank ${ranks.join(' and ')}` : <span className="dim">–</span>}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function Chunks({ chunks, d }) {
  const ranks = new Map(d.retrieved.map((r) => [r.chunk_id, r.rank]))
  const [doc, setDoc] = useState(d.retrieved[0]?.source || chunks.chunks[0].source)
  const docs = [...new Set(chunks.chunks.map((c) => c.source))]
  const mine = chunks.chunks.filter((c) => c.source === doc)
  const count = (list) => { const m = new Map(); list.forEach((c) => { const k = `${c.source}|${c.section}`; m.set(k, (m.get(k) || 0) + 1) }); return m }
  const all = count(chunks.chunks)
  const cut = [...all.values()].filter((n) => n > 1).length
  const sections = [...new Set(mine.map((c) => c.section))]
  return (
    <>
      <p className="plead">{all.size} sections became {chunks.n_chunks} chunks: {all.size - cut} fit the limit of {nf(chunks.chunk_size)} characters as they are, and {cut} were cut.</p>
      <select className="pick" aria-label="Document" value={doc} onChange={(e) => setDoc(e.target.value)}>
        {docs.map((s) => { const n = chunks.chunks.filter((c) => c.source === s).length; return <option key={s} value={s}>{s} · {n} chunk{n > 1 ? 's' : ''}</option> })}
      </select>
      <div className="pscroll">
        {sections.map((s) => {
          const parts = mine.filter((c) => c.section === s)
          return (
            <div key={s} className="psec">
              <div className="psec-h">{secText(s)}{parts.length > 1 && <span className="dim"> · cut into {parts.length}</span>}</div>
              {parts.map((c) => (
                <div key={c.chunk_id} className={`pchunk ${ranks.has(c.chunk_id) ? 'on' : ''}`}>
                  <div className="pchunk-h"><span className="mono dim">{nf(c.chars)} characters</span><Rank n={ranks.get(c.chunk_id)} /></div>
                  <p>{c.text}</p>
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </>
  )
}

export function Index({ d }) {
  const [map, setMap] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    let on = true
    indexMap(d.collection).then((m) => on && setMap(m)).catch((e) => on && setErr(e.message))
    return () => { on = false }
  }, [d.collection])
  if (err) return <p className="note bad">Cannot read the index: {err}</p>
  if (!map) return <p className="note">Loading…</p>
  const kept = map.explained_variance.reduce((a, b) => a + b, 0)
  return (
    <>
      <p className="plead">Each of the {map.points.length} chunks is stored as {nf(map.dims)} numbers. This map squeezes them into two.</p>
      <IndexMap map={map} ranks={new Map(d.retrieved.map((r) => [r.chunk_id, r.rank]))} />
      <p className="note pnote">The map keeps {pct(kept)} of the differences between chunks. Close together here does not always mean close in the index, and ranking uses all {nf(map.dims)} numbers.</p>
    </>
  )
}

export function Retrieve({ d }) {
  const facts = d.gold?.required_facts || []
  const need = [...new Map(facts.map((f) => [`${f.source}|${f.section}`, f])).values()]
  const missed = need.filter((f) => !d.retrieved.some((r) => r.source === f.source && r.section === f.section))
  return (
    <>
      <p className="plead">The {d.retrieved.length} closest chunks, with their similarity to the question (0 to 1).</p>
      <ol className="prank">
        {d.retrieved.map((r) => (
          <li key={r.chunk_id}>
            <div className="rank">{r.rank}</div>
            <div>
              <div className="prank-h"><b>{secText(r.section)}</b>{r.is_gold && <span className="tag gold">REQUIRED</span>}{r.updated_at && r.updated_at < '2026' && <span className="tag old">OLDER</span>}</div>
              <div className="mono dim">{r.source}</div>
            </div>
            <div className="pscore"><b className="mono">{r.score.toFixed(3)}</b><i className="kbar"><i style={{ width: pct(r.score) }} /></i></div>
          </li>
        ))}
      </ol>
      {need.length === 0 && <p className="note pnote">No section is required: the knowledge base does not answer this question, so the right answer is a refusal.</p>}
      {need.length > 0 && missed.length === 0 && <p className="note pnote">Every section the golden set requires was found.</p>}
      {missed.length > 0 && <div className="pmiss"><b>Required but not in the top {d.retrieved.length}</b>{missed.map((f) => <div key={f.section}>{secText(f.section)} <span className="mono dim">{f.source}</span></div>)}</div>}
    </>
  )
}

// Split `text` at the given pieces so each can be marked. Pieces that do not occur are left out.
function mark(text, pieces) {
  let parts = [{ text }]
  pieces.forEach(({ text: piece, cls, label }) => {
    parts = parts.flatMap((p) => {
      const at = p.cls || !piece ? -1 : p.text.indexOf(piece)
      return at < 0 ? [p] : [{ text: p.text.slice(0, at) }, { text: piece, cls, label }, { text: p.text.slice(at + piece.length) }]
    })
  })
  return parts.filter((p) => p.text)
}

export function Prompt({ d }) {
  if (!d.prompt) return <p className="note">The prompt of this answer cannot be rebuilt.</p>
  const user = mark(d.prompt.user, [{ text: d.question, cls: 'q', label: 'the question' }, ...d.retrieved.map((r) => ({ text: r.text, cls: 'c', label: `chunk ${r.rank}` }))])
  return (
    <>
      <p className="plead">The full text sent for this question{d.usage ? `: ${nf(d.usage.input)} tokens` : ''}. The colours mark what was filled in for it.</p>
      <div className="cg-legend"><span><i className="sw pq" />The question</span><span><i className="sw pc" />Retrieved chunks</span></div>
      <div className="pscroll">
        <span className="mlabel">USER PROMPT {d.config.prompt_version}</span>
        <pre className="ptext">{user.map((p, i) => (p.cls ? <mark key={i} className={`pm ${p.cls}`} title={p.label}>{p.text}</mark> : <span key={i}>{p.text}</span>))}</pre>
        <span className="mlabel">SYSTEM PROMPT {d.config.prompt_version}</span>
        <pre className="ptext">{d.prompt.system}</pre>
      </div>
      <p className="note pnote"><Link className="plink" to="/library?tab=prompts">See all prompt versions in the Library</Link></p>
    </>
  )
}

export function Answer({ d }) {
  const a = d.answer
  const ids = new Set(d.retrieved.map((r) => r.chunk_id))
  const bad = a.cited_chunk_ids.filter((c) => !ids.has(c))
  const n = a.cited_chunk_ids.length
  const facts = [['Model', d.config.llm_model], ['Temperature', String(d.config.temperature)], ['Time', fmtMs(d.timings.generation_ms)],
    ...(d.usage ? [['Tokens', `${nf(d.usage.input)} in · ${nf(d.usage.output)} out${d.usage.thinking ? ` · ${nf(d.usage.thinking)} thinking` : ''}`]] : [])]
  return (
    <>
      <dl className="pfacts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <span className="mlabel">WHAT THE MODEL RETURNED</span>
      <pre className="ptext pjson">{JSON.stringify(a, null, 2)}</pre>
      <ul className="pchecks">
        <li><span className="chip ok">PASSED</span>The output has the expected shape.</li>
        <li><span className={`chip ${bad.length ? 'bad' : n ? 'ok' : 'plain'}`}>{bad.length ? 'FAILED' : n ? 'PASSED' : 'NOTHING TO CHECK'}</span>
          {n === 0 ? 'The answer cites no chunk.' : bad.length ? `${bad.length} of ${n} citations ${bad.length === 1 ? 'is' : 'are'} not in the prompt: ${bad.join(', ')}` : `${n === 1 ? 'The citation is' : `All ${n} citations are`} in the prompt.`}</li>
      </ul>
      <p className="note pnote">Whether the answer is right is a separate question. <Link className="plink" to={`/?g=${d.gold?.id || ''}`}>See this answer&apos;s checks</Link> or <Link className="plink" to="/evaluation">the evaluation of all answers</Link>.</p>
    </>
  )
}
