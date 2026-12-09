"""Run the judges over the labelled sample sheet and cache every judge output.

Pure helpers (parse_facts, planned_judges, build_calls, load_judge_results) are separated from
the one function that calls the model and writes the cache (run_calls), so they can be tested
without an API key.

Cache format: one JSON object per line (written by run_logger.log_run), one line per (sample_id, judge) call. Re-running skips
calls that already have a SUCCESS line, so an interrupted run resumes and a finished run costs
nothing. Delete the file (or use another --judge_model) to re-judge from scratch.
"""
import time
from pathlib import Path

from src.evaluation.judge import judge_correct, judge_faithful
from src.utils.run_logger import log_run, read_records

JUDGES = ("correct", "faithful")


def _norm(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def parse_facts(cell: str) -> list[str]:
    """Label-sheet `required_facts` cell -> list of fact strings.

    The sheet stores "- fact" lines (a fact may continue on following lines) or the placeholder
    "(none: ...)" for no_answer items, which has no facts."""
    cell = _norm(cell)
    if not cell or cell.startswith("(none"):
        return []
    facts: list[str] = []
    for line in cell.split("\n"):
        if line.startswith("- "):
            facts.append(line[2:].strip())
        elif facts and line.strip():
            facts[-1] += " " + line.strip()
    return facts


def planned_judges(row: dict) -> list[str]:
    """Which judges apply to a label-sheet row: correct always; faithful only where the human
    labelled it (retrieved mode; full_kb rows are N/A)."""
    judges = ["correct"]
    if row["mode"] == "retrieved" and row["faithful"] in ("Y", "N"):
        judges.append("faithful")
    return judges


def build_faithful_chunks(record: dict, chunk_lookup: dict) -> list[dict]:
    """The chunks the generator saw, in retrieval order, shaped for the faithful template."""
    chunks = []
    for chunk_id, _score in record["retrieved"]:
        if chunk_id not in chunk_lookup:
            raise KeyError(f"chunk {chunk_id!r} not found in the index; was the index rebuilt with another chunk_size?")
        c = chunk_lookup[chunk_id]
        chunks.append({"chunk_id": c.chunk_id, "doc_type": c.doc_type,
                       "updated_at": c.updated_at, "text": c.text})
    return chunks


def build_calls(rows: list[dict], records: dict[str, dict[str, dict]], chunk_lookups: dict) -> list[dict]:
    """One call spec per (row, judge).

    rows: label-sheet rows (already filtered to the split).
    records: run_id -> {golden_id -> run record}.
    chunk_lookups: run_id -> {chunk_id -> Chunk} for retrieved-mode runs.
    Raises if a sheet's model_answer differs from the logged answer, because the judge must see
    exactly the text the human labelled."""
    calls = []
    for row in rows:
        record = records[row["run_id"]][row["golden_id"]]
        if _norm(record["answer"]) != _norm(row["model_answer"]):
            raise ValueError(f"{row['sample_id']}: sheet answer differs from run log answer")
        for judge in planned_judges(row):
            if judge == "correct":
                args = {"query": row["question"], "facts": parse_facts(row["required_facts"]),
                        "ref_ans": row["reference_answer"], "model_ans": row["model_answer"]}
            else:
                args = {"query": row["question"],
                        "chunks": build_faithful_chunks(record, chunk_lookups[row["run_id"]]),
                        "model_ans": row["model_answer"]}
            calls.append({"sample_id": row["sample_id"], "golden_id": row["golden_id"],
                          "mode": row["mode"], "judge": judge, "args": args})
    return calls


def load_judge_results(path: Path) -> dict[tuple[str, str], dict]:
    """Latest SUCCESS record per (sample_id, judge) from a cache file. Missing file -> {}."""
    return {(r["sample_id"], r["judge"]): r for r in read_records(path) if r["status"] == "SUCCESS"}


def build_judge_record(call: dict, result: dict, judge_model: str, prompt_version: str) -> dict:
    """The cache line for one judge call, flattened the way pipeline.build_run_record flattens an answer."""
    ok = result["status"] == "SUCCESS"
    return {
        "sample_id": call["sample_id"],
        "golden_id": call["golden_id"],
        "mode": call["mode"],
        "judge": call["judge"],
        "judge_model": judge_model,
        "prompt_version": prompt_version,
        "timestamp": time.time(),
        "verdict": result["judgement"].verdict if ok else None,
        "reason": result["judgement"].reason if ok else None,
        "token_counts": result["metadata"]["token_used"] if ok else None,
        "status": result["status"],
        "error": None if ok else result["error"],
        "error_type": None if ok else result["error_type"],
    }


def run_calls(calls: list[dict], llm, out_path: Path, judge_model: str, prompt_version: str, progress=print) -> list[dict]:
    """Run the calls not yet cached, appending each result to out_path as soon as it returns.
    Returns the records written in this run (SUCCESS and ERROR)."""
    done = load_judge_results(out_path)
    todo = [c for c in calls if (c["sample_id"], c["judge"]) not in done]
    progress(f"{len(calls)} calls planned, {len(calls) - len(todo)} already cached, {len(todo)} to run")

    judge_fns = {"correct": judge_correct, "faithful": judge_faithful}
    written = []
    for n, call in enumerate(todo, 1):
        result = judge_fns[call["judge"]](llm=llm, prompt_version=prompt_version, **call["args"])
        record = build_judge_record(call, result, judge_model, prompt_version)
        log_run(record, out_path)
        written.append(record)
        outcome = record["verdict"] if record["status"] == "SUCCESS" else f"ERROR: {record['error']}"
        progress(f"[{n}/{len(todo)}] {call['sample_id']} {call['judge']} -> {outcome}")
    return written


def pair_labels(rows: list[dict], results: dict[tuple[str, str], dict], judge: str) -> dict:
    """Align human labels with cached judge verdicts for one judge ("correct" or "faithful").

    rows: label-sheet rows (filter to a split first). results: output of load_judge_results.
    Returns {"ids", "human", "judge"} (three equal-length lists, in sheet order) plus "skipped":
    sample_ids that have a human label but no SUCCESS judge verdict. Rows without a human Y/N
    label for this judge (e.g. faithful N/A on full_kb) are not part of the comparison at all."""
    ids, human, verdicts, skipped = [], [], [], []
    for row in rows:
        label = row[judge]
        if label not in ("Y", "N"):
            continue
        result = results.get((row["sample_id"], judge))
        if result is None:
            skipped.append(row["sample_id"])
            continue
        ids.append(row["sample_id"])
        human.append(label)
        verdicts.append(result["verdict"])
    return {"ids": ids, "human": human, "judge": verdicts, "skipped": skipped}
