"""Saved experiment snapshots. The chunk-size table is a snapshot of one scripts.rag.retrieval_sweep
run (2026-12-05); it is not recomputed here because the sweep needs the embedding API."""
import json

from fastapi import APIRouter, HTTPException

from webapp.api import deps

router = APIRouter(prefix="/api/experiments", tags=["experiments"])


@router.get("/chunk-sweep")
def chunk_sweep():
    path = deps.SNAPSHOTS / "chunk_sweep.json"
    if not path.exists():
        raise HTTPException(404, "No snapshot saved.")
    return json.loads(path.read_text(encoding="utf-8"))
