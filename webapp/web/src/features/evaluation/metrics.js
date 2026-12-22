// Metrics are read from the run's own results, never listed by hand: whatever keys a run reports get a card.
// Known names get a proper title and a one-line meaning; an unknown name still shows, under its own key.
import { pct } from './ui.jsx'

const FAMILY = /^(hit|coverage)@(\d+)$/

export function describeMetric(key) {
  const m = key.match(FAMILY)
  if (m) {
    const k = Number(m[2])
    return m[1] === 'hit'
      ? { label: `Hit@${k}`, desc: k === 1 ? 'A required section is the top result' : `A required section is in the top ${k}` }
      : { label: `Coverage@${k}`, desc: `Share of each question's required sections found in the top ${k}, averaged` }
  }
  if (key === 'mrr') return { label: 'MRR', desc: 'How high the first right section ranks: 1 = top, 0.5 = second' }
  return { label: key, desc: '' }
}

export const formatMetric = (key, v) => {
  if (typeof v !== 'number') return v == null ? '–' : String(v)
  return FAMILY.test(key) ? pct(v) : v.toFixed(3)
}

// hit@ by k, then coverage@ by k, then everything else in the order the run gave it.
export function orderKeys(keys) {
  const rank = (key) => {
    const m = key.match(FAMILY)
    return m ? [m[1] === 'hit' ? 0 : 1, Number(m[2])] : [2, 0]
  }
  return [...keys].sort((a, b) => { const x = rank(a); const y = rank(b); return x[0] - y[0] || x[1] - y[1] })
}

// Required sections of one question found in the top k (a section counts once, however many facts it carries).
const foundAt = (q, k) => new Set(q.required.filter((r) => r.rank != null && r.rank <= k).map((r) => `${r.source}|${r.section}`)).size

// The "x of y" under a number, from the per-question rows and details of the questions in scope. Undefined when the
// run does not carry what is needed, so no fraction is shown rather than a wrong one.
export function fractionFor(key, rows, details) {
  const m = key.match(FAMILY)
  if (m && m[1] === 'hit') {
    return rows.length && key in rows[0] ? `${rows.filter((x) => x[key]).length} of ${rows.length} questions` : undefined
  }
  if (m) {
    if (!details.length) return undefined
    const k = Number(m[2])
    const total = details.reduce((a, q) => a + q.n_sections, 0)
    return `${details.reduce((a, q) => a + foundAt(q, k), 0)} of ${total} required sections found`
  }
  if (key === 'mrr' && rows.length) return `average over ${rows.length} questions`
  return undefined
}

// The k-indexed families, drawn as one trend each (x = k); every other metric stays a card.
export const FAMILIES = {
  hit: { label: 'Hit@k', desc: 'Share of questions with a required section in the top k' },
  coverage: { label: 'Coverage@k', desc: "Share of each question's required sections found in the top k, averaged" },
}

export function splitFamilies(stats) {
  const out = { hit: [], coverage: [], rest: [] }
  Object.keys(stats).filter((key) => key !== 'n' && typeof stats[key] === 'number').forEach((key) => {
    const m = key.match(FAMILY)
    if (m) out[m[1]].push({ k: Number(m[2]), key })
    else out.rest.push(key)
  })
  out.hit.sort((a, b) => a.k - b.k)
  out.coverage.sort((a, b) => a.k - b.k)
  return out
}
