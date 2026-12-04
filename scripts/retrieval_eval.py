import argparse
from pathlib import Path

from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.retrieval_scoring import (
    build_chunk_lookup,
    evaluate_retrieval,
    load_latest_records,
    summarize_retrieval,
)

ROOT = Path(__file__).resolve().parent.parent


def print_report(run_id: str, config: dict, summary: dict) -> None:
    overall = summary["overall"]
    ks = sorted(int(key.split("@")[1]) for key in overall if key.startswith("hit@"))
    last_k = max(ks)

    print(
        f"Run {run_id} (context_mode={config['context_mode']}, "
        f"chunk_size={config['chunk_size']}, top_k={config['top_k']})"
    )
    print(f"Items evaluated: {summary['n_items']} (no_answer excluded)")

    print("\nOverall")
    print(f"{'k':>3}  {'Hit@k':>7}  {'Coverage@k':>10}")
    for k in ks:
        print(f"{k:>3}  {overall[f'hit@{k}']:>7.3f}  {overall[f'coverage@{k}']:>10.3f}")
    print(f"MRR: {overall['mrr']:.3f}")

    print(f"\nBy category (k={last_k})")
    print(f"{'category':<24}{'n':>3}  {'Hit':>6}  {'Coverage':>8}  {'MRR':>6}")
    for cat, d in summary["by_category"].items():
        print(
            f"{cat:<24}{d['n']:>3}  {d[f'hit@{last_k}']:>6.3f}  "
            f"{d[f'coverage@{last_k}']:>8.3f}  {d['mrr']:>6.3f}"
        )

    missed = summary["missed"]
    print(f"\nMissed at k={last_k} ({len(missed)}): {', '.join(missed) if missed else '-'}")


def retrieval_eval(run_id: str) -> None:
    log_path = ROOT / "data" / "runs" / "runs.jsonl"
    latest_records = load_latest_records(log_path, run_id)
    if not latest_records:
        raise ValueError(f"No records found for run_id {run_id}")
    config = next(iter(latest_records.values()))["config"]
    if config["context_mode"] != "retrieved":
        raise ValueError(
            f"Retrieval evaluation needs a 'retrieved' run, got "
            f"context_mode={config['context_mode']} for run_id {run_id}"
        )

    golden = golden_set_loader()
    lookup = build_chunk_lookup(chunk_size=config["chunk_size"])
    per_item = evaluate_retrieval(latest_records, golden, lookup)
    summary = summarize_retrieval(per_item)
    print_report(run_id, config, summary)


def main():
    parser = argparse.ArgumentParser(description="Retrieval-layer metrics (Hit@k, coverage@k, MRR) for one run.")
    parser.add_argument("--run_id", required=True)
    args = parser.parse_args()
    retrieval_eval(args.run_id)


if __name__ == "__main__":
    main()
