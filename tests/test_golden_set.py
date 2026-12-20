from pathlib import Path
from src.evaluation.golden_set_loader import golden_set_loader
from src.core.models import GoldenItem
from src.ingestion.loader import load_policy, load_articles

def test_golden_set_loader():
    golden_items = golden_set_loader()

    original = [item for item in golden_items if not item.added_at]  # items promoted from live questions carry added_at
    assert len(original) == 50, "Expected the 50 original golden items"
    assert all(isinstance(item, GoldenItem) for item in golden_items), "All items should be instances of GoldenItem"

    assert len(set([item.id for item in golden_items])) == len(golden_items), "All items should have unique IDs"

    for item in golden_items:
        if item.category == "no_answer":
            assert item.required_facts == [], "Required facts should be empty for 'no_answer' category"
        elif not item.required_facts:
            assert item.category == "no_answer", "Only 'no_answer' category should have empty required facts"

def test_golden_sources_exists_in_knowledge_base():
    docs = load_policy(Path("data/policy.md")) + load_articles(Path("data/help_articles"))
    known = {(d.source, d.section) for d in docs}

    for item in golden_set_loader():
        for fact in item.required_facts:
            ref = (fact.source.source, fact.source.section)
            assert ref in known, f"{item.id}: {ref} not found in knowledge base"
