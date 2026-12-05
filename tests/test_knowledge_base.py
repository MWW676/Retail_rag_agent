from pathlib import Path

from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import DATA_DIR, load_articles, load_knowledge_base, load_policy


def test_knowledge_base_is_policy_followed_by_articles():
    kb = load_knowledge_base()
    expected = load_policy(DATA_DIR / "policy.md") + load_articles(DATA_DIR / "help_articles")

    assert [(d.source, d.section, d.text) for d in kb] == [(d.source, d.section, d.text) for d in expected]
    assert {d.doc_type for d in kb} == {"policy", "help_article"}


def test_knowledge_base_chunk_ids_are_unique():
    chunk_ids = [c.chunk_id for c in chunk_documents(load_knowledge_base(), chunk_size=500)]
    assert len(chunk_ids) == len(set(chunk_ids))


def test_knowledge_base_reads_given_data_dir(tmp_path: Path):
    (tmp_path / "help_articles").mkdir()
    (tmp_path / "policy.md").write_text("# Policy\n\nOnly rule.\n", encoding="utf-8")
    (tmp_path / "help_articles" / "01_a.md").write_text("# A\n\nLast updated: 2026-01-01\n\nBody.\n", encoding="utf-8")

    kb = load_knowledge_base(tmp_path)

    assert [d.source for d in kb] == ["policy.md", "01_a.md"]
