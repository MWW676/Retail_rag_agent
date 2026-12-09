"""Build the clients and the retriever from the API key and a config. Entry points (main.py, scripts/)
call these instead of assembling the objects themselves."""
import os

from dotenv import load_dotenv

from src.core.config import AppConfig
from src.models.embedding_client import GeminiEmbedder
from src.models.gemini_client import GeminiClient
from src.retrieval.retriever import Retriever
from src.storage.vector_store import ChromaStore


def get_api_key() -> str:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY is not set. Put it in .env or in the environment.")
    return api_key


def build_llm(model: str) -> GeminiClient:
    return GeminiClient(api_key=get_api_key(), llm_model=model)


def build_embedder(model: str) -> GeminiEmbedder:
    return GeminiEmbedder(api_key=get_api_key(), embedding_model=model)


def build_retriever(config: AppConfig) -> Retriever:
    return Retriever(build_embedder(config.embedding_model), ChromaStore(chunk_size=config.chunk_size), config.top_k)
