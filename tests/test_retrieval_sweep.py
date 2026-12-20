from scripts.rag.retrieval_sweep import avg_context_chars, variant_label
from src.core.models import Chunk, GoldenItem, RequiredFact, SourceRef
from src.evaluation.retrieval_scoring import evaluate_retrieval
from src.evaluation.retrieval_sweep import retrieve_ranked


def make_chunk(chunk_id, section):
    return Chunk(chunk_id=chunk_id, text="t", source="policy.md", section=section,
                 doc_type="policy", updated_at=None)


def make_item(item_id, sections):
    facts = [RequiredFact(fact="f", source=SourceRef(source="policy.md", section=s)) for s in sections]
    return GoldenItem(id=item_id, question="q", category="direct", reference_answer="r",
                      required_facts=facts, origin="test")


class FakeStore:
    """Returns the same ranking for any query, cut to k, and remembers the calls."""

    def __init__(self, ranking):
        self.ranking = ranking
        self.calls = []

    def search(self, query_embedding, k):
        self.calls.append((query_embedding, k))
        return self.ranking[:k]


RANKING = [(make_chunk("c-x", "X"), 0.9), (make_chunk("c-a", "A"), 0.8), (make_chunk("c-y", "Y"), 0.7)]


def test_retrieve_ranked_returns_chunk_ids_and_scores_in_order():
    store = FakeStore(RANKING)
    out = retrieve_ranked([make_item("g1", ["A"])], {"g1": [0.1]}, store, max_k=2)

    assert out == {"g1": {"golden_id": "g1", "retrieved": [("c-x", 0.9), ("c-a", 0.8)]}}
    assert store.calls == [([0.1], 2)]


def test_retrieve_ranked_skips_items_without_required_facts():
    store = FakeStore(RANKING)
    out = retrieve_ranked([make_item("g1", []), make_item("g2", ["A"])], {"g2": [0.2]}, store, max_k=3)

    assert list(out) == ["g2"]
    assert len(store.calls) == 1


def test_retrieve_ranked_output_feeds_evaluate_retrieval():
    lookup = {"c-x": ("policy.md", "X"), "c-a": ("policy.md", "A"), "c-y": ("policy.md", "Y")}
    golden = [make_item("g1", ["A"])]
    records = retrieve_ranked(golden, {"g1": [0.1]}, FakeStore(RANKING), max_k=3)

    row = evaluate_retrieval(records, golden, lookup, ks=(1, 3))[0]

    assert (row["hit@1"], row["hit@3"], row["rr"]) == (False, True, 0.5)


def test_avg_context_chars_sums_top_k_text_lengths():
    records = {"g1": {"retrieved": [("a", 0.9), ("b", 0.8), ("c", 0.7)]},
               "g2": {"retrieved": [("c", 0.9), ("a", 0.8), ("b", 0.7)]}}
    text_len = {"a": 10, "b": 20, "c": 30}

    assert avg_context_chars(records, text_len, k=2) == (30 + 40) / 2


def test_variant_label():
    assert variant_label(300, False) == "300"
    assert variant_label(300, True) == "300+h"
    assert variant_label(None, False) == "None"
