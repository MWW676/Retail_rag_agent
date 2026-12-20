from src.core.config import load_config
from src.core.paths import CONFIGS_DIR
from src.retrieval.retriever import Retriever
from src.wiring import build_retriever

def search_demo(query: str, retriever: Retriever, k: int) -> None:
    retrieved_results = retriever.retrieve(query)
    results = [(chunk.chunk_id, score) for chunk, score in retrieved_results]
    print(f"Question: {query}")
    print(f"Top {k} results: {results}")


if __name__ == "__main__":
    question_list = [
        "Can I cancel an order that is still pending?",
        "How do I get a refund for something I received?",
        "Can I change the payment method on my order?",
        "Can I exchange an item for a different size?",
        "Do you offer gift wrapping?"
    ]

    app_config = load_config(CONFIGS_DIR / "config.yaml")
    retriever = build_retriever(app_config)

    for question in question_list:
        search_demo(question, retriever, app_config.top_k)
