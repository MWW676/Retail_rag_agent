import argparse
import logging
from src.core.config import load_config
from src.core.models import Chunk
from src.core.paths import CONFIGS_DIR
from src.ingestion.loader import load_knowledge_base
from src.ingestion.chunker import chunk_documents
from src.storage.vector_store import ChromaStore
from src.wiring import build_embedder

logging.basicConfig(level=logging.INFO)

def embedding_text(chunk: Chunk, heading_prefix: bool) -> str:
    """Text sent to the embedder. With heading_prefix, the section path goes in front
    ('Retail agent policy>Cancel pending order' -> 'Retail agent policy > Cancel pending order').
    The text stored in the vector store (and shown to the LLM) is always chunk.text."""
    if not heading_prefix:
        return chunk.text
    return f"{chunk.section.replace('>', ' > ')}\n{chunk.text}"


def build_index(embedding_model: str, chunk_size: int | None, heading_prefix: bool = False) -> None:
    chunks = chunk_documents(load_knowledge_base(), chunk_size)
    print(f"Chunk size:{chunk_size}, heading_prefix:{heading_prefix}, chunk counts:{len(chunks)}")

    embedder = build_embedder(embedding_model)
    texts = [embedding_text(chunk, heading_prefix) for chunk in chunks]
    embeddings = embedder.embed_documents(texts)

    vector_store = ChromaStore(chunk_size=chunk_size, heading_prefix=heading_prefix)
    vector_store.reset()
    vector_store.add(chunks, embeddings)


def parse_chunk_size(value: str) -> int | None:
    """'500' -> 500; 'none' -> None (one chunk per section)."""
    return None if value.lower() == "none" else int(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the vector index for one chunk size.")
    parser.add_argument("--chunk_size", type=parse_chunk_size, required=True,
                        help="Characters per chunk (e.g. 200), or 'none' for one chunk per section.")
    parser.add_argument("--heading_prefix", action="store_true",
                        help="Embed 'section path + text' instead of text only; writes a separate '_h' collection.")
    args = parser.parse_args()

    app_config = load_config(CONFIGS_DIR / "config.yaml")
    build_index(app_config.embedding_model, args.chunk_size, args.heading_prefix)


if __name__ == "__main__":
    main()
