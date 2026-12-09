from pathlib import Path

import pytest
from src.core.models import JudgeVerdict
from src.evaluation.judge import judge_correct, judge_faithful
from src.models.errors import INVALID_OUTPUT, RATE_LIMIT

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "src" / "prompts"


class FakeClient:
    """Stands in for GeminiClient: returns a canned response and records the call."""
    def __init__(self, response):
        self.response = response
        self.calls = []

    def generate_text(self, user_msg, sys_instructions="", temperature=1.0):
        self.calls.append({"user_msg": user_msg, "temperature": temperature})
        return self.response


def ok(result):
    return {"status": "SUCCESS", "result": result, "metadata": {"model": "fake"}}


CORRECT_ARGS = dict(query="Can I return an item?", facts=["Only delivered orders can be returned"],
                    ref_ans="Yes, once the order is delivered.", model_ans="Yes, once delivered.")
CHUNKS = [{"chunk_id": "10_how_to_return_items.md-How to return items-0", "doc_type": "help",
           "updated_at": None, "text": "You can return items once the status is delivered."}]


@pytest.mark.parametrize("verdict", ["Y", "N"])
def test_judge_correct_returns_judgement(verdict):
    llm = FakeClient(ok({"reason": "because", "verdict": verdict}))
    res = judge_correct(llm=llm, prompt_version="v1", **CORRECT_ARGS)
    assert res["status"] == "SUCCESS"
    assert res["judgement"] == JudgeVerdict(reason="because", verdict=verdict)
    assert res["metadata"] == {"model": "fake"}


def test_judge_correct_prompt_has_inputs_and_temperature_zero():
    llm = FakeClient(ok({"reason": "r", "verdict": "Y"}))
    judge_correct(llm=llm, prompt_version="v1", **CORRECT_ARGS)
    call = llm.calls[0]
    assert call["temperature"] == 0.0
    assert "Only delivered orders can be returned" in call["user_msg"]
    assert "Yes, once delivered." in call["user_msg"]
    assert '"verdict"' in call["user_msg"]  # schema_str rendered


def test_judge_faithful_prompt_has_context_and_no_reference():
    llm = FakeClient(ok({"reason": "r", "verdict": "Y"}))
    res = judge_faithful("Can I return an item?", CHUNKS, "Yes, once delivered.", llm=llm, prompt_version="v1")
    assert res["judgement"].verdict == "Y"
    msg = llm.calls[0]["user_msg"]
    assert "You can return items once the status is delivered." in msg
    assert "REFERENCE ANSWER START" not in msg


def test_unknown_prompt_version_fails_loudly():
    with pytest.raises(Exception):
        judge_correct(llm=FakeClient(ok({})), prompt_version="v999", **CORRECT_ARGS)


def test_api_error_is_passed_through_like_the_generator():
    error = {"status": "ERROR", "error": "429", "error_type": RATE_LIMIT}
    res = judge_correct(llm=FakeClient(error), prompt_version="v1", **CORRECT_ARGS)
    assert res == error


@pytest.mark.parametrize("bad", [
    {"reason": "r"},                      # no verdict
    {"verdict": "Y"},                     # no reason
    {"reason": "r", "verdict": "Yes"},    # not exactly Y/N
    {"reason": "r", "verdict": "y"},
    {"reason": "r", "verdict": None},
    ["Y"],                                # not an object
])
def test_malformed_output_is_error_not_N(bad):
    res = judge_correct(llm=FakeClient(ok(bad)), prompt_version="v1", **CORRECT_ARGS)
    assert res["status"] == "ERROR" and "judgement" not in res and res["error_type"] == INVALID_OUTPUT


@pytest.mark.parametrize("version", sorted(f.stem.removeprefix("judge_correct_") for f in PROMPTS_DIR.glob("judge_correct_v*.md")))
def test_every_judge_prompt_version_renders(version):
    """Each prompt version must render with the variables the code passes, and both judges must have the version."""
    llm = FakeClient(ok({"reason": "r", "verdict": "Y"}))
    assert judge_correct(llm=llm, prompt_version=version, **CORRECT_ARGS)["status"] == "SUCCESS"
    assert judge_faithful("q?", CHUNKS, "a", llm=llm, prompt_version=version)["status"] == "SUCCESS"
