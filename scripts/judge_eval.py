"""Run the LLM judges over the labelled sheet and cache the outputs (stage 2, day 4).

Usage:
    python -m scripts.judge_eval --judge_model <model id>                 # dev split, all rows
    python -m scripts.judge_eval --judge_model <model id> --limit 1       # smoke test: 1 retrieved row, both judges
    python -m scripts.judge_eval --judge_model <model id> --dry_run       # build calls only, no API
    python -m scripts.judge_eval --judge_model <model id> --split test --final   # test split: final prompt only

This script only produces judge outputs. Agreement with the human labels is computed from the
cache by the metrics code.
"""
import argparse
import csv
import re
from pathlib import Path

from src.core.paths import JUDGE_DIR, LABELS_DIR, RUNS_PATH
from src.evaluation.judge_scoring import build_calls, run_calls
from src.storage.vector_store import ChromaStore
from src.utils.run_logger import load_latest_records
from src.wiring import build_llm

SHEET_PATH = LABELS_DIR / "label_sheet_labeled.csv"


def load_sheet(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def default_out_path(split: str, judge_model: str, prompt_version: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", judge_model)
    return JUDGE_DIR / f"judge_{split}_{safe}_{prompt_version}.jsonl"


def main():
    ap = argparse.ArgumentParser(description="Run the correct/faithful judges over the labelled sheet.")
    ap.add_argument("--judge_model", required=True)
    ap.add_argument("--prompt_version", default="v1", help="Judge prompt files judge_correct_<v>.md / judge_faithful_<v>.md.")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="Required for --split test: confirms the prompts are final.")
    ap.add_argument("--limit", type=int, default=None, help="Only the first N rows (retrieved rows first).")
    ap.add_argument("--sheet", type=Path, default=SHEET_PATH)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--dry_run", action="store_true")
    args = ap.parse_args()

    if args.split == "test" and not args.final:
        raise SystemExit("The test split is looked at once, with the final prompts. Add --final to confirm.")

    rows = [r for r in load_sheet(args.sheet) if r["split"] == args.split]
    rows.sort(key=lambda r: (r["mode"] != "retrieved", r["sample_id"]))  # retrieved first: --limit 1 exercises both judges
    if args.limit:
        rows = rows[:args.limit]

    records, chunk_lookups = {}, {}
    for run_id in {r["run_id"] for r in rows}:
        records[run_id] = load_latest_records(RUNS_PATH, run_id, success_only=True)
        config = next(iter(records[run_id].values()))["config"]
        if config["context_mode"] == "retrieved":
            store = ChromaStore(chunk_size=config["chunk_size"])
            chunk_lookups[run_id] = {c.chunk_id: c for c in store.get_all()}

    calls = build_calls(rows, records, chunk_lookups)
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
