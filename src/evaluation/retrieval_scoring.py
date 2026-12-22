from src.core.models import GoldenItem
from src.evaluation.retrieval_metrics import SectionRef, hit_at_k, coverage_at_k, reciprocal_rank
from src.ingestion.loader import load_knowledge_base
from src.ingestion.chunker import chunk_documents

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
            if golden_item.added_at:  # added after this run was made: it cannot be in it
                continue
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


def describe_retrieval(records: dict[str, dict], golden: list[GoldenItem], lookup: dict[str, SectionRef], k: int) -> list[dict]:
    """One entry per scored question, for reading rather than averaging: what each required section was,
    where (if anywhere) it ranked in the top k, and what the top k actually were.
    Same questions and same exact (source, section) matching as evaluate_retrieval; status is
    "all" (every required section in the top k), "partial" (some) or "missed" (none)."""
    out = []
    for item in golden:
        record = records.get(item.id)
        if not item.required_facts or not record:
            continue
        ranked = [(cid, score, lookup[cid]) for cid, score in record["retrieved"]]
        gold = {(f.source.source, f.source.section) for f in item.required_facts}
        top = ranked[:k]
        required = []
        for fact in item.required_facts:
            ref = (fact.source.source, fact.source.section)
            rank = next((i + 1 for i, (_, _, r) in enumerate(top) if r == ref), None)
            required.append({"fact": fact.fact, "source": ref[0], "section": ref[1], "rank": rank})
        found = {(r["source"], r["section"]) for r in required if r["rank"] is not None}
        first = next((i + 1 for i, (_, _, r) in enumerate(ranked) if r in gold), None)
        out.append({
            "golden_id": item.id, "category": item.category, "question": item.question,
            "status": "all" if len(found) == len(gold) else "partial" if found else "missed",
            "n_sections": len(gold), "n_found": len(found), "first_rank": first, "required": required,
            "retrieved": [{"rank": i + 1, "source": r[0], "section": r[1], "score": score, "is_required": r in gold}
                          for i, (_, score, r) in enumerate(top)],
        })
    return out
