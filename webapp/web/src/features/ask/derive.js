// Pure helpers: everything the result page shows is read from the replay response, nothing is computed
// that the API or the saved labels do not already say (rank lookups and counts only).
export const fmtMs = (ms) => (ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`)
export const nf = (v) => Number(v ?? 0).toLocaleString()
export const secText = (s) => s.replace(/>/g, ' › ')
export const yn = (v) => (v === 'Y' ? ['Yes', 'good'] : v === 'N' ? ['No', 'bad'] : ['–', 'na'])

export function derive(d) {
  const answer = d.answer
  const refused = !!answer.refused
  const cited = answer.cited_chunk_ids || []
  const byId = Object.fromEntries(d.retrieved.map((r) => [r.chunk_id, r]))
  const facts = d.gold?.required_facts || []
  const expectRefuse = d.gold?.category === 'no_answer'
  // A required fact counts as found when a retrieved chunk comes from the same source and section
  // (or a sub-section of it). The API marks the chunks themselves with is_gold.
  const factRank = (f) => {
    const hits = d.retrieved.filter((r) => r.source === f.source
      && (r.section === f.section || r.section.startsWith(`${f.section}>`) || f.section.startsWith(`${r.section}>`)))
    return hits.length ? Math.min(...hits.map((r) => r.rank)) : null
  }
  const scores = d.retrieved.map((r) => r.score)
  return {
    refused, cited, byId, facts, expectRefuse,
    behaveOk: refused === expectRefuse,
    allValid: cited.every((c) => byId[c]),
    n: d.retrieved.length,
    goldRanks: d.retrieved.filter((r) => r.is_gold).map((r) => r.rank),
    factRank,
    factHits: facts.filter((f) => factRank(f) !== null).length,
    maxScore: Math.max(...scores),
    minScore: Math.min(...scores),
    totalMs: (d.timings?.retrieval_ms ?? 0) + (d.timings?.generation_ms ?? 0),
  }
}

// Design preview only: strip everything that comes from the golden set or human labels, keep what a live question would have.
export const asNewQuestion = (d) => ({
  ...d, gold: null, label: null,
  judge: d.judge ? { ...d.judge, correct: null } : d.judge,
  retrieved: d.retrieved.map((r) => ({ ...r, is_gold: false })),
})
