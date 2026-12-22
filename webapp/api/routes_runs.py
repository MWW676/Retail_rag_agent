"""Run history and per-run evaluation. All numbers come from the existing scoring code in
src/evaluation (retrieval_scoring, generation_scoring); this file only calls it and reshapes."""
from fastapi import APIRouter, HTTPException

from webapp.api import deps
from webapp.api.labels import labels_for_run, read_labels, summarize_labels
from src.evaluation.generation_scoring import evaluate_generation, summarize_generation
from src.evaluation.retrieval_scoring import build_chunk_lookup, describe_retrieval, evaluate_retrieval, summarize_retrieval
from src.utils.run_logger import load_latest_records

router = APIRouter(prefix="/api", tags=["runs"])

_CACHE: dict[tuple, dict] = {}


def _mtime() -> float:
    return deps.RUNS_LOG.stat().st_mtime if deps.RUNS_LOG.exists() else 0.0


@router.get("/golden")
def golden():
    return {"items": [{"id": g.id, "question": g.question, "category": g.category,
                       "n_required_facts": len(g.required_facts)} for g in deps.golden_items()]}


@router.get("/runs")
def runs():
    golden_ids = {g.id for g in deps.golden_items()}
    by_run: dict[str, list[dict]] = {}
    for r in deps.read_run_log():
        by_run.setdefault(r["run_id"], []).append(r)
    out = []
    for run_id, recs in by_run.items():
        gids = {r["golden_id"] for r in recs if r.get("golden_id") in golden_ids}
        ok = {r["golden_id"] for r in recs if r.get("status") == "SUCCESS" and r.get("golden_id") in golden_ids}
        cfg = recs[0]["config"]
        out.append({
            "run_id": run_id, "started": min(r["timestamp"] for r in recs),
            "n_records": len(recs), "n_items": len(gids), "n_success": len(ok),
            "mode": deps.run_mode(cfg), "chunk_size": cfg.get("chunk_size"), "top_k": cfg.get("top_k"),
            "prompt_version": cfg.get("prompt_version"), "llm_model": cfg.get("llm_model"), "embedding_model": cfg.get("embedding_model"),
            "eval_grade": len(gids) >= 40,
        })
    out.sort(key=lambda r: r["started"], reverse=True)
    return {"runs": out}


def _evaluate(run_id: str) -> dict:
    key = (run_id, _mtime())
    if key in _CACHE:
        return _CACHE[key]
    golden_items = deps.golden_items()
    all_recs = load_latest_records(deps.RUNS_LOG, run_id)
    if not all_recs:
        raise HTTPException(404, f"Unknown run_id {run_id}")
    if run_id == "live":  # copies of promoted live questions: only those golden items are in this run
        golden_items = [g for g in golden_items if g.id in all_recs]
    cfg = next(iter(all_recs.values()))["config"]
    mode = deps.run_mode(cfg)
    res: dict = {"run_id": run_id, "config": cfg, "mode": mode, "n_records": len(all_recs),
                 "n_golden": len(golden_items)}

    # retrieval metrics: only for retrieved-mode runs that cover every question with required facts
    res["retrieval"] = {"available": False, "reason": ""}
    if mode != "retrieved":
        res["retrieval"]["reason"] = "full_kb runs put the whole knowledge base in the prompt, so there is no retrieval ranking to score."
    else:
        try:
            top_k = int(cfg.get("top_k") or 5)
            ks = tuple(k for k in (1, 3, 5) if k <= top_k) or (top_k,)
            lookup = build_chunk_lookup(cfg.get("chunk_size"))
            rows = evaluate_retrieval(all_recs, golden_items, lookup, ks=ks)
            res["retrieval"] = {"available": True, "ks": list(ks), "rows": rows,
                                "summary": summarize_retrieval(rows),
                                "details": describe_retrieval(all_recs, golden_items, lookup, max(ks))}
        except (ValueError, KeyError) as e:
            res["retrieval"]["reason"] = f"Not scored: {e}"

    ok_recs = load_latest_records(deps.RUNS_LOG, run_id, success_only=True)
    gen_rows = evaluate_generation(ok_recs, golden_items)
    res["generation"] = {"rows": gen_rows, "summary": summarize_generation(gen_rows, golden_items)} if gen_rows \
        else {"rows": [], "summary": None}
    _CACHE[key] = res
    return res


@router.get("/runs/{run_id}/metrics")
def run_metrics(run_id: str):
    res = _evaluate(run_id)
    labels = labels_for_run(run_id)
    res_out = {k: v for k, v in res.items()}
    res_out["labels"] = summarize_labels(list(labels.values())) if labels else None
    return res_out


@router.get("/runs/{run_id}/items")
def run_items(run_id: str):
    res = _evaluate(run_id)
    recs = load_latest_records(deps.RUNS_LOG, run_id)
    labels = labels_for_run(run_id)
    retr = {r["golden_id"]: r for r in res["retrieval"].get("rows", [])} if res["retrieval"]["available"] else {}
    found = {q["golden_id"]: q["status"] for q in res["retrieval"].get("details", [])}
    gen = {r["golden_id"]: r for r in res["generation"]["rows"]}
    top = max(res["retrieval"].get("ks", [5]), default=5)
    items = []
    for g in deps.golden_items():
        rec = recs.get(g.id)
        if rec is None:
            continue
        r, ge, lab = retr.get(g.id), gen.get(g.id), labels.get(g.id)
        items.append({
            "golden_id": g.id, "category": g.category, "question": g.question, "status": rec["status"],
            "refused": rec.get("refused"),
            "hit": r[f"hit@{top}"] if r else None, "rr": r["rr"] if r else None,
            "refusal": ge["refusal"] if ge else None,
            "invalid_citations": ge["invalid_citations"] if ge else None,
            "leaked_sources": ge["leaked_sources"] if ge else None,
            "faithful": lab["faithful"] if lab else None, "correct": lab["correct"] if lab else None,
            "note": lab["note"] if lab else None,
            "retrieval": found.get(g.id),  # all | partial | missed; None when retrieval is not scored on this question
            "answer": rec.get("answer"), "reference_answer": g.reference_answer,
        })
    return {"run_id": run_id, "hit_k": top, "items": items}


@router.get("/labels/summary")
def labels_summary():
    return summarize_labels(read_labels())


@router.get("/judge/status")
def judge_status():
    return {"available": False,
            "reason": "The LLM judge is built in stage 2, day 4. Until then only the rule metrics and the human labels exist.",
            "human_labels": summarize_labels(read_labels())}
