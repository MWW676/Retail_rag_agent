import json

from src.core.models import GoldenItem
from src.evaluation.generation_scoring import evaluate_generation, summarize_generation
from src.evaluation.retrieval_scoring import load_latest_records


def make_item(item_id, category="direct"):
    return GoldenItem(id=item_id, question="q", category=category, reference_answer="r",
                      required_facts=[], origin="test")


def make_record(retrieved_ids, cited, refused=False, answer="ok"):
    return {"retrieved": [[cid, 0.9] for cid in retrieved_ids], "cited_chunk_ids": cited, "refused": refused,
            "answer": answer}


def test_evaluate_generation_flags_ids_outside_the_record_context():
    golden = [make_item("g1"), make_item("g2")]
    records = {
        "g1": make_record(["c-a", "c-b"], ["c-a"]),
        "g2": make_record(["c-a"], ["c-a", "c-typo"]),
    }

    rows = evaluate_generation(records, golden)

    assert [(r["golden_id"], r["invalid_citations"]) for r in rows] == [("g1", []), ("g2", ["c-typo"])]


def test_evaluate_generation_handles_refusal_without_citations():
    rows = evaluate_generation({"g1": make_record(["c-a"], None, refused=True)}, [make_item("g1", "no_answer")])

    assert rows == [{"golden_id": "g1", "category": "no_answer", "refused": True, "refusal": "correct_refusal",
                     "n_cited": 0, "invalid_citations": [], "leaked_sources": []}]


def test_summarize_generation_reports_missing_items_and_invalid_citations():
    golden = [make_item("g1"), make_item("g2"), make_item("g3")]
    records = {"g1": make_record(["c-a"], ["c-x"]), "g2": make_record(["c-a"], ["c-a"], refused=True)}

    summary = summarize_generation(evaluate_generation(records, golden), golden)

    assert summary["n_items"] == 2 and summary["missing"] == ["g3"]
    assert summary["n_refused"] == 1
    assert summary["invalid_citation_items"] == [("g1", "direct", ["c-x"])]


def test_load_latest_records_success_only_skips_later_failures(tmp_path):
    log = tmp_path / "runs.jsonl"
    lines = [
        {"run_id": "r1", "golden_id": "g1", "status": "ERROR", "n": 1},
        {"run_id": "r1", "golden_id": "g1", "status": "SUCCESS", "n": 2},
        {"run_id": "r1", "golden_id": "g1", "status": "ERROR", "n": 3},
        {"run_id": "r1", "golden_id": "g2", "status": "ERROR", "n": 4},
    ]
    log.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")

    assert load_latest_records(log, "r1", success_only=True) == {"g1": lines[1]}
    assert load_latest_records(log, "r1") == {"g1": lines[2], "g2": lines[3]}


def test_summarize_generation_counts_refusal_outcomes():
    golden = [make_item("g1", "no_answer"), make_item("g2", "no_answer"), make_item("g3"), make_item("g4")]
    records = {
        "g1": make_record(["c-a"], [], refused=True),
        "g2": make_record(["c-a"], ["c-a"], refused=False),
        "g3": make_record(["c-a"], [], refused=True),
        "g4": make_record(["c-a"], ["c-a"], refused=False),
    }

    summary = summarize_generation(evaluate_generation(records, golden), golden)

    assert summary["refusal_counts"] == {"correct_refusal": 1, "missed_refusal": 1, "false_refusal": 1, "answered": 1}
    assert (summary["n_no_answer"], summary["n_answerable"]) == (2, 2)
    assert summary["missed_refusals"] == ["g2"]
    assert summary["false_refusals"] == [("g3", "direct")]


def test_summarize_generation_reports_answers_that_leak_source_names():
    golden = [make_item("g1"), make_item("g2")]
    records = {
        "g1": make_record(["c-a"], ["c-a"], answer="Only pending orders (01_how_to_cancel_an_order.md-x-0)."),
        "g2": make_record(["c-a"], ["c-a"], answer="Yes."),
    }

    summary = summarize_generation(evaluate_generation(records, golden), golden)

    assert summary["n_with_leaked_source"] == 1
    assert summary["leaked_source_items"] == [("g1", "direct", ["01_how_to_cancel_an_order.md"])]
