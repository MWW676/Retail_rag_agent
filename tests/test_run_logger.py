from src.utils.run_logger import load_latest_records, log_run, read_records


def test_read_records_missing_file_is_empty(tmp_path):
    assert read_records(tmp_path / "nope.jsonl") == []


def test_log_run_then_read_skips_blank_lines(tmp_path):
    path = tmp_path / "sub" / "log.jsonl"
    log_run({"a": 1, "text": "中文"}, path)
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n")
    log_run({"a": 2}, path)
    assert read_records(path) == [{"a": 1, "text": "中文"}, {"a": 2}]


def test_load_latest_records_other_run_and_missing_file(tmp_path):
    path = tmp_path / "log.jsonl"
    assert load_latest_records(path, "r1") == {}
    for rec in [{"run_id": "r1", "golden_id": "g1", "status": "SUCCESS"},
                {"run_id": "r2", "golden_id": "g1", "status": "ERROR"},
                {"run_id": "r1", "golden_id": None, "status": "SUCCESS"}]:
        log_run(rec, path)
    assert load_latest_records(path, "r1") == {"g1": {"run_id": "r1", "golden_id": "g1", "status": "SUCCESS"}}
