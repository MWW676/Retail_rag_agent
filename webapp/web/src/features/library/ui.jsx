import { useEffect, useMemo, useRef } from 'react'

export const day = (iso) => (iso ? new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : 'date unknown')

// A question the user has to answer before anything happens. Escape and the backdrop mean "no".
export function Dialog({ title, children, confirm, tone, busy, onConfirm, onClose }) {
  const ref = useRef(null)
  useEffect(() => { ref.current.showModal() }, [])
  return (
    <dialog ref={ref} className="dlg" aria-labelledby="dlg-title" onCancel={(e) => { e.preventDefault(); onClose() }}
      onMouseDown={(e) => { if (e.target === ref.current) onClose() }}>
      <div className="dlg-in">
        <h4 id="dlg-title">{title}</h4>
        <div className="dlg-body">{children}</div>
        <div className="dlg-act">
          <button type="button" className="btn-s" onClick={onClose}>Cancel</button>
          <button type="button" className={`btn-m ${tone || ''}`} disabled={busy} onClick={onConfirm}>{confirm}</button>
        </div>
      </div>
    </dialog>
  )
}

const inline = (text) => text.split(/(\*\*.+?\*\*|`[^`]+`)/g).map((s, i) => (
  s.startsWith('**') && s.length > 4 ? <b key={i}>{s.slice(2, -2)}</b> : s.startsWith('`') && s.length > 2 ? <code key={i}>{s.slice(1, -1)}</code> : s))

// The markdown the documents use: headings, bullet and numbered lists, bold, code, paragraphs. Anything else shows as typed.
export function MdView({ text }) {
  const out = []
  let list = null
  const close = () => { if (list) { const L = list.tag; out.push(<L key={out.length}>{list.items.map((x, i) => <li key={i} style={{ marginLeft: x.depth * 20 }}>{inline(x.text)}</li>)}</L>); list = null } }
  text.split('\n').forEach((line) => {
    const h = line.match(/^(#{1,4}) +(.*)$/)
    const li = line.match(/^(\s*)([-*]|\d+\.) +(.*)$/)
    if (li) {
      const tag = /\d/.test(li[2]) ? 'ol' : 'ul'
      if (list && list.tag !== tag) close()
      list = list || { tag, items: [] }
      list.items.push({ text: li[3], depth: Math.floor(li[1].length / 2) })
      return
    }
    close()
    if (h) { const H = `h${Math.min(h[1].length + 1, 5)}`; out.push(<H key={out.length}>{inline(h[2])}</H>) } else if (line.trim()) out.push(<p key={out.length}>{inline(line)}</p>)
  })
  close()
  return <div className="md">{out}</div>
}

// Line diff (longest common subsequence). The texts are a page long at most, so the simple table is fast enough.
export function diffLines(before, after) {
  const a = before.split('\n')
  const b = after.split('\n')
  const n = a.length
  const m = b.length
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1))
  for (let i = n - 1; i >= 0; i -= 1) for (let j = m - 1; j >= 0; j -= 1) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1])
  const out = []
  let i = 0
  let j = 0
  while (i < n || j < m) {
    if (i < n && j < m && a[i] === b[j]) { out.push([' ', a[i]]); i += 1; j += 1 } else if (i < n && (j === m || L[i + 1][j] >= L[i][j + 1])) { out.push(['-', a[i]]); i += 1 } else { out.push(['+', b[j]]); j += 1 }
  }
  return out
}

const CONTEXT = 2 // unchanged lines kept around a change
export function Diff({ before, after }) {
  const rows = useMemo(() => {
    const all = diffLines(before, after)
    const near = all.map((_, i) => all.slice(Math.max(0, i - CONTEXT), i + CONTEXT + 1).some(([k]) => k !== ' '))
    const out = []
    all.forEach((r, i) => { if (near[i]) out.push(r); else if (out.length === 0 || out[out.length - 1][0] !== '…') out.push(['…', '']) })
    return out
  }, [before, after])
  if (!rows.some(([k]) => k === '+' || k === '-')) return <p className="note">No difference.</p>
  return (
    <div className="diff" role="group" aria-label="Changes">
      {rows.map(([k, text], i) => (
        <div key={i} className={{ '+': 'add', '-': 'del', '…': 'gap' }[k] || ''}>
          <span aria-hidden="true">{k}</span><span>{k === '+' && <i className="sr">added: </i>}{k === '-' && <i className="sr">removed: </i>}{text || '\u00a0'}</span>
        </div>
      ))}
    </div>
  )
}
