"""Library page: read, add, edit and delete knowledge base documents and prompts, with their version history.
The rules live in library_store; this file only maps them to HTTP. No model call, no index write."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from webapp.api import library_store as store

router = APIRouter(prefix="/api/library", tags=["library"])


class DocBody(BaseModel):
    text: str
    note: str = ""
    base: int = 0


class CheckBody(BaseModel):
    name: str | None = None
    text: str


class PromptBody(BaseModel):
    parts: dict[str, str]
    note: str = ""
    base: int = 0


def _run(fn, *args):
    try:
        return fn(*args)
    except store.Conflict as e:
        raise HTTPException(409, str(e))
    except store.LibraryError as e:
        raise HTTPException(400, str(e))


def _with_golden(history: dict) -> dict:
    needed = store.required_sections(history["name"])
    return {**history, "golden_ids": sorted({i for ids in needed.values() for i in ids})}


@router.get("/docs")
def docs():
    out = []
    for name in store.doc_names():
        h = store.doc_history(name)
        out.append({k: v for k, v in h.items() if k != "versions"} | {"text": h["versions"][-1]["text"]})
    return {"docs": out}


@router.get("/docs/{name}")
def doc(name: str):
    return _with_golden(_run(store.doc_history, name))


@router.post("/check-doc")
def check_doc(body: CheckBody):
    return _run(store.check_doc, body.name, body.text)


@router.post("/docs")
def create_doc(body: DocBody):
    return _with_golden(_run(store.create_doc, body.text, body.note))


@router.post("/docs/{name}/versions")
def save_doc(name: str, body: DocBody):
    return _with_golden(_run(store.save_doc, name, body.text, body.note, body.base))


@router.post("/docs/{name}/delete")
def delete_doc(name: str):
    return _with_golden(_run(store.set_doc_deleted, name, True))


@router.post("/docs/{name}/recover")
def recover_doc(name: str):
    return _with_golden(_run(store.set_doc_deleted, name, False))


@router.get("/prompts/{kind}")
def prompts(kind: str):
    return _run(store.prompt_versions, kind)


@router.post("/prompts/{kind}/check")
def check_prompt(kind: str, body: PromptBody):
    _run(store.prompt_versions, kind)  # unknown kind -> 400
    return store.check_prompt(kind, body.parts)


@router.post("/prompts/{kind}")
def save_prompt(kind: str, body: PromptBody):
    return _run(store.save_prompt, kind, body.parts, body.note, body.base)


@router.post("/prompts/{kind}/{version}/delete")
def delete_prompt(kind: str, version: int):
    return _run(store.delete_prompt, kind, version)
