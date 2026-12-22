"""Evaluation page endpoints: judge calibration, one run scored by the judge, and the per-question items of a run."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from webapp.api import deps, judges, routes_evaluation, routes_runs
from webapp.api.main import app


def _write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _row(sid, golden, split, faithful, correct, mode="retrieved", note=""):
    return {"sample_id": sid, "golden_id": golden, "split": split, "faithful": faithful, "correct": correct,
            "mode": mode, "category": "paraphrase", "note": note}


def _verdict(sid, judge, verdict, version):
    return {"sample_id": sid, "judge": judge, "verdict": verdict, "reason": f"{judge} {version} {sid}",
            "prompt_version": version, "status": "SUCCESS"}


@pytest.fixture
def judged(tmp_path, monkeypatch):
    m = judges.JUDGE_MODEL
    monkeypatch.setattr(judges, "JUDGE_DIR", tmp_path)
    rows = [_row("s1", "g001", "dev", "Y", "Y"), _row("s2", "g002", "dev", "Y", "N", note="missing fact"),
            _row("s3", "g003", "dev", "N/A", "Y", mode="full_kb"),
            _row("s4", "g004", "test", "Y", "Y"),
            _row("live-a", "", "", "N", ""), _row("live-b", "", "", "N/A", "")]
    monkeypatch.setattr(routes_evaluation, "_label_rows", lambda: rows)
    _write(tmp_path / f"judge_dev_{m}_v2.jsonl", [_verdict("s1", "correct", "Y", "v2"), _verdict("s2", "correct", "Y", "v2"),
                                                  _verdict("s3", "correct", "Y", "v2"), _verdict("s1", "faithful", "Y", "v2"),
                                                  _verdict("s2", "faithful", "Y", "v2")])
    _write(tmp_path / f"judge_dev_{m}_v3.jsonl", [_verdict("s1", "correct", "Y", "v3"), _verdict("s2", "correct", "N", "v3"),
                                                  _verdict("s3", "correct", "Y", "v3"), _verdict("s1", "faithful", "Y", "v3"),
                                                  _verdict("s2", "faithful", "N", "v3")])
    _write(tmp_path / f"judge_live_{m}_v3.jsonl", [_verdict("live-a", "faithful", "Y", "v3")])
    return TestClient(app)


def test_newest_version_is_the_default_by_number(judged, tmp_path):
    assert judged.get("/api/evaluation/agreement").json()["selected"] == {"correct": "v3", "faithful": "v3"}
    _write(tmp_path / f"judge_dev_{judges.JUDGE_MODEL}_v10.jsonl", [_verdict("s1", "correct", "Y", "v10")])
    assert judged.get("/api/evaluation/agreement").json()["selected"]["correct"] == "v10"


def test_agreement_covers_dev_rows_only(judged):
    out = judged.get("/api/evaluation/agreement?correct=v2").json()
    assert out["versions"] == ["v2", "v3"] and out["selected"] == {"correct": "v2", "faithful": "v3"}
    c = out["dev"]["correct"]
    assert c["n"] == 3 and c["matrix"] == {"yy": 2, "yn": 0, "ny": 1, "nn": 0}
    assert c["agreement"] == pytest.approx(2 / 3) and c["n_recall"] == 0.0 and c["false_alarm_rate"] == 0.0
    assert [(i["sample_id"], i["human"], i["judge"]) for i in c["items"]] == [("s1", "Y", "Y"), ("s2", "N", "Y"), ("s3", "Y", "Y")]
    assert c["items"][1]["note"] == "missing fact"
    f = out["dev"]["faithful"]  # s3 is N/A (full_kb), s4 is test: neither is compared
    assert f["n"] == 2 and f["matrix"]["yn"] == 1 and f["n_human_n"] == 0  # v3 called s2 N, the human said Y


def test_version_can_be_chosen_and_unknown_falls_back(judged):
    out = judged.get("/api/evaluation/agreement?correct=v3&faithful=v9").json()
    assert out["selected"] == {"correct": "v3", "faithful": "v3"}
    assert out["dev"]["correct"]["matrix"] == {"yy": 2, "yn": 0, "ny": 0, "nn": 1}


def test_a_judge_with_no_human_n_has_undefined_recall_and_kappa(judged, tmp_path):
    out = judged.get("/api/evaluation/agreement?faithful=v2").json()
    f = out["dev"]["faithful"]
    assert f["n_human_n"] == 0 and f["n_recall"] is None and f["kappa"] is None and f["agreement"] == 1.0


def test_test_split_is_not_scored_and_live_rows_are_kept_apart(judged):
    out = judged.get("/api/evaluation/agreement").json()
    assert out["test"] == {"status": "final_only", "n_samples": 1}
    g = out["not_in_golden"]
    assert g["n_labelled"] == 1 and g["faithful"]["n"] == 1 and g["faithful"]["matrix"]["ny"] == 1  # human N, judge Y
    assert out["dev"]["correct"]["n"] == 3  # the live rows did not leak into the dev numbers


def test_no_judge_cache_gives_empty_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(judges, "JUDGE_DIR", tmp_path)
    monkeypatch.setattr(routes_evaluation, "_label_rows", lambda: [_row("s1", "g001", "dev", "Y", "Y")])
    out = TestClient(app).get("/api/evaluation/agreement").json()
    assert out["versions"] == [] and out["dev"]["correct"]["n"] == 0 and out["dev"]["correct"]["agreement"] is None


def test_run_items_carry_what_a_review_needs(monkeypatch):
    golden = [SimpleNamespace(id="g001", category="direct", question="q1", reference_answer="ref1"),
              SimpleNamespace(id="g002", category="no_answer", question="q2", reference_answer="Refuse")]
    monkeypatch.setattr(deps, "golden_items", lambda: golden)
    monkeypatch.setattr(routes_runs, "_evaluate", lambda run_id: {
        "retrieval": {"available": True, "ks": [1, 3], "rows": [{"golden_id": "g001", "hit@3": True, "rr": 1.0}],
                      "details": [{"golden_id": "g001", "status": "partial"}]},
        "generation": {"rows": []}})
    monkeypatch.setattr(routes_runs, "load_latest_records", lambda path, run_id: {
        g.id: {"status": "SUCCESS", "answer": f"answer {g.id}"} for g in golden})
    monkeypatch.setattr(routes_runs, "labels_for_run", lambda run_id: {
        "g001": {"faithful": "Y", "correct": "N", "note": "missing the limit"}})
    first, second = TestClient(app).get("/api/runs/r1/items").json()["items"]
    assert (first["note"], first["retrieval"], first["answer"], first["reference_answer"]) == \
        ("missing the limit", "partial", "answer g001", "ref1")
    assert second["note"] is None and second["retrieval"] is None  # unlabelled, and retrieval is not scored on it


def test_precision_counts_only_what_the_judge_flagged(judged):
    v3 = judged.get("/api/evaluation/agreement?correct=v3").json()["dev"]
    assert v3["correct"]["n_precision"] == 1.0  # one N from the judge, the human agreed
    assert v3["faithful"]["n_precision"] == 0.0  # one N from the judge, the human said Y
    v2 = judged.get("/api/evaluation/agreement?correct=v2").json()["dev"]
    assert v2["correct"]["n_precision"] is None  # the judge flagged nothing


def test_injection_result_follows_the_faithful_version(judged, tmp_path, monkeypatch):
    monkeypatch.setattr(routes_evaluation, "INJECTION_DIR", tmp_path)
    assert judged.get("/api/evaluation/agreement").json()["injection"] is None  # no injected answers at all
    _write(tmp_path / "injected_dev.jsonl", [{"sample_id": "s1", "inj_type": "evident_conflict"},
                                             {"sample_id": "s2", "inj_type": "subtle_conflict"}])
    _write(tmp_path / f"judge_injected_dev_{judges.JUDGE_MODEL}_v3.jsonl",
           [_verdict("s1:inj", "faithful", "N", "v3"), _verdict("s1:orig", "faithful", "Y", "v3"),
            _verdict("s2:inj", "faithful", "Y", "v3"), _verdict("s2:orig", "faithful", "Y", "v3")])
    inj = judged.get("/api/evaluation/agreement").json()["injection"]
    assert (inj["caught"], inj["total"], inj["control"]) == (1, 2, {"false_alarm": 0, "total": 2})
    assert inj["per_type"]["subtle_conflict"] == {"caught": 0, "total": 1}
    assert [(i["sample_id"], i["human"], i["judge"]) for i in inj["items"]] == [
        ("s1:inj", "N", "N"), ("s1:orig", "Y", "Y"), ("s2:inj", "N", "Y"), ("s2:orig", "Y", "Y")]
    assert judged.get("/api/evaluation/agreement?faithful=v2").json()["injection"] is None  # v2 was not run on them


def test_run_judge_uses_the_newest_version_for_one_run_and_leaves_test_out(judged, monkeypatch):
    rows = routes_evaluation._label_rows()
    runs = {"s1": "r1", "s2": "r1", "s3": "r2", "s4": "r1"}
    monkeypatch.setattr(routes_evaluation, "_label_rows", lambda: [{**r, "run_id": runs.get(r["sample_id"], "live")} for r in rows])
    out = judged.get("/api/evaluation/run_judge/r1").json()
    assert out["version"] == "v3" and out["n_test"] == 1  # s4 is counted, never scored
    assert set(out["verdicts"]) == {"g001", "g002"}  # s3 belongs to another run
    assert out["verdicts"]["g002"]["correct"]["verdict"] == "N" and out["recall"] == {"caught": 1, "total": 1}
    assert judged.get("/api/evaluation/run_judge/nope").json()["verdicts"] == {}
