import argparse
import functools
import logging
import os
import sys
import uuid
from pathlib import Path
from dotenv import load_dotenv
from src.pipeline import run_item
from src.core.config import load_config
from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.batch_runner import run_batch
from src.models.gemini_client import GeminiClient
from src.models.embedding_client import GeminiEmbedder
from src.storage.vector_store import ChromaStore
from src.retrieval.retriever import Retriever

load_dotenv()

def run_eval(config_path: Path, run_id: str | None = None) -> dict:
    app_config = load_config(config_path)
    golden_set = golden_set_loader()
    if not run_id:
        run_id = str(uuid.uuid4())
    print(f"run_id: {run_id}")

    api_key = os.getenv("GEMINI_API_KEY")
    embedder = GeminiEmbedder(api_key=api_key, embedding_model=app_config.embedding_model)
    llm = GeminiClient(api_key=api_key, llm_model=app_config.llm_model)
    vector_store = ChromaStore(chunk_size=app_config.chunk_size)
    retriever = Retriever(embedder, vector_store, app_config.top_k)
    run_one = functools.partial(run_item, retriever=retriever, llm=llm, config=app_config, run_id=run_id)

    log_path = Path(__file__).resolve().parent.parent / "data" / "runs" / "runs.jsonl"
    run_result = run_batch(golden_set, run_one, log_path, run_id)
    print(f"Run completed. Run ID: {run_id}, Total: {run_result['total']}, Success: {run_result['success']}, Failed ids: {run_result['failed_ids']}")

    return run_result


def main():
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Run the pipeline on the golden set and log every item.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run_id", default=None, help="Pass an existing run_id to resume an interrupted run.")
    args = parser.parse_args()

    run_result = run_eval(args.config, args.run_id)
    if run_result["failed_ids"]:
        logging.warning(f"Some items failed to process: {run_result['failed_ids']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
