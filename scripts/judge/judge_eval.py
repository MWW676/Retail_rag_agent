"""Run the LLM judges over the labelled samples (data/eval/labels/labels.jsonl) and cache the outputs (stage 2, day 4).

Usage:
    python -m scripts.judge.judge_eval --judge_model <model id>                 # dev split, all rows
    python -m scripts.judge.judge_eval --judge_model <model id> --limit 1       # smoke test: 1 retrieved row, both judges
    python -m scripts.judge.judge_eval --judge_model <model id> --dry_run       # build calls only, no API
    python -m scripts.judge.judge_eval --judge_model <model id> --split test --final   # test split: final prompt only

This script only produces judge outputs. Agreement with the human labels is computed from the
cache by the metrics code.
"""
import argparse
import re
from pathlib import Path

from src.core.paths import JUDGE_DIR
from src.evaluation.judge_scoring import build_calls, run_calls
from src.evaluation.label_store import chunk_lookups_for, load_label_rows
from src.wiring import build_llm


def default_out_path(split: str, judge_model: str, prompt_version: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", judge_model)
    return JUDGE_DIR / f"judge_{split}_{safe}_{prompt_version}.jsonl"


def main():
    ap = argparse.ArgumentParser(description="Run the correct/faithful judges over the labelled samples.")
    ap.add_argument("--judge_model", required=True)
    ap.add_argument("--prompt_version", default="v1", help="Judge prompt files judge_correct_<v>.md / judge_faithful_<v>.md.")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="Required for --split test: confirms the prompts are final.")
    ap.add_argument("--limit", type=int, default=None, help="Only the first N rows (retrieved rows first).")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--dry_run", action="store_true")
    args = ap.parse_args()

    if args.split == "test" and not args.final:
        raise SystemExit("The test split is looked at once, with the final prompts. Add --final to confirm.")

    rows = [r for r in load_label_rows() if r["split"] == args.split]
    rows.sort(key=lambda r: (r["mode"] != "retrieved", r["sample_id"]))  # retrieved first: --limit 1 exercises both judges
    if args.limit:
        rows = rows[:args.limit]

    chunk_lookups = chunk_lookups_for(rows)

    calls = build_calls(rows, chunk_lookups)
    out_path = args.out or default_out_path(args.split, args.judge_model, args.prompt_version)
    n_by_judge = {j: sum(1 for c in calls if c["judge"] == j) for j in ("correct", "faithful")}
    print(f"split={args.split}: {len(rows)} rows -> {len(calls)} judge calls {n_by_judge}; cache: {out_path}")
    if args.dry_run:
        return

    llm = build_llm(args.judge_model)
    written = run_calls(calls, llm, out_path, args.judge_model, args.prompt_version)
    errors = [r for r in written if r["status"] != "SUCCESS"]
    print(f"\nDone: {len(written) - len(errors)} SUCCESS, {len(errors)} ERROR in this run.")
    for r in errors:
        print(f"  {r['sample_id']} {r['judge']}: {r['error_type']} {r['error']}")
    if errors:
        print("Re-run the same command to retry only the failed calls.")


if __name__ == "__main__":
    main()
