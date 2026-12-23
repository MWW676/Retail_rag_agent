import { MODULES } from './design.js'

// Line icons on a 40 x 40 grid. Data is drawn as the thing it is; modules get a tool.
const ICONS = {
  docs: <><path d="M13 5h13l7 7v19H13z" /><path d="M26 5v7h7" /><path d="M9 10v25h20" /><path d="M18 19h10M18 25h10" /></>,
  index: <><ellipse cx="20" cy="9" rx="13" ry="4.5" /><path d="M7 9v21c0 2.5 5.8 4.5 13 4.5S33 32.500 33 30V9" /><path d="M7 19.500c0 2.500 5.800 4.500 13 4.500s13-2 13-4.500" /></>,
  prompts: <><path d="M8 6h24v28H8z" /><path d="M14 14l4 4-4 4M21 23h6" /></>,
  question: <><path d="M6 8h28v20H18l-7 7v-7H6z" /><path d="M16.500 15a3.600 3.600 0 1 1 5 3.300c-1 .5-1.500 1-1.500 2.200M20 24v.1" /></>,
  log: <><path d="M7 7h26v26H7z" /><path d="M12 14h3M19 14h9M12 20h3M19 20h9M12 26h3M19 26h6" /></>,
  golden: <><path d="M20 5l4.600 9.400 10.400 1.500-7.500 7.300 1.800 10.300L20 28.600l-9.300 4.900 1.800-10.300L5 15.900l10.400-1.500z" /></>,
  ingestion: <><path d="M6 8h12v7H6zM6 21h12v11H6z" /><path d="M24 8h10v7H24zM24 19h10v5H24zM24 28h10v5H24z" /></>,
  retrieval: <><circle cx="17" cy="17" r="10" /><path d="M24.500 24.500L34 34" /><path d="M13 17h8M17 13v8" /></>,
  generation: <><path d="M20 5l3.600 10.400L34 19l-10.400 3.600L20 33l-3.600-10.400L6 19l10.400-3.600z" /></>,
  evaluation: <><path d="M6 28a14 14 0 1 1 28 0" /><path d="M20 28l7-9M6 33h28" /></>,
}
export const Icon = ({ name, x = 0, y = 0, size = 40 }) => <svg x={x} y={y} width={size} height={size} viewBox="0 0 40 40" className="pi" aria-hidden="true">{ICONS[name]}</svg>

const C = [230, 505, 790, 1070]
const Y = [64, 196, 328]
const DATA = [
  ['docs', 0, 0, 'Documents'], ['index', 2, 0, 'Vector index'], ['prompts', 3, 0, 'Prompts'],
  ['question', 0, 1, 'Question'], ['golden', 1, 2, 'Golden set'], ['log', 3, 2, 'Run log'],
]
const MODS = [['ingestion', 1, 0], ['retrieval', 2, 1], ['generation', 3, 1], ['evaluation', 2, 2]]
const HW = 100 // half width of a node
const HH = 37
// Edges, with the module each one feeds or leaves: those of the open module move.
const EDGES = [
  [`M${C[0] + HW} ${Y[0]}H${C[1] - HW - 8}`, ['ingestion']], [`M${C[1] + HW} ${Y[0]}H${C[2] - HW - 8}`, ['ingestion']],
  [`M${C[0] + HW} ${Y[1]}H${C[2] - HW - 8}`, ['retrieval']], [`M${C[2]} ${Y[0] + HH}V${Y[1] - HH - 8}`, ['retrieval']],
  [`M${C[2] + HW} ${Y[1]}H${C[3] - HW - 8}`, ['retrieval', 'generation']], [`M${C[3]} ${Y[0] + HH}V${Y[1] - HH - 8}`, ['generation']],
  [`M${C[3]} ${Y[1] + HH}V${Y[2] - HH - 8}`, ['generation']], [`M${C[3] - HW} ${Y[2]}H${C[2] + HW + 8}`, ['evaluation']],
  [`M${C[1] + HW} ${Y[2]}H${C[2] - HW - 8}`, ['evaluation']],
]
const LANES = [['BUILD', 'when documents', 'change'], ['ASK', 'for every', 'question'], ['MEASURE', 'for every', 'run']]

export default function Architecture({ open, onOpen, facts }) {
  return (
    <div className="arch-wrap">
      <svg className="arch" viewBox="0 0 1200 424" role="group" aria-label="Architecture: documents are ingested into a vector index; a question goes through retrieval and generation; every answer is logged and evaluated against the golden set">
        <defs>
          <marker id="ah" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1L8 5L1 9" fill="none" stroke="context-stroke" strokeWidth="1.600" strokeLinecap="round" /></marker>
        </defs>
        {LANES.map(([name, a, b], i) => (
          <g key={name}>
            <rect className="lane" x="0" y={Y[i] - 56} width="1200" height="112" rx="18" />
            <text className="lane-t" x="24" y={Y[i] - 26}>{name}</text>
            <text className="lane-s" x="24" y={Y[i] - 5}>{a}</text><text className="lane-s" x="24" y={Y[i] + 12}>{b}</text>
          </g>
        ))}
        {EDGES.map(([d, mods]) => <path key={d} d={d} className={`edge ${mods.includes(open) ? `on m-${open}` : ''}`} markerEnd="url(#ah)" />)}
        <path className="edge back" d={`M${C[2]} ${Y[2] + HH}V408H10V${Y[0] + 46}H${C[0]}V${Y[0] + 32}`} markerEnd="url(#ah)" />
        <g className="back-l"><rect x="330" y="396" width="300" height="24" rx="12" /><text x="480" y="412.500" textAnchor="middle">Scores decide what to change next</text></g>
        {DATA.map(([key, c, r, title]) => (
          <g key={key} className="dnode">
            <Icon name={key} x={C[c] - 78} y={Y[r] - 22} size={44} />
            <text className="nt" x={C[c] - 22} y={Y[r] - 3}>{title}</text><text className="ns" x={C[c] - 22} y={Y[r] + 17}>{facts[key]}</text>
          </g>
        ))}
        {MODS.map(([key, c, r]) => (
          <g key={key} className={`mnode m-${key} ${open === key ? 'on' : ''}`} role="button" tabIndex={0} aria-pressed={open === key} aria-label={`${MODULES[key].title}: ${MODULES[key].what}`}
            onClick={() => onOpen(key)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(key) } }}>
            <rect x={C[c] - HW} y={Y[r] - HH} width={HW * 2} height={HH * 2} rx="16" />
            <Icon name={key} x={C[c] - 86} y={Y[r] - 20} />
            <text className="nt" x={C[c] - 34} y={Y[r] - 3}>{MODULES[key].title}</text><text className="ns" x={C[c] - 34} y={Y[r] + 17}>{MODULES[key].sub}</text>
          </g>
        ))}
      </svg>
    </div>
  )
}
