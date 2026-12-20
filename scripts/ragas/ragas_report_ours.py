"""Round B report: our judge prompt run through RAGAS DiscreteMetric vs the verdicts our own judge cached (day 7, optional).
No model call.

Usage:
    python -m scripts.ragas.ragas_report_ours --arm correct --split dev
    python -m scripts.ragas.ragas_report_ours --arm faithful --split dev

Same prompt, same model, same temperature; what differs is the calling code (RAGAS's instructor call with its own reply
schema vs our client). Rows where the verdict differs are printed with both reasons.
"""
import argparse
import csv
import json
import re

from src.core.paths import INJECTION_DIR, JUDGE_DIR, LABELS_DIR, RAGAS_DIR
from src.evaluation import judge_metrics as jm
from src.evaluation.judge_scoring import load_judge_results

MODEL = "gemini-3.5-flash-lite"


def load_scores(arm: str, split: str) -> dict[str, dict]:
    path = RAGAS_DIR / f"ragas_scores_ours_{arm}_{split}_{re.sub(r'[^A-Za-z0-9._-]', '_', MODEL)}.jsonl"
    rows = {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if r["status"] == "SUCCESS" or r["sample_id"] not in rows:
            rows[r["sample_id"]] = r
    return rows


def reason(rec: dict) -> str:
    calls = rec.get("calls") or []
    return calls[0]["response"].get("reason", "") if calls else ""


def show_diffs(ids, theirs, ours, extra):
    diff = [i for i in ids if theirs[i]["score"] != ours[i]["verdict"]]
    print(f"  verdict differs on {len(diff)} of {len(ids)} rows")
    for i in diff:
        print(f"\n    {i}  {extra(i)}  ragas-run {theirs[i]['score']} / our cache {ours[i]['verdict']}")
        print(f"      ragas-run reason: {reason(theirs[i])}")
        print(f"      our cache reason: {ours[i].get('reason', '')}")


def report_correct(split: str):
    scores = load_scores("correct", split)
    sheet = {}
    with open(LABELS_DIR / "label_sheet_labeled.before_judge_review.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            sheet[r["sample_id"]] = r
    ours = {k[0]: v for k, v in load_judge_results(JUDGE_DIR / f"judge_{split}_{MODEL}_v2.jsonl").items() if k[1] == "correct"}
    ids = sorted(i for i in scores if scores[i]["status"] == "SUCCESS")
    print(f"CORRECTNESS {split}: {len(ids)} rows scored ({len(scores) - len(ids)} errors); our v2 prompt inside RAGAS DiscreteMetric")
    human = [sheet[i]["correct"] for i in ids]
    for name, pred in (("ours inside RAGAS", [scores[i]["score"] for i in ids]), ("our own judge (cache)", [ours[i]["verdict"] for i in ids])):
        print(f"  {name:<22} agreement {jm.agreement(human, pred):.3f}, N recall {jm.n_recall(human, pred):.3f}, "
              f"false alarm {jm.false_alarm_rate(human, pred):.3f}, kappa {jm.cohen_kappa(human, pred):.3f}")
    show_diffs(ids, scores, ours, lambda i: f"human {sheet[i]['correct']}")


def report_faithful(split: str):
    scores = load_scores("faithful", split)
    injected = [json.loads(l) for l in open(INJECTION_DIR / f"injected_{split}.jsonl", encoding="utf-8") if l.strip()]
    ours = {k[0]: v for k, v in load_judge_results(JUDGE_DIR / f"judge_injected_{split}_{MODEL}_v3.jsonl").items() if k[1] == "faithful"}
    ids = sorted(i for i in scores if scores[i]["status"] == "SUCCESS")
    print(f"FAITHFULNESS {split}: {len(ids)} rows scored ({len(scores) - len(ids)} errors); our v3 prompt inside RAGAS DiscreteMetric")
    for name, pred in (("ours inside RAGAS", lambda i: scores[i]["score"]), ("our own judge (cache)", lambda i: ours[i]["verdict"])):
        caught = sum(pred(f"{r['sample_id']}:inj") == "N" for r in injected if f"{r['sample_id']}:inj" in scores)
        fa = sum(pred(f"{r['sample_id']}:orig") == "N" for r in injected if f"{r['sample_id']}:orig" in scores)
        print(f"  {name:<22} injected caught {caught}/{len(injected)}, originals flagged {fa}/{len(injected)}")
    types = {f"{r['sample_id']}:inj": r["inj_type"] for r in injected}
    show_diffs(ids, scores, ours, lambda i: types.get(i, "original"))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", choices=["faithful", "correct"], required=True)
    ap.add_argument("--split", choices=["dev"], default="dev")
    args = ap.parse_args()
    (report_faithful if args.arm == "faithful" else report_correct)(args.split)


if __name__ == "__main__":
    main()
