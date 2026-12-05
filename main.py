import argparse
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.core.config import load_config
from src.models.embedding_client import GeminiEmbedder
from src.models.gemini_client import GeminiClient
from src.pipeline import retail_rag_agent
from src.retrieval.retriever import Retriever
from src.storage.vector_store import ChromaStore

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "configs" / "retrieved.yaml"


def ask(question: str, config_path: Path) -> None:
    """Answer one customer question with the RAG assistant and print the answer and its evidence."""
    config = load_config(config_path)
    api_key = os.getenv("GEMINI_API_KEY")
    embedder = GeminiEmbedder(api_key=api_key, embedding_model=config.embedding_model)
    llm = GeminiClient(api_key=api_key, llm_model=config.llm_model)
    retriever = Retriever(embedder, ChromaStore(chunk_size=config.chunk_size), config.top_k)

    retrieved, result, timings = retail_rag_agent(question, retriever, llm, config)
    if result["status"] != "SUCCESS":
        print(f"Failed ({result['error_type']}): {result['error']}")
        sys.exit(1)

    answer = result["answer"]
    print(f"Q: {question}\n")
    print(f"A: {answer.answer}\n")
    print(f"Refused: {answer.refused}")
    print(f"Cited: {answer.cited_chunk_ids}")
    print("Retrieved:")
    for chunk, score in retrieved:
        print(f"  {score:.3f}  {chunk.chunk_id}")
    print(f"Timings (ms): {timings}")


def main():
    logging.basicConfig(level=logging.WARNING)
    load_dotenv()
    parser = argparse.ArgumentParser(description="Ask the retail assistant one question.")
    parser.add_argument("--question", required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    ask(args.question, args.config)


if __name__ == "__main__":
    main()
