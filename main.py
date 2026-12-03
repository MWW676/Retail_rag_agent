import sys
import logging
import argparse
from pathlib import Path
from scripts.run_eval import run_eval
logging.basicConfig(level=logging.INFO)

def main():
    parser = argparse.ArgumentParser(description="Run evaluation on the golden set.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run_id", default=None)
    args = parser.parse_args()

    run_result = run_eval(args.config, args.run_id)
    if run_result["failed_ids"]:
        logging.warning(f"Some items failed to process: {run_result['failed_ids']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
