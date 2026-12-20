import pytest

from src.core.models import GoldenItem, RequiredFact, SourceRef
from src.evaluation.retrieval_scoring import evaluate_retrieval, summarize_retrieval

LOOKUP = {
    "c-a": ("policy.md", "A"),
    "c-b": ("policy.md", "B"),
    "c-x": ("article.md", "X"),
    "c-y": ("article.md", "Y"),
}


def make_item(item_id, category, sections):
    facts = [RequiredFact(fact="f", source=SourceRef(source="policy.md", section=s)) for s in sections]
    return GoldenItem(
        id=item_id, question="q", category=category,
        reference_answer="r", required_facts=facts, origin="test",
    )


def make_record(*chunk_ids):
    return {"retrieved": [[cid, 0.9] for cid in chunk_ids]}


def test_evaluate_row_values():
    golden = [make_item("g1", "direct", ["A"])]
    records = {"g1": make_record("c-x", "c-a", "c-y")}  # gold is at rank 2

    row = evaluate_retrieval(records, golden, LOOKUP, ks=(1, 3))[0]

    assert row == {
        "golden_id": "g1", "category": "direct",
        "hit@1": False, "coverage@1": 0.0,
        "hit@3": True, "coverage@3": 1.0,
        "rr": 0.5,
    }


def test_evaluate_skips_items_without_required_facts():
    golden = [make_item("g1", "no_answer", []), make_item("g2", "direct", ["A"])]
    records = {"g2": make_record("c-a")}  # no record for g1 on purpose

    rows = evaluate_retrieval(records, golden, LOOKUP)

    assert [r["golden_id"] for r in rows] == ["g2"]


def test_evaluate_missing_record_raises():
    golden = [make_item("g1", "direct", ["A"])]
    with pytest.raises(ValueError):
        evaluate_retrieval({}, golden, LOOKUP)


def test_evaluate_unknown_chunk_id_raises():
    golden = [make_item("g1", "direct", ["A"])]
    records = {"g1": make_record("c-unknown")}
    with pytest.raises(KeyError):
        evaluate_retrieval(records, golden, LOOKUP)


def test_summarize_overall_by_category_and_missed():
    per_item = [
        {"golden_id": "g1", "category": "direct", "hit@1": True, "coverage@1": 1.0,
         "hit@3": True, "coverage@3": 1.0, "rr": 1.0},
        {"golden_id": "g2", "category": "direct", "hit@1": False, "coverage@1": 0.0,
         "hit@3": True, "coverage@3": 0.5, "rr": 0.5},
        {"golden_id": "g3", "category": "multi_chunk", "hit@1": False, "coverage@1": 0.0,
         "hit@3": False, "coverage@3": 0.0, "rr": 0.0},
    ]

    s = summarize_retrieval(per_item)

    assert s["n_items"] == 3
    assert s["overall"]["hit@1"] == pytest.approx(1 / 3)
    assert s["overall"]["hit@3"] == pytest.approx(2 / 3)
    assert s["overall"]["coverage@3"] == pytest.approx(0.5)
    assert s["overall"]["mrr"] == pytest.approx(0.5)
    assert s["by_category"]["direct"] == {
        "n": 2, "hit@3": 1.0, "coverage@3": 0.75, "mrr": 0.75,
    }
    assert s["by_category"]["multi_chunk"]["hit@3"] == 0.0
    assert s["missed"] == ["g3"]


def test_item_added_after_the_run_is_skipped_not_an_error():
    from src.core.models import GoldenItem
    from src.evaluation.retrieval_scoring import evaluate_retrieval
    fact = {"fact": "f", "source": {"source": "a.md", "section": "S"}}
    old = GoldenItem(id="g001", question="q", category="direct", reference_answer="r", required_facts=[fact], origin="o")
    new = GoldenItem(id="g002", question="q2", category="direct", reference_answer="r", required_facts=[fact], origin="o", added_at="2026-12-20")
    with pytest.raises(ValueError):
        evaluate_retrieval({}, [old], {})  # an old item with no record is still an error
    assert evaluate_retrieval({}, [new], {}) == []
