import json
import time
from collections.abc import Callable
from pathlib import Path
from src.core.models import GoldenItem
from src.utils.run_logger import log_run

def load_done_ids(log_path: Path, run_id: str) -> set[str]:
    done_set = set()
    if not log_path.exists():
        return done_set

    with open(log_path, "r", encoding="utf-8") as f:
        logs = [json.loads(line) for line in f.readlines()]

    for log in logs:
        if log.get("run_id") == run_id and log.get("status") == "SUCCESS":
            done_set.add(log.get("golden_id"))

    return done_set

def run_batch(items: list[GoldenItem], run_one: Callable[[GoldenItem], dict], log_path: Path, run_id: str, max_passes: int = 3, cooldown_s: float = 60) -> dict:
    done_set = load_done_ids(log_path, run_id)
    remaining_items = [item for item in items if item.id not in done_set]

    for pass_count in range(max_passes):
        if not remaining_items:
            break

        for item in remaining_items:
            try:
                record = run_one(item)
                log_run(record, log_path)
            except Exception as e:
                print(f"Error processing item {item.id}: {e}")

        done_set = load_done_ids(log_path, run_id)
        remaining_items = [item for item in items if item.id not in done_set]

        if remaining_items:
            print(f"Pass {pass_count + 1} completed. Remaining items: {len(remaining_items)}. Cooling down for {cooldown_s} seconds.")
            time.sleep(cooldown_s)

    return {
        "run_id": run_id,
        "total": len(items),
        "success": len(done_set),
        "failed_ids": [item.id for item in remaining_items]
    }
