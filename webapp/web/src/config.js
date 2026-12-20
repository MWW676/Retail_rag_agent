// The saved run this page replays: an eval-grade run in "retrieved" mode (matched by id prefix).
export const DEMO_RUN_PREFIX = 'ad3401cb'

// One-click example questions. Each is a golden-set question (dev split) with a saved SUCCESS record
// in the run above. Typing any other golden-set question also works; the label is only a short name.
export const SAMPLES = [
  { golden_id: 'g006', label: 'Can I cancel a shipped order?' },
  { golden_id: 'g005', label: 'Do you offer gift wrapping?' },
  { golden_id: 'g042', label: 'Cancel now, or confirm first?' },
]
