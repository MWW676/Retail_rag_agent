import { yn, secText } from './derive.js'

// One block of evidence: a small label and what belongs to it. The gap between blocks is wider than the gap inside one.
function Sec({ title, meta, children }) {
  return (
    <div className="msec">
      <h4>{title}{meta && <span>{meta}</span>}</h4>
      {children}
    </div>
  )
}

function Human({ v }) {
  return <Sec title="HUMAN LABEL"><p><b className={yn(v)[1]}>{v ? yn(v)[0] : 'Not labelled'}</b></p></Sec>
}

function JudgeRow({ j, model }) {
  if (!j) return null
  const [label, cls] = yn(j.verdict)
  return (
    <Sec title="LLM JUDGE" meta={`${model} · prompt ${j.prompt}`}>
      <p><b className={cls}>{label}</b></p>
      <p className="why">{j.reason}</p>
    </Sec>
  )
}

function buildMetrics(d, m) {
  const lab = d.label || {}
  const J = d.judge || {}
  const { refused, cited, facts, n } = m
  const noFacts = !facts.length
  const hitRank = m.goldRanks.length ? Math.min(...m.goldRanks) : null
  const expect = m.expectRefuse ? 'a refusal' : 'an answer'
  const inGolden = !!d.gold
  const humanF = lab.faithful
  const faithV = humanF || J.faithful?.verdict
  const judging = d.judge_state === 'running'
  return [
    {
      key: 'behaviour', label: 'RESPONSE',
      group: 'any',
      value: refused ? 'Refused' : 'Answered', cls: !inGolden || m.behaveOk ? (refused ? 'amber' : 'cy') : 'bad',
      sub: !inGolden ? 'nothing in the golden set to compare with'
        : m.behaveOk ? `matches the golden set, which expects ${expect}` : `golden set expects ${expect}`,
      body: (
        <>
          <Sec title="WHAT THE ASSISTANT DID"><p>{refused ? 'It refused to answer and cited no chunk.' : `It answered and cited ${cited.length} chunk${cited.length === 1 ? '' : 's'}.`}</p></Sec>
          <Sec title="WHAT THE GOLDEN SET EXPECTS">
          {inGolden ? (
            <p>
              {m.expectRefuse ? 'A refusal: the knowledge base does not cover this question.' : 'An answer built from the knowledge base.'}{' '}
              <span className={`chip ${m.behaveOk ? 'ok' : 'bad'}`}>{m.behaveOk ? 'MATCH' : 'MISMATCH'}</span>
            </p>
          ) : <p className="dim">Not in the golden set, so there is no expected behaviour to compare with.</p>}
          </Sec>
        </>
      ),
    },
    {
      key: 'citations', label: 'CITATIONS', group: 'any',
      value: cited.length ? (m.allValid ? 'Valid' : 'Invalid') : 'None', cls: cited.length ? (m.allValid ? 'good' : 'bad') : 'na',
      sub: cited.length ? `${cited.length} cited · ${m.allValid ? 'all in the retrieved set' : 'some not retrieved'}` : 'nothing to validate',
      body: cited.length ? (
        <Sec title="CITED CHUNKS">
          {cited.map((c) => {
            const r = m.byId[c]
            return r ? (
              <div className="row" key={c}>
                <div className="rk">{r.rank}</div>
                <div className="tx"><div className="src">{r.source}</div><div>{secText(r.section)}</div></div>
                <span className="chip ok">IN TOP {n}</span>
              </div>
            ) : (
              <div className="row" key={c}>
                <div className="rk no">?</div>
                <div className="tx"><div className="src">{c}</div></div>
                <span className="chip bad">NOT RETRIEVED</span>
              </div>
            )
          })}
        </Sec>
      ) : <p>No chunk cited.</p>,
    },
    {
      key: 'gold', label: 'GOLD EVIDENCE', group: 'golden',
      value: !inGolden || noFacts ? 'n/a' : hitRank ? `Hit @${hitRank}` : 'Miss', cls: !inGolden || noFacts ? 'na' : hitRank ? 'good' : 'amber',
      sub: !inGolden ? 'not in the golden set · needs required evidence'
        : noFacts ? 'no fact required' : `${m.factHits} of ${facts.length} required source${facts.length === 1 ? '' : 's'} in the top ${n}`,
      body: !inGolden ? <p className="dim">Hit rank needs the chunks that hold the required facts, which only golden-set questions have.</p>
        : noFacts ? <p>No fact required: the right behaviour is to refuse.</p> : (
        <Sec title="CHUNKS WITH THE REQUIRED FACTS">
          {facts.map((f) => {
            const k = m.factRank(f)
            return (
              <div className="row" key={f.fact}>
                <div className={`rk ${k ? '' : 'no'}`}>{k ?? '–'}</div>
                <div className="tx"><div>{f.fact}</div><div className="src">{f.source} › {secText(f.section)}</div></div>
                <span className={`chip ${k ? 'ok' : 'miss'}`}>{k ? `HIT @${k}` : `NOT IN TOP ${n}`}</span>
              </div>
            )
          })}
        </Sec>
      ),
    },
    {
      key: 'faithful', label: 'FAITHFUL', group: 'any', value: faithV ? yn(faithV)[0] : judging ? 'Checking…' : d.judge_state === 'na' ? 'n/a' : '–', cls: yn(faithV)[1],
      sub: humanF ? 'human label · answer stays within the retrieved text'
        : d.judge_state === 'na' ? 'a refusal is not checked for faithfulness'
        : judging ? 'auto check · running' : d.judge_state === 'error' ? 'auto check failed' : 'auto check · not human-verified',
      body: (
        <>
          <Human v={humanF} />
          <JudgeRow j={J.faithful} model={J.model} />
        </>
      ),
    },
    {
      key: 'correct', label: 'CORRECT', group: 'golden',
      value: inGolden ? yn(lab.correct)[0] : 'n/a', cls: inGolden ? yn(lab.correct)[1] : 'na',
      sub: inGolden ? 'human label · matches the reference answer' : 'not in the golden set · needs a reference answer',
      body: !inGolden ? <p className="dim">Correctness is judged against a reference answer, which only golden-set questions have.</p> : (
        <>
          <Human v={lab.correct} />
          <Sec title="REFERENCE ANSWER">
          <p className="hl-ref">{(d.gold?.reference_answer || '').trim()}</p>
          {d.gold?.notes && <p className="note">{d.gold.notes}</p>}
          </Sec>
          {!!facts.length && (
            <Sec title="REQUIRED FACTS">
              <ul className="bul">{facts.map((f) => <li key={f.fact}>{f.fact}</li>)}</ul>
            </Sec>
          )}
          <JudgeRow j={J.correct} model={J.model} />
        </>
      ),
    },
  ]
}

const GROUPS = [
  { id: 'any', title: 'COMPUTED FOR ANY QUESTION' },
  { id: 'golden', title: 'NEEDS A GOLDEN-SET ENTRY' },
]

export default function Checks({ d, m, open, setOpen }) {
  const items = buildMetrics(d, m)
  return (
    <div className="card sticky">
      <div className="card-head"><h3>CHECKS</h3><span className="mono dim">click a check to see the evidence</span></div>
      {GROUPS.map((g) => (
        <div className="metrics" key={g.id}>
          <div className="mgroup">{g.title}</div>
          {items.filter((x) => x.group === g.id).map((x) => (
            <div key={x.key} className={`metric ${open === x.key ? 'open' : ''}`}>
              <button className="mhead" type="button" aria-expanded={open === x.key} onClick={() => setOpen(open === x.key ? null : x.key)}>
                <span className="mlabel">{x.label}</span>
                <span className={`mval ${x.cls}`}>{x.value}</span>
                <span className="msub">{x.sub}</span>
                <span className="chev">▼</span>
              </button>
              <div className="mbody">{x.body}</div>
            </div>
          ))}
          {g.id === 'golden' && !d.gold && (
            <div className="addgold">
              <button type="button" disabled title="Coming soon">＋ Add to golden set</button>
              <span>coming soon</span>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
