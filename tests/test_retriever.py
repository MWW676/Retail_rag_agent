from unittest.mock import MagicMock
import pytest
from src.retrieval.retriever import Retriever

@pytest.fixture
def fake_embedder():
    return MagicMock()

@pytest.fixture
def fake_store():
    return MagicMock()

def test_empty_collection_value_error(fake_store, fake_embedder):
    fake_store.search.return_value = []

    retriever = Retriever(fake_embedder, fake_store, 3)
    with pytest.raises(ValueError):
        retriever.retrieve("q")

def test_retrieve_passes_embedding_and_k(fake_embedder, fake_store, sample_chunks):
    fake_embedder.embed_query.return_value = [0.1, 0.2, 0.3]
    fake_store.search.return_value = sample_chunks

    retriever = Retriever(fake_embedder, fake_store, top_k=5)
    results = retriever.retrieve("Can I cancel?")

    fake_embedder.embed_query.assert_called_once_with("Can I cancel?")
    fake_store.search.assert_called_once_with([0.1, 0.2, 0.3], 5)
    assert results == sample_chunks
