import pytest
from types import SimpleNamespace

from src.core.models import JudgeVerdict

from src.evaluation.judge_scoring import (parse_facts, planned_judges, build_faithful_chunks, build_calls,
                                          build_judge_record, load_judge_results, run_calls)


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.n_calls = 0

    def generate_text(self, user_msg, sys_instructions="", temperature=1.0):
        self.n_calls += 1
        return self.responses.pop(0)


def ok(verdict):
    return {"status": "SUCCESS", "result": {"reason": "r", "verdict": verdict}, "metadata": {"token_used": {"prompt_token_count": 7}}}


def row(sample_id="s001", mode="retrieved", faithful="Y", run_id="run1", golden_id="g001"):
    return {"sample_id": sample_id, "mode": mode, "faithful": faithful, "run_id": run_id,
            "golden_id": golden_id, "question": "q?", "reference_answer": "ref",
            "required_facts": "- fact one\n- fact two", "model_answer": "answer"}


def test_parse_facts_bullets_and_continuation():
    assert parse_facts("- a\n- b continues\n  on next line\n- c") == ["a", "b continues on next line", "c"]


def test_parse_facts_no_answer_placeholder():
    assert parse_facts("(none: no_answer item)") == []


def test_planned_judges():
    assert planned_judges(row(mode="retrieved", faithful="Y")) == ["correct", "faithful"]
    assert planned_judges(row(mode="full_kb", faithful="N/A")) == ["correct"]


def test_build_faithful_chunks_keeps_retrieval_order_and_fails_on_missing():
    lookup = {"a": SimpleNamespace(chunk_id="a", doc_type="policy", updated_at=None, text="A"),
              "b": SimpleNamespace(chunk_id="b", doc_type="help_article", updated_at="2025", text="B")}
    chunks = build_faithful_chunks({"retrieved": [["b", 0.9], ["a", 0.8]]}, lookup)
    assert [c["chunk_id"] for c in chunks] == ["b", "a"]
    assert chunks[0] == {"chunk_id": "b", "doc_type": "help_article", "updated_at": "2025", "text": "B"}
    with pytest.raises(KeyError):
        build_faithful_chunks({"retrieved": [["zzz", 0.1]]}, lookup)


def test_build_calls_and_answer_mismatch_guard():
    lookup = {"a": SimpleNamespace(chunk_id="a", doc_type="policy", updated_at=None, text="A")}
    records = {"run1": {"g001": {"answer": "answer", "retrieved": [["a", 0.9]]}}}
    calls = build_calls([row()], records, {"run1": lookup})
    assert [(c["judge"], c["sample_id"]) for c in calls] == [("correct", "s001"), ("faithful", "s001")]
    assert calls[0]["args"]["facts"] == ["fact one", "fact two"]
    assert "ref_ans" not in calls[1]["args"]  # faithful never sees the reference answer
    records["run1"]["g001"]["answer"] = "a different answer"
    with pytest.raises(ValueError):
        build_calls([row()], records, {"run1": lookup})


def make_calls():
    return [{"sample_id": "s001", "golden_id": "g001", "mode": "full_kb", "judge": "correct",
             "args": {"query": "q?", "facts": ["f"], "ref_ans": "ref", "model_ans": "ans"}}]


def test_build_judge_record_flattens_success_and_error():
    call = make_calls()[0]
    good = build_judge_record(call, {"status": "SUCCESS", "judgement": JudgeVerdict(reason="why", verdict="N"),
                                     "metadata": {"token_used": {"prompt_token_count": 7}}}, "m", "v1")
    assert (good["verdict"], good["reason"], good["status"], good["error"]) == ("N", "why", "SUCCESS", None)
    assert good["token_counts"] == {"prompt_token_count": 7} and good["prompt_version"] == "v1"
    bad = build_judge_record(call, {"status": "ERROR", "error": "boom", "error_type": "server_error"}, "m", "v1")
    assert (bad["verdict"], bad["reason"], bad["token_counts"]) == (None, None, None)
    assert (bad["status"], bad["error"], bad["error_type"]) == ("ERROR", "boom", "server_error")


def test_run_calls_caches_and_resumes(tmp_path):
    out = tmp_path / "judge.jsonl"
    # first run: API error -> cached as ERROR, not as a verdict
    c1 = FakeClient([{"status": "ERROR", "error": "boom", "error_type": "server_error"}])
    written = run_calls(make_calls(), c1, out, "m", "v1", progress=lambda *_: None)
    assert written[0]["status"] == "ERROR" and written[0]["verdict"] is None
    assert load_judge_results(out) == {}
    # second run retries the failed call and caches the SUCCESS
    c2 = FakeClient([ok("N")])
    run_calls(make_calls(), c2, out, "m", "v1", progress=lambda *_: None)
    assert load_judge_results(out)[("s001", "correct")]["verdict"] == "N"
    # third run: everything cached, no API call
    c3 = FakeClient([])
    assert run_calls(make_calls(), c3, out, "m", "v1", progress=lambda *_: None) == [] and c3.n_calls == 0
    assert len(out.read_text().strip().splitlines()) == 2


def test_pair_labels_skips_unlabelled_and_missing():
    from src.evaluation.judge_scoring import pair_labels
    rows = [{"sample_id": "s1", "correct": "Y", "faithful": "Y"},
            {"sample_id": "s2", "correct": "N", "faithful": "N/A"},
            {"sample_id": "s3", "correct": "Y", "faithful": "Y"}]
    results = {("s1", "correct"): {"verdict": "Y"}, ("s2", "correct"): {"verdict": "Y"},
               ("s1", "faithful"): {"verdict": "N"}}
    c = pair_labels(rows, results, "correct")
    assert (c["ids"], c["human"], c["judge"], c["skipped"]) == (["s1", "s2"], ["Y", "N"], ["Y", "Y"], ["s3"])
    f = pair_labels(rows, results, "faithful")  # s2 is N/A -> not compared; s3 has no verdict
    assert (f["ids"], f["human"], f["judge"], f["skipped"]) == (["s1"], ["Y"], ["N"], ["s3"])
