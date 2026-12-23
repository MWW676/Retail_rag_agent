import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { liveStatus } from '../api/client.js'

// Pages that are planned but not built yet are shown dimmed and are not links.

export default function Layout() {
  const [live, setLive] = useState(false) // true when GEMINI_API_KEY is set: new questions can be asked live
  useEffect(() => { liveStatus().then((s) => setLive(!!s.live_available)).catch(() => {}) }, [])
  return (
    <div className="page">
      <div className="wrap">
        <header className="top">
          <Link to="/" className="brand" aria-label="Retail Support RAG home">
            <svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M6 11h16v8a7 7 0 0 1-7 7h-2a7 7 0 0 1-7-7z" /><path d="M22 13h2a3 3 0 0 1 0 6h-2" /><path d="M11 4v3M16 4v3" />
            </svg>
            <span>Retail Support RAG</span>
          </Link>
          <nav className="topnav">
            <NavLink to="/" end className={({ isActive }) => (isActive ? 'active' : '')}>Ask</NavLink>
            <NavLink to="/library" className={({ isActive }) => (isActive ? 'active' : '')}>Library</NavLink>
            <NavLink to="/pipeline" className={({ isActive }) => (isActive ? 'active' : '')}>Pipeline</NavLink>
            <NavLink to="/evaluation" className={({ isActive }) => (isActive ? 'active' : '')}>Evaluation</NavLink>
            <span className="soon" title="Next page">Experiments</span>
          </nav>
          <div className="badge"><i />{live ? 'LIVE + REPLAY' : 'REPLAY ONLY'}</div>
        </header>
        <main><Outlet /></main>
        <div style={{ height: 40 }} />
      </div>
    </div>
  )
}
