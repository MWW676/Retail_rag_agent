"""Ask a question and see every step: embed, retrieve, prompt, generate.

live  -> calls the real pipeline (needs GEMINI_API_KEY and the Gemini free tier is slow and flaky)
replay -> rebuilds the same trace from a saved run record; no API call, so it always works
"""
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from webapp.api import deps
from webapp.api.judges import judge_verdicts
from webapp.api.labels import labels_for_run
from webapp.api.routes_index import project
from src.core.config import AppConfig
from src.core.models import Chunk
from src.generation.generator import build_prompt
from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import load_knowledge_base
from src.models.embedding_client import GeminiEmbedder
from src.models.gemini_client import GeminiClient
from src.pipeline import retail_rag_agent
from src.retrieval.retriever import Retriever
from src.storage.vector_store import ChromaStore

router = APIRouter(prefix="/api/search", tags=["search"])


class RunConfig(BaseModel):
    llm_model: str = "gemma-4-26b-a4b-it"
    embedding_model: str = "gemini-embedding-001"
    temperature: float = 0
    chunk_size: int | None = 500
    top_k: int = 5
    prompt_version: str = "v3"
    context_mode: str = "retrieved"
    heading_prefix: bool = False


class AskRequest(BaseModel):
    question: str
    config: RunConfig = RunConfig()


class ReplayRequest(BaseModel):
    run_id: str
    golden_id: str


class _RecordingEmbedder:
    """Delegates to the real embedder and remembers the last query vector, so the map page can
    place the query without a second API call."""
    def __init__(self, inner: GeminiEmbedder):
        self.inner = inner
        self.last_query_vector: list[float] | None = None

    def embed_query(self, text: str):
        self.last_query_vector = self.inner.embed_query(text)
        return self.last_query_vector

    def __getattr__(self, name):
        return getattr(self.inner, name)


def _chunk_view(rank: int, chunk: Chunk, score: float | None, gold: set, cited: set) -> dict:
    return {"rank": rank, "chunk_id": chunk.chunk_id, "score": score, "source": chunk.source,
            "section": chunk.section, "doc_type": chunk.doc_type, "updated_at": chunk.updated_at,
            "chars": len(chunk.text), "text": chunk.text,
            "is_gold": (chunk.source, chunk.section) in gold if gold else None,
            "is_cited": chunk.chunk_id in cited}


def _gold_for(golden_id: str | None) -> tuple[set, dict | None]:
    if not golden_id:
        return set(), None
    for item in deps.golden_items():
        if item.id == golden_id:
            gold = {(f.source.source, f.source.section) for f in item.required_facts}
            return gold, {"id": item.id, "category": item.category, "reference_answer": item.reference_answer,
                          "required_facts": [{"fact": f.fact, "source": f.source.source, "section": f.source.section}
                                             for f in item.required_facts],
                          "notes": item.notes}
    return set(), None


@router.get("/status")
def status():
    return {"live_available": deps.live_available()}


@router.post("/ask")
def ask(req: AskRequest):
    if not deps.live_available():
        raise HTTPException(503, "Live search needs GEMINI_API_KEY. Use replay instead.")
    cfg = req.config
    app_cfg = AppConfig(**cfg.model_dump(exclude={"heading_prefix"}))
    key = deps.api_key()
    embedder = _RecordingEmbedder(GeminiEmbedder(api_key=key, embedding_model=app_cfg.embedding_model))
    llm = GeminiClient(api_key=key, llm_model=app_cfg.llm_model)
    store = ChromaStore(chunk_size=app_cfg.chunk_size, heading_prefix=cfg.heading_prefix)
    retriever = Retriever(embedder, store, app_cfg.top_k)

    t0 = time.perf_counter()
    try:
        retrieved, result, timings = retail_rag_agent(req.question, retriever, llm, app_cfg)
    except Exception as e:  # for example an empty index
        return {"status": "ERROR", "error": f"{type(e).__name__}: {e}", "error_type": "pipeline",
                "question": req.question, "config": cfg.model_dump()}
    system, user = build_prompt(req.question, retrieved, app_cfg.prompt_version)
    answer = result["answer"] if result["status"] == "SUCCESS" else None
    cited = set(answer.cited_chunk_ids) if answer else set()
    query_point = None
    if embedder.last_query_vector is not None:
        try:
            query_point = project(store.collection_name, embedder.last_query_vector)
        except Exception:
            query_point = None
    return {
        "status": result["status"], "error": result.get("error"), "error_type": result.get("error_type"),
        "question": req.question, "config": cfg.model_dump(), "collection": store.collection_name,
        "retrieved": [_chunk_view(i + 1, c, s, set(), cited) for i, (c, s) in enumerate(retrieved)],
        "prompt": {"system": system, "user": user},
        "answer": answer.model_dump() if answer else None,
        "tokens": result["metadata"]["token_used"] if answer else None,
        "timings": timings, "total_ms": round((time.perf_counter() - t0) * 1000),
        "query_point": query_point, "gold": None, "mode": "live",
    }


def _usage(tc: dict | None) -> dict | None:
    """Token counts of one saved call. Thinking tokens are the total minus input and output when the
    API left the field empty (it does for models that did not think)."""
    if not tc or tc.get("prompt_token_count") is None:
        return None
    prompt, out, total = tc.get("prompt_token_count") or 0, tc.get("candidates_token_count") or 0, tc.get("total_token_count") or 0
    thinking = tc.get("thoughts_token_count")
    return {"input": prompt, "output": out, "total": total,
            "thinking": thinking if thinking is not None else max(0, total - prompt - out)}


@router.post("/replay")
def replay(req: ReplayRequest):
    records = [r for r in deps.read_run_log() if r.get("run_id") == req.run_id and r.get("golden_id") == req.golden_id]
    if not records:
        raise HTTPException(404, "No record for that run and question.")
    rec = records[-1]
    cfg = rec["config"]
    size = cfg.get("chunk_size")
    lookup = {c.chunk_id: c for c in chunk_documents(load_knowledge_base(), chunk_size=size)}
    missing = [cid for cid, _ in rec["retrieved"] if cid not in lookup]
    pairs = [(lookup[cid], score) for cid, score in rec["retrieved"] if cid in lookup]
    gold, golden = _gold_for(req.golden_id)
    cited = set(rec.get("cited_chunk_ids") or [])
    mode = deps.run_mode(cfg)
    prompt = None
    try:
        s, u = build_prompt(rec["question"], pairs, cfg.get("prompt_version", "v3"))
        prompt = {"system": s, "user": u}
    except Exception:
        prompt = None
    label = labels_for_run(req.run_id).get(req.golden_id)
    shown = pairs if mode == "retrieved" else pairs[:0]  # full_kb: the whole KB is the context
    return {
        "status": rec["status"], "error": rec.get("error"), "error_type": rec.get("error_type"),
        "question": rec["question"], "config": cfg, "mode": "replay", "context_mode": mode,
        "collection": f"policy_cs{size}" if size else "policy_cs_full",
        "retrieved": [_chunk_view(i + 1, c, s, gold, cited) for i, (c, s) in enumerate(shown)],
        "n_context_chunks": len(pairs), "missing_chunk_ids": missing,
        "prompt": prompt,
        "answer": {"answer": rec["answer"], "cited_chunk_ids": rec["cited_chunk_ids"], "refused": rec["refused"]}
        if rec["status"] == "SUCCESS" else None,
        "tokens": (rec.get("token_counts") or {}).get("token_used"),
        "usage": _usage(rec.get("token_counts")),
        "prompt_chars": len(prompt["system"]) + len(prompt["user"]) if prompt else None,
        "timings": {"retrieval_ms": rec.get("retrieval_ms"), "generation_ms": rec.get("generation_ms")},
        "query_point": None, "gold": golden,
        "label": {k: label[k] for k in ("faithful", "correct", "note", "split")} if label else None,
        "judge": judge_verdicts(label.get("sample_id"), label.get("split")) if label else None,
    }
