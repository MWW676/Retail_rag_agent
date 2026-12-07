import json
from pathlib import Path
from src.core.models import GoldenItem
from src.evaluation.retrieval_metrics import SectionRef, hit_at_k, coverage_at_k, reciprocal_rank
from src.ingestion.loader import load_knowledge_base
from src.ingestion.chunker import chunk_documents

def load_latest_records(log_path: Path, run_id: str, success_only: bool = False) -> dict[str, dict]:
    """Latest record per golden_id for one run. With success_only, records whose status is not
    SUCCESS are skipped, so the result is the latest SUCCESS record (generation metrics need this;
    retrieval metrics keep failed records because their retrieved field is already stored)."""
    out = {}
    with open(log_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("run_id") == run_id and r.get("golden_id"):
                if success_only and r.get("status") != "SUCCESS":
                    continue
                out[r["golden_id"]] = r

    return out

def build_chunk_lookup(chunk_size: int | None) -> dict[str, SectionRef]:
    chunks = chunk_documents(load_knowledge_base(), chunk_size=chunk_size)
    return {chunk.chunk_id: (chunk.source, chunk.section) for chunk in chunks}

def evaluate_retrieval(records: dict[str, dict], golden: list[GoldenItem], lookup: dict[str, SectionRef], ks: tuple[int, ...] = (1,3,5)) -> list[dict]:
    out = []

    for golden_item in golden:
        if not golden_item.required_facts:
            continue
        golden_id = golden_item.id
        category = golden_item.category

        gold = set()
        required_sources = [item.source for item in golden_item.required_facts]
        for source in required_sources:
            gold.add((source.source, source.section))

        record = records.get(golden_id)
        if not record:
            raise ValueError(f"Missing record for golden id: {golden_id}.")
        retrieved = record["retrieved"]
        ranked = []
        for chunk_id,_ in retrieved:
            ranked.append(lookup[chunk_id])

        q_eval_results = {
            "golden_id": golden_id,
            "category": category
        }
        for k in ks:
            q_eval_results[f"hit@{k}"] = hit_at_k(ranked, gold, k)
            q_eval_results[f"coverage@{k}"] = coverage_at_k(ranked, gold, k)
        q_eval_results["rr"] = reciprocal_rank(ranked, gold)
        out.append(q_eval_results)

    return out


def summarize_retrieval(per_item: list[dict]) -> dict:
    n_items = len(per_item)
    out = {"n_items": n_items}

    overall_dict = {}
    ks = [int(k.split("@")[1]) for k in per_item[0].keys() if k.startswith("hit@") or k.startswith("coverage@")]
    for k in sorted(set(ks)):
        overall_dict[f"hit@{k}"] = sum([1 for item in per_item if item[f"hit@{k}"]]) / n_items
        overall_dict[f"coverage@{k}"] = sum([item[f"coverage@{k}"] for item in per_item]) / n_items
    overall_dict["mrr"] = sum([item["rr"] for item in per_item]) / n_items
    out["overall"] = overall_dict

    categories = [item["category"] for item in per_item]
    category_dicts = {}
    last_k = max(ks)
    for cat in categories:
        cat_dict = {}
        cat_items = [item for item in per_item if item['category'] == cat]
        cat_count = len(cat_items)
        cat_dict["n"] = cat_count
        cat_dict[f"hit@{last_k}"] = sum(1 for item in cat_items if item[f"hit@{last_k}"]) / cat_count
        cat_dict[f"coverage@{last_k}"] = sum(item[f"coverage@{last_k}"] for item in cat_items) / cat_count
        cat_dict["mrr"] = sum(item["rr"] for item in cat_items) / cat_count
        category_dicts[cat] = cat_dict
    out["by_category"] = category_dicts

    out["missed"] = [item["golden_id"] for item in per_item if not item[f"hit@{last_k}"]]
    return out
