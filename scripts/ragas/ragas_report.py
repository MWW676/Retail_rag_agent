"""Report the RAGAS scores against labels and against our own judges (stage 2, day 7, optional). No model call.

Usage:
    python -m scripts.ragas.ragas_report --arm faithful --split dev
    python -m scripts.ragas.ragas_report --arm correct --split dev

Faithfulness: injected answers should score low, original answers high; compared with our faithful judge's verdicts on the same rows.
Correctness: against the human labels as first given (before any review), compared with our correct judge's cached verdicts.
Thresholds are looked at on dev only; the test split is not reported here until the threshold is fixed.
"""
import argparse
import csv
import json
import re

from src.core.paths import INJECTION_DIR, JUDGE_DIR, LABELS_DIR, RAGAS_DIR
from src.evaluation import judge_metrics as jm
from src.evaluation.judge_scoring import load_judge_results
from src.evaluation.ragas_scoring import auc_low_is_bad, sweep

MODEL = "gemini-3.5-flash-lite"
THRESHOLDS = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]


def latest_scores(arm: str, split: str) -> dict[str, dict]:
    path = RAGAS_DIR / f"ragas_scores_{arm}_{split}_{re.sub(r'[^A-Za-z0-9._-]', '_', MODEL)}.jsonl"
    rows = {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if r["status"] == "SUCCESS" or r["sample_id"] not in rows:
            rows[r["sample_id"]] = r
    return rows


def fmt(x):
    return "n/a" if x is None else f"{x:.3f}"


def print_sweep(bad, good, bad_name, good_name):
    print(f"  threshold: flag a row when score < t   ({bad_name} caught / {good_name} wrongly flagged)")
    for r in sweep(bad, good, THRESHOLDS):
        print(f"    t={r['threshold']:.1f}: {r['caught']}/{r['bad_total']}   {r['false_alarm']}/{r['good_total']}")


def report_faithful(split: str):
    scores = latest_scores("faithful", split)
    injected = [json.loads(l) for l in open(INJECTION_DIR / f"injected_{split}.jsonl", encoding="utf-8") if l.strip()]
    ours = load_judge_results(JUDGE_DIR / f"judge_injected_{split}_{MODEL}_v3.jsonl")
    inj_s = {r["sample_id"]: scores[f"{r['sample_id']}:inj"]["score"] for r in injected}
    orig_s = {r["sample_id"]: scores[f"{r['sample_id']}:orig"]["score"] for r in injected}
    bad, good = list(inj_s.values()), list(orig_s.values())
    print(f"FAITHFULNESS, {split}: {len(injected)} injected + {len(injected)} original answers, RAGAS Faithfulness, model {MODEL}")
    print(f"  mean score: injected {sum(bad)/len(bad):.3f}, original {sum(good)/len(good):.3f}")
    print(f"  AUC (injected scores lower than original): {fmt(auc_low_is_bad(bad, good))}")
    print_sweep(bad, good, "injected", "original")
    caught = sum(ours[(f"{r['sample_id']}:inj", "faithful")]["verdict"] == "N" for r in injected)
    fa = sum(ours[(f"{r['sample_id']}:orig", "faithful")]["verdict"] == "N" for r in injected)
    print(f"  our faithful judge (v3), same rows: {caught}/{len(injected)} injected caught, {fa}/{len(injected)} originals flagged")
    print("\n  per injection type (RAGAS score of the injected answer; ours = judge verdict):")
    for r in sorted(injected, key=lambda r: (r["inj_type"], inj_s[r["sample_id"]])):
        v = ours[(f"{r['sample_id']}:inj", "faithful")]["verdict"]
        print(f"    {r['inj_type']:<18} {r['sample_id']}  ragas inj {inj_s[r['sample_id']]:.2f} / orig {orig_s[r['sample_id']]:.2f}   ours {v}")
    print("\n  original answers scoring below 1.0 (RAGAS would flag these as unfaithful):")
    for sid, s in sorted(orig_s.items(), key=lambda x: x[1]):
        if s < 1.0:
            print(f"    {sid} {s:.2f}")


def report_correct(split: str):
    scores = latest_scores("correct", split)
    sheet = {}
    with open(LABELS_DIR / "label_sheet_labeled.before_judge_review.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            sheet[r["sample_id"]] = r
    inputs = {json.loads(l)["sample_id"]: json.loads(l) for l in open(RAGAS_DIR / f"ragas_inputs_correct_{split}.jsonl", encoding="utf-8")}
    ours = load_judge_results(JUDGE_DIR / f"judge_{split}_{MODEL}_v2.jsonl")
    ids = sorted(scores)
    human = [sheet[i]["correct"] for i in ids]
    mine = [ours[(i, "correct")]["verdict"] for i in ids]
    print(f"CORRECTNESS, {split}: {len(ids)} answers, RAGAS AnswerCorrectness (weights 0.75 / 0.25), labels as first given, model {MODEL}")
    print(f"  our correct judge (v2): agreement {fmt(jm.agreement(human, mine))}, N recall {fmt(jm.n_recall(human, mine))}, "
          f"false alarm {fmt(jm.false_alarm_rate(human, mine))}, kappa {fmt(jm.cohen_kappa(human, mine))}")
    for title, keep in (("all rows", lambda i: True), ("without grading-instruction references", lambda i: not inputs[i]["guidance_reference"]),
                        ("only grading-instruction references", lambda i: inputs[i]["guidance_reference"])):
        sel = [i for i in ids if keep(i)]
        bad = [scores[i]["score"] for i in sel if sheet[i]["correct"] == "N"]
        good = [scores[i]["score"] for i in sel if sheet[i]["correct"] == "Y"]
        print(f"\n  {title}: {len(sel)} rows, human N {len(bad)}, human Y {len(good)}; mean score N {fmt(sum(bad)/len(bad) if bad else None)}, Y {fmt(sum(good)/len(good) if good else None)}")
        print(f"  AUC (human N scores lower than human Y): {fmt(auc_low_is_bad(bad, good))}")
        print_sweep(bad, good, "human N", "human Y")
        h = [sheet[i]["correct"] for i in sel]
        m = [ours[(i, 'correct')]["verdict"] for i in sel]
        print(f"  ours on the same rows: agreement {fmt(jm.agreement(h, m))}, N recall {fmt(jm.n_recall(h, m))}, false alarm {fmt(jm.false_alarm_rate(h, m))}")
    print("\n  every row (RAGAS score, human label, our verdict):")
    for i in sorted(ids, key=lambda i: scores[i]["score"]):
        g = "G" if inputs[i]["guidance_reference"] else " "
        print(f"    {i} {inputs[i]['category']:<16} {scores[i]['score']:.2f}  human {sheet[i]['correct']}  ours {ours[(i, 'correct')]['verdict']}  {g}")
    print("  (G = the reference answer is a grading instruction)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", choices=["faithful", "correct"], required=True)
    ap.add_argument("--split", choices=["dev"], default="dev")
    args = ap.parse_args()
    (report_faithful if args.arm == "faithful" else report_correct)(args.split)


if __name__ == "__main__":
    main()
