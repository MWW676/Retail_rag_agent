import pytest

from src.evaluation.injection import apply_injection, build_injected_rows, load_injections, support_warnings

ROW = {"sample_id": "s1", "golden_id": "g1", "split": "dev", "faithful": "Y",
       "model_answer": "The address can only be changed while the status is pending; later it is fixed.",
       "retrieved_context": "Address: can be modified only when status is pending. Refunds take 5 to 7 business days."}


def test_apply_injection_changes_exactly_one_place():
    out = apply_injection("a pending b", "pending", "processing")
    assert out == "a processing b"


@pytest.mark.parametrize("answer,find,replace", [
    ("a b", "zzz", "x"),            # not found
    ("a pending pending", "pending", "x"),  # twice
    ("a b", "a", "a"),              # no change
])
def test_apply_injection_rejects_bad_edits(answer, find, replace):
    with pytest.raises(ValueError):
        apply_injection(answer, find, replace)


def test_support_warnings_flags_text_already_in_context_and_known_numbers():
    assert support_warnings("only when status is pending", ROW["retrieved_context"])
    assert support_warnings("refunds take 5 to 7 days", ROW["retrieved_context"])
    assert support_warnings("a 30 day return window", ROW["retrieved_context"]) == []


def test_build_injected_rows_applies_edit_and_keeps_original():
    entry = {"sample_id": "s1", "type": "evident_conflict", "find": "pending;", "replace": "processing;"}
    [row] = build_injected_rows([entry], [ROW], "dev")
    assert "processing;" in row["injected_answer"] and "pending;" in row["original_answer"]
    assert row["inj_type"] == "evident_conflict" and row["golden_id"] == "g1"


@pytest.mark.parametrize("override", [{"split": "test"}, {"faithful": "N"}])
def test_build_injected_rows_only_accepts_faithful_rows_of_the_split(override):
    entry = {"sample_id": "s1", "type": "evident_conflict", "find": "pending;", "replace": "processing;"}
    with pytest.raises(ValueError):
        build_injected_rows([entry], [{**ROW, **override}], "dev")


def test_load_injections_validates_type_and_required_fields(tmp_path):
    good = tmp_path / "ok.yaml"
    good.write_text("- {sample_id: s1, type: subtle_conflict, find: a, replace: b}\n")
    assert load_injections(good)[0]["type"] == "subtle_conflict"
    bad = tmp_path / "bad.yaml"
    bad.write_text("- {sample_id: s1, type: nonsense, find: a, replace: b}\n")
    with pytest.raises(ValueError):
        load_injections(bad)


def test_summarize_injection_counts_caught_and_false_alarms():
    from src.evaluation.injection import summarize_injection
    rows = [{"sample_id": "s1", "inj_type": "evident_conflict"}, {"sample_id": "s2", "inj_type": "subtle_baseless"},
            {"sample_id": "s3", "inj_type": "subtle_baseless"}]
    res = {("s1:inj", "faithful"): {"verdict": "N"}, ("s1:orig", "faithful"): {"verdict": "Y"},
           ("s2:inj", "faithful"): {"verdict": "Y"}, ("s2:orig", "faithful"): {"verdict": "N"}}
    s = summarize_injection(rows, res)
    assert s["per_type"]["evident_conflict"] == {"caught": 1, "total": 1}
    assert s["per_type"]["subtle_baseless"] == {"caught": 0, "total": 1}
    assert s["control"] == {"false_alarm": 1, "total": 2}
    assert s["skipped"] == ["s3:inj", "s3:orig"]


def test_build_injection_calls_makes_inj_and_orig_calls(monkeypatch):
    import src.evaluation.judge_scoring as js
    from src.evaluation.injection import build_injection_calls
    monkeypatch.setattr(js, "build_faithful_chunks", lambda rec, lk: [{"chunk_id": "c1"}])
    sheet = [{**ROW, "run_id": "r1", "question": "q?", "_record": {}, "_lookup_key": "r1"}]
    inj = [{"sample_id": "s1", "golden_id": "g1", "injected_answer": "NEW", "original_answer": "OLD"}]
    calls = build_injection_calls(inj, sheet, {"r1": {}})
    assert [(c["sample_id"], c["args"]["model_ans"]) for c in calls] == [("s1:inj", "NEW"), ("s1:orig", "OLD")]
    assert all(c["judge"] == "faithful" and c["args"]["query"] == "q?" for c in calls)
