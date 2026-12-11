"""Write the inputs for the RAGAS comparison to data/eval/ragas/ (stage 2, day 7, optional).

Usage (project environment; no model call):
    python -m scripts.ragas_export --arm faithful --split dev       # injected + original answers, faithful
    python -m scripts.ragas_export --arm correct --split dev        # labelled-sheet answers, correctness
    add --ours: same rows plus "our_prompt" (our judge prompt, correct v2 / faithful v3, rendered, without the JSON-format
    part) -> ragas_inputs_ours_<arm>_<split>.jsonl, for ragas_compare.py --prompt ours

scripts/ragas_compare.py reads these files in a separate environment that has ragas installed.
"""
import argparse
import json

from src.core.paths import RAGAS_DIR, RUNS_PATH
from src.evaluation.injection import build_injection_calls
from src.evaluation.judge_scoring import build_calls
from src.evaluation.ragas_inputs import OURS_VERSIONS, correct_row, faithful_row, our_prompt
from src.storage.vector_store import ChromaStore
from src.utils.run_logger import load_latest_records
from scripts.injection_eval import load_injected
from scripts.judge_eval import SHEET_PATH, load_sheet


def _records_and_chunks(run_ids: set[str]):
    records, lookups = {}, {}
    for run_id in run_ids:
        records[run_id] = load_latest_records(RUNS_PATH, run_id, success_only=True)
        config = next(iter(records[run_id].values()))["config"]
        if config["context_mode"] == "retrieved":
            lookups[run_id] = {c.chunk_id: c for c in ChromaStore(chunk_size=config["chunk_size"]).get_all()}
    return records, lookups


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", choices=["faithful", "correct"], required=True)
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--ours", action="store_true", help="Also write our rendered judge prompt into each row.")
    args = ap.parse_args()

    sheet = load_sheet(SHEET_PATH)
    by_id = {r["sample_id"]: r for r in sheet}
    if args.arm == "faithful":
        injected = load_injected(args.split)
        records, lookups = _records_and_chunks({by_id[r["sample_id"]]["run_id"] for r in injected})
        calls = build_injection_calls(injected, sheet, records, lookups)
        rows = [faithful_row(c) for c in calls]
    else:
        split_rows = [r for r in sheet if r["split"] == args.split]
        records, lookups = _records_and_chunks({r["run_id"] for r in split_rows})
        calls = [c for c in build_calls(split_rows, records, lookups) if c["judge"] == "correct"]
        rows = [correct_row(c, by_id[c["sample_id"]]["category"]) for c in calls]

    if args.ours:
        for row, call in zip(rows, calls):
            row["our_prompt"] = our_prompt(args.arm, call)
            row["our_prompt_version"] = OURS_VERSIONS[args.arm]
    RAGAS_DIR.mkdir(parents=True, exist_ok=True)
    out = RAGAS_DIR / f"ragas_inputs_{'ours_' if args.ours else ''}{args.arm}_{args.split}.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    extra = f", {sum(r['guidance_reference'] for r in rows)} with a grading-instruction reference" if args.arm == "correct" else ""
    print(f"{len(rows)} rows -> {out}{extra}")


if __name__ == "__main__":
    main()
