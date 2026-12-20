"""LEGACY: built the first 79-row labelling sheet for judge calibration (stage 2, step 5). Labels now live in
data/eval/labels/labels.jsonl (see scripts/judge/labels_csv.py, which exports unlabelled records and imports labels).
Kept as the record of how the first sample was drawn; do not run it over the label store.

Rows:
  - every SUCCESS answer of the retrieved run  -> label faithful + correct
  - a stratified sample of the full_kb run      -> label correct only
Rows are shuffled with a fixed seed so the two modes of the same question are
not next to each other. Each row is assigned to a dev or test split.

Usage:
    python -m scripts.judge.make_label_sheet --retrieved_run <run_id> --full_kb_run <run_id>
Refuses to overwrite an existing sheet (it may contain your labels) unless --force.
"""
import csv
import random
import argparse
from pathlib import Path
from collections import defaultdict

from src.core.paths import LABELS_DIR, RUNS_PATH
from src.evaluation.golden_set_loader import golden_set_loader
from src.storage.vector_store import ChromaStore
from src.utils.run_logger import load_latest_records
# Riskiest categories first: the full_kb sample is filled round-robin in this order.
CATEGORY_ORDER = ["stale_conflict", "false_premise", "no_answer", "prompt_injection",
                  "multi_chunk", "paraphrase", "direct"]
FIELDS = ["sample_id", "question", "reference_answer", "required_facts", "model_answer",
          "retrieved_context", "faithful", "correct", "note",
          "split", "mode", "category", "golden_id", "run_id"]


def pick_stratified(ids_by_cat: dict[str, list[str]], n: int, rng: random.Random) -> list[str]:
    pools = {c: rng.sample(v, len(v)) for c, v in ids_by_cat.items()}
    picked = []
    while len(picked) < n and any(pools.values()):
        for cat in CATEGORY_ORDER:
            if pools.get(cat) and len(picked) < n:
                picked.append(pools[cat].pop())
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--retrieved_run", required=True)
    ap.add_argument("--full_kb_run", required=True)
    ap.add_argument("--n_full_kb", type=int, default=30)
    ap.add_argument("--dev_ratio", type=float, default=0.4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=LABELS_DIR / "label_sheet.csv")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.out.exists() and not args.force:
        raise SystemExit(f"{args.out} exists and may contain your labels. Use --force to overwrite.")

    rng = random.Random(args.seed)
    golden = {g.id: g for g in golden_set_loader()}
    chunk_text = {c.chunk_id: c.text for c in ChromaStore(chunk_size=500).get_all()}

    ret = load_latest_records(RUNS_PATH, args.retrieved_run, success_only=True)
    full = load_latest_records(RUNS_PATH, args.full_kb_run, success_only=True)

    by_cat = defaultdict(list)
    for gid in full:
        by_cat[golden[gid].category].append(gid)
    full_ids = pick_stratified(by_cat, args.n_full_kb, rng)

    plan = [("retrieved", args.retrieved_run, gid, ret[gid]) for gid in ret] + \
           [("full_kb", args.full_kb_run, gid, full[gid]) for gid in full_ids]

    rows = []
    for mode, run_id, gid, rec in plan:
        g = golden[gid]
        if mode == "retrieved":
            ctx = "\n\n".join(f"[{cid}]\n{chunk_text.get(cid, '(chunk text not found)')}"
                              for cid, _ in rec["retrieved"])
            faithful = ""
        else:
            ctx = "(full knowledge base, not labelled for faithfulness)"
            faithful = "N/A"
        rows.append({
            "question": g.question,
            "reference_answer": g.reference_answer,
            "required_facts": "\n".join(f"- {rf.fact}" for rf in g.required_facts) or "(none: no_answer item)",
            "model_answer": rec["answer"],
            "retrieved_context": ctx,
            "faithful": faithful, "correct": "", "note": "",
            "mode": mode, "category": g.category, "golden_id": gid, "run_id": run_id,
        })

    # dev/test split inside each mode, then shuffle all rows
    for mode in ("retrieved", "full_kb"):
        idx = [i for i, r in enumerate(rows) if r["mode"] == mode]
        rng.shuffle(idx)
        n_dev = round(len(idx) * args.dev_ratio)
        for k, i in enumerate(idx):
            rows[i]["split"] = "dev" if k < n_dev else "test"
    rng.shuffle(rows)
    for n, r in enumerate(rows, 1):
        r["sample_id"] = f"s{n:03d}"

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    counts = defaultdict(int)
    for r in rows:
        counts[(r["mode"], r["split"])] += 1
    print(f"Wrote {len(rows)} rows to {args.out}")
    print(dict(counts))
    print("category counts:", dict(sorted(defaultdict(int, {c: sum(1 for r in rows if r['category'] == c) for c in CATEGORY_ORDER}).items())))


if __name__ == "__main__":
    main()
