import json

from webapp.api import judges


def _write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _row(sample_id, judge, verdict, version, status="SUCCESS"):
    return {"sample_id": sample_id, "judge": judge, "verdict": verdict, "reason": f"{judge} {version}",
            "prompt_version": version, "status": status}


def test_prefers_the_version_named_in_preferred(tmp_path, monkeypatch):
    monkeypatch.setattr(judges, "JUDGE_DIR", tmp_path)
    m = judges.JUDGE_MODEL
    _write(tmp_path / f"judge_dev_{m}_v2.jsonl", [_row("s1", "correct", "Y", "v2"), _row("s1", "faithful", "N", "v2")])
    _write(tmp_path / f"judge_dev_{m}_v3.jsonl", [_row("s1", "correct", "N", "v3"), _row("s1", "faithful", "Y", "v3")])
    out = judges.judge_verdicts("s1", "dev")
    assert out["correct"]["prompt"] == "v3" and out["correct"]["verdict"] == "N"
    assert out["faithful"]["prompt"] == "v3" and out["faithful"]["verdict"] == "Y"


def test_falls_back_and_skips_failed_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(judges, "JUDGE_DIR", tmp_path)
    m = judges.JUDGE_MODEL
    _write(tmp_path / f"judge_test_{m}_v2.jsonl", [_row("s9", "correct", "Y", "v2"), _row("s9", "faithful", "Y", "v2", status="ERROR")])
    out = judges.judge_verdicts("s9", "test")
    assert out["correct"]["verdict"] == "Y" and out["faithful"] is None


def test_unknown_sample_or_missing_split_gives_none(tmp_path, monkeypatch):
    monkeypatch.setattr(judges, "JUDGE_DIR", tmp_path)
    assert judges.judge_verdicts("nope", "dev") is None
    assert judges.judge_verdicts(None, "dev") is None
    assert judges.judge_verdicts("s1", None) is None
