"""Injected-hallucination samples: take a real answer labelled faithful and change ONE fact.

The injected answer is unfaithful by construction, so no human label is needed. Pure functions only
(no model calls): load the injection list, apply each edit, and flag edits whose new wording may still
be supported by the context (those would not be real hallucinations).

Injection list (YAML, written by hand), one entry per edit:
    - sample_id: s010
      type: evident_conflict
      find: "can only be changed while the order status is pending;"
      replace: "can only be changed while the order status is processing;"
      note: optional
"""
import re
from pathlib import Path

import yaml

# RAGTruth's two axes: conflict with the context vs information the context does not have; evident vs subtle.
INJECTION_TYPES = ("evident_conflict", "evident_baseless", "subtle_conflict", "subtle_baseless")


def load_injections(path: Path) -> list[dict]:
    """YAML list -> list of entries; every entry needs sample_id, type, find, replace."""
    entries = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    for e in entries:
        missing = [k for k in ("sample_id", "type", "find", "replace") if not e.get(k)]
        if missing:
            raise ValueError(f"injection entry {e.get('sample_id', '?')} is missing {missing}")
        if e["type"] not in INJECTION_TYPES:
            raise ValueError(f"{e['sample_id']}: type must be one of {INJECTION_TYPES}, got {e['type']!r}")
    return entries


def apply_injection(answer: str, find: str, replace: str) -> str:
    """Replace `find` by `replace` in `answer`. `find` must occur exactly once, so exactly one place changes."""
    count = answer.count(find)
    if count != 1:
        raise ValueError(f"`find` must occur exactly once in the answer, found {count}: {find!r}")
    if replace == find:
        raise ValueError("`replace` equals `find`: nothing would change")
    return answer.replace(find, replace)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def support_warnings(replace: str, context: str) -> list[str]:
    """Reasons the injected wording may still be supported by the context (empty list = no sign of it).

    A heuristic, not a verdict: a person reads every warning before the sample is used."""
    warnings = []
    ctx, new = _norm(context), _norm(replace)
    if len(new) >= 12 and new in ctx:  # a very short replacement ("." or "no") matches anything
        warnings.append("replacement text appears verbatim in the context")
    numbers = re.findall(r"\d+", new)
    if numbers and all(n in re.findall(r"\d+", ctx) for n in numbers):
        warnings.append(f"every number in the replacement ({', '.join(numbers)}) also appears in the context")
    return warnings


def build_injected_rows(entries: list[dict], sheet_rows: list[dict], split: str) -> list[dict]:
    """Entries + label-sheet rows -> one row per injection.

    Only rows that are in `split`, retrieved mode and labelled faithful Y can be injected (the original must
    be a faithful answer, or the change would not be the only unfaithful thing)."""
    by_id = {r["sample_id"]: r for r in sheet_rows}
    out = []
    for e in entries:
        row = by_id.get(e["sample_id"])
        if row is None:
            raise ValueError(f"{e['sample_id']}: not in the label sheet")
        if row["split"] != split or row["faithful"] != "Y":
            raise ValueError(f"{e['sample_id']}: must be a {split} row with faithful = Y "
                             f"(got split={row['split']}, faithful={row['faithful']})")
        out.append({
            "sample_id": e["sample_id"],
            "golden_id": row["golden_id"],
            "inj_type": e["type"],
            "original_answer": row["model_answer"].strip(),
            "injected_answer": apply_injection(row["model_answer"].strip(), e["find"], e["replace"]),
            "find": e["find"],
            "replace": e["replace"],
            "warnings": support_warnings(e["replace"], row["retrieved_context"]),
        })
    return out


def build_injection_calls(injected_rows: list[dict], sheet_rows: list[dict], records: dict, chunk_lookups: dict) -> list[dict]:
    """Two faithful-judge calls per injected row: the injected answer and the original answer (control).

    Call ids are "<sample_id>:inj" and "<sample_id>:orig", so both fit the judge cache's (sample_id, judge) key.
    The judge sees the same chunks the generator saw (same lookup as the labelled-sheet calls)."""
    from src.evaluation.judge_scoring import build_faithful_chunks  # local import: keeps this module's top level model-free

    by_id = {r["sample_id"]: r for r in sheet_rows}
    calls = []
    for inj in injected_rows:
        row = by_id[inj["sample_id"]]
        chunks = build_faithful_chunks(records[row["run_id"]][row["golden_id"]], chunk_lookups[row["run_id"]])
        for suffix, answer in (("inj", inj["injected_answer"]), ("orig", inj["original_answer"])):
            calls.append({"sample_id": f"{inj['sample_id']}:{suffix}", "golden_id": inj["golden_id"],
                          "mode": "retrieved", "judge": "faithful",
                          "args": {"query": row["question"], "chunks": chunks, "model_ans": answer}})
    return calls


def summarize_injection(injected_rows: list[dict], results: dict) -> dict:
    """Recall on injected answers (judge N = caught), false alarm on the original answers (judge N = wrong).

    results: judge_scoring.load_judge_results output. Rows with a missing SUCCESS verdict are listed in
    "skipped" and left out of both counts."""
    per_type = {t: {"caught": 0, "total": 0} for t in INJECTION_TYPES}
    control = {"false_alarm": 0, "total": 0}
    skipped = []
    for r in injected_rows:
        inj = results.get((f"{r['sample_id']}:inj", "faithful"))
        orig = results.get((f"{r['sample_id']}:orig", "faithful"))
        if inj is None:
            skipped.append(f"{r['sample_id']}:inj")
        else:
            per_type[r["inj_type"]]["total"] += 1
            per_type[r["inj_type"]]["caught"] += inj["verdict"] == "N"
        if orig is None:
            skipped.append(f"{r['sample_id']}:orig")
        else:
            control["total"] += 1
            control["false_alarm"] += orig["verdict"] == "N"
    return {"per_type": per_type, "control": control, "skipped": skipped}
