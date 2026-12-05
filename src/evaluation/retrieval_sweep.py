from src.core.models import GoldenItem
from src.storage.vector_store import ChromaStore

def retrieve_ranked(golden: list[GoldenItem], query_embeddings: dict[str, list[float]], store: ChromaStore, max_k: int) -> dict[str, dict]:
    out = {}
    for item in golden:
        if not item.required_facts:
            continue
        golden_id = item.id
        embedded_query = query_embeddings[golden_id]
        retrieved = store.search(embedded_query,max_k)
        out[golden_id] = {"golden_id": golden_id, "retrieved": [(chunk.chunk_id, score) for chunk, score in retrieved]}

    return out
