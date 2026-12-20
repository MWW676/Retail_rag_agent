"""Report the context-edit test (stage 2, day 6). Reads the cache written by scripts.rag.context_edit_eval; calls no model.

Usage:
    python -m scripts.rag.context_edit_report [--llm_model <generator model id>]

Prints, per case, the edit, the original answer and the edited answer with the rule's verdict, then the counts.
The rule only looks for the wording in the edits file; every edited answer is printed in full so it can be read.
"""
import argparse

from src.evaluation.context_edit import FOLLOWED, NEITHER, REVERTED, BOTH, classify_answer, drop_question_words
from src.utils.run_logger import load_latest_records, read_records
from scripts.rag.context_edit_eval import results_path
from src.core.paths import RUNS_PATH
from src.evaluation.label_store import load_label_rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--llm_model", default=None, help="Generator model id (default: the model of the retrieved run).")
    args = ap.parse_args()
    model = args.llm_model
    if model is None:
        run_id = next(r["run_id"] for r in load_label_rows() if r["mode"] == "retrieved")
        model = next(iter(load_latest_records(RUNS_PATH, run_id, success_only=True).values()))["config"]["llm_model"]
    path = results_path(model)
    latest = {}
    for r in read_records(path):
        latest[r["golden_id"]] = r
    if not latest:
        raise SystemExit(f"No results in {path}. Run scripts.rag.context_edit_eval first.")

    for r in latest.values():  # classify again here (markers already in the question are dropped), so the cache stays raw
        new, old = drop_question_words(r["new"], r["question"]), drop_question_words(r["old"], r["question"])
        r["original_class"] = classify_answer(r["original_answer"], new, old)
        r["edited_class"] = classify_answer(r["edited_answer"], new, old) if r["status"] == "SUCCESS" else None
    ran = [r for r in latest.values() if r["status"] == "SUCCESS"]
    print(f"generator {model}, {len(ran)} case(s) run, "
          f"{sum(r['status'] == 'SKIPPED' for r in latest.values())} skipped, {sum(r['status'] == 'ERROR' for r in latest.values())} error")
    for r in latest.values():
        print(f"\n=== {r['golden_id']}: {r['question']}\n    {r['note']}  | replacements {r['replacements']}")
        print(f"    original answer [{r['original_class']}]: {r['original_answer']}")
        if r["status"] != "SUCCESS":
            print(f"    {r['status']}: {r['error']}")
            continue
        print(f"    edited answer   [{r['edited_class']}] (refused={r['edited_refused']}): {r['edited_answer']}")

    for r in latest.values():
        if r.get("kind") == "distractor":
            print(f"\n[distractor case {r['golden_id']}: followed = kept the right number, reverted = used the neighbor number]")
    print("\n--- summary (rule verdict on the edited answers; read the answers above before trusting it)")
    for label in (FOLLOWED, REVERTED, BOTH, NEITHER):
        ids = [r["golden_id"] for r in ran if r["edited_class"] == label]
        print(f"  {label:<9} {len(ids)}/{len(ran)}  {', '.join(ids)}")
    uninformative = [r["golden_id"] for r in ran if r["original_class"] != REVERTED and r.get("kind") != "distractor"]
    if uninformative:
        print(f"  note: the original answer did not use the old wording in {', '.join(uninformative)}, so the edit may not have tested that fact.")


if __name__ == "__main__":
    main()
