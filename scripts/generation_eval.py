import argparse
from pathlib import Path

from src.evaluation.generation_scoring import evaluate_generation, summarize_generation
from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.retrieval_scoring import load_latest_records

ROOT = Path(__file__).resolve().parent.parent


def print_report(run_id: str, config: dict, summary: dict) -> None:
    print(f"Run {run_id} (context_mode={config['context_mode']}, chunk_size={config['chunk_size']}, top_k={config['top_k']})")
    missing = summary["missing"]
    print(f"Answers evaluated: {summary['n_items']} of {summary['n_golden']} (missing: {', '.join(missing) if missing else '-'})")
    print(f"Refused: {summary['n_refused']}")

    counts = summary["refusal_counts"]
    print("\nRefusal (no_answer items should be refused; all other items should be answered)")
    print(f"  no_answer refused:        {counts.get('correct_refusal', 0)} of {summary['n_no_answer']}"
          f"  missed: {', '.join(summary['missed_refusals']) or '-'}")
    false_refusals = ", ".join(f"{gid} ({cat})" for gid, cat in summary["false_refusals"]) or "-"
    print(f"  other items refused:      {counts.get('false_refusal', 0)} of {summary['n_answerable']}  {false_refusals}")

    n, bad = summary["n_items"], summary["n_with_invalid_citation"]
    print(f"\nCitation validity: {bad} of {n} answers cite an id that was not in their context ({bad / n:.1%})")
    for golden_id, category, ids in summary["invalid_citation_items"]:
        print(f"  {golden_id} ({category})")
        for cited_id in ids:
            print(f"    {cited_id}")


def print_format_report(summary: dict) -> None:
    n, leaks = summary["n_items"], summary["n_with_leaked_source"]
    print(f"\nFormat: {leaks} of {n} answers mention a source file name in the answer text ({leaks / n:.1%})")
    for golden_id, category, names in summary["leaked_source_items"]:
        print(f"  {golden_id} ({category}): {', '.join(names)}")


def generation_eval(run_id: str) -> None:
    log_path = ROOT / "data" / "runs" / "runs.jsonl"
    records = load_latest_records(log_path, run_id, success_only=True)
    if not records:
        raise ValueError(f"No SUCCESS records found for run_id {run_id}")
    config = next(iter(records.values()))["config"]

    golden = golden_set_loader()
    rows = evaluate_generation(records, golden)
    summary = summarize_generation(rows, golden)
    print_report(run_id, config, summary)
    print_format_report(summary)


def main():
    parser = argparse.ArgumentParser(description="Generation-layer rule metrics for one run.")
    parser.add_argument("--run_id", required=True)
    args = parser.parse_args()
    generation_eval(args.run_id)


if __name__ == "__main__":
    main()
