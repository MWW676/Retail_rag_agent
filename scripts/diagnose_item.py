"""Diagnose why one golden item is slow or failing.

Sends the exact same prompt as the pipeline, with NO retry, and prints what the
API returned: elapsed time, finish_reason, token usage (incl. thinking tokens),
and whether the text is empty. Results are printed only, nothing is logged.

Usage:
    python -m scripts.diagnose_item --config configs/retrieved.yaml --ids g028 g049
    python -m scripts.diagnose_item --config configs/full_kb.yaml --ids g049 --repeat 3
"""
import os
import time
import argparse
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

from src.core.config import load_config
from src.evaluation.golden_set_loader import golden_set_loader
from src.generation.generator import build_prompt
from src.models.embedding_client import GeminiEmbedder
from src.retrieval.retriever import Retriever
from src.storage.vector_store import ChromaStore

load_dotenv()


def get_context(question, config, retriever):
    if config.context_mode == "retrieved":
        return retriever.retrieve(question)
    return [(chunk, 1.0) for chunk in retriever.vector_store.get_all()]


def call_once(client, model, sys_instruction, user_msg, temperature):
    cfg = types.GenerateContentConfig(
        temperature=temperature,
        system_instruction=sys_instruction,
        response_mime_type="application/json",
    )
    t0 = time.perf_counter()
    try:
        resp = client.models.generate_content(model=model, contents=user_msg, config=cfg)
    except Exception as e:
        return {"elapsed_s": round(time.perf_counter() - t0, 1),
                "exception": f"{type(e).__module__}.{type(e).__name__}: {str(e)[:150]}"}
    elapsed = round(time.perf_counter() - t0, 1)

    cand = resp.candidates[0] if resp.candidates else None
    usage = resp.usage_metadata
    parts = (cand.content.parts if cand and cand.content and cand.content.parts else []) or []
    return {
        "elapsed_s": elapsed,
        "finish_reason": getattr(cand, "finish_reason", None),
        "text_len": len(resp.text) if resp.text else 0,
        "n_parts": len(parts),
        "n_thought_parts": sum(1 for p in parts if getattr(p, "thought", False)),
        "prompt_tokens": getattr(usage, "prompt_token_count", None),
        "output_tokens": getattr(usage, "candidates_token_count", None),
        "thought_tokens": getattr(usage, "thoughts_token_count", None),
        "total_tokens": getattr(usage, "total_token_count", None),
        "prompt_feedback": getattr(resp, "prompt_feedback", None),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--ids", nargs="+", required=True, help="golden ids, e.g. g028 g049")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout_s", type=int, default=120)
    parser.add_argument("--pause_s", type=int, default=10)
    args = parser.parse_args()

    config = load_config(args.config)
    api_key = os.getenv("GEMINI_API_KEY")
    embedder = GeminiEmbedder(api_key=api_key, embedding_model=config.embedding_model)
    retriever = Retriever(embedder, ChromaStore(chunk_size=config.chunk_size), config.top_k)
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=args.timeout_s * 1000))

    items = {it.id: it for it in golden_set_loader()}
    for gid in args.ids:
        item = items[gid]
        retrieved = get_context(item.question, config, retriever)
        sys_instruction, user_msg = build_prompt(item.question, retrieved, config.prompt_version)
        print(f"\n== {gid} [{item.category}] mode={config.context_mode} chunks={len(retrieved)}")
        print(f"   question: {item.question}")
        print(f"   retrieved: {[c.chunk_id for c, _ in retrieved][:10]}")
        print(f"   prompt chars: system={len(sys_instruction)} user={len(user_msg)}")
        for i in range(args.repeat):
            info = call_once(client, config.llm_model, sys_instruction, user_msg, config.temperature)
            print(f"   try {i + 1}: {info}")
            time.sleep(args.pause_s)


if __name__ == "__main__":
    main()
