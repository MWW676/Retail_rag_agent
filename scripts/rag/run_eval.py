import argparse
import functools
import logging
import sys
import uuid
from pathlib import Path
from src.pipeline import run_item
from src.core.config import load_config
from src.core.paths import RUNS_PATH
from src.evaluation.golden_set_loader import golden_set_loader
from src.evaluation.batch_runner import run_batch
from src.wiring import build_llm, build_retriever

def run_eval(config_path: Path, run_id: str | None = None) -> dict:
    app_config = load_config(config_path)
    golden_set = golden_set_loader()
    if not run_id:
        run_id = str(uuid.uuid4())
    print(f"run_id: {run_id}")

    llm = build_llm(app_config.llm_model)
    retriever = build_retriever(app_config)
    run_one = functools.partial(run_item, retriever=retriever, llm=llm, config=app_config, run_id=run_id)

    run_result = run_batch(golden_set, run_one, RUNS_PATH, run_id)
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
