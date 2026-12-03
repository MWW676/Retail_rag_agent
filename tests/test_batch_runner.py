from unittest.mock import MagicMock
from src.core.models import GoldenItem
from src.evaluation.batch_runner import run_batch

RUN_ID = "test-run"

def make_item(item_id: str) -> GoldenItem:
    return GoldenItem(id=item_id, question="q", category="direct",
                      reference_answer="a", required_facts=[], origin="test")

def record(item_id: str, status: str = "SUCCESS") -> dict:
    return {"run_id": RUN_ID, "golden_id": item_id, "status": status}

def test_retries_until_success(tmp_path):
    # 1st call raises, 2nd returns an ERROR record, 3rd succeeds.
    run_one = MagicMock(side_effect=[RuntimeError("503"), record("t1", "ERROR"), record("t1")])

    result = run_batch([make_item("t1")], run_one, tmp_path / "runs.jsonl", RUN_ID,
                       max_passes=3, cooldown_s=0)

    assert run_one.call_count == 3
    assert result["success"] == 1
    assert result["failed_ids"] == []


def test_resume_skips_done_items(tmp_path):
    log_path = tmp_path / "runs.jsonl"
    items = [make_item("t1"), make_item("t2")]

    # First run: t1 succeeds, t2 fails, and there is only one pass.
    first = MagicMock(side_effect=[record("t1"), RuntimeError("503")])
    first_result = run_batch(items, first, log_path, RUN_ID, max_passes=1, cooldown_s=0)
    assert first_result["failed_ids"] == ["t2"]

    # Second run with the same run_id: only t2 should be run again.
    second = MagicMock(return_value=record("t2"))
    second_result = run_batch(items, second, log_path, RUN_ID, max_passes=1, cooldown_s=0)

    second.assert_called_once()
    assert second.call_args.args[0].id == "t2"
    assert second_result["success"] == 2
    assert second_result["failed_ids"] == []


def test_reports_persistent_failure(tmp_path):
    run_one = MagicMock(side_effect=RuntimeError("503"))  # raises on every call

    result = run_batch([make_item("t1")], run_one, tmp_path / "runs.jsonl", RUN_ID,
                       max_passes=2, cooldown_s=0)

    assert run_one.call_count == 2
    assert result["success"] == 0
    assert result["failed_ids"] == ["t1"]
