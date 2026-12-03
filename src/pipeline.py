import time
from src.core.models import Chunk, GoldenItem
from src.models.gemini_client import GeminiClient
from src.retrieval.retriever import Retriever
from src.generation.generator import generate_answer
from src.core.config import AppConfig

def retail_rag_agent(query: str, retriever: Retriever, llm: GeminiClient, config: AppConfig):
    t0 = time.perf_counter()
    if config.context_mode == "retrieved":
        retrieved_results = retriever.retrieve(query)
    else:
        retrieved_results = [(chunk, 1.0) for chunk in retriever.vector_store.get_all()]
    t1 = time.perf_counter()
    result = generate_answer(question=query, retrieved=retrieved_results, llm=llm,
                             prompt_version=config.prompt_version, temperature=config.temperature)
    t2 = time.perf_counter()

    timings = {"retrieval_ms": round((t1 - t0) * 1000), "generation_ms": round((t2 - t1) * 1000)}
    return retrieved_results, result, timings


def build_run_record(run_id: str, retrieved_results: list[tuple[Chunk, float]], question: str,
                     result: dict, config: AppConfig, timings: dict, golden_item_id: str | None=None) -> dict:
    ok = result["status"] == "SUCCESS"
    return {
        "run_id": run_id,
        "golden_id": golden_item_id,
        "timestamp": time.time(),
        "question": question,
        "config": config.model_dump(),
        "retrieved": [(chunk.chunk_id, score) for chunk, score in retrieved_results],
        "answer": result["answer"].answer if ok else None,
        "refused": result["answer"].refused if ok else None,
        "cited_chunk_ids": result["answer"].cited_chunk_ids if ok else None,
        "token_counts": result["metadata"]["token_used"] if ok else None,
        "status": result["status"],
        "error": None if ok else result["error"],
        "error_type": None if ok else result["error_type"],
        **timings,
    }

def run_item(item: GoldenItem, retriever, llm, config, run_id) -> dict:
    retrieved_results, result, timings = retail_rag_agent(item.question, retriever, llm, config)
    record = build_run_record(run_id, retrieved_results, item.question, result, config, timings, item.id)
    return record