import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import Docs from './Docs.jsx'
import Prompts from './Prompts.jsx'
import { Dialog } from './ui.jsx'

// What the assistant works from: the knowledge base and the prompts. Read, add, edit, delete, and look back at any version.
// Saving always adds a version; nothing on this page changes what the assistant uses now.
export default function LibraryPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'prompts' ? 'prompts' : 'docs'
  const dirty = useRef(false) // unsaved text in the editor
  const onDirty = useCallback((x) => { dirty.current = x }, [])
  const [leave, setLeave] = useState(null) // what to do once the user agrees to lose the text

  const guard = useCallback((fn) => { if (dirty.current) setLeave(() => fn); else fn() }, [])
  useEffect(() => {
    const unload = (e) => { if (dirty.current) e.preventDefault() }
    // Links of the top bar leave this page without asking it, so catch them before the router does.
    const click = (e) => {
      const a = e.target.closest?.('a[href]')
      if (a && dirty.current && !window.confirm('Leave this page? Your unsaved changes will be lost.')) { e.preventDefault(); e.stopPropagation() }
    }
    window.addEventListener('beforeunload', unload)
    document.addEventListener('click', click, true)
    return () => { window.removeEventListener('beforeunload', unload); document.removeEventListener('click', click, true) }
  }, [])

  return (
    <section className="stack lib">
      <div className="jbar ltabs">
        <div className="jtabs" role="tablist" aria-label="Library">
          {[['docs', 'Knowledge base'], ['prompts', 'Prompts']].map(([k, text]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} className={tab === k ? 'on' : ''} onClick={() => tab !== k && guard(() => setParams(k === 'docs' ? {} : { tab: k }))}>{text}</button>
          ))}
        </div>
        <span className="dim ltip">Saving adds a version. The assistant keeps using the version marked in use.</span>
      </div>
      {tab === 'docs'
        ? <Docs picked={params.get('doc')} onPick={(doc) => setParams({ doc })} guard={guard} onDirty={onDirty} />
        : <Prompts kind={['correct', 'faithful'].includes(params.get('kind')) ? params.get('kind') : 'assistant'} onKind={(kind) => setParams({ tab: 'prompts', kind })} guard={guard} onDirty={onDirty} />}
      {leave && (
        <Dialog title="Discard your changes?" confirm="Discard" tone="danger" onClose={() => setLeave(null)} onConfirm={() => { dirty.current = false; const go = leave; setLeave(null); go() }}>
          <p>The text you are editing is not saved.</p>
        </Dialog>
      )}
    </section>
  )
}
