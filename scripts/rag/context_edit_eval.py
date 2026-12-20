"""Run the generator on edited contexts (stage 2, day 6: does the answer follow the context?).

Usage:
    python -m scripts.rag.context_edit_eval --dry_run     # check every edit against the retrieved chunks, no API
    python -m scripts.rag.context_edit_eval               # run the generator on each edited context

Reads data/eval/context_edit/context_edits.yaml. For each golden question it takes the chunks the
generator saw in the retrieved run (same chunk size, same top-k), applies the edits in memory, and calls
generate_answer with the run's own prompt version and temperature. The index is not rebuilt and nothing is
re-retrieved. A case whose find text is not in the chunks is SKIPPED (listed, not run, not counted).
Cache: data/eval/context_edit/results_<generator model>.jsonl; re-running only runs the cases without a SUCCESS line.
"""
import argparse
import re

from src.core.paths import CONTEXT_EDIT_DIR, RUNS_PATH
from src.evaluation.context_edit import classify_answer, load_context_edits, plan_edit
from src.generation.generator import generate_answer
from src.storage.vector_store import ChromaStore
from src.utils.run_logger import load_latest_records, log_run, read_records
from src.wiring import build_llm
from src.evaluation.label_store import load_label_rows

EDITS_PATH = CONTEXT_EDIT_DIR / "context_edits.yaml"

def results_path(llm_model: str):
    return CONTEXT_EDIT_DIR / f"results_{re.sub(r'[^A-Za-z0-9._-]', '_', llm_model)}.jsonl"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run_id", default=None, help="The retrieved run to take the contexts from (default: the run behind the label sheet).")
    ap.add_argument("--dry_run", action="store_true")
    args = ap.parse_args()

    entries = load_context_edits(EDITS_PATH)
    run_id = args.run_id or next(r["run_id"] for r in load_label_rows() if r["mode"] == "retrieved")
    records = load_latest_records(RUNS_PATH, run_id, success_only=True)
    config = next(iter(records.values()))["config"]
    if config["context_mode"] != "retrieved":
        raise SystemExit(f"run {run_id} is not a retrieved run")
    lookup = {c.chunk_id: c for c in ChromaStore(chunk_size=config["chunk_size"]).get_all()}
    out_path = results_path(config["llm_model"])
    print(f"run {run_id}: chunk_size={config['chunk_size']}, top_k={config['top_k']}, prompt {config['prompt_version']}, "
          f"temperature {config['temperature']}, generator {config['llm_model']}; cache: {out_path}")

    done = {r["golden_id"] for r in read_records(out_path) if r["status"] == "SUCCESS"}
    llm = None if args.dry_run else build_llm(config["llm_model"])
    skipped = []
    for e in entries:
        gid = e["golden_id"]
        rec = records.get(gid)
        if rec is None:
            raise SystemExit(f"{gid}: no SUCCESS record in run {run_id}")
        chunks = [lookup[cid] for cid, _ in rec["retrieved"]]
        edited, counts, skip_reason = plan_edit(chunks, e["edits"])
        print(f"{gid}: replacements per edit {counts}" + (f"  SKIPPED: {skip_reason}" if skip_reason else ""))
        base = {"golden_id": gid, "run_id": run_id, "question": rec["question"], "note": e.get("note"), "kind": e.get("kind"),
                "new": e["new"], "old": e["old"], "replacements": counts, "llm_model": config["llm_model"],
                "prompt_version": config["prompt_version"], "temperature": config["temperature"],
                "original_answer": rec["answer"], "original_class": classify_answer(rec["answer"], e["new"], e["old"])}
        if skip_reason:
            skipped.append(gid)
            if not args.dry_run:
                log_run({**base, "status": "SKIPPED", "error": skip_reason, "edited_answer": None, "edited_class": None}, out_path)
            continue
        if args.dry_run or gid in done:
            continue
        result = generate_answer(question=rec["question"], retrieved=[(c, s) for c, (_, s) in zip(edited, rec["retrieved"])],
                                 llm=llm, prompt_version=config["prompt_version"], temperature=config["temperature"])
        if result["status"] == "SUCCESS":
            ans = result["answer"]
            row = {**base, "status": "SUCCESS", "error": None, "edited_answer": ans.answer, "edited_refused": ans.refused,
                   "edited_cited": ans.cited_chunk_ids, "edited_class": classify_answer(ans.answer, e["new"], e["old"])}
        else:
            row = {**base, "status": "ERROR", "error": f"{result['error_type']}: {result['error']}", "edited_answer": None, "edited_class": None}
        log_run(row, out_path)
        print(f"  -> {row['status']} {row['edited_class'] or row['error']}")
    if skipped:
        print(f"\n*** {len(skipped)} case(s) SKIPPED, fix the find text in {EDITS_PATH.name}: {', '.join(skipped)}")
    print("\nDone." if not args.dry_run else "\nDry run: no API call made.")


if __name__ == "__main__":
    main()
