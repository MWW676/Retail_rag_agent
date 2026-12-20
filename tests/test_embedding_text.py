from scripts.rag.build_index import embedding_text
from src.core.models import Chunk


def make_chunk(section: str) -> Chunk:
    return Chunk(chunk_id="x-0", text="Pending orders can be cancelled.", source="policy.md",
                 section=section, doc_type="policy", updated_at=None)


def test_embedding_text_without_prefix_is_chunk_text():
    chunk = make_chunk("Retail agent policy>Cancel pending order")
    assert embedding_text(chunk, heading_prefix=False) == "Pending orders can be cancelled."


def test_embedding_text_with_prefix_puts_section_path_first():
    chunk = make_chunk("Retail agent policy>Cancel pending order")
    assert embedding_text(chunk, heading_prefix=True) == (
        "Retail agent policy > Cancel pending order\nPending orders can be cancelled."
    )
