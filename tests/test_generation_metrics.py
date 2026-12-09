import pytest
from src.evaluation.generation_metrics import invalid_citations, refusal_outcome, leaked_sources

def test_all_citations_valid():
    res = invalid_citations(
    ["policy.md-Retail agent policy>Cancel pending order-0"],
    ["policy.md-Retail agent policy>Cancel pending order-0", "01_how_to_cancel_an_order.md-How to cancel an order-0"],
)
    assert res == [], "All citations should be valid"

def test_some_citations_invalid():
    res = invalid_citations(
        ["13_why_we_ask_you_to_confirm_before_changes.md-Why we ask you to_confirm_before_changes-0"],
        ["13_why_we_ask_you_to_confirm_before_changes.md-Why we ask you to confirm before changes-0"],
    )
    assert res == ["13_why_we_ask_you_to_confirm_before_changes.md-Why we ask you to_confirm_before_changes-0"], "Expected invalid citation not found"

@pytest.mark.parametrize("category,refused,expected", [
    ("no_answer", True, "correct_refusal"),
    ("no_answer", False, "missed_refusal"),
    ("direct", True, "false_refusal"),
    ("direct", False, "answered")
])
def test_refusal_outcome(category, refused, expected):
    assert refusal_outcome(category, refused) == expected

@pytest.mark.parametrize("answer,expected", [
    ("Please refer to the policy.md file for more information.", ["policy.md"]),
    ("You can find the details in 01_how_to_cancel_an_order.md and policy.md.", ["01_how_to_cancel_an_order.md", "policy.md"]),
    ("No relevant sources found.", []),
])
def test_leaked_sources(answer, expected):
    assert leaked_sources(answer) == expected
