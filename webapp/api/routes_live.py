"""Ask a new question in three steps, so the page can show real progress.

  POST /api/live/retrieve  embed the question and search the index
  POST /api/live/generate  build the prompt, call the model, append the record to live.jsonl
  POST /api/live/judge     faithfulness judge on that record, cached next to the other judge verdicts

Each live record goes into data/runs/live.jsonl (its own file, same record layout as the run log, with run_id "live",
golden_id null and source "live"). No metric script or /api/runs reads that file, so live questions never reach a metric
until one is promoted to the golden set (then a copy with its golden_id is appended to runs.jsonl).
The three steps are stateless: the page sends back what the previous step returned.
"""
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from webapp.api import deps
from webapp.api.judges import JUDGE_MODEL, PREFERRED
from webapp.api.routes_search import RunConfig, _chunk_view, _usage
from src.core.config import AppConfig
from src.core.paths import JUDGE_DIR
from src.evaluation.judge import judge_faithful
from src.evaluation.judge_scoring import build_faithful_chunks, build_judge_record, load_judge_results
from src.generation.generator import build_prompt, generate_answer
from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import load_knowledge_base
from src.models.embedding_client import GeminiEmbedder
from src.models.gemini_client import GeminiClient
from src.pipeline import build_run_record
from src.retrieval.retriever import Retriever
from src.storage.vector_store import ChromaStore
from src.utils.run_logger import log_run, read_records

router = APIRouter(prefix="/api/live", tags=["live"])

LIVE_RUN_ID = "live"


def _app_config(cfg: RunConfig) -> AppConfig:
    return AppConfig(**cfg.model_dump(exclude={"heading_prefix"}))


# The three builders below are the only places that touch the network or the index (tests replace them).
def _retriever(cfg: RunConfig, app_cfg: AppConfig) -> Retriever:
    embedder = GeminiEmbedder(api_key=deps.api_key(), embedding_model=app_cfg.embedding_model)
    store = ChromaStore(chunk_size=app_cfg.chunk_size, heading_prefix=cfg.heading_prefix)
    return Retriever(embedder, store, app_cfg.top_k)


def _llm(model: str) -> GeminiClient:
    return GeminiClient(api_key=deps.api_key(), llm_model=model)


def _chunk_lookup(chunk_size: int | None) -> dict:
    return {c.chunk_id: c for c in chunk_documents(load_knowledge_base(), chunk_size=chunk_size)}


def _need_live() -> None:
    if not deps.live_available():
        raise HTTPException(503, "Live questions need GEMINI_API_KEY.")


def _error(stage: str, e: Exception | str) -> dict:
    return {"status": "ERROR", "error": f"{type(e).__name__}: {e}" if isinstance(e, Exception) else e, "error_type": stage}


def _judge_path(version: str):
    return JUDGE_DIR / f"judge_live_{JUDGE_MODEL}_{version}.jsonl"


class RetrieveRequest(BaseModel):
    question: str
    config: RunConfig = RunConfig()


@router.post("/retrieve")
def retrieve(req: RetrieveRequest):
    _need_live()
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Empty question.")
    if req.config.context_mode != "retrieved":
        raise HTTPException(400, "Live questions use retrieved mode.")
    app_cfg = _app_config(req.config)
    t0 = time.perf_counter()
    try:
        results = _retriever(req.config, app_cfg).retrieve(question)
    except Exception as e:  # for example an empty index or a failed embedding call
        return _error("retrieval", e)
    ms = round((time.perf_counter() - t0) * 1000)
    return {"status": "SUCCESS", "live_id": uuid.uuid4().hex[:12], "question": question,
            "config": req.config.model_dump(), "retrieval_ms": ms,
            "retrieved": [_chunk_view(i + 1, c, s, set(), set()) for i, (c, s) in enumerate(results)]}


class GenerateRequest(BaseModel):
    live_id: str
    question: str
    config: RunConfig = RunConfig()
    retrieved: list[tuple[str, float]]  # (chunk_id, score) in rank order, as /retrieve returned them
    retrieval_ms: int


@router.post("/generate")
def generate(req: GenerateRequest):
    _need_live()
    app_cfg = _app_config(req.config)
    lookup = _chunk_lookup(app_cfg.chunk_size)
    missing = [cid for cid, _ in req.retrieved if cid not in lookup]
    if missing:
        raise HTTPException(409, f"Chunks not in the current index: {missing}")
    pairs = [(lookup[cid], score) for cid, score in req.retrieved]

    t0 = time.perf_counter()
    try:
        result = generate_answer(question=req.question, retrieved=pairs, llm=_llm(app_cfg.llm_model),
                                 prompt_version=app_cfg.prompt_version, temperature=app_cfg.temperature)
    except Exception as e:
        result = _error("generation", e)
    timings = {"retrieval_ms": req.retrieval_ms, "generation_ms": round((time.perf_counter() - t0) * 1000)}

    record = build_run_record(LIVE_RUN_ID, pairs, req.question, result, app_cfg, timings, None)
    record["live_id"] = req.live_id
    record["source"] = "live"
    log_run(record, deps.LIVE_LOG)

    cited = set(record["cited_chunk_ids"] or [])
    system, user = build_prompt(req.question, pairs, app_cfg.prompt_version)
    ok = record["status"] == "SUCCESS"
    size = app_cfg.chunk_size
    return {
        "status": record["status"], "error": record["error"], "error_type": record["error_type"],
        "live_id": req.live_id, "question": req.question, "config": req.config.model_dump(),
        "mode": "live", "context_mode": "retrieved",
        "collection": f"policy_cs{size}" if size else "policy_cs_full",
        "retrieved": [_chunk_view(i + 1, c, s, set(), cited) for i, (c, s) in enumerate(pairs)],
        "n_context_chunks": len(pairs), "missing_chunk_ids": [],
        "prompt": {"system": system, "user": user}, "prompt_chars": len(system) + len(user),
        "answer": {"answer": record["answer"], "cited_chunk_ids": record["cited_chunk_ids"], "refused": record["refused"]} if ok else None,
        "tokens": (record["token_counts"] or {}).get("token_used"),
        "usage": _usage(record["token_counts"]),
        "timings": timings, "query_point": None, "gold": None, "label": None, "judge": None,
    }


class JudgeRequest(BaseModel):
    live_id: str


def cached_judge(live_id: str) -> dict | None:
    """The cached faithful verdict for one live record, in the shape /judge returns it, or None."""
    hit = load_judge_results(_judge_path(PREFERRED["faithful"])).get((f"live-{live_id}", "faithful"))
    if hit is None:
        return None
    return {"status": "SUCCESS", "model": JUDGE_MODEL,
            "faithful": {"verdict": hit["verdict"], "reason": hit["reason"], "prompt": hit["prompt_version"]}}


@router.post("/judge")
def judge(req: JudgeRequest):
    _need_live()
    rec = next((r for r in reversed(read_records(deps.LIVE_LOG)) if r.get("live_id") == req.live_id), None)
    if rec is None:
        raise HTTPException(404, "No live record with that id.")
    if rec["status"] != "SUCCESS":
        raise HTTPException(409, "That question has no answer to judge.")
    if rec.get("refused"):  # a refusal says nothing that could be unfaithful, so it is not judged (like full_kb)
        return {"status": "NOT_APPLICABLE", "reason": "refusal"}
    version = PREFERRED["faithful"]
    path = _judge_path(version)
    sample_id = f"live-{req.live_id}"
    cached = load_judge_results(path).get((sample_id, "faithful"))
    if cached is None:
        try:
            chunks = build_faithful_chunks(rec, _chunk_lookup(rec["config"].get("chunk_size")))
            result = judge_faithful(rec["question"], chunks, rec["answer"], _llm(JUDGE_MODEL), version)
        except Exception as e:
            return _error("judge", e)
        call = {"sample_id": sample_id, "golden_id": None, "mode": "retrieved", "judge": "faithful"}
        cached = build_judge_record(call, result, JUDGE_MODEL, version)
        log_run(cached, path)
    if cached["status"] != "SUCCESS":
        return {"status": "ERROR", "error": cached["error"], "error_type": cached["error_type"]}
    return {"status": "SUCCESS", "model": JUDGE_MODEL,
            "faithful": {"verdict": cached["verdict"], "reason": cached["reason"], "prompt": cached["prompt_version"]}}
