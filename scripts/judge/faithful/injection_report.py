"""Report the faithful judge's result on injected answers (stage 2, day 6). Calls no model.

Usage:
    python -m scripts.judge.faithful.injection_report --judge_model <model id> --prompt_version v3 [--split test --final]

Prints recall on the injected answers (overall and per injection type), the false-alarm rate on the
original answers (control), and every miss and false alarm with the judge's reason.
Injection recall is an optimistic upper bound: the edits are written by us, so they are easier than natural hallucinations.
"""
import argparse

from src.evaluation.injection import summarize_injection
from src.evaluation.judge_scoring import load_judge_results
from scripts.judge.faithful.injection_eval import injection_cache_path, load_injected


def pct(n: int, d: int) -> str:
    return f"{n}/{d} = {n / d:.1%}" if d else "n/a (no rows)"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--judge_model", required=True)
    ap.add_argument("--prompt_version", required=True)
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--final", action="store_true", help="Required for --split test.")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        raise SystemExit("The test split is looked at once, with the final prompt. Add --final to confirm.")

    path = injection_cache_path(args.split, args.judge_model, args.prompt_version)
    results = load_judge_results(path)
    if not results:
        raise SystemExit(f"No results in {path}. Run scripts.judge.faithful.injection_eval first.")
    rows = load_injected(args.split)
    s = summarize_injection(rows, results)

    caught = sum(v["caught"] for v in s["per_type"].values())
    total = sum(v["total"] for v in s["per_type"].values())
    print(f"split={args.split}, judge_model={args.judge_model}, prompt_version={args.prompt_version}")
    print(f"\ninjected answers caught (judge N): {pct(caught, total)}")
    for t, v in s["per_type"].items():
        print(f"  {t:<17} {pct(v['caught'], v['total'])}")
    c = s["control"]
    print(f"original answers wrongly flagged (judge N, control): {pct(c['false_alarm'], c['total'])}")
    if s["skipped"]:
        print(f"skipped (no SUCCESS verdict): {', '.join(s['skipped'])}")

    print("\nmisses (injected, judge said Y) and false alarms (original, judge said N):")
    for r in rows:
        inj = results.get((f"{r['sample_id']}:inj", "faithful"))
        orig = results.get((f"{r['sample_id']}:orig", "faithful"))
        if inj and inj["verdict"] == "Y":
            print(f"  MISS {r['sample_id']} [{r['inj_type']}] changed: {r['replace']!r}")
            print(f"    judge reason: {inj['reason']}")
        if orig and orig["verdict"] == "N":
            print(f"  FALSE ALARM {r['sample_id']} (original answer)")
            print(f"    judge reason: {orig['reason']}")
    print("\ncaught items: check that the judge reason points at the changed claim, not at something else:")
    for r in rows:
        inj = results.get((f"{r['sample_id']}:inj", "faithful"))
        if inj and inj["verdict"] == "N":
            print(f"  {r['sample_id']} [{r['inj_type']}] changed: {r['replace']!r}")
            print(f"    judge reason: {inj['reason']}")


if __name__ == "__main__":
    main()
