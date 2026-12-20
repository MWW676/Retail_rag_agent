"""Check rule 4 of the correct judge (refusals) on hand-written refusal answers (stage 2, day 6).

Usage:
    python -m scripts.judge.correct.refusal_check --judge_model <model id> --prompt_version v3 --dry_run
    python -m scripts.judge.correct.refusal_check --judge_model <model id> --prompt_version v3
    python -m scripts.judge.correct.refusal_check --judge_model <model id> --prompt_version v3 --report_only

Samples: data/eval/refusal_check/refusal_samples.yaml. One correct-judge call per sample; each sample's
expected verdict is written next to it. Cache: data/eval/judge/judge_refusal_<model>_<version>.jsonl.
"""
import argparse
import re

import yaml

from src.core.paths import DATA_DIR, JUDGE_DIR
from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.judge_scoring import load_judge_results, run_calls
from src.wiring import build_llm

SAMPLES_PATH = DATA_DIR / "eval" / "refusal_check" / "refusal_samples.yaml"


def cache_path(judge_model: str, prompt_version: str):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", judge_model)
    return JUDGE_DIR / f"judge_refusal_{safe}_{prompt_version}.jsonl"


def build_refusal_calls(samples: list[dict], golden: dict) -> list[dict]:
    calls = []
    for s in samples:
        item = golden[s["golden_id"]]
        if item.category != "no_answer":
            raise ValueError(f"{s['id']}: {s['golden_id']} is not a no_answer item")
        calls.append({"sample_id": s["id"], "golden_id": s["golden_id"], "mode": "synthetic", "judge": "correct",
                      "args": {"query": item.question, "facts": [], "ref_ans": item.reference_answer.strip(),
                               "model_ans": s["answer"]}})
    return calls


def print_report(samples: list[dict], results: dict) -> None:
    ok = 0
    for s in samples:
        r = results.get((s["id"], "correct"))
        verdict = r["verdict"] if r else "-"
        match = verdict == s["expect"]
        ok += match
        print(f"{s['id']} {s['golden_id']} {s['kind']:<17} expect {s['expect']}  judge {verdict}  {'ok' if match else 'MISMATCH'}")
        if not match:
            print(f"    answer: {s['answer']}")
            if r:
                print(f"    reason: {r['reason']}")
    print(f"\nagree with expected: {ok}/{len(samples)}")
    for kind in dict.fromkeys(s["kind"] for s in samples):
        group = [s for s in samples if s["kind"] == kind]
        hit = sum(results.get((s["id"], "correct"), {}).get("verdict") == s["expect"] for s in group)
        print(f"  {kind:<17} {hit}/{len(group)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--judge_model", required=True)
    ap.add_argument("--prompt_version", required=True)
    ap.add_argument("--dry_run", action="store_true")
    ap.add_argument("--report_only", action="store_true")
    args = ap.parse_args()

    with open(SAMPLES_PATH, encoding="utf-8") as f:
        samples = yaml.safe_load(f)["samples"]
    golden = {g.id: g for g in golden_set_loader()}
    calls = build_refusal_calls(samples, golden)
    out_path = cache_path(args.judge_model, args.prompt_version)
    if not args.report_only:
        print(f"{len(samples)} samples -> {len(calls)} correct-judge calls; cache: {out_path}")
        if args.dry_run:
            return
        written = run_calls(calls, build_llm(args.judge_model), out_path, args.judge_model, args.prompt_version)
        for r in written:
            if r["status"] != "SUCCESS":
                print(f"  ERROR {r['sample_id']}: {r['error_type']} {r['error']}")
    print()
    print_report(samples, load_judge_results(out_path))


if __name__ == "__main__":
    main()
