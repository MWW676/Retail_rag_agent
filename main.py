import argparse
import logging
import sys
from pathlib import Path
from src.core.config import load_config
from src.core.paths import CONFIGS_DIR
from src.pipeline import retail_rag_agent
from src.wiring import build_llm, build_retriever

DEFAULT_CONFIG = CONFIGS_DIR / "retrieved.yaml"


def ask(question: str, config_path: Path) -> None:
    """Answer one customer question with the RAG assistant and print the answer and its evidence."""
    config = load_config(config_path)
    llm = build_llm(config.llm_model)
    retriever = build_retriever(config)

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
    parser = argparse.ArgumentParser(description="Ask the retail assistant one question.")
    parser.add_argument("--question", required=True)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    ask(args.question, args.config)

if __name__ == "__main__":
    main()
