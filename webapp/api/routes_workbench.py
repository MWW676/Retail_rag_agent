"""Labelling workbench: new questions asked live, waiting for a human faithful label.

  GET  /api/workbench/queue          live questions (latest SUCCESS record per live_id), split into unlabelled / labelled
  GET  /api/workbench/item/{live_id} one question: answer, retrieved chunks (cited ones marked), the label if any
  POST /api/workbench/golden         add the question to the golden set (needs its faithful label first)
  POST /api/workbench/label          save faithful Y/N + note (a refusal takes N/A: refusals are not labelled for faithfulness) (appended to the label store), then reveal the judge verdict

The judge verdict is only returned for a question that already has a label (blind labelling): the item endpoint
hides it until then, and /label returns it with the saved label. A question the judge has not seen yet is judged
at that moment. Adding a question to the golden set is a separate step, not here.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.evaluation import golden_set_loader as gsl
from src.evaluation.golden_promote import CATEGORIES, append_golden_item, build_item, next_golden_id, validate_entry
from src.evaluation.label_store import append_label, load_labels, split_for
from src.utils.run_logger import log_run, read_records
from webapp.api import deps
from webapp.api import routes_live
from webapp.api.routes_search import _chunk_view

router = APIRouter(prefix="/api/workbench")


def _sample_id(live_id: str) -> str:
    return f"live-{live_id}"


def _records() -> dict[str, dict]:
    """live_id -> latest SUCCESS record, in the order they were asked."""
    out: dict[str, dict] = {}
    for r in read_records(deps.LIVE_LOG):
        if r.get("live_id") and r.get("status") == "SUCCESS":
            out.pop(r["live_id"], None)
            out[r["live_id"]] = r
    return out


def _sections(lookup: dict) -> list[dict]:
    """Every (source, section) the knowledge base has under this question's chunking: where a required fact can live."""
    return [{"source": s, "section": sec} for s, sec in sorted({(c.source, c.section) for c in lookup.values()})]


def _label(live_id: str) -> dict | None:
    lab = load_labels(deps.LABELS_LOG).get(_sample_id(live_id))
    if lab is None or lab.get("faithful") not in ("Y", "N", "N/A"):
        return None
    return {"faithful": lab["faithful"], "note": lab.get("note") or "", "labelled_at": lab.get("labelled_at"),
            "golden_id": lab.get("golden_id")}


def _entry(rec: dict) -> dict:
    lab = _label(rec["live_id"])
    judge = routes_live.cached_judge(rec["live_id"]) if lab else None  # only for labelled questions: blind until then
    return {"live_id": rec["live_id"], "question": rec["question"], "timestamp": rec.get("timestamp"),
            "refused": rec.get("refused"), "faithful_applicable": not rec.get("refused"), "label": lab,
            "judge": judge["faithful"]["verdict"] if judge else None}


@router.get("/queue")
def queue():
    entries = [_entry(r) for r in _records().values()]
    todo = [e for e in entries if e["label"] is None]
    done = [e for e in entries if e["label"] is not None]
    return {"unlabelled": todo, "labelled": done, "counts": {"unlabelled": len(todo), "labelled": len(done)}}


@router.get("/item/{live_id}")
def item(live_id: str):
    rec = _records().get(live_id)
    if rec is None:
        raise HTTPException(404, "No answered live question with that id.")
    cfg = rec["config"]
    lookup = routes_live._chunk_lookup(cfg.get("chunk_size"))
    cited = set(rec.get("cited_chunk_ids") or [])
    chunks = []
    for i, (cid, score) in enumerate(rec["retrieved"]):
        if cid in lookup:
            chunks.append(_chunk_view(i + 1, lookup[cid], score, set(), cited))
        else:  # the knowledge base changed since the question was asked
            chunks.append({"rank": i + 1, "chunk_id": cid, "score": score, "source": "(chunk no longer in the knowledge base)",
                           "section": "", "doc_type": None, "updated_at": None, "chars": 0, "text": "", "is_gold": None,
                           "is_cited": cid in cited})
    label = _label(live_id)
    return {"live_id": live_id, "question": rec["question"], "timestamp": rec.get("timestamp"), "config": cfg,
            "answer": {"answer": rec["answer"], "cited_chunk_ids": rec.get("cited_chunk_ids") or [],
                       "refused": rec.get("refused")},
            "faithful_applicable": not rec.get("refused"), "retrieved": chunks, "label": label,
            "categories": CATEGORIES, "sections": _sections(lookup),
            "judge": routes_live.cached_judge(live_id) if label else None}  # blind until labelled


class LabelRequest(BaseModel):
    live_id: str
    faithful: str
    note: str = ""


@router.post("/label")
def label(req: LabelRequest):
    rec = _records().get(req.live_id)
    if rec is None:
        raise HTTPException(404, "No answered live question with that id.")
    allowed = ("N/A",) if rec.get("refused") else ("Y", "N")  # refusals are not labelled for faithfulness
    if req.faithful not in allowed:
        raise HTTPException(400, f"faithful must be {' or '.join(allowed)} for this question.")
    before = load_labels(deps.LABELS_LOG).get(_sample_id(req.live_id)) or {}
    saved = append_label({"sample_id": _sample_id(req.live_id), "source": "live", "live_id": req.live_id, "run_id": "live",
                          "faithful": req.faithful, "note": req.note.strip(),
                          "golden_id": before.get("golden_id"), "correct": before.get("correct"), "split": before.get("split")},
                         deps.LABELS_LOG)  # a later faithful edit keeps what promotion added
    if rec.get("refused"):
        return {"label": {"faithful": saved["faithful"], "note": saved["note"], "labelled_at": saved["labelled_at"]},
                "judge": None}
    judge = routes_live.cached_judge(req.live_id)
    if judge is None:
        try:
            judge = routes_live.judge(routes_live.JudgeRequest(live_id=req.live_id))
        except HTTPException as e:  # no API key: the label is saved, the verdict can be fetched later
            judge = {"status": "UNAVAILABLE", "error": e.detail}
    return {"label": {"faithful": saved["faithful"], "note": saved["note"], "labelled_at": saved["labelled_at"]},
            "judge": judge}


class FactIn(BaseModel):
    fact: str
    source: str
    section: str


class GoldenRequest(BaseModel):
    live_id: str
    category: str
    reference_answer: str
    required_facts: list[FactIn] = []
    correct: str


@router.post("/golden")
def add_to_golden(req: GoldenRequest):
    rec = _records().get(req.live_id)
    if rec is None:
        raise HTTPException(404, "No answered live question with that id.")
    sample_id = _sample_id(req.live_id)
    current = load_labels(deps.LABELS_LOG).get(sample_id)
    if current is None or current.get("faithful") not in ("Y", "N", "N/A"):
        raise HTTPException(409, "Save the faithful label first (for a refusal, mark it as reviewed).")
    if current.get("golden_id"):
        raise HTTPException(409, f"Already in the golden set as {current['golden_id']}.")
    if req.correct not in ("Y", "N"):
        raise HTTPException(400, "correct must be Y or N.")
    lookup = routes_live._chunk_lookup(rec["config"].get("chunk_size"))
    entry = {"question": rec["question"], "category": req.category, "reference_answer": req.reference_answer,
             "required_facts": [f.model_dump() for f in req.required_facts]}
    existing = gsl.golden_set_loader()
    try:
        validate_entry(entry, {(c.source, c.section) for c in lookup.values()}, existing)
    except ValueError as e:
        raise HTTPException(400, str(e))

    golden_id = next_golden_id(existing)
    asked_on = datetime.fromtimestamp(float(rec["timestamp"]), tz=timezone.utc).date().isoformat()
    item = build_item(golden_id, entry, f"{asked_on} live question {req.live_id}")
    try:
        original = append_golden_item(gsl.GOLDEN_SET_PATH, item)
    except ValueError as e:
        raise HTTPException(500, str(e))
    try:  # a copy of the record that now carries its golden id; the live record itself is never edited
        log_run({**rec, "golden_id": golden_id, "promoted_from": req.live_id}, deps.RUNS_LOG)
        append_label({**current, "golden_id": golden_id, "correct": req.correct, "split": split_for(golden_id)}, deps.LABELS_LOG)
    except Exception:
        gsl.GOLDEN_SET_PATH.write_text(original, encoding="utf-8")
        raise
    return {"golden_id": golden_id, "split": split_for(golden_id), "category": req.category}
