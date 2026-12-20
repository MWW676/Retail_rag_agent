"""Offline check of scripts/ragas/ragas_compare.py: the tracing wrapper, retry and scoring path with a fake model (no network)."""
import pytest

pytest.importorskip("ragas")

from ragas.embeddings.base import BaseRagasEmbedding  # noqa: E402

from scripts.ragas import ragas_compare as rc  # noqa: E402


class FakeInner:
    """Stands in for ragas's InstructorLLM: returns canned structured outputs by response model name."""
    def __init__(self, fail_first=0, error="503 UNAVAILABLE"):
        self.calls = 0
        self.fail_first = fail_first
        self.error = error

    def generate(self, prompt, response_model):
        self.calls += 1
        if self.calls <= self.fail_first:
            raise RuntimeError(self.error)
        name = response_model.__name__
        if name == "StatementGeneratorOutput":
            return response_model.model_validate({"statements": ["A is true.", "B is true."]})
        if name == "NLIStatementOutput":
            return response_model.model_validate({"statements": [
                {"statement": "A is true.", "reason": "stated", "verdict": 1},
                {"statement": "B is true.", "reason": "not stated", "verdict": 0}]})
        if name == "ClassificationWithReason":
            return response_model.model_validate({
                "TP": [{"statement": "A is true.", "reason": "r"}], "FP": [{"statement": "B is true.", "reason": "r"}], "FN": []})
        if name == "DiscreteResponseModel":
            self.last_prompt = prompt
            return response_model.model_validate({"reason": "one fact missing", "value": "N"})
        raise AssertionError(name)


class FakeEmbeddings(BaseRagasEmbedding):
    def embed_text(self, text, **kwargs):
        return [1.0, 0.0]

    async def aembed_text(self, text, **kwargs):
        return [1.0, 0.0]

    def embed_texts(self, texts, **kwargs):
        return [[1.0, 0.0] for _ in texts]

    async def aembed_texts(self, texts, **kwargs):
        return [[1.0, 0.0] for _ in texts]


FAITH_ROW = {"sample_id": "s1:inj", "golden_id": "g1", "user_input": "q", "response": "A is true. B is true.",
             "retrieved_contexts": ["A is true."]}
CORRECT_ROW = {"sample_id": "s2", "golden_id": "g2", "user_input": "q", "response": "A is true. B is true.",
               "reference": "A is true."}


def test_faithfulness_scores_supported_share_and_records_calls():
    llm = rc.make_tracing_llm(FakeInner(), min_interval=0)
    metric = rc.build_metric("faithful", llm, None)
    assert rc.score_row(metric, "faithful", FAITH_ROW) == 0.5
    assert len(llm.trace) == 2  # statement split + verdicts
    assert llm.trace[1]["response"]["statements"][1]["verdict"] == 0


def test_correctness_combines_f1_and_similarity():
    llm = rc.make_tracing_llm(FakeInner(), min_interval=0)
    metric = rc.build_metric("correct", llm, FakeEmbeddings())
    score = rc.score_row(metric, "correct", CORRECT_ROW)
    # F1 = 1 / (1 + 0.5 * (1 + 0)) = 2/3; similarity of identical vectors = 1; weights 0.75 / 0.25
    assert score == pytest.approx(0.75 * (2 / 3) + 0.25 * 1.0)
    assert len(llm.trace) == 3  # response statements, reference statements, classification


def test_transient_error_is_retried(monkeypatch):
    monkeypatch.setattr(rc.time, "sleep", lambda s: None)
    inner = FakeInner(fail_first=1)
    llm = rc.make_tracing_llm(inner, min_interval=0)
    assert llm.generate("p", __import__("ragas.metrics.collections.faithfulness.util", fromlist=["x"]).StatementGeneratorOutput).statements
    assert inner.calls == 2


def test_other_error_is_not_retried(monkeypatch):
    monkeypatch.setattr(rc.time, "sleep", lambda s: None)
    inner = FakeInner(fail_first=5, error="400 INVALID_ARGUMENT bad request")
    llm = rc.make_tracing_llm(inner, min_interval=0)
    from ragas.metrics.collections.faithfulness.util import StatementGeneratorOutput
    with pytest.raises(RuntimeError):
        llm.generate("p", StatementGeneratorOutput)
    assert inner.calls == 1


def test_our_prompt_goes_through_discrete_metric_unchanged_even_with_braces():
    inner = FakeInner()
    llm = rc.make_tracing_llm(inner, min_interval=0)
    metric = rc.build_metric("correct", llm, None, "ours")
    our = "Rule 1 {not a placeholder} and {{two}}.\n[MODEL ANSWER START]\nanswer {x}\n[MODEL ANSWER END]\n"
    row = {"our_prompt": our}
    assert rc.score_row(metric, "correct", row, "ours", llm) == "N"
    assert inner.last_prompt == our  # RAGAS adds nothing around it
    assert llm.trace[0]["response"] == {"reason": "one fact missing", "value": "N"}
