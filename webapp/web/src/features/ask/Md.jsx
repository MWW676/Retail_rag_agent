// Chunk text is markdown from the knowledge base; only **bold** is rendered, the rest stays plain text.
export default function Md({ text }) {
  return text.split(/(\*\*.+?\*\*)/g).map((part, i) =>
    part.startsWith('**') && part.endsWith('**') && part.length > 4 ? <b key={i}>{part.slice(2, -2)}</b> : part)
}
