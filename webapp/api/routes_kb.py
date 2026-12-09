"""Knowledge base pages: documents as loaded, and how a chunk size cuts them."""
from statistics import median

from fastapi import APIRouter

from src.ingestion.chunker import chunk_documents
from src.ingestion.loader import load_knowledge_base

router = APIRouter(prefix="/api/kb", tags=["knowledge base"])


@router.get("/documents")
def documents():
    docs = load_knowledge_base()
    sections = [{"source": d.source, "section": d.section, "doc_type": d.doc_type,
                 "updated_at": d.updated_at, "chars": len(d.text), "text": d.text} for d in docs]
    by_source: dict[str, dict] = {}
    for s in sections:
        entry = by_source.setdefault(s["source"], {"source": s["source"], "doc_type": s["doc_type"],
                                                   "updated_at": s["updated_at"], "n_sections": 0, "chars": 0})
        entry["n_sections"] += 1
        entry["chars"] += s["chars"]
    lengths = [s["chars"] for s in sections]
    return {
        "sources": list(by_source.values()),
        "sections": sections,
        "stats": {"n_sections": len(sections), "median_chars": median(lengths) if lengths else 0,
                  "max_chars": max(lengths, default=0)},
    }


@router.get("/chunks")
def chunks(chunk_size: int = 0):
    """chunk_size 0 means one chunk per section (the 'none' index)."""
    size = chunk_size or None
    cs = chunk_documents(load_knowledge_base(), chunk_size=size)
    lengths = [len(c.text) for c in cs]
    return {
        "chunk_size": size,
        "n_chunks": len(cs),
        "median_chars": median(lengths) if lengths else 0,
        "chunks": [{"chunk_id": c.chunk_id, "source": c.source, "section": c.section,
                    "doc_type": c.doc_type, "chars": len(c.text), "text": c.text} for c in cs],
    }
