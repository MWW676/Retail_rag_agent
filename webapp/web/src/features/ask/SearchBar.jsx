import { useState } from 'react'

export default function SearchBar({ initial = '', placeholder, disabled, onSubmit }) {
  const [text, setText] = useState(initial)
  return (
    <form className="search" onSubmit={(e) => { e.preventDefault(); if (text.trim()) onSubmit(text.trim()) }}>
      <input value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} autoComplete="off" />
      <button className="btn" type="submit" disabled={disabled}>Ask</button>
    </form>
  )
}
