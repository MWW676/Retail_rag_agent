import pytest

from src.core.models import GoldenItem, RequiredFact, SourceRef
from src.evaluation.retrieval_scoring import describe_retrieval, evaluate_retrieval, summarize_retrieval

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


def test_describe_shows_where_each_required_section_ranked_and_what_came_back():
    golden = [make_item("g1", "multi_chunk", ["A", "B"]), make_item("g2", "direct", ["A"]), make_item("g3", "direct", ["B"])]
    golden.append(make_item("g4", "no_answer", []))
    records = {"g1": make_record("c-x", "c-a", "c-y"), "g2": make_record("c-x", "c-y"), "g3": make_record("c-b")}
    out = {d["golden_id"]: d for d in describe_retrieval(records, golden, LOOKUP, k=3)}
    assert list(out) == ["g1", "g2", "g3"]  # no_answer has nothing to retrieve, so it is not scored
    g1 = out["g1"]
    assert g1["status"] == "partial" and (g1["n_sections"], g1["n_found"], g1["first_rank"]) == (2, 1, 2)
    assert [(r["section"], r["rank"]) for r in g1["required"]] == [("A", 2), ("B", None)]
    assert [(c["rank"], c["section"], c["is_required"]) for c in g1["retrieved"]] == [(1, "X", False), (2, "A", True), (3, "Y", False)]
    assert out["g2"]["status"] == "missed" and out["g2"]["first_rank"] is None
    assert out["g3"]["status"] == "all" and out["g3"]["first_rank"] == 1


def test_describe_only_looks_at_the_top_k_but_first_rank_looks_further():
    golden = [make_item("g1", "direct", ["B"])]
    records = {"g1": make_record("c-x", "c-y", "c-b")}
    d = describe_retrieval(records, golden, LOOKUP, k=2)[0]
    assert d["status"] == "missed" and len(d["retrieved"]) == 2 and d["required"][0]["rank"] is None
    assert d["first_rank"] == 3  # matches evaluate_retrieval's rr, which reads the whole list
