"""Run the faithful judge over the injected answers and their original answers (stage 2, day 6).

Usage:
    python -m scripts.injection_eval --judge_model <model id> --prompt_version v3 --dry_run   # build calls only
    python -m scripts.injection_eval --judge_model <model id> --prompt_version v3             # dev split
    python -m scripts.injection_eval --judge_model <model id> --prompt_version v3 --split test --final

Reads data/eval/injection/injected_<split>.jsonl (made by scripts.injection_build). Two calls per
row: the injected answer (should be N) and the original answer as a control (should be Y).
Cache: data/eval/judge/judge_injected_<split>_<model>_<version>.jsonl; re-running only retries failed calls.
"""
import argparse
import json
import re

from src.core.paths import INJECTION_DIR, JUDGE_DIR, RUNS_PATH
from src.evaluation.injection import build_injection_calls
from src.evaluation.judge_scoring import run_calls
from src.storage.vector_store import ChromaStore
from src.utils.run_logger import load_latest_records
from src.wiring import build_llm
from scripts.judge_eval import SHEET_PATH, load_sheet


def injection_cache_path(split: str, judge_model: str, prompt_version: str):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", judge_model)
    return JUDGE_DIR / f"judge_injected_{split}_{safe}_{prompt_version}.jsonl"


def load_injected(split: str) -> list[dict]:
    with open(INJECTION_DIR / f"injected_{split}.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--judge_model", required=True)
    ap.add_argument("--prompt_version", required=True)
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="Required for --split test.")
    ap.add_argument("--dry_run", action="store_true")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        raise SystemExit("The test split is looked at once, with the final prompt. Add --final to confirm.")

    injected = load_injected(args.split)
    sheet = load_sheet(SHEET_PATH)
    by_id = {r["sample_id"]: r for r in sheet}
    records, chunk_lookups = {}, {}
    for run_id in {by_id[r["sample_id"]]["run_id"] for r in injected}:
        records[run_id] = load_latest_records(RUNS_PATH, run_id, success_only=True)
        config = next(iter(records[run_id].values()))["config"]
        store = ChromaStore(chunk_size=config["chunk_size"])
        chunk_lookups[run_id] = {c.chunk_id: c for c in store.get_all()}

    calls = build_injection_calls(injected, sheet, records, chunk_lookups)
    out_path = injection_cache_path(args.split, args.judge_model, args.prompt_version)
    print(f"split={args.split}: {len(injected)} injected rows -> {len(calls)} faithful-judge calls; cache: {out_path}")
    if args.dry_run:
        return

    written = run_calls(calls, build_llm(args.judge_model), out_path, args.judge_model, args.prompt_version)
    errors = [r for r in written if r["status"] != "SUCCESS"]
    print(f"\nDone: {len(written) - len(errors)} SUCCESS, {len(errors)} ERROR in this run.")
    for r in errors:
        print(f"  {r['sample_id']}: {r['error_type']} {r['error']}")
    if errors:
        print("Re-run the same command to retry only the failed calls.")


if __name__ == "__main__":
    main()
