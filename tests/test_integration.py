import os
import pytest
from pathlib import Path
from dotenv import load_dotenv
from src.core.config import load_config
from src.storage.vector_store import ChromaStore
from src.models.gemini_client import GeminiClient
from src.models.embedding_client import GeminiEmbedder
from src.retrieval.retriever import Retriever
from src.generation.generator import generate_answer

@pytest.fixture(scope="module")
def live_setup():
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    config = load_config(Path(__file__).resolve().parent.parent / "configs" / "config.yaml")
    embedder = GeminiEmbedder(api_key=api_key, embedding_model=config.embedding_model)
    retriever = Retriever(embedder, ChromaStore(chunk_size=config.chunk_size), config.top_k)
    llm = GeminiClient(api_key=api_key, llm_model=config.llm_model)
    return config, retriever, llm

@pytest.mark.integration
def test_gemini_embedder(live_setup):
    config, retriever, _ = live_setup
    retrieved_results = retriever.retrieve(question="Can I cancel an order that is still pending?")
    assert len(retrieved_results) == config.top_k

@pytest.mark.integration
def test_gemini_client_generate_content(live_setup):
    config, retriever, llm = live_setup
    query="Can I cancel an order that is still pending?"
    retrieved_results = retriever.retrieve(question=query)
    result = generate_answer(question=query, retrieved=retrieved_results, llm=llm,
                             prompt_version=config.prompt_version, temperature=config.temperature)

    assert result["status"] == "SUCCESS", result.get("error")
    assert result["answer"].answer
