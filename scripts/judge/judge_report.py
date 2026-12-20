"""Agreement between the cached judge verdicts and the human labels (stage 2, day 4).

Usage:
    python -m scripts.judge.judge_report --judge_model <model id>                 # dev split
    python -m scripts.judge.judge_report --judge_model <model id> --split test --final

Reads the cache written by scripts.judge.judge_eval; calls no model. For each judge (correct, faithful)
prints the confusion matrix, the metrics with their denominators, and every item where judge and
human disagree, with the judge's reason and the human note, so the errors can be read one by one.
"""
import argparse

from src.evaluation.judge_metrics import agreement, cohen_kappa, confusion_matrix, false_alarm_rate, n_recall
from src.evaluation.judge_scoring import load_judge_results, pair_labels
from src.evaluation.label_store import load_label_rows
from scripts.judge.judge_eval import default_out_path

JUDGES = ("correct", "faithful")


def ratio(value: float | None, num: int, den: int, why_none: str) -> str:
    return f"{num}/{den} = {value:.1%}" if value is not None else f"n/a ({why_none})"


def print_judge_report(judge: str, rows: list[dict], results: dict) -> None:
    paired = pair_labels(rows, results, judge)
    human, verdicts = paired["human"], paired["judge"]
    print(f"\n=== {judge}: {len(human)} compared, {len(paired['skipped'])} skipped (no SUCCESS verdict)"
          f"{': ' + ', '.join(paired['skipped']) if paired['skipped'] else ''}")
    if not human:
        return

    (yy, yn), (ny, nn) = confusion_matrix(human, verdicts)
    print(f"{'':>10}{'judge Y':>9}{'judge N':>9}")
    print(f"{'human Y':>10}{yy:>9}{yn:>9}")
    print(f"{'human N':>10}{ny:>9}{nn:>9}")
    print(f"agreement:        {ratio(agreement(human, verdicts), yy + nn, len(human), 'no items')}")
    print(f"N recall:         {ratio(n_recall(human, verdicts), nn, ny + nn, 'no human N')}   (human N that the judge also called N)")
    print(f"false alarm rate: {ratio(false_alarm_rate(human, verdicts), yn, yy + yn, 'no human Y')}   (human Y that the judge called N)")
    kappa = cohen_kappa(human, verdicts)
    print(f"Cohen's kappa:    {f'{kappa:.3f}' if kappa is not None else 'n/a (undefined: both sides use one class)'}")

    by_id = {row["sample_id"]: row for row in rows}
    disagreements = [(i, h, v) for i, h, v in zip(paired["ids"], human, verdicts) if h != v]
    print(f"\ndisagreements ({len(disagreements)}):")
    for sample_id, h, v in disagreements:
        row = by_id[sample_id]
        print(f"  {sample_id} ({row['golden_id']}, {row['mode']}, {row['category']}): human {h}, judge {v}")
        print(f"    judge reason: {results[(sample_id, judge)]['reason']}")
        if row["note"]:
            print(f"    human note:   {row['note']}")


def main():
    ap = argparse.ArgumentParser(description="Judge-vs-human agreement from the cached judge outputs.")
    ap.add_argument("--judge_model", required=True)
    ap.add_argument("--prompt_version", default="v1")
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="Required for --split test: confirms the prompts are final.")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        raise SystemExit("The test split is looked at once, with the final prompts. Add --final to confirm.")

    rows = [r for r in load_label_rows() if r["split"] == args.split]
    path = default_out_path(args.split, args.judge_model, args.prompt_version)
    results = load_judge_results(path)
    if not results:
        raise SystemExit(f"No judge results in {path}. Run scripts.judge.judge_eval first.")
    print(f"split={args.split}, judge_model={args.judge_model}, prompt_version={args.prompt_version}, cache={path}")
    for judge in JUDGES:
        print_judge_report(judge, rows, results)


if __name__ == "__main__":
    main()
