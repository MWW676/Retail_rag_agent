"""Vector store pages: which indexes exist and a 2-D picture of one of them."""
import numpy as np
from fastapi import APIRouter, HTTPException

from webapp.api.deps import parse_collection_name
from src.storage.vector_store import ChromaStore

router = APIRouter(prefix="/api/index", tags=["vector store"])

HEAD = 24  # the first numbers of each vector, sent along so the page can show what an embedding looks like
_PCA_CACHE: dict[tuple[str, int], dict] = {}


def _store(name: str) -> ChromaStore:
    size, prefix = parse_collection_name(name)
    return ChromaStore(chunk_size=size, heading_prefix=prefix)


@router.get("/collections")
def collections():
    store = ChromaStore(chunk_size=500)
    out = []
    for col in store.client.list_collections():
        size, prefix = parse_collection_name(col.name)
        out.append({"name": col.name, "chunk_size": size, "heading_prefix": prefix, "count": col.count()})
    out.sort(key=lambda c: (c["chunk_size"] is None, c["chunk_size"] or 0, c["heading_prefix"]))
    return {"collections": out}


def pca_model(name: str) -> dict:
    """Project all stored vectors to 2-D with PCA (plain numpy). Cached per collection and size."""
    store = _store(name)
    count = store.collection.count()
    if count == 0:
        raise HTTPException(404, f"Collection {name} is empty or missing.")
    key = (name, count)
    if key in _PCA_CACHE:
        return _PCA_CACHE[key]
    resp = store.collection.get(include=["embeddings", "metadatas", "documents"])
    x = np.asarray(resp["embeddings"], dtype=float)
    mean = x.mean(axis=0)
    _, s, vt = np.linalg.svd(x - mean, full_matrices=False)
    comps = vt[:2]
    xy = (x - mean) @ comps.T
    var = (s ** 2) / (s ** 2).sum()
    points = [{"id": i, "source": m.get("source", ""), "section": m.get("section", ""),
               "doc_type": m.get("doc_type", ""), "chars": len(d), "x": float(p[0]), "y": float(p[1]),
               "head": [round(float(v), 4) for v in vec[:HEAD]]}
              for i, m, d, p, vec in zip(resp["ids"], resp["metadatas"], resp["documents"], xy, x)]
    model = {"mean": mean, "comps": comps, "points": points,
             "explained": [float(var[0]), float(var[1])], "dims": int(x.shape[1])}
    _PCA_CACHE[key] = model
    return model


def project(name: str, vector: list[float]) -> dict:
    """Place a query vector on the same 2-D map as the stored chunks."""
    m = pca_model(name)
    p = (np.asarray(vector, dtype=float) - m["mean"]) @ m["comps"].T
    return {"x": float(p[0]), "y": float(p[1])}


@router.get("/map")
def index_map(collection: str):
    m = pca_model(collection)
    return {"collection": collection, "dims": m["dims"], "explained_variance": m["explained"],
            "points": m["points"]}
