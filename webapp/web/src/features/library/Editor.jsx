import { useEffect, useState } from 'react'
import { Diff, MdView } from './ui.jsx'

// Edit mode: write, then review the change before it is saved as a new version.
// `parts` is what is edited: [{ key, label, text }]. `check(texts)` returns { errors, warnings }; `save(texts, note)` resolves
// when stored. `preview` shows rendered markdown next to the text (documents), prompts are edited as plain text.
export default function Editor({ heading, saveLabel, parts, preview, isNew, check, save, onDirty, onExit }) {
  const [texts, setTexts] = useState(() => Object.fromEntries(parts.map((p) => [p.key, p.text])))
  const [note, setNote] = useState('')
  const [review, setReview] = useState(null) // the check result while reviewing
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const changed = parts.some((p) => texts[p.key] !== p.text)
  useEffect(() => { onDirty(changed); return () => onDirty(false) }, [changed, onDirty])

  const run = async (fn) => {
    setBusy(true)
    setErr('')
    try { await fn() } catch (e) { setErr(e.message); setBusy(false) }
  }
  const toReview = () => run(async () => {
    const r = await check(texts)
    setBusy(false)
    if (r.errors.length) setErr(r.errors.join(' '))
    else setReview(r)
  })

  return (
    <div className="ed">
      <div className="ed-head">
        <h4>{heading}</h4>
        <span className="chip miss">{review ? 'REVIEW' : 'EDITING'}</span>
      </div>
      {!review && parts.map((p) => (
        <div key={p.key} className={preview ? 'ed-split' : ''}>
          <label className="ed-part">
            <span className="mlabel">{p.label}</span>
            <textarea className="ed-text" spellCheck={preview} value={texts[p.key]} onChange={(e) => setTexts({ ...texts, [p.key]: e.target.value })}
              rows={Math.min(30, Math.max(preview ? 18 : 8, texts[p.key].split('\n').length + 1))} />
          </label>
          {preview && <div className="ed-part"><span className="mlabel">PREVIEW</span><div className="ed-prev"><MdView text={texts[p.key]} /></div></div>}
        </div>
      ))}
      {review && (
        <>
          {review.warnings.length > 0 && <ul className="ed-warn">{review.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
          {parts.map((p) => (
            <div key={p.key} className="ed-part">
              <span className="mlabel">{isNew ? p.label : `CHANGES${parts.length > 1 ? ` · ${p.label}` : ''}`}</span>
              {isNew ? <div className="ed-prev"><MdView text={texts[p.key]} /></div> : <Diff before={p.text} after={texts[p.key]} />}
            </div>
          ))}
          <label className="ed-part">
            <span className="mlabel">WHAT CHANGED AND WHY (OPTIONAL)</span>
            <input className="wb-note" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Shown in the version history" />
          </label>
        </>
      )}
      {err && <p className="ed-err" role="alert">{err}</p>}
      <div className="ed-act">
        {review
          ? <><button type="button" className="btn-s" disabled={busy} onClick={() => { setReview(null); setErr('') }}>Back to editing</button>
            <button type="button" className="btn-m" disabled={busy} onClick={() => run(() => save(texts, note))}>{saveLabel}</button></>
          : <><button type="button" className="btn-s" onClick={onExit}>Cancel</button>
            <button type="button" className="btn-m" disabled={busy || !changed} onClick={toReview}>Review changes</button></>}
      </div>
    </div>
  )
}
