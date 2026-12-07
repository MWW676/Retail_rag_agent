from src.core.models import GoldenItem
from collections import Counter

from src.evaluation.generation_metrics import invalid_citations, leaked_sources, refusal_outcome


def evaluate_generation(records: dict[str, dict], golden: list[GoldenItem]) -> list[dict]:
    """One row per golden item that has a record. Items without a record are skipped here and
    reported by summarize_generation (a run can miss an item after repeated service failures).

    The ids an answer may cite are the chunk_ids in the record's `retrieved` field. In full_kb mode
    that field lists the whole knowledge base, so the same rule covers both modes."""
    rows = []
    for item in golden:
        record = records.get(item.id)
        if record is None:
            continue
        available = [chunk_id for chunk_id, _ in record["retrieved"]]
        cited = record["cited_chunk_ids"] or []
        rows.append({
            "golden_id": item.id,
            "category": item.category,
            "refused": record["refused"],
            "refusal": refusal_outcome(item.category, record["refused"]),
            "n_cited": len(cited),
            "invalid_citations": invalid_citations(cited, available),
            "leaked_sources": leaked_sources(record["answer"]),
        })
    return rows


def summarize_generation(rows: list[dict], golden: list[GoldenItem]) -> dict:
    evaluated = {row["golden_id"] for row in rows}
    with_invalid = [row for row in rows if row["invalid_citations"]]
    with_leak = [row for row in rows if row["leaked_sources"]]
    outcomes = Counter(row["refusal"] for row in rows)
    return {
        "n_golden": len(golden),
        "n_items": len(rows),
        "missing": [item.id for item in golden if item.id not in evaluated],
        "n_refused": sum(1 for row in rows if row["refused"]),
        "refusal_counts": dict(outcomes),
        "n_no_answer": outcomes["correct_refusal"] + outcomes["missed_refusal"],
        "n_answerable": outcomes["false_refusal"] + outcomes["answered"],
        "missed_refusals": [row["golden_id"] for row in rows if row["refusal"] == "missed_refusal"],
        "false_refusals": [(row["golden_id"], row["category"]) for row in rows if row["refusal"] == "false_refusal"],
        "n_with_invalid_citation": len(with_invalid),
        "n_with_leaked_source": len(with_leak),
        "leaked_source_items": [(row["golden_id"], row["category"], row["leaked_sources"]) for row in with_leak],
        "invalid_citation_items": [(row["golden_id"], row["category"], row["invalid_citations"]) for row in with_invalid],
    }
