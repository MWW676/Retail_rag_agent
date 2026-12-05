"""Retrieval-only sweep: compare chunk sizes (and heading prefix on/off) without calling the LLM.

For each variant, retrieve the full top-max_k ranking for every golden question
(query vectors are embedded once and reused across indexes), score it with the
existing retrieval metrics, and print one table row per variant.

A variant is a chunk size, optionally with the heading prefix ("300+h" = chunk size 300,
section path embedded in front of each chunk; build it with
`python -m scripts.build_index --chunk_size 300 --heading_prefix`).

Usage:
    python -m scripts.retrieval_sweep
    python -m scripts.retrieval_sweep --chunk_sizes 300,500 --prefix_sizes 300 --baseline 300
"""
import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from scripts.build_index import parse_chunk_size
from src.core.config import load_config
from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.retrieval_scoring import (
    build_chunk_lookup,
    evaluate_retrieval,
    summarize_retrieval,
)
from src.evaluation.retrieval_sweep import retrieve_ranked
from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import load_knowledge_base
from src.models.embedding_client import GeminiEmbedder
from src.storage.vector_store import ChromaStore

ROOT = Path(__file__).resolve().parent.parent


def variant_label(chunk_size: int | None, heading_prefix: bool) -> str:
    return f"{chunk_size}{'+h' if heading_prefix else ''}"


def embed_questions(golden, embedder) -> dict[str, list[float]]:
    """Embed each question that has required_facts once."""
    return {item.id: embedder.embed_query(item.question) for item in golden if item.required_facts}


def avg_context_chars(records: dict[str, dict], text_len: dict[str, int], k: int) -> float:
    """Average number of characters the top-k chunks put into the prompt, per question."""
    totals = [sum(text_len[chunk_id] for chunk_id, _ in rec["retrieved"][:k]) for rec in records.values()]
    return sum(totals) / len(totals)


def run_variant(golden, query_embeddings, chunk_size: int | None, heading_prefix: bool, ks: tuple[int, ...]) -> dict:
    chunks = chunk_documents(load_knowledge_base(), chunk_size)
    text_len = {chunk.chunk_id: len(chunk.text) for chunk in chunks}

    store = ChromaStore(chunk_size, heading_prefix)
    label = variant_label(chunk_size, heading_prefix)
    if store.collection.count() == 0:
        raise SystemExit(f"Index for '{label}' is empty. Build it first: python -m scripts.build_index "
                         f"--chunk_size {chunk_size if chunk_size else 'none'}{' --heading_prefix' if heading_prefix else ''}")

    records = retrieve_ranked(golden, query_embeddings, store, max_k=max(ks))
    per_item = evaluate_retrieval(records, golden, build_chunk_lookup(chunk_size), ks=ks)
    summary = summarize_retrieval(per_item)

    return {
        "label": label,
        "n_chunks": len(chunks),
        "avg_len": sum(text_len.values()) / len(chunks),
        "summary": summary,
        "per_item": per_item,
        "chars_by_k": {k: avg_context_chars(records, text_len, k) for k in ks},
    }


def print_table(results: list[dict], ks: tuple[int, ...]) -> None:
    n = results[0]["summary"]["n_items"]
    print(f"Questions evaluated: {n} (no_answer excluded). Hit@k = hits/{n}; one question is about {100 / n:.1f} points.")
    header = f"{'variant':>8} {'chunks':>6} {'avg_len':>7} " + " ".join(f"{'Hit@' + str(k):>11}" for k in ks)
    print(header + f" {'MRR@' + str(max(ks)):>7} {'chars@5':>8}")
    for r in results:
        overall = r["summary"]["overall"]
        cells = []
        for k in ks:
            rate = overall[f"hit@{k}"]
            cells.append(f"{round(rate * n)}/{n} ({rate:.0%})".rjust(11))
        chars = f"{r['chars_by_k'][5]:.0f}" if 5 in r["chars_by_k"] else "-"
        print(f"{r['label']:>8} {r['n_chunks']:>6} {r['avg_len']:>7.0f} " + " ".join(cells)
              + f" {overall['mrr']:>7.3f} {chars:>8}")


def print_chars_by_k(results: list[dict], ks: tuple[int, ...]) -> None:
    """Average prompt characters per question at each k, so variants can be compared at similar context length."""
    print("\nAverage characters in the top-k context, per question:")
    print(f"{'variant':>8} " + " ".join(f"{'k=' + str(k):>8}" for k in ks))
    for r in results:
        print(f"{r['label']:>8} " + " ".join(f"{r['chars_by_k'][k]:>8.0f}" for k in ks))


def print_flips(results: list[dict], k: int, baseline: str) -> None:
    """Per-question view at one k: which questions are hit under which variant."""
    labels = [r["label"] for r in results]
    base = next((r for r in results if r["label"] == baseline), results[0])
    hit = {r["label"]: {row["golden_id"]: row[f"hit@{k}"] for row in r["per_item"]} for r in results}
    category = {row["golden_id"]: row["category"] for row in base["per_item"]}
    ids = [row["golden_id"] for row in base["per_item"]]

    print(f"\nChanges vs {base['label']} at k={k} (gained = hit now, missed in baseline):")
    for label in labels:
        if label == base["label"]:
            continue
        gained = [i for i in ids if hit[label][i] and not hit[base["label"]][i]]
        lost = [i for i in ids if hit[base["label"]][i] and not hit[label][i]]
        print(f"  {label}: gained {len(gained)} {gained}; lost {len(lost)} {lost}")

    print(f"\nQuestions whose hit differs across variants at k={k} (X = hit):")
    print(f"{'id':>6} {'category':<16} " + " ".join(f"{label:>7}" for label in labels))
    for i in ids:
        marks = [hit[label][i] for label in labels]
        if len(set(marks)) > 1:
            print(f"{i:>6} {category[i]:<16} " + " ".join(f"{'X' if m else '.':>7}" for m in marks))

    missed_all = [i for i in ids if not any(hit[label][i] for label in labels)]
    print(f"\nMissed under every variant at k={k}: {len(missed_all)}")
    for i in missed_all:
        print(f"  {i} ({category[i]})")


def print_first_hit_ranks(results: list[dict], k: int, baseline: str) -> None:
    """For questions missed at k in the baseline: rank of the first gold chunk (1 = top), '-' if not in the ranking."""
    labels = [r["label"] for r in results]
    base = next((r for r in results if r["label"] == baseline), results[0])
    rank = {r["label"]: {row["golden_id"]: (round(1 / row["rr"]) if row["rr"] > 0 else None) for row in r["per_item"]}
            for r in results}
    category = {row["golden_id"]: row["category"] for row in base["per_item"]}
    missed = [row["golden_id"] for row in base["per_item"] if not row[f"hit@{k}"]]

    print(f"\nRank of the first gold chunk for the {len(missed)} questions missed at k={k} under {base['label']}:")
    print(f"{'id':>6} {'category':<16} " + " ".join(f"{label:>7}" for label in labels))
    for i in missed:
        cells = [str(rank[label][i]) if rank[label][i] else "-" for label in labels]
        print(f"{i:>6} {category[i]:<16} " + " ".join(f"{c:>7}" for c in cells))


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare chunk sizes and heading prefix with retrieval metrics only.")
    parser.add_argument("--chunk_sizes", default="200,300,500,none",
                        help="Comma-separated chunk sizes without prefix; 'none' = one chunk per section.")
    parser.add_argument("--prefix_sizes", default="200,300",
                        help="Comma-separated chunk sizes to also run with the heading prefix ('' for none).")
    parser.add_argument("--ks", default="1,3,5,10,20", help="Comma-separated k values.")
    parser.add_argument("--compare_k", type=int, default=5, help="k used for the per-question comparison.")
    parser.add_argument("--baseline", default="300",
                        help="Variant label the others are compared against, e.g. 300 or 300+h (default 300).")
    args = parser.parse_args()
    variants = [(parse_chunk_size(v), False) for v in args.chunk_sizes.split(",") if v]
    variants += [(parse_chunk_size(v), True) for v in args.prefix_sizes.split(",") if v]
    ks = tuple(int(v) for v in args.ks.split(","))

    load_dotenv()
    app_config = load_config(ROOT / "configs" / "config.yaml")
    embedder = GeminiEmbedder(os.getenv("GEMINI_API_KEY"), app_config.embedding_model)

    golden = golden_set_loader()
    query_embeddings = embed_questions(golden, embedder)
    results = [run_variant(golden, query_embeddings, size, prefixed, ks) for size, prefixed in variants]
    print_table(results, ks)
    print_chars_by_k(results, ks)
    print_flips(results, args.compare_k, args.baseline)
    print_first_hit_ranks(results, args.compare_k, args.baseline)


if __name__ == "__main__":
    main()
