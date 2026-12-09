"""Read and write the JSONL record files: the run log (data/runs/runs.jsonl) and the judge cache."""
import json
from pathlib import Path


def log_run(record: dict, log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_records(log_path: Path) -> list[dict]:
    """Every record in a JSONL file, in file order. A missing file has no records."""
    if not Path(log_path).exists():
        return []
    with open(log_path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_latest_records(log_path: Path, run_id: str, success_only: bool = False) -> dict[str, dict]:
    """Latest record per golden_id for one run. With success_only, records whose status is not
    SUCCESS are skipped, so the result is the latest SUCCESS record (generation metrics need this;
    retrieval metrics keep failed records because their retrieved field is already stored)."""
    out = {}
    for r in read_records(log_path):
        if r.get("run_id") == run_id and r.get("golden_id"):
            if success_only and r.get("status") != "SUCCESS":
                continue
            out[r["golden_id"]] = r

    return out
