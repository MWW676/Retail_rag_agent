from types import SimpleNamespace

import pytest

from src.evaluation.label_store import append_label, load_label_rows, load_labels, next_sample_id
from src.utils.run_logger import log_run

FACT = SimpleNamespace(fact="fact one")
GOLDEN = {"g001": SimpleNamespace(id="g001", question="gold q?", reference_answer="ref", category="direct", required_facts=[FACT])}


def rec(**kw):
    base = {"run_id": "run1", "golden_id": "g001", "question": "gold q?", "answer": "A1", "status": "SUCCESS",
            "retrieved": [["c1", 0.9]], "config": {"context_mode": "retrieved", "chunk_size": 500}}
    return {**base, **kw}


@pytest.fixture
def paths(tmp_path):
    runs, live, labels = tmp_path / "runs.jsonl", tmp_path / "live.jsonl", tmp_path / "labels.jsonl"
    log_run(rec(), runs)
    log_run(rec(run_id="live", golden_id=None, question="new q?", answer="A2", live_id="abc"), live)
    return runs, live, labels


def test_latest_label_wins_and_history_is_kept(paths):
    _, _, labels = paths
    append_label({"sample_id": "s001", "source": "runs", "run_id": "run1", "golden_id": "g001", "faithful": "Y"}, labels)
    append_label({"sample_id": "s001", "source": "runs", "run_id": "run1", "golden_id": "g001", "faithful": "N", "correct": "Y"}, labels)
    assert load_labels(labels)["s001"]["faithful"] == "N"
    assert len(labels.read_text().splitlines()) == 2
    assert next_sample_id(load_labels(labels)) == "s002"


def test_rows_join_label_log_and_golden_set(paths):
    runs, live, labels = paths
    append_label({"sample_id": "s001", "source": "runs", "run_id": "run1", "golden_id": "g001",
                  "faithful": "Y", "correct": "N", "split": "dev"}, labels)
    append_label({"sample_id": "live-abc", "source": "live", "live_id": "abc", "faithful": "Y"}, labels)
    rows = {r["sample_id"]: r for r in load_label_rows(labels, runs, live, golden=GOLDEN)}
    g, n = rows["s001"], rows["live-abc"]
    assert (g["question"], g["reference_answer"], g["required_facts"], g["model_answer"], g["category"]) == \
           ("gold q?", "ref", "- fact one", "A1", "direct")
    assert n["question"] == "new q?" and n["model_answer"] == "A2" and n["golden_id"] == "" and n["split"] == ""
    assert n["reference_answer"] == "" and n["run_id"] == "live" and n["_lookup_key"] == "live:500"


def test_a_label_without_its_record_is_an_error(paths):
    runs, live, labels = paths
    append_label({"sample_id": "s009", "source": "runs", "run_id": "run1", "golden_id": "g404", "faithful": "Y"}, labels)
    with pytest.raises(ValueError):
        load_label_rows(labels, runs, live, golden=GOLDEN)


def test_a_label_needs_a_source(paths):
    with pytest.raises(ValueError):
        append_label({"sample_id": "s001"}, paths[2])


def test_split_is_a_fixed_function_of_the_golden_id():
    from src.evaluation.label_store import split_for
    sides = [split_for(f"g{n:03d}") for n in range(1, 201)]
    assert split_for("g007") == split_for("g007")
    assert 0.6 < sides.count("dev") / len(sides) < 0.8  # about 7 : 3
